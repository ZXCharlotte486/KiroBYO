"""Opt-in AWS/GCP billing reports. These read operations can themselves cost money.
No background refresh, no automatic pagination/retry, no inference credentials.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from urllib.parse import urlsplit

from ..credential_store import CredentialStoreError, decode_provider_secrets
from ..paths import app_home
from .cache import QueryCache
from .cloud_auth import bound_entry, cloud_secret
from .queries import amount, host_of
from .reports import _date_range

AWS_HOST = 'ce.us-east-1.amazonaws.com'
GCP_HOST = 'generativelanguage.googleapis.com'
_CACHE_KEY = secrets.token_bytes(32)
_CACHE = QueryCache(max_entries=128, ttl=6 * 3600)


def kind_for(provider):
    host = host_of(provider.get('base_url', ''))
    if provider.get('preset_id') == 'bedrock' and re.fullmatch(r'bedrock-runtime\.[a-z]{2}(?:-[a-z]+)+-\d\.amazonaws\.com', host) and urlsplit(provider['base_url']).path.rstrip('/') == '':
        return 'aws'
    if provider.get('preset_id') == 'gemini' and host == GCP_HOST:
        return 'google'
    return None


def _sign(key, value):
    return hmac.new(key, value.encode(), hashlib.sha256).digest()


def aws_request(secret, account, start, end, now):
    sid, sk, token = secret
    payload = {'TimePeriod': {'Start': start, 'End': end}, 'Granularity': 'DAILY',
               'Metrics': ['UnblendedCost'], 'Filter': {'And': [
                   {'Dimensions': {'Key': 'SERVICE', 'Values': ['Amazon Bedrock']}},
                   {'Dimensions': {'Key': 'LINKED_ACCOUNT', 'Values': [account]}}]}}
    data = json.dumps(payload, separators=(',', ':')).encode()
    stamp = now.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    day = stamp[:8]
    headers = {'host': AWS_HOST, 'content-type': 'application/x-amz-json-1.1',
               'x-amz-date': stamp, 'x-amz-target': 'AWSInsightsIndexService.GetCostAndUsage'}
    if token:
        headers['x-amz-security-token'] = token
    keys = sorted(headers)
    signed = ';'.join(keys)
    canonical = '\n'.join(('POST', '/', '', ''.join(f'{k}:{headers[k]}\n' for k in keys), signed, hashlib.sha256(data).hexdigest()))
    scope = f'{day}/us-east-1/ce/aws4_request'
    message = '\n'.join(('AWS4-HMAC-SHA256', stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()))
    key = ('AWS4' + sk).encode()
    for part in (day, 'us-east-1', 'ce', 'aws4_request'):
        key = _sign(key, part)
    headers['Authorization'] = f'AWS4-HMAC-SHA256 Credential={sid}/{scope}, SignedHeaders={signed}, Signature={_sign(key,message).hex()}'
    return f'https://{AWS_HOST}/', headers, data


def _currency(v):
    return isinstance(v, str) and re.fullmatch(r'[A-Z]{3}', v) is not None


def _report(metric, scope, start, end, values):
    return {'metric': metric, 'scope': scope, 'period_start': start, 'period_end': end,
            'amounts': [{'currency': k, 'amount': str(v)} for k, v in sorted(values.items())]}


def project_aws(body, start, end):
    if not isinstance(body, dict) or body.get('NextPageToken') or not isinstance(body.get('ResultsByTime'), list):
        return None
    expected = set()
    day = datetime.fromisoformat(start)
    while day.date().isoformat() < end:
        expected.add((day.date().isoformat(), (day + timedelta(days=1)).date().isoformat()))
        day += timedelta(days=1)
    values = {}
    for row in body['ResultsByTime']:
        if not isinstance(row, dict) or not isinstance(row.get('TimePeriod'), dict) or type(row.get('Estimated')) is not bool:
            return None
        period = row['TimePeriod']; pair = (period.get('Start'), period.get('End'))
        if not all(isinstance(v,str) for v in pair) or pair not in expected:
            return None
        expected.remove(pair)
        total = row.get('Total'); metric = total.get('UnblendedCost') if isinstance(total, dict) else None
        if not isinstance(metric, dict) or not _currency(metric.get('Unit')) or amount(metric.get('Amount')) is None:
            return None
        c = metric['Unit']; values[c] = values.get(c, Decimal(0)) + amount(metric['Amount'])
    if expected or not values:
        return None
    return _report('aws_unblended_cost', 'aws_linked_account', start, end, values)


def _valid_google(entry):
    patterns = {'billing_project': r'[a-z][a-z0-9-]{4,28}[a-z0-9]', 'usage_project': r'[a-z][a-z0-9-]{4,28}[a-z0-9]',
                'export_table': r'[a-z][a-z0-9-]{4,28}[a-z0-9]\.[A-Za-z0-9_]{1,128}\.gcp_billing_export_(?:resource_)?v1_[A-Za-z0-9_]{1,128}',
                'service_id': r'[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}', 'location': r'[A-Za-z0-9-]{2,40}'}
    return all(isinstance(entry.get(k),str) and re.fullmatch(p,entry[k]) for k,p in patterns.items()) and type(entry.get('maximum_bytes_billed')) is int and 1 <= entry['maximum_bytes_billed'] <= 10**12


def google_request(entry, token, start, end, timeout_seconds):
    # Table identifier is strictly validated. All user-selected values are bound parameters.
    sql = f'''SELECT currency, CAST(SUM(CAST(cost AS NUMERIC) + IFNULL((SELECT SUM(CAST(c.amount AS NUMERIC)) FROM UNNEST(credits) c),0)) AS STRING) AS net_cost
FROM `{entry['export_table']}`
WHERE usage_start_time >= TIMESTAMP(@start_date) AND usage_start_time < TIMESTAMP(@end_date)
AND project.id = @project_id AND service.id = @service_id GROUP BY currency'''
    params = [('start_date','DATE',start),('end_date','DATE',end),('project_id','STRING',entry['usage_project']),('service_id','STRING',entry['service_id'])]
    body = {'query':sql, 'useLegacySql':False, 'parameterMode':'NAMED', 'maximumBytesBilled':str(entry['maximum_bytes_billed']),
            'location':entry['location'], 'timeoutMs':max(100,min(5000,int(timeout_seconds*1000)-500)), 'maxResults':20,
            'queryParameters':[{'name':n,'parameterType':{'type':t},'parameterValue':{'value':v}} for n,t,v in params]}
    return ('https://bigquery.googleapis.com/bigquery/v2/projects/'+entry['billing_project']+'/queries',
            {'Authorization':'Bearer '+token,'Content-Type':'application/json','Accept':'application/json'},json.dumps(body).encode())


def project_google(body, start, end):
    if not isinstance(body,dict) or body.get('jobComplete') is not True or body.get('errors') or body.get('pageToken'):
        return None
    rows=body.get('rows'); schema=body.get('schema'); fields=schema.get('fields') if isinstance(schema,dict) else None
    if not isinstance(rows,list) or not rows or str(body.get('totalRows'))!=str(len(rows)) or not isinstance(fields,list) or len(fields)!=2 or not all(isinstance(f,dict) for f in fields) or [f.get('name') for f in fields]!=['currency','net_cost']:
        return None
    values={}
    for row in rows:
        f=row.get('f') if isinstance(row,dict) else None
        if not isinstance(f,list) or len(f)!=2 or not all(isinstance(x,dict) for x in f): return None
        c,v=f[0].get('v'),amount(f[1].get('v'))
        if not _currency(c) or v is None or c in values: return None
        values[c]=v
    return _report('gcp_net_export_cost','gcp_project_service',start,end,values)


def query(provider, entry, store, request_json, timeout_seconds, *, now=None):
    kind=kind_for(provider)
    if not kind or not isinstance(entry,dict) or entry.get('allow_paid_queries') is not True:
        return None
    ref=bound_entry(provider,entry,kind,{host_of(provider['base_url'])})
    if not ref: return None
    now=now or datetime.now(timezone.utc); start,end=(x.date().isoformat() for x in _date_range(now))
    if kind=='aws':
        account=entry.get('linked_account_id'); secret=cloud_secret(store,ref)
        if not secret or not isinstance(account,str) or not re.fullmatch(r'\d{12}',account): return None
        request=lambda: aws_request(secret,account,start,end,now)
        project=project_aws; credential=secret
    else:
        if not _valid_google(entry): return None
        try: token=decode_provider_secrets(store.get(ref)).api_key
        except CredentialStoreError: return None
        if not token or any(c in token for c in '\r\n'): return None
        request=lambda: google_request(entry,token,start,end,timeout_seconds)
        project=project_google; credential=token
    # Do not store raw credentials or authenticated requests. Partition by workspace,
    # instance, explicit query parameters and current secret to prevent stale identity reuse.
    key=hmac.new(_CACHE_KEY,json.dumps([str(app_home()),provider.get('id'),provider.get('base_url'),entry,credential,start,end],sort_keys=True).encode(),hashlib.sha256).digest()
    def load():
        url,headers,data=request()
        body,error=request_json(url,headers=headers,data=data,timeout_seconds=timeout_seconds)
        report=project(body,start,end)
        return {'official_reports':[report],'billing_type':'pay_as_you_go','report_updated_at':now.timestamp(),'updated_at':now.timestamp()} if report is not None else None
    return _CACHE.get_or_load(key,load)
