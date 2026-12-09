import json
from urllib.parse import urlsplit, parse_qs
from kiro_byo.accounts import alibaba, tencent, service
from kiro_byo.paths import use_app_home
from test_110_account_module import Store, provider, config


def test_alibaba_monthly_bill_only_and_scope(tmp_path, monkeypatch):
    p=provider('qwen','dashscope.aliyuncs.com')
    e={'provider':'alibaba','host':'dashscope.aliyuncs.com','credential_ref':'env:ALI','mode':'payg','billing_host':'business.aliyuncs.com','include_billing':True,'management_region':'cn-beijing'}
    store=Store({'infer':'inference-key','env:ALI':json.dumps({'secret_id':'id','secret_key':'private'})})
    calls=[]
    def read(url,**kw):
        u=urlsplit(url); params=parse_qs(u.query); calls.append(u.hostname)
        if u.hostname=='business.aliyuncs.com': return None,'denied'
        assert u.hostname=='modelstudio.cn-beijing.aliyuncs.com' and u.path=='/modelstudio/billing/overview'
        assert kw['headers']['x-acs-action']=='GetBillingOverview' and kw['headers']['x-acs-version']=='2026-02-10'
        assert json.loads(params['groupBy'][0])==[{'code':'MAAS_TYPE'}]
        assert {x['code']:x['values'] for x in json.loads(params['filter'][0])['dimensions']}=={'MAAS_TYPE':['inference'],'CHARGE_TYPE':['postpaid'],'FEE_TYPE':['billing']}
        assert 'private' not in str(kw) and 'inference-key' not in str(kw)
        return {'success':True,'data':{'currency':'CNY','totalAmount':'12.30','groups':[{'key':'inference','amount':'12.30'}]}},''
    monkeypatch.setattr(service,'_request_json',read)
    with use_app_home(tmp_path):
        config(tmp_path,e)
        r=service.account_status_for_provider(p,store)
        assert r['state']=='ok' and r['features']==['billing'] and not r['balances']
        assert r['official_reports'][0]['scope']=='modelstudio_inference'
        assert r['official_reports'][0]['amounts']==[{'currency':'CNY','amount':'12.30'}]
        assert r['report_errors']==['alibaba-balance']
        service.account_status_for_provider({**p,'base_url':'https://relay.example/v1'},store)
    assert calls==['business.aliyuncs.com','modelstudio.cn-beijing.aliyuncs.com']


def test_alibaba_rejects_mismatched_bill():
    d={'currency':'USD','totalAmount':'20','groups':[{'key':'training','amount':'20'}]}
    assert alibaba.project_monthly_bill({'success':True,'data':d},'2026-12-01','2027-01-01') is None
    d['groups']=[{'key':'inference','amount':'19'}]
    assert alibaba.project_monthly_bill({'success':True,'data':d},'2026-12-01','2027-01-01') is None
    d['groups']=[]
    assert alibaba.project_monthly_bill({'success':True,'data':d},'2026-12-01','2027-01-01') is None


def test_tencent_product_report_does_not_use_all_cloud_total():
    p=provider('hunyuan','tokenhub.tencentmaas.com')
    e={'provider':'tencent','host':'tokenhub.tencentmaas.com','credential_ref':'env:TC','mode':'payg','include_billing':True}
    store=Store({'env:TC':json.dumps({'secret_id':'id','secret_key':'private'})})
    def read(url,**kw):
        assert url=='https://billing.tencentcloudapi.com/'
        h=kw['headers']; assert '/billing/tc3_request' in h['Authorization']
        if h['X-TC-Action']=='DescribeAccountBalance': return {'Response':{'RealBalance':200}},''
        assert h['X-TC-Action']=='DescribeBillSummaryByProduct' and h['X-TC-Version']=='2018-07-09'
        params=json.loads(kw['data']); assert params['BeginTime']==params['EndTime'] and params['PayType']=='consume'
        return {'Response':{'Ready':1,'SummaryTotal':{'RealTotalCost':'9000'},'SummaryOverview':[{'BusinessCodeName':'CVM','BillMonth':params['BeginTime'],'RealTotalCost':'8992.50'},{'BusinessCodeName':'TokenHub','BillMonth':params['BeginTime'],'RealTotalCost':'7.50'}]}},''
    r=tencent.query(p,e,store,read,1)
    assert r['balances'][0]['total']=='2' and r['official_reports'][0]['scope']=='tokenhub_product'
    assert r['official_reports'][0]['amounts']==[{'currency':'CNY','amount':'7.50'}]
    assert '9000' not in str(r)


def test_tencent_pending_or_missing_product_is_not_zero():
    for d in ({'Ready':0,'SummaryOverview':[]},{'Ready':1,'SummaryOverview':[]},{'Ready':1,'SummaryOverview':[{'BusinessCodeName':'TokenHub','BillMonth':'2026-11','RealTotalCost':'8'}]}):
        assert tencent.project_monthly_bill({'Response':d},'2026-12','2026-12-01','2027-01-01') is None
