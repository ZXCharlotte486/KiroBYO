from datetime import datetime, timezone
from urllib.parse import urlsplit, parse_qs
import json
from kiro_byo.accounts import alibaba, tencent, service, reports
from kiro_byo.paths import use_app_home
from test_110_account_module import Store, provider, config


def test_alibaba_cloud_balance_and_no_credential_leak(tmp_path, monkeypatch):
    p=provider('qwen','dashscope.aliyuncs.com')
    e={'provider':'alibaba','host':'dashscope.aliyuncs.com','credential_ref':'env:ALI','mode':'payg','billing_host':'business.aliyuncs.com'}
    store=Store({'infer':'inference-key','env:ALI':json.dumps({'secret_id':'test-id','secret_key':'private-secret'})})
    calls=[]
    def fetch(url, **kw):
        calls.append((url,kw)); assert urlsplit(url).hostname=='business.aliyuncs.com'
        params=parse_qs(urlsplit(url).query); assert params['Action']==['QueryAccountBalance'] and params['Version']==['2017-12-14'] and params['Signature']
        assert 'private-secret' not in url and 'inference-key' not in url
        return {'Success':True,'Data':{'Currency':'CNY','AvailableAmount':'-1.25','AvailableCashAmount':'0','CreditAmount':'20'}},''
    monkeypatch.setattr(service,'_request_json',fetch)
    with use_app_home(tmp_path):
        config(tmp_path,e)
        r=service.account_status_for_provider(p,store)
        assert r['state']=='ok' and r['balances'][0]['total']=='-1.25' and r['balances'][0]['scope']=='cloud_account'
        p['base_url']='https://relay.example/v1'; service.account_status_for_provider(p,store)
    assert len(calls)==1


def test_team_grouped_not_combined_and_signing():
    p=provider('qwen','token-plan.ap-southeast-1.maas.aliyuncs.com')
    e={'provider':'alibaba','host':'token-plan.ap-southeast-1.maas.aliyuncs.com','credential_ref':'env:ALI','mode':'team','management_region':'ap-southeast-1'}
    store=Store({'env:ALI':json.dumps({'secret_id':'id','secret_key':'private','session_token':'temp-token'})})
    def fetch(url, **kw):
        assert url=='https://modelstudio.ap-southeast-1.aliyuncs.com/tokenplan/subscription/stats'
        h=kw['headers']; assert h['x-acs-action']=='GetSubscriptionStats' and h['x-acs-version']=='2026-02-10'
        assert 'x-acs-security-token' in h['Authorization'] and 'private' not in str(h)
        return {'Success':True,'Data':{'Items':[{'SeatType':'standard','TotalSeats':2,'AssignedSeats':1,'SeatCredits':100,'SeatRemainingCredits':40,'SeatRefreshTime':1790920800000},{'SeatType':'pro','TotalSeats':3,'AssignedSeats':2,'SeatCredits':500,'SeatRemainingCredits':400}]}},''
    r=alibaba.query(p,e,store,fetch,1)
    assert r['billing_type']=='team_plan' and len(r['quotas'])==2
    assert [w['remaining_percent'] for w in r['quotas']]==[40,80]
    assert all(w['scope']=='seat_type' for w in r['quotas'])
    assert r['team_seat_groups'][1]=={'tier':'pro','total':3,'assigned':2}
    assert alibaba.query(p,{**e,'mode':'payg'},store,fetch,1) is None
    assert alibaba.project_team({'Success':False,'Data':{'Items':[]}}) is None


def test_tencent_cash_not_credit_limit():
    p=provider('hunyuan','tokenhub.tencentmaas.com')
    e={'provider':'tencent','host':'tokenhub.tencentmaas.com','credential_ref':'env:TC','mode':'payg'}
    store=Store({'env:TC':json.dumps({'secret_id':'AKIDtest','secret_key':'private-test'})})
    def fetch(url, **kw):
        assert url=='https://billing.tencentcloudapi.com/'
        h=kw['headers']; assert h['X-TC-Action']=='DescribeAccountBalance' and h['X-TC-Version']=='2018-07-09'
        assert '/billing/tc3_request' in h['Authorization'] and 'private-test' not in str(h)
        return {'Response':{'RealBalance':125,'CashAccountBalance':150,'OweAmount':25,'CreditAmount':10000}},''
    r=tencent.query(p,e,store,fetch,1)
    assert r['balances'][0]['total']=='1.25' and r['billing_type']=='pay_as_you_go' and 'available' not in r


def test_mistral_limit_is_not_balance_or_invoice(tmp_path):
    p=provider('mistral','api.mistral.ai')
    with use_app_home(tmp_path):
        config(tmp_path,{'provider':'mistral','host':'api.mistral.ai','credential_ref':'env:MISTRAL'})
        def fetch(url,key,**kw):
            assert url=='https://api.mistral.ai/v1/admin/spend-limit' and key=='admin'
            return {'limits':{'currency':'USD','completion':{'usage_limit':100,'usage':20,'total_usage':40}}},''
        r=reports.enrich(p,Store({'env:MISTRAL':'admin'}),{'state':'unsupported','balances':[]},fetch)
        assert r['state']=='ok' and r['quotas'][0]['remaining_percent']==80 and not r['balances']
        assert r['official_reports'][0]['metric']=='current_month_limit_usage'
