"""RSI security & determinism; no provider I/O, no scheduler, no fake quality claim."""
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

from kiro_byo.governance import rsi_governance as gov, rsi_pipeline, rsi_replay
from kiro_byo.policy_packs import parse_policy_pack


def setup(tmp_path, monkeypatch):
    pack=parse_policy_pack(json.loads((Path(__file__).resolve().parents[2]/'Tiga'/'policy.json').read_text()))
    monkeypatch.setattr(rsi_pipeline.rsi_extension,'status',lambda home: {'enabled':True})
    monkeypatch.setattr(rsi_pipeline,'get_policy_pack',lambda id: pack if id=='tiga' else None)
    monkeypatch.setattr(rsi_pipeline,'TurnTelemetryStore',lambda:SimpleNamespace(recent=lambda limit: []))
    sk=Ed25519PrivateKey.generate()
    pk=sk.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw).hex()
    monkeypatch.setenv('KIRO_BYO_RSI_APPROVER_PUBKEY_HEX',pk)
    candidate={'schema':1,'candidate_id':'test-signed-001','reason':'A small controlled speed experiment.',
               'changes':[{'pack':'tiga','form':'multi','weights':{'quality':.46,'speed':.29,'economy':.25}}]}
    rsi_pipeline.import_candidate(tmp_path,candidate)
    rsi_pipeline.run_observation(tmp_path,candidate['candidate_id'])
    return sk,pk,candidate


def sign(sk, challenge):
    envelope=challenge['envelope']
    raw=gov.DOMAIN+gov._canonical(envelope)
    return {'candidate_id':envelope['candidate_id'],'action':envelope['action'],
            'envelope':envelope,'signature':sk.sign(raw).hex()}


def mark_gates_for_test_only(home):
    """Simulate a future independent verified evaluator, never a production path."""
    rows=rsi_pipeline._read_candidates(home)
    r=rows[0]['report']
    r['gates']={g:'pass' for g in ('G0','G1','G2','G3','G4')}
    r['report_sha256']=rsi_pipeline._sha({k:v for k,v in r.items() if k!='report_sha256'})
    rsi_pipeline._write_candidates(home,rows)


def test_no_key_or_unsigned_api_fails_closed(tmp_path,monkeypatch):
    sk,pk,c=setup(tmp_path,monkeypatch)
    monkeypatch.delenv('KIRO_BYO_RSI_APPROVER_PUBKEY_HEX')
    assert gov.active_overlay('tiga','multi','abcdef',home=tmp_path) is None
    assert gov.status(tmp_path)['state']=='locked'
    with pytest.raises((ValueError,PermissionError)):
        gov.signed_action(tmp_path, {'candidate_id':c['candidate_id'],'action':'activate',
                                     'envelope':{},'signature':'0'*128})
    assert not (tmp_path/'data'/'rsi'/'ssv_events_v1.json').exists()


def test_regression_gates_block_even_valid_signature(tmp_path,monkeypatch):
    sk,pk,c=setup(tmp_path,monkeypatch)
    challenge=gov.approval_challenge(tmp_path,c['candidate_id'],'activate')
    with pytest.raises(ValueError, match='gates incomplete'):
        gov.signed_action(tmp_path,sign(sk,challenge))
    assert gov.status(tmp_path)['active']==[]


def test_signed_21_day_overlay_and_revoke(tmp_path,monkeypatch):
    sk,pk,c=setup(tmp_path,monkeypatch)
    mark_gates_for_test_only(tmp_path)
    chall=gov.approval_challenge(tmp_path,c['candidate_id'],'activate')
    with pytest.raises(PermissionError):
        gov.signed_action(tmp_path,{**sign(sk,chall),'signature':'00'*64})
    start=int(time.time())
    result=gov.signed_action(tmp_path,sign(sk,chall))
    assert result['status']=='active'
    assert 21*86400-2 <= result['expires_at']-start <= 21*86400+2
    baseline=rsi_pipeline._read_candidates(tmp_path)[0]['changes'][0]['baseline_sha256']
    active=gov.active_overlay('tiga','multi',baseline,home=tmp_path)
    assert active is not None and active[0]['quality']==.46
    assert gov.active_overlay('tiga','multi','wrong-baseline',home=tmp_path) is None
    assert gov.active_overlay('tiga','multi',baseline,home=tmp_path,now=start+22*86400) is None
    with pytest.raises(ValueError,match='already active'):
        gov.signed_action(tmp_path,sign(sk,chall))
    revoke=gov.approval_challenge(tmp_path,c['candidate_id'],'revoke')
    assert gov.signed_action(tmp_path,sign(sk,revoke))['status']=='revoked'
    assert gov.active_overlay('tiga','multi',baseline,home=tmp_path) is None
    assert len(gov._read(tmp_path))==2


def test_signed_ledger_tamper_fails_closed(tmp_path,monkeypatch):
    sk,pk,c=setup(tmp_path,monkeypatch)
    mark_gates_for_test_only(tmp_path)
    gov.signed_action(tmp_path,sign(sk,gov.approval_challenge(tmp_path,c['candidate_id'],'activate')))
    p=tmp_path/'data'/'rsi'/'ssv_events_v1.json'
    doc=json.loads(p.read_text());doc['events'][0]['changes'][0]['weights']['quality']=.90
    p.write_text(json.dumps(doc))
    baseline=rsi_pipeline._read_candidates(tmp_path)[0]['changes'][0]['baseline_sha256']
    assert gov.active_overlay('tiga','multi',baseline,home=tmp_path) is None
    assert gov.status(tmp_path)['state']=='locked'


def test_other_signer_or_bad_timestamp_rejected(tmp_path,monkeypatch):
    sk,pk,c=setup(tmp_path,monkeypatch)
    mark_gates_for_test_only(tmp_path)
    chall=gov.approval_challenge(tmp_path,c['candidate_id'],'activate')
    with pytest.raises(PermissionError):
        gov.signed_action(tmp_path,sign(Ed25519PrivateKey.generate(),chall))
    chall['envelope']['issued_at']-=1000
    with pytest.raises(PermissionError):
        gov.signed_action(tmp_path,sign(sk,chall))


def test_frozen_score_replay_and_legacy_refusal():
    assert rsi_replay.replay({})['reason']=='legacy_snapshot_not_replayable'
    rows=[{'provider_id':'p','model':'a','score':.8,'quality':.9,'speed':.4,'economy':.4,'runtime_samples':0},
          {'provider_id':'q','model':'b','score':.7,'quality':.4,'speed':.9,'economy':.9,'runtime_samples':0}]
    snap={'schema':1,'kind':'frozen_scored_candidates','pack':'tiga','form':'multi',
          'candidate_count':2,'weights':[.5,.25,.25], 'candidates':rows,
          'ranked':[['p','a'],['q','b']], 'selected':['p','a'],
          'selection_source':'policy_ranked'}
    snap['snapshot_sha256']=rsi_replay.digest(snap)
    a=rsi_replay.replay(snap,(.2,.4,.4))
    assert a['baseline_verified'] and a['changed'] and not a['quality_proof']
    assert a==rsi_replay.replay(snap,(.2,.4,.4))
    snap['candidates'][0]['score']=1.1
    assert rsi_replay.replay(snap)['reason']=='snapshot_integrity_mismatch'


def test_read_directory_redirection_is_refused(tmp_path,monkeypatch):
    sk,pk,c=setup(tmp_path,monkeypatch)
    target=tmp_path/'outside';target.mkdir()
    rsi=(tmp_path/'data'/'rsi');rsi.rename(tmp_path/'renamed')
    rsi.symlink_to(target,target_is_directory=True)
    assert gov.active_overlay('tiga','multi','hash',home=tmp_path) is None
    assert not list(target.iterdir())

def test_signed_authorization_binds_changes_and_expiry(tmp_path,monkeypatch):
    sk,pk,c=setup(tmp_path,monkeypatch)
    mark_gates_for_test_only(tmp_path)
    gov.signed_action(tmp_path,sign(sk,gov.approval_challenge(tmp_path,c['candidate_id'],'activate')))
    p=tmp_path/'data'/'rsi'/'ssv_events_v1.json'
    original=json.loads(p.read_text())
    baseline=rsi_pipeline._read_candidates(tmp_path)[0]['changes'][0]['baseline_sha256']
    # Attacker rehashes the event chain but cannot forge the operator signature.
    for mutation in ('weight','expiry','created_at'):
        doc=json.loads(json.dumps(original))
        e=doc['events'][0]
        if mutation=='weight':
            e['changes'][0]['weights']['quality']=0.8
        elif mutation=='expiry':
            e['expires_at'] += 365*86400
        else:
            e['created_at']+=60
            e['expires_at']+=60
        e['event_sha256']=gov._sha({k:v for k,v in e.items() if k!='event_sha256'})
        p.write_text(json.dumps(doc))
        assert gov.active_overlay('tiga','multi',baseline,home=tmp_path) is None
    p.write_text(json.dumps(original))
    assert gov.active_overlay('tiga','multi',baseline,home=tmp_path) is not None


def test_schedule_never_calls_models_or_autocreates_candidate(tmp_path,monkeypatch):
    from kiro_byo.governance import rsi_schedule
    monkeypatch.setattr(rsi_schedule.rsi_extension,'status',lambda home: {'enabled':False})
    assert rsi_schedule.run_once(tmp_path)=={'schema':1,'state':'disabled','observed':0,'provider_calls':0}
    assert not (tmp_path/'data').exists()
    sk,pk,c=setup(tmp_path,monkeypatch)
    # No snapshots mean no evaluator run, even if a draft is present.
    result=rsi_schedule.run_once(tmp_path)
    assert result['observed']==0 and result['provider_calls']==0 and result['approval_actions']==0
    assert rsi_pipeline.candidates(tmp_path)['candidates'][0]['status']=='observed' # manually observed in setup


def test_signed_overlay_is_applied_only_as_routing_weights(monkeypatch):
    """A new form overlay affects the policy intent, not the source plug-in pack."""
    from kiro_byo.cardinal import mode_router as router
    from kiro_byo.config import KiroByoConfig, ModelSpec, ProviderSpec
    import kiro_byo.governance.rsi_governance as gov

    policy = parse_policy_pack(json.loads(
        (Path(__file__).resolve().parents[2] / 'Tiga' / 'policy.json').read_text()))
    monkeypatch.setattr(router, 'get_policy_pack', lambda ident: policy if ident == 'tiga' else None)
    spec = ModelSpec(provider_id='fake', provider_name='Synthetic', model_id='fake-model',
        name='Synthetic', task_types=('agent_chat',), input_modalities=('text',),
        output_modalities=('text',), tool_use=True, agent_candidate=True,
        context_window=128000, routing_quality=.6, routing_speed=.7, routing_economy=.8)
    config = KiroByoConfig(providers=(ProviderSpec(
        id='fake',name='Synthetic',type='openai-compatible',
        base_url='https://no-network.invalid',api_key='',models=(spec,)),))
    kwargs = dict(pack='tiga', policy='multi', prompt='你好', history=[], has_image=False,
        tools_required=False,tools_available=False)
    monkeypatch.setattr(gov,'active_overlay', lambda *args,**kwargs: None)
    base=router.route_model(config, **kwargs)
    assert base is not None and base.overlay_sha256 == ''
    original=base.policy_definition.routing
    weights={'quality':.44,'speed':.30,'economy':.26}
    monkeypatch.setattr(gov,'active_overlay',lambda *args,**kwargs:(weights,'test-signed-overlay-digest'))
    changed=router.route_model(config,**kwargs)
    assert changed is not None and changed.overlay_sha256=='test-signed-overlay-digest'
    assert tuple(float(getattr(changed.policy_definition.routing,k)) for k in ('quality','speed','economy')) == (.44,.30,.26)
    assert changed.policy_definition.orchestration == base.policy_definition.orchestration
    assert tuple(float(getattr(original,k)) for k in ('quality','speed','economy')) != (.44,.30,.26)
    assert policy.policy('multi').execution.routing == original
