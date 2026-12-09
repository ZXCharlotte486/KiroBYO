from kiro_byo.accounts import service, volcengine as ark
from kiro_byo.accounts.queries import project
from kiro_byo.paths import use_app_home
from test_110_account_module import Store, provider, config
from test_110_account_ark import response
import json


def test_glm_team_bound_query(tmp_path, monkeypatch):
    p=provider('zhipu','open.bigmodel.cn')
    entry={'provider':'zhipu','host':'open.bigmodel.cn','mode':'team','organization_id':'org-1','project_id':'proj-2'}
    calls=[]
    def fetch(url, **kw):
        calls.append(url)
        assert url=='https://open.bigmodel.cn/api/monitor/usage/quota/limit?type=2'
        assert kw['headers']['Bigmodel-Organization']=='org-1'
        assert kw['headers']['Bigmodel-Project']=='proj-2'
        assert kw['headers']['Authorization']=='infer-key'
        return {'code':200,'data':{'limits':[{'type':'CREDIT_LIMIT','unit':3,'number':5,'usage':100,'currentValue':25,'remaining':75}]}},''
    monkeypatch.setattr(service,'_request_json',fetch)
    with use_app_home(tmp_path):
        config(tmp_path,entry)
        r=service.account_status_for_provider(p,Store({'infer':'infer-key'}))
        assert r['state']=='ok' and r['billing_type']=='team_plan' and r['quotas'][0]['remaining_percent']==75
        config(tmp_path,{**entry,'project_id':'bad\nheader'})
        assert service.account_status_for_provider(p,Store({'infer':'infer-key'}))['state']=='error'
    assert len(calls)==1


def test_glm_invalid_response_not_quota():
    assert project('glm-team',{'code':403,'data':{'limits':[{'type':'CREDIT_LIMIT','unit':3,'percentage':20}]}},'open.bigmodel.cn') is None
    assert project('glm-team',{'data':{'limits':[{'type':'CREDIT_LIMIT','unit':3,'number':12,'percentage':20}]}},'open.bigmodel.cn') is None


def test_coding_team_signed_seat_bound(tmp_path,monkeypatch):
    p=provider('volcengine','ark.cn-beijing.volces.com');p['base_url']='https://ark.cn-beijing.volces.com/api/coding/v3'
    entry={'provider':'volcengine','host':'ark.cn-beijing.volces.com','credential_ref':'env:ARK','mode':'coding-team','seat_id':'seat-1'}
    row={'SeatID':'seat-1','QuotaUsage':[{'Level':'weekly','Percent':42,'ResetTimestamp':1796700000}]}
    def fetch(url,**kw):
        assert url=='https://open.volcengineapi.com/?Action=GetSeatInfoUsage&Version=2024-01-01'
        assert json.loads(kw['data'])=={'SeatID':'seat-1','Scene':''}
        return response('coding-team',row),''
    monkeypatch.setattr(service,'_request_json',fetch)
    with use_app_home(tmp_path):
        config(tmp_path,entry)
        r=service.account_status_for_provider(p,Store({'infer':'infer-key','env:ARK':json.dumps({'secret_id':'id','secret_key':'sk'})}))
    assert r['billing_type']=='team_plan' and r['quotas'][0]['remaining_percent']==58 and r['source']=='community'
    assert ark.project('coding-team',response('coding-team',row),'other') is None
    assert ark.project('coding-team',response('coding-team',{'QuotaUsage':row['QuotaUsage']}),'seat-1') is None


def test_brand_picker_legacy_aliases_not_visible():
    from kiro_byo.provider_catalog import public_presets, provider_preset
    ids=[p['id'] for p in public_presets()]
    assert ids.count('xiaomi')==ids.count('qwen')==1
    assert 'xiaomi-tokenplan' not in ids and 'qwen-tokenplan' not in ids
    assert provider_preset('xiaomi-tokenplan') and provider_preset('qwen-tokenplan')
