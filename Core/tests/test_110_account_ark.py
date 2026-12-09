from datetime import datetime, timezone
import json
from urllib.parse import urlsplit, parse_qs
from kiro_byo.accounts import volcengine as ark, alibaba, service
from kiro_byo.paths import use_app_home
from test_110_account_module import Store, provider, config


def response(mode,result):
    return {'ResponseMetadata':{'Action':ark.ROUTES[mode][3]},'Result':result}


def test_agent_quota_and_scope():
    row={'AFPFiveHour':{'Quota':'100','Used':'42','ResetTime':1796700000000},'AFPDaily':{'Quota':'0','Used':'0'},'PlanType':'Max'}
    personal=ark.project('agent-personal',response('agent-personal',row))
    assert abs(personal['quotas'][0]['remaining_percent']-58)<1e-8 and len(personal['quotas'])==1
    assert personal['quotas'][0]['unit']=='AFP' and personal['billing_type']=='personal_plan'
    body=response('agent-team',{'SeatAFPUsages':[dict(row,SeatID='seat-1')]})
    assert ark.project('agent-team',body,'seat-2') is None
    assert ark.project('agent-team',body,'seat-1')['quotas'][0]['scope']=='seat'
    assert ark.project('agent-personal',{'ResponseMetadata':{'Action':'GetAFPUsage','Error':{}},'Result':{}}) is None


def test_coding_percent_and_epoch():
    r=ark.project('coding-personal',response('coding-personal',{'QuotaUsage':[{'Level':'session','Percent':15,'ResetTimestamp':1796700000},{'Level':'weekly','Percent':None},{'Level':'monthly','Percent':0,'ResetTimestamp':0}]}))
    assert [w['remaining_percent'] for w in r['quotas']]==[85,100]
    assert r['quotas'][0]['reset_at']==1796700000000 and r['quotas'][1]['reset_at'] is None
    assert r['source']=='community'


def test_ark_signed_team_bound_to_connection(tmp_path,monkeypatch):
    p=provider('volcengine','ark.cn-beijing.volces.com');p['base_url']='https://ark.cn-beijing.volces.com/api/plan/v3'
    e={'provider':'volcengine','host':'ark.cn-beijing.volces.com','credential_ref':'env:ARK','mode':'agent-team','seat_id':'seat-1'}
    store=Store({'infer':'infer-secret','env:ARK':json.dumps({'secret_id':'AK-test','secret_key':'SK-private','session_token':'STS-token'})})
    calls=[]
    def fetch(url,**kw):
        calls.append(url)
        assert url=='https://ark.cn-beijing.volcengineapi.com/?Action=GetSeatAFPUsage&Version=2024-01-01'
        assert json.loads(kw['data'])=={'SeatIDs':['seat-1']}
        assert 'x-security-token' in kw['headers']['Authorization'] and 'SK-private' not in str(kw) and 'infer-secret' not in str(kw)
        return response('agent-team',{'SeatAFPUsages':[{'SeatID':'seat-1','AFPMonthly':{'Quota':'1000','Used':'200'}}]}),''
    monkeypatch.setattr(service,'_request_json',fetch)
    with use_app_home(tmp_path):
        config(tmp_path,e)
        r=service.account_status_for_provider(p,store)
        assert r['state']=='ok' and r['billing_type']=='team_plan'
        p['base_url']='https://relay.example/api/plan/v3';service.account_status_for_provider(p,store)
    assert len(calls)==1


def test_payg_balance_distinct_from_credit_and_signature():
    r=ark.project('payg',response('payg',{'AvailableBalance':'-2.00','CashBalance':'0','CreditLimit':'10'}))
    assert r['balances'][0]['total']=='-2.00' and r['balances'][0]['scope']=='cloud_account'
    url,h,d=ark.signed_request('payg',('id','secret',None),{},datetime(2026,12,8,tzinfo=timezone.utc))
    assert d is None and urlsplit(url).hostname=='billing.volcengineapi.com'
    assert '/20261208/cn-beijing/billing/request' in h['Authorization']


def test_alibaba_personal_ratio_not_percentage():
    r=alibaba.project_personal({'data':{'success':True,'result':{'per1MonthPercentage':0.42,'per1MonthResetTime':1796700000000}}})
    assert len(r['quotas'])==1 and abs(r['quotas'][0]['remaining_percent']-58)<1e-8
    assert alibaba.project_personal({'data':{'success':False,'per1MonthPercentage':0}}) is None
    assert alibaba.project_personal({'per1MonthPercentage':42}) is None


def test_alibaba_personal_explicit_token_and_region():
    p=provider('qwen','token-plan.ap-southeast-1.maas.aliyuncs.com')
    e={'provider':'alibaba','host':'token-plan.ap-southeast-1.maas.aliyuncs.com','credential_ref':'env:ALI','mode':'personal','management_region':'ap-southeast-1','console_site':'international'}
    store=Store({'infer':'sk-sp-inference','env:ALI':'console-access-token'})
    calls=[]
    def fetch(url,**kw):
        calls.append(url)
        assert urlsplit(url).hostname=='bailian-singapore-cs.alibabacloud.com'
        assert kw['headers']['Authorization']=='Bearer console-access-token'
        assert parse_qs(kw['data'].decode())['region']==['ap-southeast-1']
        return {'data':{'per1MonthPercentage':0.1}},''
    assert alibaba.query(p,e,store,fetch,1)['quotas'][0]['remaining_percent']==90
    assert alibaba.query(p,{**e,'management_region':'cn-beijing'},store,fetch,1) is None
    assert len(calls)==1
