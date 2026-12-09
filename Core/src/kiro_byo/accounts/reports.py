"""Read-only official reports, separate from inference credentials.

All paths are fixed, and optional management authorization is bound to a
configured connection ID and its exact official origin. A report never becomes
an account-wide balance or per-key cost unless the API actually says so.
"""
from __future__ import annotations
import json
import re
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from urllib.parse import urlencode
from ..paths import app_home
from ..credential_store import decode_provider_secrets, CredentialStoreError
from .queries import host_of, amount, balance, window

MANAGEMENT = {('mistral','api.mistral.ai'):'mistral', ('openai','api.openai.com'):'openai', ('grok','api.x.ai'):'xai', ('anthropic','api.anthropic.com'):'anthropic', ('custom','openrouter.ai'):'router', ('openrouter','openrouter.ai'):'router'}


def authorization_entry(provider):
    try:
        path = app_home()/'config'/'account_authorizations.json'
        if path.stat().st_size > 65536: return None
        data=json.loads(path.read_text(encoding='utf-8'))
        entry=data.get(str(provider.get('id'))) if isinstance(data,dict) else None
    except (OSError,ValueError,TypeError): return None
    return entry if isinstance(entry,dict) else None


def management_config(provider):
    kind = MANAGEMENT.get((provider.get('preset_id'),host_of(provider.get('base_url',''))))
    if not kind: return None, None
    entry=authorization_entry(provider)
    if not isinstance(entry,dict) or entry.get('provider')!=kind or entry.get('host')!=host_of(provider.get('base_url','')): return kind,None
    ref=entry.get('credential_ref')
    if not isinstance(ref,str) or not ref.startswith('env:') or not ref[4:].isidentifier() or ref==(provider.get('credential') or {}).get('ref'): return kind,None
    return kind,ref


def _date_range(now):
    end=now.astimezone(timezone.utc).replace(hour=0,minute=0,second=0,microsecond=0)
    return end-timedelta(days=7),end


def _sum_money(rows, field, *, nested=False, cents=False):
    values={}
    if not isinstance(rows,list): return None
    for r in rows:
        if not isinstance(r,dict): return None
        m=r.get(field)
        currency=(m.get('currency') if isinstance(m,dict) else None) if nested else r.get('currency')
        v=amount(m.get('value') if isinstance(m,dict) else None) if nested else amount(m)
        if not isinstance(currency,str) or not currency or v is None: return None
        currency=currency.upper(); values[currency]=values.get(currency,Decimal(0))+(v/100 if cents else v)
    return [{'currency':c,'amount':str(v)} for c,v in sorted(values.items())]


def _bucket_rows(body):
    if not isinstance(body,dict) or body.get('has_more') is not False or not isinstance(body.get('data'),list): return None
    rows=[]
    for b in body['data']:
        if not isinstance(b,dict) or not isinstance(b.get('results'),list): return None
        rows.extend(b['results'])
    return rows


def _sum_counts(rows, mapping):
    if not isinstance(rows,list) or not rows: return {}
    return {dst:sum(r[src] for r in rows) for src,dst in mapping.items() if all(isinstance(r,dict) and type(r.get(src)) is int and r[src]>=0 for r in rows)}


def _report(kind, body, start, end):
    if not isinstance(body,dict): return None
    if kind.startswith('mimo-'):
        rows=body.get('data')
        if body.get('object')!='list' or not isinstance(rows,list): return None
        if kind=='mimo-bill':
            money=_sum_money(rows,'final_paid_amount')
            return {'scope':'account','period_start':start,'period_end':end,'metric':'cash_paid','amounts':money} if money is not None else None
        money=_sum_money(rows,'consumed_amount')
        model_rows=[r for r in rows if isinstance(r,dict) and r.get('resource_type')=='model']
        counts=_sum_counts(rows,{'request_count':'requests'}) | _sum_counts(model_rows,{'total_tokens':'total_tokens','input_cache_hit_tokens':'cached_tokens','input_cache_miss_tokens':'uncached_tokens','output_tokens':'output_tokens'})
        return {'scope':'account','period_start':start,'period_end':end,'metric':'discounted_consumption','amounts':money, 'counts':counts} if money is not None else None
    if kind in ('anthropic-cost','anthropic-usage'):
        # Analytics v2026-08-24 has flat rows with nested usage/cost.
        # Never publish a partial or not-yet-refreshed reporting period as a total.
        if body.get('has_more') is not False or not isinstance(body.get('data'),list): return None
        refreshed=body.get('data_refreshed_at')
        try:
            fresh=datetime.fromisoformat(refreshed.replace('Z','+00:00'))
            boundary=datetime.fromisoformat(end).replace(tzinfo=timezone.utc)
            if fresh.tzinfo is None or fresh < boundary: return None
        except (ValueError, TypeError, AttributeError): return None
        field='cost' if kind=='anthropic-cost' else 'usage'
        rows=[r.get(field) if isinstance(r,dict) else None for r in body['data']]
        if any(not isinstance(r,dict) for r in rows): return None
        if kind=='anthropic-cost': money=_sum_money(rows,'amount',cents=True)
        else:
            counts=_sum_counts(rows,{'uncached_input_tokens':'uncached_tokens','output_tokens':'output_tokens','cache_read_input_tokens':'cached_tokens','total_tokens':'total_tokens','requests':'requests'})
            if rows and all(isinstance(r.get('cache_creation'),dict) and all(type(r['cache_creation'].get(k)) is int and r['cache_creation'][k]>=0 for k in ('ephemeral_5m_input_tokens','ephemeral_1h_input_tokens')) for r in rows):
                counts['cache_write_tokens']=sum(r['cache_creation']['ephemeral_5m_input_tokens']+r['cache_creation']['ephemeral_1h_input_tokens'] for r in rows)
            return {'scope':'organization','period_start':start,'period_end':end,'metric':'completion_usage','counts':counts} if counts else None
    else:
        rows=_bucket_rows(body)
        if rows is None: return None
        if kind=='openai-cost': money=_sum_money(rows,'amount',nested=True)
        elif kind=='openai-usage':
            counts=_sum_counts(rows,{'input_tokens':'input_tokens','output_tokens':'output_tokens','input_cached_tokens':'cached_tokens','num_model_requests':'requests'})
            return {'scope':'organization','period_start':start,'period_end':end,'metric':'completion_usage','counts':counts}
        else: return None
    return {'scope':'organization','period_start':start,'period_end':end,'metric':'reported_cost','amounts':money} if money is not None else None


def _xai_spend(body,start,end):
    if not isinstance(body,dict) or body.get('limitReached') is not False or not isinstance(body.get('timeSeries'),list): return None
    value=Decimal(0)
    for series in body['timeSeries']:
        points=series.get('dataPoints') if isinstance(series,dict) else None
        if not isinstance(points,list): return None
        for p in points:
            v=p.get('values') if isinstance(p,dict) else None
            if not isinstance(v,list) or len(v)!=1 or amount(v[0]) is None: return None
            value+=amount(v[0])
    return {'scope':'team','period_start':start,'period_end':end,'metric':'reported_cost','amounts':[{'currency':'USD','amount':str(value)}]}


def enrich(provider, store, result, fetch, *, timeout_seconds=8, now=None, request_json=None):
    """Best effort independent reports. Partial success cannot erase quota facts."""
    now=now or datetime.now(timezone.utc); start,end=_date_range(now)
    kind,ref=management_config(provider)
    jobs=[]
    if result.get('billing_type')=='pay_as_you_go' and provider.get('preset_id') in ('xiaomi','xiaomi-tokenplan') and host_of(provider.get('base_url',''))=='api.xiaomimimo.com':
        cred=(provider.get('credential') or {}).get('ref')
        try: key=decode_provider_secrets(store.get(cred)).api_key if cred else ''
        except CredentialStoreError: key=''
        if key.startswith('sk-'):
            last=end-timedelta(days=1); query=urlencode({'start_date':start.date().isoformat(),'end_date':last.date().isoformat()})
            jobs=[('mimo-usage','https://api.xiaomimimo.com/v1/platform/usage/daily?'+query,key,{}),('mimo-bill','https://api.xiaomimimo.com/v1/platform/billing/daily?'+query,key,{})]
    if kind:
        result['management_status']='authorization_required'
        if ref:
            try: key=decode_provider_secrets(store.get(ref)).api_key
            except CredentialStoreError: key=''
            if key:
                result['management_status']='configured'
                if kind=='mistral': jobs.append(('mistral-spend','https://api.mistral.ai/v1/admin/spend-limit',key,{}))
                if kind=='router': jobs.append(('router-credits','https://openrouter.ai/api/v1/credits',key,{}))
                if kind=='openai':
                    query=urlencode({'start_time':int(start.timestamp()),'end_time':int(end.timestamp()),'limit':7,'bucket_width':'1d'})
                    jobs.extend([('openai-cost','https://api.openai.com/v1/organization/costs?'+query,key,{}),('openai-usage','https://api.openai.com/v1/organization/usage/completions?'+query,key,{})])
                if kind=='anthropic':
                    query=urlencode({'starting_at':start.isoformat().replace('+00:00','Z'),'ending_at':end.isoformat().replace('+00:00','Z'),'limit':1000,'time_bucket_width':'1d'})
                    root='https://api.anthropic.com/v1/organizations/analytics/'
                    jobs.extend([('anthropic-cost',root+'cost?'+query,key,{'auth_style':'anthropic_analytics'}),('anthropic-usage',root+'usage?'+query,key,{'auth_style':'anthropic_analytics'})])
                if kind=='xai':
                    entry=authorization_entry(provider) or {}; team=entry.get('team_id')
                    if isinstance(team,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,100}',team):
                        root='https://management-api.x.ai/v1/billing/teams/'+team
                        jobs.append(('xai-balance',root+'/prepaid/balance',key,{}))
                        if request_json is not None:
                            payload={'analyticsRequest':{'timeRange':{'startTime':start.strftime('%Y-%m-%d %H:%M:%S'),'endTime':end.strftime('%Y-%m-%d %H:%M:%S'),'timezone':'Etc/GMT'},'timeUnit':'TIME_UNIT_DAY','values':[{'name':'usd','aggregation':'AGGREGATION_SUM'}],'groupBy':[],'filters':[]}}
                            jobs.append(('xai-spend',root+'/usage',key,{'payload':payload}))
                    else: result['management_status']='authorization_required'
    reports=[]; errors=[]
    for name,url,key,kwargs in jobs:
        if 'payload' in kwargs:
            body,error=request_json(url,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept':'application/json'},data=json.dumps(kwargs['payload']).encode(),timeout_seconds=timeout_seconds)
        else:
            body,error=fetch(url,key,timeout_seconds=timeout_seconds,**kwargs)
        if name=='mistral-spend':
            limits=body.get('limits') if isinstance(body,dict) else None
            completion=limits.get('completion') if isinstance(limits,dict) else None
            currency=limits.get('currency') if isinstance(limits,dict) else None
            if isinstance(completion,dict) and isinstance(currency,str) and re.fullmatch(r'[A-Z]{3}',currency):
                cap=amount(completion.get('usage_limit')); used=amount(completion.get('usage'))
                if completion.get('no_monthly_limit') is not True and cap is not None and used is not None and cap>=0 and used>=0:
                    w=window('monthly_spend_limit',total=cap,used=used,unit=currency)
                    if w:
                        w['scope']='organization'; result['quotas']=[*result.get('quotas',[]),w]
                total=amount(completion.get('total_usage'))
                if total is not None or (cap is not None and used is not None):
                    if total is not None: reports.append({'scope':'organization','metric':'current_month_limit_usage','amounts':[{'currency':currency,'amount':str(total)}]})
                    result.update(state='ok',query_capability='account',note='',source='official',updated_at=now.timestamp())
                    if result.get('billing_type') in (None,'unknown'): result['billing_type']='api_billing'
                    continue
        elif name=='xai-balance':
            d=body.get('total') if isinstance(body,dict) else None
            v=d.get('val') if isinstance(d,dict) else None
            if isinstance(v,str) and re.fullmatch(r'-?\d+',v):
                # Official endpoint; sign convention confirmed by community, not live-tested.
                result['balances']=[{**balance('USD',-Decimal(v)/100),'scope':'team','source':'community'}]
                result.update(billing_type='pay_as_you_go',query_capability='account',state='ok',note='',source='community',updated_at=now.timestamp())
                continue
        elif name=='xai-spend':
            report=_xai_spend(body,start.date().isoformat(),end.date().isoformat())
            if report is not None: reports.append(report); continue
        elif name=='router-credits':
            d=body.get('data') if isinstance(body,dict) else None
            total=amount(d.get('total_credits')) if isinstance(d,dict) else None
            used=amount(d.get('total_usage')) if isinstance(d,dict) else None
            if total is not None and used is not None:
                result['balances']=[balance('USD',total-used)]
                result['balances'][0]['scope']='account'; reports.append({'scope':'account','metric':'lifetime_usage','amounts':[{'currency':'USD','amount':str(used)}]}); continue
        elif body is not None:
            report=_report(name,body,start.date().isoformat(),end.date().isoformat())
            if report is not None: reports.append(report); continue
        errors.append(name)
    if reports:
        result['official_reports']=reports; result['query_capability']='account'; result['state']='ok'; result['note']=''; result['source']='community' if any(b.get('source')=='community' for b in result.get('balances',[])) else 'official'; result['report_updated_at']=now.timestamp()
        if not result.get('updated_at'): result['updated_at']=now.timestamp()
    elif errors and result.get('state')=='unsupported':
        result.update(state='error',query_capability='account',note='Official report unavailable',updated_at=now.timestamp())
    # A successful management-plane API query identifies API billing, not a
    # consumer subscription or necessarily a pay-as-you-go payment contract.
    if kind and reports and result.get('billing_type') in (None,'unknown'):
        result['billing_type']='api_billing'
    if errors: result['report_errors']=errors
    return result
