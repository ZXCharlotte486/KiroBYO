"""Volcengine read-only account control plane. Never send inference keys here.
Official Agent Plan APIs and finance API; personal Coding Plan uses the
OpenTOP compatibility contract documented by ark-cli. Explicit seat binding
is required until automatic caller identity can be verified.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit

from .cloud_auth import bound_entry, cloud_secret
from .queries import amount, balance, number, window, host_of

HOSTS = {'ark.cn-beijing.volces.com'}
ARK_HOST = 'ark.cn-beijing.volcengineapi.com'
OPEN_HOST = 'open.volcengineapi.com'
BILL_HOST = 'billing.volcengineapi.com'
ROUTES = {
    'payg': (BILL_HOST, 'billing', '2022-01-01', 'QueryBalanceAcct', 'GET'),
    'agent-personal': (ARK_HOST, 'ark', '2024-01-01', 'GetAFPUsage', 'POST'),
    'agent-team': (ARK_HOST, 'ark', '2024-01-01', 'GetSeatAFPUsage', 'POST'),
    'coding-personal': (OPEN_HOST, 'ark', '2024-01-01', 'GetCodingPlanUsage', 'POST'),
    'coding-team': (OPEN_HOST, 'ark', '2024-01-01', 'GetSeatInfoUsage', 'POST'),
}


def _sign(key, value):
    return hmac.new(key, value.encode(), hashlib.sha256).digest()


def signed_request(mode, secret, payload, now):
    host, service, version, action, method = ROUTES[mode]
    sid, sk, token = secret
    date = now.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    day = date[:8]
    body = json.dumps(payload, separators=(',', ':')).encode() if method == 'POST' else b''
    digest = hashlib.sha256(body).hexdigest()
    query = urlencode({'Action': action, 'Version': version})
    headers = {'host': host, 'x-date': date, 'x-content-sha256': digest}
    if method == 'POST':
        headers['content-type'] = 'application/json'
    if token:
        headers['x-security-token'] = token
    names = sorted(headers)
    signed = ';'.join(names)
    canonical = '\n'.join((method, '/', query, ''.join(k+':'+headers[k]+'\n' for k in names), signed, digest))
    scope = f'{day}/cn-beijing/{service}/request'
    message = '\n'.join(('HMAC-SHA256', date, scope, hashlib.sha256(canonical.encode()).hexdigest()))
    key = sk.encode()
    for part in (day, 'cn-beijing', service, 'request'):
        key = _sign(key, part)
    signature = _sign(key, message).hex()
    headers['Authorization'] = f'HMAC-SHA256 Credential={sid}/{scope}, SignedHeaders={signed}, Signature={signature}'
    headers['Accept'] = 'application/json'
    return f'https://{host}/?{query}', headers, body if method == 'POST' else None


def _reset(value, seconds=False):
    if type(value) is not int:
        return None
    value = value * 1000 if seconds else value
    return value if 10**12 <= value < 10**13 else None


def _afp(data, scope):
    quotas = []
    for key, label in [('AFPFiveHour','five_hour'),('AFPDaily','daily'),('AFPWeekly','weekly'),('AFPMonthly','month_total')]:
        row = data.get(key)
        if not isinstance(row, dict):
            continue
        total, used = number(row.get('Quota')), number(row.get('Used'))
        # A zero daily quota can mean this window does not apply.
        if total is None or total <= 0 or used is None or used < 0:
            continue
        q = window(label, total=total, used=used, remaining=max(0,total-used), reset=_reset(row.get('ResetTime')), unit='AFP')
        if q:
            q['scope'] = scope
            quotas.append(q)
    return quotas


def project(mode, body, seat_id=None):
    if not isinstance(body, dict):
        return None
    meta = body.get('ResponseMetadata')
    if not isinstance(meta, dict) or 'Error' in meta or meta.get('Action') != ROUTES[mode][3]:
        return None
    data = body.get('Result')
    if not isinstance(data, dict):
        return None
    if mode == 'payg':
        total = amount(data.get('AvailableBalance'))
        if total is None:
            return None
        b = balance('CNY',total, [(k,amount(data.get(v))) for k,v in [('cash','CashBalance'),('credit_limit','CreditLimit'),('frozen','FreezeAmount'),('debt','ArrearsBalance')]])
        b['scope'] = 'cloud_account'
        return {'billing_type':'pay_as_you_go','balances':[b]}
    if mode == 'agent-team':
        rows = data.get('SeatAFPUsages')
        if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict) or rows[0].get('SeatID')!=seat_id:
            return None
        data = rows[0]
    if mode.startswith('agent-'):
        quotas = _afp(data,'seat' if mode=='agent-team' else 'account')
        if not quotas:
            return None
        result = {'billing_type':'team_plan' if mode=='agent-team' else 'personal_plan','quotas':quotas}
        if data.get('PlanType') in ('Small','Medium','Large','Max'):
            result['plan_name'] = 'Agent Plan '+data['PlanType']
        return result
    if mode in ('coding-personal','coding-team'):
        # Candidate response projection; do not guess nested layouts or ratios.
        if mode=='coding-team' and (not seat_id or data.get('SeatID')!=seat_id):
            return None
        rows = data.get('QuotaUsage')
        if not isinstance(rows,list):
            return None
        quotas=[]; seen=set()
        for row in rows:
            if not isinstance(row,dict): continue
            label = {'session':'five_hour','weekly':'weekly','monthly':'month_total'}.get(row.get('Level'))
            used=number(row.get('Percent'))
            if label is None or label in seen or used is None or not 0<=used<=100: continue
            seen.add(label)
            q=window(label,percent=100-used,reset=_reset(row.get('ResetTimestamp'),seconds=True))
            q['scope']='seat' if mode=='coding-team' else 'account'; quotas.append(q)
        return {'billing_type':'team_plan' if mode=='coding-team' else 'personal_plan','plan_name':'Coding Plan','quotas':quotas,'source':'community'} if quotas else None
    return None


def query(provider, entry, store, request_json, timeout_seconds):
    if provider.get('preset_id')!='volcengine' or not isinstance(entry,dict):
        return None
    mode=entry.get('mode')
    if mode not in ROUTES:
        return None
    # Data plane identifies product family, not personal/team edition. Never
    # guess the latter from an identical endpoint or fall back on auth errors.
    path=urlsplit(provider.get('base_url','')).path.rstrip('/')
    allowed = {'payg':('/api/v3','/api/compatible'), 'agent-personal':('/api/plan','/api/plan/v3'), 'agent-team':('/api/plan','/api/plan/v3'), 'coding-personal':('/api/coding','/api/coding/v3'), 'coding-team':('/api/coding','/api/coding/v3')}
    if path not in allowed[mode]:
        return None
    ref=bound_entry(provider,entry,'volcengine',HOSTS)
    secret=cloud_secret(store,ref) if ref else None
    if secret is None:
        return None
    seat=entry.get('seat_id') if mode in ('agent-team','coding-team') else None
    if mode in ('agent-team','coding-team') and (not isinstance(seat,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',seat)):
        return None
    # The CN finance API does not return currency. Require explicit currency
    # confirmation rather than assume an international account uses CNY.
    if mode=='payg' and entry.get('currency')!='CNY':
        return None
    payload = {'SeatID':seat,'Scene':''} if mode=='coding-team' else {'SeatIDs':[seat]} if seat else {}
    url,headers,data=signed_request(mode,secret,payload,datetime.now(timezone.utc))
    body,error=request_json(url,headers=headers,data=data,timeout_seconds=timeout_seconds)
    return project(mode,body,seat)
