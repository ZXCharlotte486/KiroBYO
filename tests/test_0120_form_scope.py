"""Native Crew source scopes: only dialogue/collaboration can use a form."""
import os
from types import SimpleNamespace
import pytest
from kiro_byo.diagnostics.resource_attribution import (
    FORM_SOURCES, SOURCES, form_admission, record_form, session_form_allowed,
)
from kiro_byo.diagnostics.routing_dashboard import _telemetry_policy
from kiro_byo.host.crew_session_options import CrewSessionOptions
from kiro_byo.host.crew_linkage import BACKGROUND_MODEL_META
from kiro_byo.protocol import type_selection_id
from test_0120_native_background_chain import host, endpoint, configure, install_mode

SCOPES=[('session','kirocrew','dashboard',''),('bot','custom-bot','dashboard','bot'),
        ('guest','kirocrew-guest','',''),('side','kirocrew','side',''),('thread','kirocrew','thread',''),
        ('conductor','kirocrew-conductor','',''),('worker','kirocrew-worker','',''),('subagent','custom-worker','subagent',''),
        ('cron','kirocrew','cron',''),('heartbeat','kirocrew-heartbeat','heartbeat',''),
        ('taskrunner','kirocrew','taskrunner',''),('workflow','kirocrew','workflow',''),
        ('workflow_author','kirocrew','workflow_author',''),('secretary','kirocrew','secretary',''),
        ('research','kirocrew-research','',''),('dashboard_agent','kirocrew-dashboard-author','',''),
        ('custom_agent','unclassified','',''),('unknown','','','')]

@pytest.mark.parametrize('source,agent,channel,role',SCOPES)
def test_source_matrix(source,agent,channel,role):
    session=SimpleNamespace(agent=SimpleNamespace(agent_id=agent),host_options=CrewSessionOptions(
        crew_managed=True,confirmed=True,attribution_channel=channel,orchestration_role=role))
    assert session_form_allowed(session)==(source in FORM_SOURCES)

@pytest.mark.parametrize('source,agent,channel,role',[row for row in SCOPES if row[0]!='unknown'])
def test_acp_model_catalogue_and_selection(host,source,agent,channel,role):
    install_mode('tiga');cfg=configure(host,'http://127.0.0.1:1/v1','tiga')
    params=host.in_band_params(agent)
    params['_meta']['kiro-byo/session-options'].update(attribution_channel=channel,orchestration_role=role)
    row=host.request('session/new',params)['result'];sid=row['sessionId'];session=host.server.sessions[sid]
    form=type_selection_id('tiga','multi');allowed=source in FORM_SOURCES
    assert any(x['modelId']==form for x in row['models']['availableModels'])==allowed
    assert session.selection_kind==('type' if allowed else 'concrete')
    result=host.request('session/set_config_option',{'sessionId':sid,'configId':'model','value':form})
    assert ('result' in result)==allowed
    assert host.request('session/load',dict(params,sessionId=sid)).get('result') is not None
    assert host.server.sessions[sid].selection_kind==('type' if allowed else 'concrete')

@pytest.mark.parametrize('source',sorted(SOURCES))
def test_excluded_utility_has_no_form_attribution(source):
    row={'request_source':source,'request_source_basis':'host_channel','mode_pack':'gaia','mode_type':'ssv',
         'decision_mode_pack':'gaia','decision_mode_type':'ssv','requested_model':'kiro-byo-type:gaia:ssv'}
    if source in FORM_SOURCES:
        assert record_form(row)['kind']=='form'
        assert _telemetry_policy(row)==('gaia','ssv')
    else:
        assert record_form(row)['kind']=='none'
        assert _telemetry_policy(row)==('','')

@pytest.mark.parametrize('mode',['tiga','dyna','gaia'])
def test_real_background_http_is_concrete_under_every_main_mode(host,endpoint,mode):
    install_mode(mode);url,requests=endpoint;cfg=configure(host,url,mode)
    params=host.in_band_params('kirocrew-lite');params['_meta'][BACKGROUND_MODEL_META]=cfg.public_models[0][0]
    row=host.request('session/new',params)['result'];sid=row['sessionId']
    result=host.request('session/prompt',{'sessionId':sid,'prompt':[{'type':'text','text':'Generate a short title'}],
        '_meta':{'kiro':{'byoUtilitySurface':'chat_title_regenerate'}}})
    assert result['result']['stopReason']=='end_turn'
    assert len(requests)==1 and requests[0]['model']=='test-model' and not requests[0].get('tools')
    session=host.server.sessions[sid];assert session.selection_kind=='concrete'
    assert not session.background_mode_pack and not session.background_mode_type


def test_explicit_old_cron_form_never_falls_back_to_billable_model(host):
    install_mode('tiga');cfg=configure(host,'http://127.0.0.1:1/v1','tiga')
    params=host.in_band_params('kirocrew');params['_meta']['kiro-byo/session-options']['attribution_channel']='cron'
    params['_meta']['kiro']['modelId']=type_selection_id('tiga','multi')
    row=host.request('session/new',params)['result'];sid=row['sessionId']
    assert host.server.sessions[sid].model==''
    assert host.request('session/load',dict(params,sessionId=sid)).get('result') is not None
    assert host.server.sessions[sid].model==''
    result=host.request('session/prompt',{'sessionId':sid,'prompt':[{'type':'text','text':'task'}]})
    assert 'error' in result

@pytest.mark.parametrize('mode',['core','tiga'])
@pytest.mark.parametrize('channel',['cron','heartbeat','workflow'])
def test_automation_requires_concrete_pin_before_transport(host,endpoint,mode,channel):
    if mode!='core':install_mode(mode)
    url,requests=endpoint;cfg=configure(host,url,mode);pin=cfg.public_models[0][0]
    params=host.in_band_params('kirocrew');params['_meta']['kiro-byo/session-options']['attribution_channel']=channel
    row=host.request('session/new',params)['result'];sid=row['sessionId']
    prompt={'sessionId':sid,'prompt':[{'type':'text','text':'Perform the task'}]}
    assert host.server.sessions[sid].model==''
    assert 'error' in host.request('session/prompt',prompt)
    for denied in ('auto',type_selection_id('tiga','multi'),'not-installed'):
        assert 'error' in host.request('session/set_config_option',{'sessionId':sid,'configId':'model','value':denied})
    assert 'result' in host.request('session/load',dict(params,sessionId=sid))
    assert 'error' in host.request('session/prompt',prompt)
    assert not requests
    assert 'result' in host.request('session/set_config_option',{'sessionId':sid,'configId':'model','value':pin})
    assert host.request('session/prompt',prompt)['result']['stopReason']=='end_turn'
    assert len(requests)==1 and requests[0]['model']=='test-model'


@pytest.mark.parametrize('source,agent,channel,role,reason',[
    ('session','kirocrew','dashboard','','form_source'),
    ('bot','custom-bot','dashboard','bot','form_source'),
    ('worker','kirocrew-worker','','worker','form_source'),
    ('cron','kirocrew','cron','','non_form_source'),
    ('heartbeat','kirocrew-heartbeat','heartbeat','','non_form_source'),
    ('custom_agent','unclassified','','','non_form_source'),
])
def test_form_admission_reason_is_explicit(source,agent,channel,role,reason):
    session=SimpleNamespace(agent=SimpleNamespace(agent_id=agent),host_options=CrewSessionOptions(
        crew_managed=True,confirmed=True,attribution_channel=channel,orchestration_role=role))
    allowed,actual=form_admission(session)
    assert actual==reason
    assert allowed==(reason=='form_source')


@pytest.mark.parametrize('agent',['kirocrew-lite','kirocrew-knowledge'])
def test_utility_agents_admit_no_form(agent):
    session=SimpleNamespace(agent=SimpleNamespace(agent_id=agent),host_options=CrewSessionOptions(
        crew_managed=True,confirmed=True,attribution_channel='background'))
    assert form_admission(session)==(False,'crew_utility_agent')
    assert session_form_allowed(session) is False


def test_generic_client_default_is_named():
    session=SimpleNamespace(agent=SimpleNamespace(agent_id=''),host_options=CrewSessionOptions())
    assert form_admission(session)==(True,'generic_client_default')


def _attribution_events(host):
    return [call for call in host.server.runtime_trace.record.call_args_list
            if call.args and call.args[0]=='acp.session.attributed']


def test_session_new_records_content_free_attribution(host):
    configure(host,'http://127.0.0.1:1/v1')
    params=host.in_band_params('custom-bot')
    params['_meta']['kiro-byo/session-options']['orchestration_role']='bot'
    row=host.request('session/new',params)['result']
    events=_attribution_events(host)
    assert len(events)==1
    call=events[0]
    assert call.kwargs['session_id']==row['sessionId']
    data=call.kwargs['data']
    assert data['harness']=='kiro-byo'
    assert data['pid']==os.getpid() and data['parent_pid']==os.getppid()
    assert data['stage']=='session_new' and data['agent_id']=='custom-bot'
    assert (data['request_source'],data['request_source_basis'],data['request_source_group'])==('bot','host_role','chat')
    assert (data['form_allowed'],data['form_reason'])==(True,'form_source')
    assert data['crew_managed'] is True and data['options_confirmed'] is True
    assert data['memory_mode']=='persistent'
    assert 'prompt' not in data and 'content' not in data


def test_session_new_evidence_marks_non_form_utility(host):
    configure(host,'http://127.0.0.1:1/v1')
    params=host.in_band_params('kirocrew')
    params['_meta']['kiro-byo/session-options']['attribution_channel']='cron'
    host.request('session/new',params)
    data=_attribution_events(host)[0].kwargs['data']
    assert (data['request_source'],data['request_source_group'])==('cron','automation')
    assert (data['form_allowed'],data['form_reason'])==(False,'non_form_source')


def test_session_new_evidence_marks_utility_agent(host):
    configure(host,'http://127.0.0.1:1/v1')
    host.request('session/new',host.in_band_params('kirocrew-lite'))
    data=_attribution_events(host)[0].kwargs['data']
    assert data['request_source']=='background' and data['agent_id']=='kirocrew-lite'
    assert (data['form_allowed'],data['form_reason'])==(False,'crew_utility_agent')


def test_ingress_evidence_respects_incognito(host):
    configure(host,'http://127.0.0.1:1/v1')
    host.request('session/new',host.in_band_params('kirocrew',memory='incognito'))
    assert not _attribution_events(host)
