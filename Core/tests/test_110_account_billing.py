from datetime import datetime, timezone, timedelta
import json
from concurrent.futures import ThreadPoolExecutor
from kiro_byo.accounts import cloud_billing as cb, service, tencent
from kiro_byo.paths import use_app_home
from test_110_account_module import Store, provider, config

NOW=datetime(2026,12,8,tzinfo=timezone.utc)

def aws_body():
    return {'ResultsByTime':[{'TimePeriod':{'Start':(NOW-timedelta(days=i)).date().isoformat(),'End':(NOW-timedelta(days=i-1)).date().isoformat()},'Estimated':True,'Total':{'UnblendedCost':{'Amount':'0.125','Unit':'USD'}}} for i in range(7,0,-1)]}

def aws_config():
    p=provider('bedrock','bedrock-runtime.us-east-1.amazonaws.com');p['base_url']='https://bedrock-runtime.us-east-1.amazonaws.com'
    e={'provider':'aws','host':'bedrock-runtime.us-east-1.amazonaws.com','credential_ref':'env:AWS','linked_account_id':'123456789012','allow_paid_queries':True}
    st=Store({'infer':'infer-secret','env:AWS':json.dumps({'secret_id':'AKID','secret_key':'SECRET','session_token':'TOKEN'})})
    return p,e,st

def google_config():
    p=provider('gemini','generativelanguage.googleapis.com')
    e={'provider':'google','host':'generativelanguage.googleapis.com','credential_ref':'env:GCP','billing_project':'billing-project','usage_project':'gemini-project','export_table':'billing-project.billing.gcp_billing_export_v1_EXAMPLE','service_id':'AAAA-BBBB-CCCC','location':'US','maximum_bytes_billed':1000000,'allow_paid_queries':True}
    return p,e,Store({'infer':'infer-secret','env:GCP':'access-token'})

def google_body():
    return {'jobComplete':True,'totalRows':'1','schema':{'fields':[{'name':'currency'},{'name':'net_cost'}]},'rows':[{'f':[{'v':'USD'},{'v':'1.20'}]}]}

def test_aws_cost_scope_and_signature(tmp_path):
    p,e,st=aws_config();calls=[]
    def fetch(url,**kw):
        calls.append(url);assert url=='https://ce.us-east-1.amazonaws.com/'
        assert 'infer-secret' not in str(kw) and 'SECRET' not in str(kw)
        assert '/20261208/us-east-1/ce/aws4_request' in kw['headers']['Authorization']
        assert kw['headers']['x-amz-security-token']=='TOKEN'
        body=json.loads(kw['data']);assert body['Filter']['And'][1]['Dimensions']['Values']==['123456789012']
        return aws_body(),''
    with use_app_home(tmp_path):
        assert cb.query(p,{**e,'allow_paid_queries':False},st,fetch,1,now=NOW) is None
        r=cb.query(p,e,st,fetch,1,now=NOW)
        assert r['official_reports'][0]['amounts']==[{'currency':'USD','amount':'0.875'}]
        r['official_reports'].clear()
        assert cb.query(p,e,st,fetch,1,now=NOW)['official_reports']
        assert cb.query({**p,'base_url':'https://relay.example'},e,st,fetch,1,now=NOW) is None
    assert len(calls)==1

def test_aws_reject_truncated_duplicate_and_wrong_currency():
    body=aws_body();start,end='2026-12-01','2026-12-08'
    assert cb.project_aws({**body,'NextPageToken':'next'},start,end) is None
    assert cb.project_aws({'ResultsByTime':body['ResultsByTime'][:-1]},start,end) is None
    assert cb.project_aws({'ResultsByTime':body['ResultsByTime']+[body['ResultsByTime'][0]]},start,end) is None

def test_google_query_parameters_cap_and_no_partial(tmp_path):
    p,e,st=google_config();calls=[]
    def fetch(url,**kw):
        calls.append(url);assert url=='https://bigquery.googleapis.com/bigquery/v2/projects/billing-project/queries'
        assert kw['headers']['Authorization']=='Bearer access-token' and 'infer-secret' not in str(kw)
        d=json.loads(kw['data']);assert d['maximumBytesBilled']=='1000000' and d['useLegacySql'] is False
        assert 'service.id = @service_id' in d['query'] and 'UNNEST(credits)' in d['query']
        return google_body(),''
    with use_app_home(tmp_path):
        assert cb.query(p,{**e,'export_table':'evil` DROP TABLE'},st,fetch,1,now=NOW) is None
        assert cb.query(p,{**e,'maximum_bytes_billed':0},st,fetch,1,now=NOW) is None
        r=cb.query(p,e,st,fetch,1,now=NOW);assert r['official_reports'][0]['amounts'][0]['amount']=='1.20'
    assert len(calls)==1
    for patch in ({'jobComplete':False},{'pageToken':'next'},{'totalRows':'2'},{'errors':[{}]}):
        assert cb.project_google({**google_body(),**patch},'a','b') is None

def test_paid_failure_is_throttled_and_auth_change_invalidates(tmp_path):
    p,e,st=google_config();calls=[]
    def fetch(url,**kw): calls.append(kw['headers']['Authorization']);return None,'timeout'
    with use_app_home(tmp_path):
        for _ in range(2): assert cb.query(p,e,st,fetch,1,now=NOW) is None
        st.values['env:GCP']='rotated';assert cb.query(p,e,st,fetch,1,now=NOW) is None
    assert calls==['Bearer access-token','Bearer rotated']

def test_service_routes_new_cloud_billing(tmp_path,monkeypatch):
    p,e,st=google_config();monkeypatch.setattr(service,'_request_json',lambda *a,**k:(google_body(),''))
    with use_app_home(tmp_path):
        config(tmp_path,e);r=service.account_status_for_provider(p,st)
    assert r['state']=='ok' and r['features']==['billing'] and not r['balances']

def test_tencent_masked_key_quota_is_separate():
    p=provider('hunyuan','tokenhub.tencentmaas.com');e={'provider':'tencent','host':'tokenhub.tencentmaas.com','credential_ref':'env:TC','mode':'team','region':'ap-guangzhou','team_id':'team-a','api_key_id':'key-a'}
    st=Store({'env:TC':json.dumps({'secret_id':'AKID','secret_key':'secret'})});calls=[]
    def fetch(url,**kw):
        action=kw['headers']['X-TC-Action'];calls.append(action)
        if action=='DescribeTokenPlan':return {'Response':{'TeamId':'team-a','Status':'enable','ProductType':'enterprise','PackageInfo':{'TotalQuota':'1000','TotalUsed':'200'}}},''
        assert action=='DescribeTokenPlanApiKeyList'
        assert json.loads(kw['data'])['Filters']==[{'Name':'ApiKeyId','Op':'EXACT','Values':['key-a']}]
        return {'Response':{'TotalCount':1,'ApiKeySet':[{'ApiKeyId':'key-a','TeamId':'team-a','ProductType':'enterprise','ApiKey':'sk-tp-****','Balance':{'ExclusiveQuota':'100','ExclusiveUsed':'20','ExclusiveRemain':'80','SharedQuota':'-1','SharedUsed':'10','SharedRemain':'-1'}}]}},''
    r=tencent.query(p,e,st,fetch,1)
    assert len(calls)==2 and len(r['quotas'])==2 and r['quotas'][1]['scope']=='configured_key'
    assert r['quotas'][1]['remaining_percent']==80 and 'sk-tp' not in str(r)
    assert tencent.project_team_key({'Response':{'TotalCount':1,'ApiKeySet':[{'TeamId':'different','ApiKeyId':'key-a'}]}},'team-a','key-a','enterprise') is None


def test_cache_single_flight_and_unrelated_requests_concurrent():
    from threading import Event
    from kiro_byo.accounts.cache import QueryCache
    c=QueryCache(max_entries=3,ttl=100); entered=Event(); release=Event(); calls=[]
    def load():
        calls.append('a');entered.set();assert release.wait(2);return {'value':1}
    with ThreadPoolExecutor(max_workers=3) as pool:
        a=pool.submit(c.get_or_load,'a',load);assert entered.wait(1)
        b=pool.submit(c.get_or_load,'a',load)
        try:
            assert pool.submit(c.get_or_load,'b',lambda:{'value':2}).result(1)=={'value':2}
        finally: release.set()
        assert a.result()==b.result()=={'value':1} and calls==['a']


def test_minimax_current_cn_endpoint_and_weekly_only():
    from kiro_byo.accounts.resolver import _minimax_token_plan
    p=provider('minimax','api.minimax.cn');s=Store({'infer':'sk-cp-example'})
    def fetch(url,key,**kw):
        assert url=='https://www.minimax.cn/v1/token_plan/remains'
        return {'model_remains':[{'model_name':'MiniMax-M4','current_weekly_total_count':100,'current_weekly_usage_count':25}]},''
    r=_minimax_token_plan(p,s,timeout_seconds=1,fetch_json=fetch)
    assert r['state']=='ok' and r['quota_models'][0]['interval'] is None and r['quota_models'][0]['weekly']['remaining_percent']==25


def test_minimax_old_inference_host_uses_current_query_origin():
    from kiro_byo.accounts.resolver import _minimax_token_plan
    p=provider('minimax','api.minimaxi.com');s=Store({'infer':'sk-cp-example'})
    def fetch(url,key,**kw):
        assert url=='https://www.minimax.cn/v1/token_plan/remains'
        return {'model_remains':[{'model_name':'general','current_weekly_total_count':0,'current_weekly_usage_count':0,'current_weekly_remaining_percent':82,'current_weekly_status':1,'current_interval_total_count':0,'current_interval_usage_count':0,'current_interval_remaining_percent':100,'current_interval_status':3}]},''
    r=_minimax_token_plan(p,s,timeout_seconds=1,fetch_json=fetch)
    q=r['quota_models'][0]
    assert q['interval'] is None and q['weekly']['remaining_percent']==82 and q['weekly']['used_count'] is None
    assert q['weekly']['total_count'] is None


def test_minimax_remaining_count_not_used_count():
    from kiro_byo.accounts.resolver import _quota_window
    row={'current_interval_total_count':100,'current_interval_usage_count':75}
    q=_quota_window(row,weekly=False)
    assert q['remaining_percent']==75 and q['used_count']==25
    assert _quota_window({'current_interval_total_count':0,'current_interval_usage_count':0},weekly=False) is None
