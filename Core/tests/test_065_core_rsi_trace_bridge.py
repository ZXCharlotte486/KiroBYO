"""Core->Gaia RSI: read-only, metadata-only, unsigned evidence projection."""
from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest

from kiro_byo.governance import rsi_extension, rsi_workspace
from kiro_byo.paths import use_app_home
from kiro_byo.governance.rsi_execution_evidence import _mapped_receipt, snapshot as trace_snapshot
from kiro_byo.diagnostics.runtime_trace import RuntimeTraceStore

ROOT = Path(__file__).resolve().parents[2]


def _install_gaia(home):
    package = ROOT / 'Gaia'
    if not (package / "manifest.json").is_file():
        import pytest
        pytest.skip("private Gaia source not distributed publicly")
    manifest = json.loads((package / 'manifest.json').read_text('utf-8'))
    buffer = BytesIO()
    with ZipFile(buffer, 'w') as archive:
        for name in ('manifest.json', *sorted(manifest['files'])):
            archive.write(package / name, arcname=name)
    with use_app_home(home):
        rsi_extension.install(buffer.getvalue(), home)
        rsi_extension.set_enabled(True, home)


def test_existing_runtime_trace_produces_bounded_unattested_rsi_view(tmp_path, monkeypatch):
    _install_gaia(tmp_path)
    monkeypatch.setenv('KIRO_BYO_RUNTIME_TRACE', 'full')
    with use_app_home(tmp_path):
        trace = RuntimeTraceStore()
        trace.record('turn.completed', session_id='PRIVATE-SESSION-ID',
                     data={'outcome': 'success', 'provider_id': 'SECRET-PROVIDER'},
                     content={'prompt': 'PRIVATE-CHAT-TEXT'})
        trace.record('tool.call.completed', run_id='PRIVATE-RUN-ID',
                     data={'status': 'failed', 'tool': 'PRIVATE-TOOL'},
                     content={'arguments': {'password': 'PRIVATE-PASSWORD'},
                              'result': 'PRIVATE-TOOL-RESULT'})
        trace.record('tool.dispatch.blocked', data={'reason': 'policy', 'user': 'PRIVATE-USER'})
        trace.record('turn.rollback', data={'reason': 'PRIVATE-REASON'})
        trace.record('misc.unknown', data={'payload': 'PRIVATE-MISC'})
        result = rsi_workspace.snapshot(tmp_path)
    stage = result['stages']['CORE_EXECUTION']
    assert stage['status'] == 'core_trace_unattested'
    assert stage['source'] == 'Core RuntimeTraceStore (local metadata)'
    assert stage['events'] == 4
    assert stage['event_types'] == {'agent_step': 1, 'tool_result': 1, 'tool_call': 1, 'rollback': 1}
    assert stage['results']['success'] == 1
    assert stage['results']['failure'] == 1
    assert stage['results']['denied'] == 1
    assert stage['rollback_results']['unknown'] == 1
    assert any('unsigned Core' in x['relation'] for x in result['lineage'] if x.get('from') == 'CORE_EXECUTION')
    assert stage['signed_receipt'] is False
    assert stage['eligible_for_sv_ssv'] is False
    assert result['automatic_execution'] is False
    assert result['quality_proof'] is False
    serial = json.dumps(result, ensure_ascii=False)
    for secret in ('PRIVATE-SESSION-ID', 'PRIVATE-RUN-ID', 'PRIVATE-CHAT-TEXT',
                   'PRIVATE-PASSWORD', 'PRIVATE-TOOL-RESULT', 'PRIVATE-PROVIDER',
                   'PRIVATE-TOOL', 'PRIVATE-USER', 'PRIVATE-REASON', 'PRIVATE-MISC'):
        assert secret not in serial


def test_trace_disabled_no_file_and_gaia_opt_out(tmp_path, monkeypatch):
    monkeypatch.setenv('KIRO_BYO_RUNTIME_TRACE', 'metadata')
    assert trace_snapshot(tmp_path, lambda rows: {})['status'] == 'no_retained_events'
    _install_gaia(tmp_path)
    with use_app_home(tmp_path):
        assert rsi_workspace.snapshot(tmp_path)['stages']['CORE_EXECUTION']['status'] == 'no_retained_events'
        monkeypatch.setenv('KIRO_BYO_RUNTIME_TRACE', 'off')
        assert rsi_workspace.snapshot(tmp_path)['stages']['CORE_EXECUTION']['status'] == 'tracing_disabled'
        rsi_extension.set_enabled(False, tmp_path)
        assert rsi_workspace.snapshot(tmp_path)['stages'] == {}
    assert not (tmp_path / 'data').exists()


def test_trace_projection_whitelist_and_uncertain_status():
    assert _mapped_receipt({'event': 'acp.inbound', 'content': {'prompt': 'private'}}) is None
    assert _mapped_receipt({'event': 'tool.call.completed', 'data': {
        'status': 'completed', 'interruption': 'steered'}})['result'] == 'unknown'
    assert _mapped_receipt({'event': 'tool.dispatch.blocked', 'data': {
        'reason': 'cancelled'}})['result'] == 'cancelled'
    assert _mapped_receipt({'event': 'tool.effect.uncertain', 'data': {
        'tool': 'secret'}})['result'] == 'unknown'
    assert _mapped_receipt({'event': 'turn.rollback'})['rollback_result'] == 'unknown'
    assert _mapped_receipt({'event': 'model.route.selected'})['event'] == 'agent_step'
    assert _mapped_receipt({'event': 'turn.completed', 'data': {'outcome': 'error'}})['result'] == 'failure'
    assert _mapped_receipt({'event': 'turn.completed', 'data': {'outcome': 'fake_success'}})['result'] == 'unknown'
    assert _mapped_receipt({'event': 123}) is None


def test_trace_uses_bounded_window_and_rejects_unexpected_digest(tmp_path, monkeypatch):
    monkeypatch.setenv('KIRO_BYO_RUNTIME_TRACE', 'metadata')
    path = tmp_path / 'data/runtime_trace/events.jsonl'
    path.parent.mkdir(parents=True)
    path.write_text(''.join(json.dumps({'event': 'turn.completed',
                                        'data': {'outcome': 'success'}, 'content': 'PRIVATE'}) + '\n'
                            for _ in range(280)), encoding='utf-8')
    calls = []
    def digest(rows):
        calls.append(rows)
        return {'schema': 1, 'status': 'unverified_input',
                'events': len(rows), 'event_types': {'agent_step': len(rows)},
                'results': {'success': len(rows)}, 'failure_categories': {},
                'rollback_results': {}}
    result = trace_snapshot(tmp_path, digest)
    assert result['events'] == 256
    assert len(calls[0]) == 256
    assert 'PRIVATE' not in json.dumps(calls[0])
    assert trace_snapshot(tmp_path, lambda _: {'schema': 1, 'status': 'verified'})['status'] == 'source_unavailable'
    assert trace_snapshot(tmp_path, lambda _: {'schema': 1, 'status': 'unverified_input',
        'events': 256, 'event_types': {'PRIVATE-PAYLOAD': 1}, 'results': {},
        'failure_categories': {}, 'rollback_results': {}})['status'] == 'source_unavailable'

    path.write_bytes(b'x' * (16 * 1024 * 1024 + 1))
    assert trace_snapshot(tmp_path, digest)['status'] == 'source_unavailable'


def test_core_gaia_bridge_never_registers_host_or_write_route():
    core = Path(__file__).resolve().parents[1]
    routes = (core / 'backend/routes.py').read_text(encoding='utf-8')
    assert 'AppRoute("GET", "/rsi/insights", get_rsi_insights)' in routes
    assert 'AppRoute("POST", "/rsi/insights"' not in routes
    ui = (core / 'ui/index.mjs').read_text(encoding='utf-8')
    assert "stages.CORE_EXECUTION?.status==='core_trace_unattested'" in ui
    assert "api('/rsi/insights')" in ui


def test_trace_symlink_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv('KIRO_BYO_RUNTIME_TRACE', 'metadata')
    path = tmp_path / 'data/runtime_trace/events.jsonl'
    path.parent.mkdir(parents=True)
    other = tmp_path / 'secret.jsonl'
    other.write_text('{"event":"turn.completed"}\n')
    try:
        path.symlink_to(other)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks unavailable here')
    assert trace_snapshot(tmp_path, lambda rows: {})['status'] == 'source_unavailable'


def test_semantic_query_gets_same_unsigned_core_view_only_when_gaia_enabled(tmp_path, monkeypatch):
    from kiro_byo.governance import rsi_semantic_registry

    monkeypatch.setenv('KIRO_BYO_RUNTIME_TRACE', 'metadata')
    with use_app_home(tmp_path):
        assert 'core_execution' not in rsi_semantic_registry.query('evidence')
        _install_gaia(tmp_path)
        RuntimeTraceStore().record('turn.completed', data={'outcome': 'success'})
        proof = rsi_semantic_registry.query('evidence')
        assert proof['core_execution']['status'] == 'core_trace_unattested'
        assert proof['core_execution']['events'] == 1
        assert proof['core_execution']['signed_receipt'] is False
        assert proof['guardrails']['core_runtime_trace_is_sv_ssv_evidence'] is False
        rsi_extension.set_enabled(False, tmp_path)
        assert 'core_execution' not in rsi_semantic_registry.query('evidence')


@pytest.mark.parametrize("mutate", [False, True])
def test_digest_must_match_actual_core_receipts(tmp_path, monkeypatch, mutate):
    monkeypatch.setenv('KIRO_BYO_RUNTIME_TRACE', 'metadata')
    path = tmp_path / 'data/runtime_trace/events.jsonl'
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({'event': 'turn.completed', 'data': {'outcome': 'error'}}) + '\n', encoding='utf-8')
    def misleading(rows):
        if mutate:
            rows[0]['result'] = 'success'
        return {'schema': 1, 'status': 'unverified_input', 'events': 1,
                'event_types': {'agent_step': 1}, 'results': {'success': 1},
                'failure_categories': {'core_error': 1}, 'rollback_results': {}}
    assert trace_snapshot(tmp_path, misleading)['status'] == 'source_unavailable'


def test_adjusted_round_lifecycle_keeps_incomplete_and_legacy_evidence_separate(tmp_path, monkeypatch):
    monkeypatch.setenv('KIRO_BYO_RUNTIME_TRACE', 'metadata')
    trace = RuntimeTraceStore(path=tmp_path / 'data/runtime_trace/events.jsonl')
    def record(kind, task, *, turn='PRIVATE-TURN', attempt=1, **extra):
        trace.record('agent.subagent.provider_' + kind, session_id='PRIVATE-SESSION',
                     turn_id=turn, run_id='PRIVATE-RUN', data={
                         'reasoning_adjusted': True, 'stage': 'analysis', 'step': 2,
                         'attempt': attempt, 'task_id': task, 'model': 'PRIVATE-MODEL', **extra})
    record('started', 'paired')
    record('completed', 'paired')
    record('started', 'no-return')
    record('completed', 'no-start')
    record('started', 'cross-turn')
    record('completed', 'cross-turn', turn='PRIVATE-OTHER-TURN')
    record('completed', 'reversed')
    record('started', 'reversed')
    record('started', 'duplicate')
    record('started', 'duplicate')
    record('completed', 'duplicate')
    record('started', 'attempt-mismatch')
    record('completed', 'attempt-mismatch', attempt=2)
    record('started', 'bad-step', step=True)
    record('started', 'bad-flag', reasoning_adjusted=1)
    record('completed', 'bad-attempt', attempt=True)
    # A historical return did not carry the attempt or a complete scope.
    trace.record('agent.subagent.provider_completed', data={
        'reasoning_adjusted': True, 'stage': 'analysis', 'step': 2})
    view = trace_snapshot(tmp_path, lambda _: pytest.fail('not historical result evidence'))
    assert view['events'] == 0 and view['results'] == {}
    assert view['scheduler_reasoning']['adjusted_rounds_returned'] == 8
    lifecycle = view['scheduler_reasoning_lifecycle']
    assert lifecycle == {
        'started_observations': 7, 'returned_observations': 8, 'paired_observations': 1,
        'unpaired_started': 6, 'unpaired_returned': 7,
        'evidence_grade': 'local_invocation_window_only', 'signed_receipt': False,
        'quality_proof': False, 'eligible_for_sv_ssv': False,
    }
    assert 'PRIVATE-' not in json.dumps(view)
    assert 'cross-turn' not in json.dumps(view)
