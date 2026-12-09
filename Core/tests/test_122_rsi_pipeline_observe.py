"""RSI observation invariants: fail closed on all production mutations."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from kiro_byo.governance import rsi_pipeline, rsi_replay
from kiro_byo.cardinal.mode_router import _weights_from_routing
from kiro_byo.policy_packs import parse_policy_pack, execution_policy_sha256


@pytest.fixture
def isolated(monkeypatch, tmp_path):
    source = Path(__file__).resolve().parents[2] / 'Tiga' / 'policy.json'
    pack = parse_policy_pack(json.loads(source.read_text(encoding='utf-8')))
    monkeypatch.setattr(rsi_pipeline.rsi_extension, 'status', lambda home: {'enabled': True})
    monkeypatch.setattr(rsi_pipeline, 'get_policy_pack', lambda name: pack if name == 'tiga' else None)
    monkeypatch.setattr(rsi_pipeline, 'TurnTelemetryStore', lambda: SimpleNamespace(recent=lambda limit: []))
    return tmp_path, pack


def proposal():
    return {'schema': 1, 'candidate_id': 'multi-speed-001', 'reason': 'Small exploratory preference adjustment.',
            'changes': [{'pack': 'tiga', 'form': 'multi',
                         'weights': {'quality': .46, 'speed': .29, 'economy': .25}}]}


def test_disabled_does_not_write_or_read_private(isolated, monkeypatch):
    home, _ = isolated
    monkeypatch.setattr(rsi_pipeline.rsi_extension, 'status', lambda home: {'enabled': False})
    with pytest.raises(ValueError, match='enabled'):
        rsi_pipeline.overview(home)
    with pytest.raises(ValueError, match='enabled'):
        rsi_pipeline.import_candidate(home, proposal())
    assert not (home / 'data').exists()


def test_validation_rejects_out_of_bounds_and_unknown_fields(isolated):
    home, _ = isolated
    invalid = proposal()
    invalid['changes'][0]['weights'] = {'quality': .2, 'speed': .55, 'economy': .25}
    with pytest.raises(ValueError, match='0.08'):
        rsi_pipeline.import_candidate(home, invalid)
    invalid = proposal()
    invalid['changes'][0]['extra'] = 'tool_override'
    with pytest.raises(ValueError, match='fields'):
        rsi_pipeline.import_candidate(home, invalid)
    invalid = proposal()
    invalid['changes'][0]['weights']['quality'] = float('nan')
    with pytest.raises(ValueError, match='bounds'):
        rsi_pipeline.import_candidate(home, invalid)
    assert not (home / 'data').exists()


def test_candidate_never_approves_and_deterministic_report(isolated):
    home, pack = isolated
    created = rsi_pipeline.import_candidate(home, proposal())
    assert created['status'] == 'drafted' and not created['approval_available']
    with pytest.raises(ValueError, match='duplicate'):
        rsi_pipeline.import_candidate(home, proposal())
    report = rsi_pipeline.run_observation(home, proposal()['candidate_id'])
    assert report['evaluation'] == 'score_sensitivity_not_full_replay'
    assert report['gates']['G2'] != 'pass'
    assert report['extra_provider_calls'] == 0
    assert report == rsi_pipeline.run_observation(home, proposal()['candidate_id'])
    assert rsi_pipeline.candidates(home)['candidates'][0]['status'] == 'observed'
    with pytest.raises(PermissionError):
        rsi_pipeline.reject_approval()


def test_front_back_partition_and_content_free_digest(isolated, monkeypatch):
    home, _ = isolated
    rows = [
        {'outcome':'error','provider_id':'a','served_model':'b','is_background_role':False,
         'error_category':'transport','error_kind':'Timeout','error_site':'C:/secret', 'task_profile':'code'},
        {'outcome':'error','provider_id':'a','served_model':'b','is_background_role':False,
         'error_category':'transport','error_kind':'Timeout','task_profile':'code'},
        {'outcome':'success','provider_id':'a','served_model':'b','is_background_role':True},
        {'outcome':'error','provider_id':'a','served_model':'b','is_background_role':False,
         'error_category':'api_key=supersecret','error_kind':'C:/users/private'},
        {'outcome':'success','provider_id':'a','served_model':'b'},
    ]
    monkeypatch.setattr(rsi_pipeline, 'TurnTelemetryStore',
                        lambda: SimpleNamespace(recent=lambda limit: rows))
    assert rsi_pipeline.overview(home)['data']['foreground_evidence'] == 3
    assert rsi_pipeline.overview(home)['data']['background_excluded'] == 1
    report = rsi_pipeline.digest(home)
    data = json.dumps(report)
    assert 'secret' not in data and 'C:/users/' not in data
    assert next(r for r in report['events'] if r['kind'] == 'Timeout')['count'] == 2


def test_policy_sha_change_blocks_observation(isolated, monkeypatch):
    home, pack = isolated
    rsi_pipeline.import_candidate(home, proposal())
    original = rsi_pipeline.execution_policy_sha256
    monkeypatch.setattr(rsi_pipeline, 'execution_policy_sha256', lambda pack, policy: 'different-policy-sha')
    report = rsi_pipeline.run_observation(home, proposal()['candidate_id'])
    assert report['results'][0]['reason'] == 'baseline_policy_changed'
    assert not report['approval_available']


def test_observed_frozen_sensitivity_no_provider(isolated, monkeypatch):
    home, pack = isolated
    policy = pack.policy('multi')
    sha = execution_policy_sha256('tiga', policy)
    capsule = {
        'schema': 1, 'kind': 'frozen_scored_candidates',
        'pack': 'tiga', 'form': 'multi', 'effective_policy_sha256': sha,
        'task_profile': 'casual', 'complexity': .2,
        'selected': ['q', 'n'], 'ranked': [['q', 'n'], ['p', 'm']],
        'weights': list(_weights_from_routing(policy.execution.routing, .2, 'casual')),
        'candidates': [
            {'provider_id':'p','model':'m','score':.65,'quality':.8,'speed':.5,'economy':.5},
            {'provider_id':'q','model':'n','score':.775,'quality':.7,'speed':.9,'economy':.8},
        ],
        'candidate_count': 2, 'selection_source': 'policy_ranked',
    }
    capsule['snapshot_sha256'] = rsi_replay.digest(capsule)
    row = {'is_background_role':False, 'outcome':'success','provider_id':'q','served_model':'n',
           'task_profile':'casual','mode_pack':'tiga','mode_type':'multi',
           'policy_execution_sha256':sha,'specialist_execution_state':'not_observed',
           'route_replay_snapshot':capsule}
    monkeypatch.setattr(rsi_pipeline, 'TurnTelemetryStore',
                        lambda: SimpleNamespace(recent=lambda limit: [row]))
    rsi_pipeline.import_candidate(home, proposal())
    report = rsi_pipeline.run_observation(home, proposal()['candidate_id'])
    assert report['results'][0]['status'] == 'sensitivity_only'
    assert report['gates']['G0'] == 'insufficient_data'
    assert report == rsi_pipeline.run_observation(home, proposal()['candidate_id'])


def test_redirected_directory_is_refused_before_lock_write(isolated, tmp_path):
    home, _ = isolated
    target = tmp_path / 'outside'
    target.mkdir()
    (home / 'data').symlink_to(target, target_is_directory=True)
    with pytest.raises(ValueError, match='redirected'):
        rsi_pipeline.import_candidate(home, proposal())
    assert not list(target.iterdir())
