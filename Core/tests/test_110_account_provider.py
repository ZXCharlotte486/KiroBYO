import json
from urllib.parse import urlsplit, parse_qs
from kiro_byo.accounts import alibaba, baidu, service
from kiro_byo.paths import use_app_home
from test_110_account_module import Store, provider, config


def test_baidu_balance_readonly_and_bound(tmp_path, monkeypatch):
    p=provider('qianfan','qianfan.baidubce.com')
    e={'provider':'baidu','host':'qianfan.baidubce.com','credential_ref':'env:BCE','mode':'payg','currency':'CNY'}
    store=Store({'infer':'model-key','env:BCE':json.dumps({'secret_id':'ak-id','secret_key':'secret'})})
    calls=[]
    def read(url, **kw):
        calls.append(url)
        assert url=='https://billing.baidubce.com/v1/finance/cash/balance' and kw['data']==b''
        auth=kw['headers']['Authorization']
        assert auth.startswith('bce-auth-v1/ak-id/') and len(auth.split('/')[-1])==64
        assert 'secret' not in auth and 'model-key' not in auth
        return {'cashBalance':'85.75'},''
    monkeypatch.setattr(service,'_request_json',read)
    with use_app_home(tmp_path):
        config(tmp_path,e)
        r=service.account_status_for_provider(p,store)
        assert r['state']=='ok' and r['balances'][0]['total']=='85.75' and r['balances'][0]['scope']=='cloud_account'
        service.account_status_for_provider({**p,'base_url':'https://relay.example/v1'},store)
    assert len(calls)==1
    assert baidu.query(p,{**e,'credential_ref':'infer'},store,read,1) is None


def test_alibaba_beijing_seat_shared_and_scope():
    host='token-plan.cn-beijing.maas.aliyuncs.com'
    p=provider('qwen',host)
    e={'provider':'alibaba','host':host,'credential_ref':'env:ALI','mode':'team','management_region':'cn-beijing','seat_id':'seat-1','include_shared_packages':True}
    store=Store({'env:ALI':json.dumps({'secret_id':'id','secret_key':'private'})})
    eq={'EquityType':'CREDITS','CycleTotalValue':100,'CycleSurplusValue':30,'CycleEndTime':1790920800000}
    def envelope(items): return {'Success':True,'Data':{'Items':items,'Total':len(items),'PageNo':1}}
    def read(url, **kw):
        u=urlsplit(url); assert u.hostname=='modelstudio.cn-beijing.aliyuncs.com'
        action=kw['headers']['x-acs-action']
        assert 'private' not in str(kw['headers'])
        if action=='GetSubscriptionStats':
            return envelope([{'SeatType':'pro','TotalSeats':3,'AssignedSeats':2,'SeatCredits':500,'SeatRemainingCredits':400}]),''
        if action=='GetSubscriptionSeatDetails':
            assert parse_qs(u.query)['SeatId']==['seat-1']
            return envelope([{'SeatId':'seat-1','Status':'NORMAL','AssignedStatus':'ASSIGNED','EquityList':[eq],'AccountEmail':'private@example.com'}]),''
        assert action=='ListSubscriptionSharedPackages'
        return envelope([{'InstanceCode':'pkg-1','Status':'NORMAL','EquityList':[eq]}]),''
    r=alibaba.query(p,e,store,read,1)
    assert [w['scope'] for w in r['quotas']]==['seat_type','seat','team']
    assert [w['remaining_percent'] for w in r['quotas']]==[80,30,30]
    assert 'private@example.com' not in str(r)
    assert alibaba.query(p,{**e,'management_region':'ap-southeast-1'},store,read,1) is None
    assert alibaba.project_shared({'Success':True,'Data':{'Items':[],'Total':1,'PageNo':1}}) is None
    assert alibaba.project_seat(envelope([{'SeatId':'other','Status':'NORMAL','AssignedStatus':'ASSIGNED','EquityList':[eq]}]),'seat-1') is None
