"""Frozen execution policy provenance; synthetic only, not authenticated E2E."""
from dataclasses import replace
from types import SimpleNamespace

from kiro_byo.policy_packs import (
    ExecutionPolicy, PolicyDefinition, RoutingProfile, UserPolicySemantics,
    execution_policy_sha256,
)
from kiro_byo.cardinal.mode_router import RouteDecision
from kiro_byo.runtime.turn_telemetry_builder import build_turn_telemetry


def policy(quality=0.5, label='Sky Type'):
    return PolicyDefinition('sky', UserPolicySemantics(label, label, 'desc', 'short'),
                            ExecutionPolicy(RoutingProfile(quality, 0.3, 0.2)))


def test_digest_binds_pack_type_and_every_execution_weight_not_ui_language():
    first = policy()
    original = execution_policy_sha256('tiga', first)
    assert len(original) == 64
    assert original == execution_policy_sha256('tiga', first)
    assert original == execution_policy_sha256('tiga', policy(label='天际形态'))
    assert original != execution_policy_sha256('dyna', first)
    assert original != execution_policy_sha256('tiga', replace(first, id='power'))
    assert original != execution_policy_sha256('tiga', policy(quality=0.49))


def test_telemetry_records_actual_execution_digest_without_prompts(monkeypatch):
    from kiro_byo.runtime import turn_telemetry_builder as builder
    monkeypatch.setattr(builder, 'route_diagnostics', lambda *a, **kw: {'status':'fixture'})
    p = policy()
    route = RouteDecision('tiga', 'Tiga', 'sky', 'Sky', p, None,
                          None, None, SimpleNamespace(), (), ())
    class State:
        served_provider_id = 'prov'
        served_model_id = 'model'
        model = SimpleNamespace(thinking_preference='auto')
        observed_efforts = set()
        observed_thinking_modes = set()
        def __getattr__(self, k): return 0
    session = SimpleNamespace(session_id='sample-session', model='tiga:sky',
                              agent=SimpleNamespace(agent_id=''))
    item = build_turn_telemetry(session, State(), outcome='success',
                                completed_at=1795000000.0, total_ms=2.0,
                                first_ms=1.0, routing_decision=route,
                                reasoning_summary=lambda _: 'auto')
    assert item.mode_pack == 'tiga' and item.mode_type == 'sky'
    assert item.policy_execution_sha256 == execution_policy_sha256('tiga', p)
    assert item.schema_version == 6  # optional field; no persisted schema migration
    assert 'sample-secret-prompt' not in repr(item)
