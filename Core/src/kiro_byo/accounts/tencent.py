"""Tencent TokenHub read-only TC3 management adapter (2026-03-22)."""
from __future__ import annotations
import hashlib, hmac, json, re, time
from datetime import datetime, timezone
from .queries import window, host_of, amount, balance, china_billing_month
from .cloud_auth import bound_entry, cloud_secret

HOST='tokenhub.tencentcloudapi.com'
ACTIONS={'personal':'DescribeTokenPlanPersonalPackage','team':'DescribeTokenPlan','payg':'DescribeAccountBalance','team-key':'DescribeTokenPlanApiKeyList','monthly-bill':'DescribeBillSummaryByProduct'}
BILLING_HOST='billing.tencentcloudapi.com'


def sign(action, payload, secret_id, secret_key, region, stamp, token=None):
    if action not in ACTIONS.values(): raise ValueError('not a read-only action')
    service,host,version=('billing',BILLING_HOST,'2018-07-09') if action in (ACTIONS['payg'],ACTIONS['monthly-bill']) else ('tokenhub',HOST,'2026-03-22')
    data=json.dumps(payload,separators=(',',':'),ensure_ascii=False).encode()
    digest=lambda x:hashlib.sha256(x).hexdigest()
    mac=lambda k,s:hmac.new(k,s.encode(),hashlib.sha256).digest()
    date=datetime.fromtimestamp(stamp,timezone.utc).strftime('%Y-%m-%d')
    scope=f'{date}/{service}/tc3_request'
    content='application/json; charset=utf-8'; signed='content-type;host;x-tc-action'
    canonical=f'POST\n/\n\ncontent-type:{content}\nhost:{host}\nx-tc-action:{action.lower()}\n\n{signed}\n{digest(data)}'
    string=f'TC3-HMAC-SHA256\n{stamp}\n{scope}\n{digest(canonical.encode())}'
    k=mac(mac(mac(('TC3'+secret_key).encode(),date),service),'tc3_request')
    signature=mac(k,string).hex()
    headers={'Content-Type':content,'Host':host,'X-TC-Action':action,'X-TC-Version':version,'X-TC-Region':region,'X-TC-Timestamp':str(stamp),'Authorization':f'TC3-HMAC-SHA256 Credential={secret_id}/{scope}, SignedHeaders={signed}, Signature={signature}'}
    if token: headers['X-TC-Token']=token
    return data,headers


def project(body, mode, expected):
    d=body.get('Response') if isinstance(body,dict) else None
    if not isinstance(d,dict) or d.get('Error'): return None
    if mode=='payg':
        total=amount(d.get('RealBalance'))
        if total is None: return None
        components=[]
        for label,field in [('cash','CashAccountBalance'),('granted','PresentAccountBalance'),('income','IncomeIntoAccountBalance'),('frozen','FreezeAmount'),('debt','OweAmount'),('credit_limit','CreditAmount')]:
            v=amount(d.get(field))
            if v is not None: components.append((label,v/100))
        row=balance('CNY',total/100,components); row['scope']='cloud_account'
        return {'billing_type':'pay_as_you_go','balances':[row]}
    if mode=='personal':
        if d.get('ProductType')!=expected or d.get('PackageStatus') not in ('active','used_up','isolated','stopped','destroyed','unpurchased','processing','failed'): return None
        status=d['PackageStatus']
        w=window('plan_total',total=d.get('TotalCredits'),used=d.get('TotalUsed'),unit='Credits') if status in ('active','used_up') else None
        return {'billing_type':'personal_plan','plan_name':expected,'subscription_status':status,'available':status=='active','quotas':[w] if w else [],'subscription_expires_at':d.get('ExpireTime'),'subscription_cycle_end':d.get('PeriodEndDate')}
    if d.get('TeamId')!=expected or d.get('Status') not in ('enable','disable'): return None
    p=d.get('PackageInfo'); windows=[]; product=d.get('ProductType')
    unit={'enterprise':'Credits','enterprise-auto':'Tokens'}.get(product)
    if isinstance(p,dict) and unit:
        for label,t,u in [('plan_total','TotalQuota','TotalUsed'),('team_shared','SharedPool','SharedUsed'),('team_allocated','ExclusiveAllocated','ExclusiveUsed')]:
            w=window(label,total=p.get(t),used=p.get(u),unit=unit)
            if w: windows.append(w)
    result={'billing_type':'team_plan','subscription_status':d['Status'],'available':d['Status']=='enable' and d.get('StopReason') not in ('ISOLATED','FROZEN','EXHAUSTED','DESTROYED'),'quotas':windows,'plan_name':product}
    # API keys are not employee seats. Never conflate the two.
    result['team_key_counts']={k:d[v] for k,v in [('used','ApiKeyCount'),('limit','ApiKeyMax')] if type(d.get(v)) is int and d[v]>=0}
    return result


def query(provider, entry, store, request_json, timeout_seconds):
    if provider.get('preset_id')!='hunyuan' or host_of(provider.get('base_url',''))!='tokenhub.tencentmaas.com': return None
    ref=bound_entry(provider,entry,'tencent',{'tokenhub.tencentmaas.com'})
    if not ref: return None
    mode=entry.get('mode'); region=entry.get('region','')
    if mode not in ('personal','team','payg') or not isinstance(region,str) or (mode!='payg' and not region) or (region and not re.fullmatch(r'[a-z0-9-]{1,40}',region)): return None
    expected=entry.get('product_type') if mode=='personal' else entry.get('team_id') if mode=='team' else None
    if mode=='personal' and expected not in ('personal','personal-hunyuan'): return None
    if mode=='team' and (not isinstance(expected,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',expected)): return None
    secret=cloud_secret(store,ref)
    if secret is None: return None
    sid,sk,token=secret
    payload={'ProductType':expected} if mode=='personal' else {'TeamId':expected} if mode=='team' else {}
    data,headers=sign(ACTIONS[mode],payload,sid,sk,region,int(time.time()),token)
    if not region: headers.pop('X-TC-Region',None)
    body,error=request_json('https://'+headers['Host']+'/',headers=headers,data=data,timeout_seconds=timeout_seconds)
    result = project(body,mode,expected)
    if mode=='payg' and entry.get('include_billing') is True:
        month,start,end=china_billing_month()
        data,headers=sign(ACTIONS['monthly-bill'],{'BeginTime':month,'EndTime':month,'PayType':'consume'},sid,sk,'',int(time.time()),token)
        headers.pop('X-TC-Region',None)
        bill_body,_=request_json('https://'+BILLING_HOST+'/',headers=headers,data=data,timeout_seconds=timeout_seconds)
        bill=project_monthly_bill(bill_body,month,start,end)
        if bill is not None:
            if result is None: result={'billing_type':'pay_as_you_go','report_errors':['tencent-balance']}
            result['official_reports']=[bill]
        elif result is not None:
            result['report_errors']=['tencent-monthly-bill']
    key_id = entry.get('api_key_id')
    if result is not None and mode == 'team' and key_id is not None:
        if isinstance(key_id,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}',key_id):
            payload={'TeamId':expected,'Offset':0,'Limit':1,'Filters':[{'Name':'ApiKeyId','Op':'EXACT','Values':[key_id]}]}
            data,headers=sign(ACTIONS['team-key'],payload,sid,sk,region,int(time.time()),token)
            key_body,error=request_json('https://'+headers['Host']+'/',headers=headers,data=data,timeout_seconds=timeout_seconds)
            facts=project_team_key(key_body,expected,key_id,result.get('plan_name'))
            if facts is not None:
                result['quotas'].extend(facts)
                return result
        result['report_errors']=['team-key-quota']
    return result


def project_team_key(body, team_id, key_id, product):
    """Use the masked list endpoint, not the plaintext secret/detail endpoint."""
    d=body.get('Response') if isinstance(body,dict) else None
    if not isinstance(d,dict) or d.get('Error') or d.get('TotalCount')!=1:
        return None
    rows=d.get('ApiKeySet')
    if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict): return None
    row=rows[0]
    if row.get('ApiKeyId')!=key_id or row.get('TeamId')!=team_id or row.get('ProductType')!=product:
        return None
    unit={'enterprise':'Credits','enterprise-auto':'Tokens'}.get(product)
    b=row.get('Balance')
    if not unit or not isinstance(b,dict): return None
    quotas=[]
    for label,prefix in [('key_exclusive','Exclusive'),('key_shared','Shared')]:
        total,used,remaining=(amount(b.get(prefix+k)) for k in ('Quota','Used','Remain'))
        if total is None or used is None or total<=0 or used<0: continue
        if remaining is not None and remaining<0: continue
        if remaining is not None and max(0,total-used)!=remaining: continue
        w=window(label,total=total,used=used,remaining=remaining,unit=unit)
        if w: w['scope']='configured_key'; quotas.append(w)
    return quotas or None


def project_monthly_bill(body,month,start,end):
    d=body.get('Response') if isinstance(body,dict) else None
    if not isinstance(d,dict) or d.get('Error') or type(d.get('Ready')) is not int or d['Ready']!=1: return None
    rows=d.get('SummaryOverview')
    if not isinstance(rows,list): return None
    # Official TokenHub billing guide names the product TokenHub. Do not use
    # SummaryTotal (all cloud products), or infer zero if the row is absent.
    matches=[r for r in rows if isinstance(r,dict) and r.get('BusinessCodeName') in ('TokenHub','大模型服务平台 TokenHub')]
    if len(matches)!=1 or matches[0].get('BillMonth')!=month: return None
    total=amount(matches[0].get('RealTotalCost'))
    if total is None or total<0: return None
    return {'scope':'tokenhub_product','metric':'discounted_consumption','period_start':start,'period_end':end,
            'amounts':[{'currency':'CNY','amount':str(total)}]}
