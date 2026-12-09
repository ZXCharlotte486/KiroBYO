from datetime import datetime, timezone
import json
from kiro_byo.accounts import service, reports, tencent, queries
from kiro_byo.paths import use_app_home

class Store:
    def __init__(self, values): self.values=values
    def get(self, ref): return self.values.get(ref)

def provider(preset,host):
    return {'id':'p','preset_id':preset,'base_url':'https://'+host+'/v1','credential':{'ref':'infer','configured':True}}

def config(tmp, entry):
    (tmp/'config').mkdir(exist_ok=True)
    (tmp/'config'/'account_authorizations.json').write_text(json.dumps({'p':entry}))

def test_compat_import_and_independent_core():
    from kiro_byo.models import account_status
    from kiro_byo.providers import account_queries
    assert account_status is service and account_queries is queries

def test_mimo_reports_distinguish_cash_from_consumption():
    p=provider('xiaomi','api.xiaomimimo.com'); calls=[]
    def fetch(url,key,**kw):
        calls.append((url,key))
        row={'currency':'CNY','final_paid_amount':'1.05'} if '/billing/' in url else {'currency':'CNY','consumed_amount':'2.05','resource_type':'model','request_count':2,'total_tokens':10}
        return {'object':'list','data':[row]},''
    result=reports.enrich(p,Store({'infer':'sk-test'}),{'billing_type':'pay_as_you_go','state':'ok','balances':[{'total':'8'}]},fetch,now=datetime(2026,12,8,tzinfo=timezone.utc))
    assert result['balances'][0]['total']=='8'
    assert [r['amounts'][0]['amount'] for r in result['official_reports']]==['2.05','1.05']
    assert 'start_date=2026-12-01&end_date=2026-12-07' in calls[0][0]
    assert all(key=='sk-test' for _,key in calls)

def test_management_bound_to_instance_and_never_inference_key(tmp_path):
    p=provider('openai','api.openai.com'); calls=[]
    def fetch(url,key,**kw):
        calls.append((url,key));return {'has_more':False,'data':[{'results':[{'amount':{'currency':'usd','value':'1.23'}}]}]},''
    with use_app_home(tmp_path):
        config(tmp_path,{'provider':'openai','host':'api.openai.com','credential_ref':'env:ADMIN'})
        r=reports.enrich(p,Store({'infer':'sk-test','env:ADMIN':'admin-test'}),{'state':'unsupported'},fetch)
        assert r['official_reports'][0]['amounts'][0]['amount']=='1.23'
        assert r['billing_type']=='api_billing'
        assert all(k=='admin-test' for _,k in calls)
        calls.clear();p['base_url']='https://relay.example/v1'
        reports.enrich(p,Store({'env:ADMIN':'admin-test'}),{},fetch)
        assert calls==[]

def test_partial_report_never_presents_incomplete_total():
    assert reports._report('openai-cost',{'has_more':True,'data':[]},'a','b') is None
    assert reports._report('anthropic-cost',{'has_more':False,'data_refreshed_at':'2026-12-08T01:00:00Z','data':[{'cost':{'amount':'123','currency':'USD'}}]},'2026-12-01','2026-12-08')['amounts'][0]['amount']=='1.23'

def test_tencent_personal_and_team_not_mixed():
    a=tencent.project({'Response':{'ProductType':'personal','PackageStatus':'active','TotalCredits':'100','TotalUsed':'15'}},'personal','personal')
    assert a['billing_type']=='personal_plan' and a['quotas'][0]['remaining_percent']==85
    b=tencent.project({'Response':{'TeamId':'tp-ent-test','Status':'enable','ProductType':'enterprise-auto','PackageInfo':{'TotalQuota':'100','TotalUsed':'30','SharedPool':'50','SharedUsed':'10'},'ApiKeyCount':2,'ApiKeyMax':5}},'team','tp-ent-test')
    assert b['billing_type']=='team_plan' and b['quotas'][1]['remaining_percent']==80 and b['quotas'][0]['unit']=='Tokens'
    assert b['team_key_counts']=={'used':2,'limit':5} and 'seats' not in b
    assert tencent.project({'Response':{'TeamId':'other','Status':'enable'}},'team','tp-ent-test') is None

def test_tencent_signed_query_does_not_send_secret_or_plaintext_inference_key():
    p=provider('hunyuan','tokenhub.tencentmaas.com'); calls=[]
    def fetch(url,**kw):
        calls.append((url,kw));return {'Response':{'ProductType':'personal','PackageStatus':'active','TotalCredits':'100','TotalUsed':'15'}},''
    e={'provider':'tencent','host':'tokenhub.tencentmaas.com','credential_ref':'env:TC','mode':'personal','region':'ap-guangzhou','product_type':'personal'}
    store=Store({'infer':'inference-test','env:TC':json.dumps({'secret_id':'AKIDtest','secret_key':'private-test'})})
    assert tencent.query(p,e,store,fetch,2)['billing_type']=='personal_plan'
    url,kw=calls[0];assert url=='https://tokenhub.tencentcloudapi.com/'
    assert kw['headers']['X-TC-Action']=='DescribeTokenPlanPersonalPackage'
    assert 'private-test' not in str(kw) and 'inference-test' not in str(kw)
    assert kw['headers']['Authorization'].startswith('TC3-HMAC-SHA256 Credential=AKIDtest/')
    p['base_url']='https://custom.test/v1';assert tencent.query(p,e,store,fetch,2) is None and len(calls)==1

def test_opencode_go_only_and_missing_windows():
    assert queries.strategy('https://opencode.ai/zen/go/v1','custom','k')[0]=='opencode-go'
    assert queries.strategy('https://opencode.ai/zen/v1','custom','k') is None
    r=queries.project('opencode-go',{'usage':{'rolling':{'usagePercent':32,'resetInSec':100}}},'opencode.ai')
    assert len(r['quotas'])==1 and r['quotas'][0]['remaining_percent']==68

def test_xai_team_balance_signed_cents_and_spend(tmp_path):
    p=provider('grok','api.x.ai')
    with use_app_home(tmp_path):
        config(tmp_path,{'provider':'xai','host':'api.x.ai','credential_ref':'env:XAI','team_id':'team-1'})
        def fetch(url,key,**kw):
            assert key=='management-test' and url.endswith('/team-1/prepaid/balance')
            return {'total':{'val':'-1250'}},''
        def post(url,**kw):
            assert url.endswith('/team-1/usage') and kw['headers']['Authorization']=='Bearer management-test'
            return {'limitReached':False,'timeSeries':[{'dataPoints':[{'values':[1.25]},{'values':[0.5]}]}]},''
        r=reports.enrich(p,Store({'env:XAI':'management-test'}),{'state':'unsupported'},fetch,request_json=post)
        assert r['balances'][0]['total']=='12.5' and r['source']=='community'
        assert r['official_reports'][0]['amounts'][0]['amount']=='1.75'
        assert r['official_reports'][0]['scope']=='team'


def test_anthropic_current_analytics_paths_and_no_legacy(tmp_path):
    p=provider('anthropic','api.anthropic.com'); calls=[]
    def fetch(url,key,**kw):
        calls.append((url,key,kw))
        row={'cost':{'amount':'41280.000000','currency':'USD'}} if '/cost?' in url else {'usage':{'uncached_input_tokens':10,'cache_read_input_tokens':20,'cache_creation':{'ephemeral_5m_input_tokens':3,'ephemeral_1h_input_tokens':4},'output_tokens':5,'total_tokens':42,'requests':2}}
        return {'has_more':False,'data_refreshed_at':'2026-12-08T01:00:00Z','data':[row]},''
    with use_app_home(tmp_path):
        config(tmp_path,{'provider':'anthropic','host':'api.anthropic.com','credential_ref':'env:ADMIN'})
        r=reports.enrich(p,Store({'infer':'sk-test','env:ADMIN':'admin-test'}),{'state':'unsupported'},fetch,now=datetime(2026,12,8,tzinfo=timezone.utc))
    assert r['billing_type']=='api_billing'
    assert len(calls)==2 and all('/v1/organizations/analytics/' in u and k=='admin-test' and kw['auth_style']=='anthropic_analytics' and 'time_bucket_width=1d' in u for u,k,kw in calls)
    assert r['official_reports'][0]['amounts'][0]['amount']=='412.800000'
    assert r['official_reports'][1]['counts']=={'uncached_tokens':10,'cached_tokens':20,'output_tokens':5,'total_tokens':42,'requests':2,'cache_write_tokens':7}


def test_anthropic_stale_partial_or_legacy_report_rejected():
    body={'has_more':False,'data_refreshed_at':'2026-12-07T23:59:00Z','data':[{'cost':{'amount':'123','currency':'USD'}}]}
    assert reports._report('anthropic-cost',body,'2026-12-01','2026-12-08') is None
    body['data_refreshed_at']='2026-12-08T01:00:00Z';body['has_more']=True
    assert reports._report('anthropic-cost',body,'2026-12-01','2026-12-08') is None
    body['has_more']=False;body['data']=[{'results':[{'amount':'123','currency':'USD'}]}]
    assert reports._report('anthropic-cost',body,'2026-12-01','2026-12-08') is None


def test_anthropic_analytics_header_and_origin(monkeypatch):
    calls=[]
    def fake(url,**kw): calls.append((url,kw)); return {},''
    monkeypatch.setattr(service,'_request_json',fake)
    url='https://api.anthropic.com/v1/organizations/analytics/usage'
    service._fetch_json(url,'admin-test',timeout_seconds=1,auth_style='anthropic_analytics')
    assert calls[0][1]['headers']['anthropic-beta']=='analytics-usage-cost-2026-08-24'
    assert calls[0][1]['headers']['x-api-key']=='admin-test'
    assert service._fetch_json('https://relay.example/v1/organizations/analytics/usage','admin-test',timeout_seconds=1,auth_style='anthropic_analytics')[0] is None
    assert len(calls)==1
