"""Alibaba Cloud read-only finance and team statistics (BSS RPC and ACS3).

The billing API describes the entire cloud account. Team statistics are grouped
by seat type, never a particular inference key's own or shared-pool quota.
"""
from __future__ import annotations
import base64, hashlib, hmac, uuid, re, json
from datetime import datetime, timezone
from urllib.parse import quote, urlencode
from .cloud_auth import bound_entry, cloud_secret
from .queries import amount, balance, window, host_of, china_billing_month

PAYG_HOSTS={'dashscope.aliyuncs.com','dashscope-intl.aliyuncs.com','dashscope-us.aliyuncs.com'}
TEAM_HOSTS={'token-plan.cn-beijing.maas.aliyuncs.com','token-plan.ap-southeast-1.maas.aliyuncs.com'}
BSS_HOSTS={'business.aliyuncs.com','business.ap-southeast-1.aliyuncs.com'}
TEAM_HOST='modelstudio.ap-southeast-1.aliyuncs.com'
TEAM_PATH='/tokenplan/subscription/stats'


def _encoded(params):
    return urlencode(sorted(params.items()),quote_via=quote,safe='~')


def rpc_balance_url(host, sid, sk, token, date, nonce):
    if host not in BSS_HOSTS: raise ValueError('unknown billing host')
    params={'Action':'QueryAccountBalance','Version':'2017-12-14','Format':'JSON','AccessKeyId':sid,'SignatureMethod':'HMAC-SHA1','SignatureVersion':'1.0','Timestamp':date,'SignatureNonce':nonce}
    if token: params['SecurityToken']=token
    canonical='GET&%2F&'+quote(_encoded(params),safe='~')
    params['Signature']=base64.b64encode(hmac.new((sk+'&').encode(),canonical.encode(),hashlib.sha1).digest()).decode()
    return 'https://'+host+'/?'+_encoded(params)


def team_headers(sid, sk, token, date, nonce, *, host=TEAM_HOST, path=TEAM_PATH, action='GetSubscriptionStats', params=None):
    digest=hashlib.sha256(b'').hexdigest()
    headers={'host':host,'x-acs-action':action,'x-acs-version':'2026-02-10','x-acs-date':date,'x-acs-content-sha256':digest,'x-acs-signature-nonce':nonce}
    if token: headers['x-acs-security-token']=token
    names=sorted(headers); signed=';'.join(names)
    canonical='GET\n'+path+'\n'+_encoded(params or {})+'\n'+''.join(k+':'+headers[k].strip()+'\n' for k in names)+'\n'+signed+'\n'+digest
    text='ACS3-HMAC-SHA256\n'+hashlib.sha256(canonical.encode()).hexdigest()
    sig=hmac.new(sk.encode(),text.encode(),hashlib.sha256).hexdigest()
    headers['Authorization']=f'ACS3-HMAC-SHA256 Credential={sid},SignedHeaders={signed},Signature={sig}'
    headers['Accept']='application/json'
    return headers


def project_balance(body):
    d=body.get('Data') if isinstance(body,dict) and body.get('Success') is True else None
    if not isinstance(d,dict) or d.get('Currency') not in ('CNY','USD','JPY'): return None
    total=amount(d.get('AvailableAmount'))
    if total is None: return None
    row=balance(d['Currency'],total,[('cash',amount(d.get('AvailableCashAmount'))),('credit_limit',amount(d.get('CreditAmount')))])
    row['scope']='cloud_account'
    return {'balances':[row],'billing_type':'pay_as_you_go'}


def _timestamp(value):
    # Official examples and contract are milliseconds. Do not guess units.
    return value if type(value) is int and 10**12<=value<10**13 else None


def project_team(body):
    d=body.get('Data') if isinstance(body,dict) and body.get('Success') is True else None
    if not isinstance(d,dict) or not isinstance(d.get('Items'),list) or not d['Items']: return None
    groups=[]; quotas=[]; seen=set()
    for row in d['Items']:
        if not isinstance(row,dict): return None
        tier=row.get('SeatType'); total=row.get('TotalSeats'); assigned=row.get('AssignedSeats')
        if tier not in ('standard','pro','max') or tier in seen or type(total) is not int or type(assigned) is not int or not 0<=assigned<=total: return None
        seen.add(tier)
        groups.append({'tier':tier,'total':total,'assigned':assigned})
        w=window('seat_type_credits',total=row.get('SeatCredits'),remaining=row.get('SeatRemainingCredits'),reset=_timestamp(row.get('SeatRefreshTime')),unit='Credits')
        if w is not None:
            w.update(model_name=tier,scope='seat_type'); quotas.append(w)
    return {'billing_type':'team_plan','quotas':quotas,'team_seat_groups':groups,'subscription_cycle_end':_timestamp(d.get('SubscriptionEndTime'))}


def query(provider, entry, store, request_json, timeout_seconds):
    if provider.get('preset_id') not in ('qwen','qwen-tokenplan'): return None
    mode=entry.get('mode') if isinstance(entry,dict) else None
    if mode=='personal': return query_personal(provider,entry,store,request_json,timeout_seconds)
    hosts=PAYG_HOSTS if mode=='payg' else TEAM_HOSTS if mode=='team' else set()
    ref=bound_entry(provider,entry,'alibaba',hosts)
    if not ref: return None
    secret=cloud_secret(store,ref)
    if secret is None: return None
    sid,sk,token=secret
    date=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'); nonce=uuid.uuid4().hex
    if mode=='payg':
        host=entry.get('billing_host')
        if host not in BSS_HOSTS: return None
        url=rpc_balance_url(host,sid,sk,token,date,nonce)
        body,error=request_json(url,headers={'Accept':'application/json'},timeout_seconds=timeout_seconds)
        result=project_balance(body)
        if entry.get('include_billing') is not True: return result
        # The management region is explicit and restricted to current verified hosts.
        region=entry.get('management_region')
        report=None
        if region in ('cn-beijing','ap-southeast-1'):
            month,start,end=china_billing_month()
            report=query_monthly_bill(sid,sk,token,date,region,month,start,end,request_json,timeout_seconds)
        if report is not None:
            if result is None: result={'billing_type':'pay_as_you_go','report_errors':['alibaba-balance']}
            result['official_reports']=[report]
        elif result is not None:
            result['report_errors']=['alibaba-monthly-bill']
        return result
    region=entry.get('management_region')
    if region not in ('cn-beijing','ap-southeast-1') or host_of(provider.get('base_url','')) != f'token-plan.{region}.maas.aliyuncs.com': return None
    host=f'modelstudio.{region}.aliyuncs.com'
    def read(path,action,params=None):
        qs=_encoded(params or {})
        url='https://'+host+path+('?' + qs if qs else '')
        headers=team_headers(sid,sk,token,date,uuid.uuid4().hex,host=host,path=path,action=action,params=params)
        body,_=request_json(url,headers=headers,timeout_seconds=timeout_seconds)
        return body
    result=project_team(read(TEAM_PATH,'GetSubscriptionStats'))
    if result is None: return None
    errors=[]
    seat=entry.get('seat_id')
    if seat is not None:
        if isinstance(seat,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}',seat):
            body=read('/tokenplan/subscription/seat-detail','GetSubscriptionSeatDetails',{'PageNo':1,'PageSize':1,'SeatId':seat})
            quotas=project_seat(body,seat)
            if quotas: result['quotas'].extend(quotas)
            else: errors.append('alibaba-seat')
        else: errors.append('alibaba-seat')
    if entry.get('include_shared_packages') is True:
        body=read('/tokenplan/subscription/shared-packages','ListSubscriptionSharedPackages',{'PageNo':1,'PageSize':20,'StatusList.1':'NORMAL'})
        quotas=project_shared(body)
        if quotas is None: errors.append('alibaba-shared-packages')
        else: result['quotas'].extend(quotas)
    if errors: result['report_errors']=errors
    return result


def _equity_windows(row, label, scope):
    equities=row.get('EquityList')
    if not isinstance(equities,list): return []
    out=[]
    for equity in equities:
        if not isinstance(equity,dict) or equity.get('EquityType')!='CREDITS': continue
        w=window(label,total=equity.get('CycleTotalValue'),remaining=equity.get('CycleSurplusValue'),reset=_timestamp(equity.get('CycleEndTime')),unit='Credits')
        if w:
            w['scope']=scope; out.append(w)
    return out


def _complete_items(body):
    d=body.get('Data') if isinstance(body,dict) and body.get('Success') is True else None
    if not isinstance(d,dict) or not isinstance(d.get('Items'),list): return None
    if type(d.get('Total')) is not int or d['Total']!=len(d['Items']) or d.get('PageNo')!=1: return None
    return d['Items']


def project_seat(body, seat):
    rows=_complete_items(body)
    if not rows or len(rows)!=1 or not isinstance(rows[0],dict): return None
    row=rows[0]
    if row.get('SeatId')!=seat or row.get('Status')!='NORMAL' or row.get('AssignedStatus')!='ASSIGNED': return None
    return _equity_windows(row,'seat_credits','seat') or None


def project_shared(body):
    rows=_complete_items(body)
    if rows is None: return None
    out=[]; seen=set()
    for row in rows:
        if not isinstance(row,dict) or row.get('Status')!='NORMAL': return None
        ident=row.get('InstanceCode')
        if not isinstance(ident,str) or not ident or ident in seen: return None
        seen.add(ident)
        windows=_equity_windows(row,'shared_pool','team')
        if not windows: return None
        # Keep independent package windows; never sum unlike expiry periods.
        for w in windows: w['model_name']=f'#{len(seen)}'
        out.extend(windows)
    return out


# CLI 2.8 console gateway. Explicitly authorized console access token, not a
# model API key; no browser cookie extraction or login side effects.
_PERSONAL_GATEWAYS = {
    ('cn-beijing','domestic'): ('bailian-cs.console.aliyun.com','BroadScopeAspnGateway'),
    ('cn-beijing','international'): ('bailian-cs.console.alibabacloud.com','BroadScopeAspnGateway'),
    ('ap-southeast-1','domestic'): ('modelstudio-cs.console.aliyun.com','IntlBroadScopeAspnGateway'),
    ('ap-southeast-1','international'): ('bailian-singapore-cs.alibabacloud.com','IntlBroadScopeAspnGateway'),
}
_PERSONAL_API='zeldaHttp.apikeyMgr./tokenplan/personal/api/v2/usage'


def project_personal(body):
    from .queries import number
    if not isinstance(body,dict) or body.get('success') is False or body.get('hasQuotaData') is False:
        return None
    # Gateway responses can wrap a successful result in data/result. Reject
    # failure envelopes even if they happen to contain numeric fields.
    for _ in range(3):
        if body.get('success') is False or body.get('errorCode') or body.get('hasQuotaData') is False:
            return None
        if any(k.startswith('per') and k.endswith('Percentage') for k in body):
            break
        child=body.get('data',body.get('result'))
        if not isinstance(child,dict): return None
        body=child
    quotas=[]
    for prefix,label in [('per5Hour','five_hour'),('per1Day','daily'),('per1Week','weekly'),('per1Month','month_total')]:
        ratio=number(body.get(prefix+'Percentage'))
        # CLI quota-box defines this field as a consumed ratio in [0,1].
        if ratio is None or not 0<=ratio<=1: continue
        w=window(label,percent=(1-ratio)*100,reset=_timestamp(body.get(prefix+'ResetTime')))
        w['scope']='account'; quotas.append(w)
    return {'billing_type':'personal_plan','quotas':quotas,'plan_name':'Token Plan','source':'community'} if quotas else None


def query_personal(provider, entry, store, request_json, timeout_seconds):
    import json
    from ..credential_store import CredentialStoreError, decode_provider_secrets
    ref=bound_entry(provider,entry,'alibaba',TEAM_HOSTS)
    if not ref: return None
    region=entry.get('management_region'); site=entry.get('console_site')
    route=_PERSONAL_GATEWAYS.get((region,site))
    if not route or host_of(provider.get('base_url','')) != f'token-plan.{region}.maas.aliyuncs.com': return None
    try: token=decode_provider_secrets(store.get(ref)).api_key
    except CredentialStoreError: return None
    if not token or token.startswith(('sk-','sk-sp-')) or any(c in token for c in '\r\n'): return None
    host,action=route
    url='https://'+host+'/cli/api.json?'+urlencode({'action':action,'product':'sfm_bailian','api':_PERSONAL_API})
    params={'Api':_PERSONAL_API,'V':'1.0','Data':{'cornerstoneParam':{'protocol':'V2','console':'ONE_CONSOLE','productCode':'p_efm','switchUserType':3,'consoleSite':'BAILIAN_ALIYUN'}}}
    data=urlencode({'params':json.dumps(params,separators=(',',':')),'region':region}).encode()
    body,error=request_json(url,headers={'Authorization':'Bearer '+token,'Content-Type':'application/x-www-form-urlencoded','Accept':'application/json'},data=data,timeout_seconds=timeout_seconds)
    return project_personal(body)


def query_monthly_bill(sid,sk,token,date,region,month,start,end,request_json,timeout_seconds):
    # SDK serializes complex query parameters as JSON, not dotted RPC fields.
    host=f'modelstudio.{region}.aliyuncs.com'
    path='/modelstudio/billing/overview'
    dimensions=[{'code':code,'values':[value],'selectType':'IN'} for code,value in
                [('MAAS_TYPE','inference'),('CHARGE_TYPE','postpaid'),('FEE_TYPE','billing')]]
    params={'billMonth':month,'groupBy':json.dumps([{'code':'MAAS_TYPE'}],separators=(',',':')),
            'filter':json.dumps({'dimensions':dimensions},separators=(',',':')),
            'regionId':region,'granularity':'MONTH','zeroFilter':'false'}
    headers=team_headers(sid,sk,token,date,uuid.uuid4().hex,host=host,path=path,action='GetBillingOverview',params=params)
    body,_=request_json('https://'+host+path+'?'+_encoded(params),headers=headers,timeout_seconds=timeout_seconds)
    return project_monthly_bill(body,start,end)


def project_monthly_bill(body,start,end):
    d=body.get('data') if isinstance(body,dict) and body.get('success') is True else None
    if not isinstance(d,dict) or not isinstance(d.get('currency'),str) or not re.fullmatch(r'[A-Z]{3}',d['currency']): return None
    rows=d.get('groups'); total=amount(d.get('totalAmount'))
    # Only accept the requested inference group; no fabricated zero on empty data.
    if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict) or rows[0].get('key')!='inference': return None
    if total is None or amount(rows[0].get('amount'))!=total: return None
    return {'scope':'modelstudio_inference','metric':'reported_cost','period_start':start,'period_end':end,
            'amounts':[{'currency':d['currency'],'amount':str(total)}]}
