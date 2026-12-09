"""Bounded, metadata-only projection of the *existing* Core runtime trace.

This is a read-only observation bridge for the opt-in Gaia workspace. Trace
entries are local, mutable records: they are NOT authenticated receipts and
cannot certify task quality, reviewer identity or SV/SSV promotion eligibility.
No raw trace rows, correlation IDs, provider/tool names, arguments, user content
or absolute file paths cross this boundary.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from ..diagnostics.runtime_trace import RuntimeTraceStore, trace_mode
from ..cardinal.cardinal_scheduler import (observed_refusal_reason, observed_connection_refusal_phase,
                                 observed_retry_refusal, observed_progress_refusal)

_MAX_ROWS = 256
_MAX_BYTES = 16 * 1024 * 1024  # avoid blocking App UI on unusually large full traces
_COUNTER_KEYS = {
    'event_types': frozenset({'agent_step', 'tool_call', 'tool_result',
                              'permission_denied', 'rollback', 'handoff', 'session_end'}),
    'results': frozenset({'success', 'failure', 'denied', 'cancelled', 'unknown'}),
    'failure_categories': frozenset({'timeout', 'transport', 'policy', 'permission',
                                     'validation', 'tool_error', 'core_error', 'unknown'}),
    'rollback_results': frozenset({'success', 'failed', 'not_attempted', 'unknown'}),
}


def _safe_counters(summary: dict[str, Any], expected: int) -> dict[str, dict[str, int]]:
    # Plugin code is isolated, but its return values are still untrusted.
    if type(summary.get('events')) is not int or summary['events'] != expected:
        raise ValueError('Gaia execution digest event count mismatch')
    cleaned = {}
    for field, allowed in _COUNTER_KEYS.items():
        values = summary.get(field)
        if not isinstance(values, dict) or any(
            key not in allowed or type(count) is not int or not 0 <= count <= expected
            for key, count in values.items()
        ):
            raise ValueError('Gaia execution digest contains invalid counters')
        cleaned[field] = dict(values)
    return cleaned


def _mapped_receipt(row: Any) -> dict[str, str] | None:
    """Strictly project known Core events; never copy arbitrary trace data."""
    if not isinstance(row, dict):
        return None
    event = row.get('event')
    data = row.get('data')
    if not isinstance(event, str):
        return None
    data = data if isinstance(data, dict) else {}
    result = 'unknown'
    failure = 'unknown'
    rollback = 'unknown'

    if event == 'turn.completed':
        category = 'agent_step'
        outcome = data.get('outcome')
        result = ({'success': 'success', 'error': 'failure',
                   'cancelled': 'cancelled', 'interrupted': 'cancelled'}.get(outcome, 'unknown')
                  if isinstance(outcome, str) else 'unknown')
        if result == 'failure':
            failure = 'core_error'  # generic category; do not read arbitrary error text
    elif event in {'provider.round.started', 'provider.retry', 'model.route.selected',
                   'model.route.fallback'}:
        category = 'agent_step'
    elif event == 'provider.round.completed':
        category, result = 'agent_step', 'success'  # round, not end-to-end task
    elif event in {'provider.round.failed', 'runtime.internal_error',
                   'run.finalization_failed', 'execution.guard.stopped'}:
        category, result = 'agent_step', 'failure'
        failure = 'policy' if event == 'execution.guard.stopped' else 'core_error'
    elif event == 'tool.call.started':
        category = 'tool_call'
    elif event == 'tool.call.completed':
        category = 'tool_result'
        state = data.get('status')
        # A completed tool may still have an uncertain external side effect.
        interruption = data.get('interruption')
        result = 'unknown' if interruption in ('cancelled', 'steered') else (
            {'completed': 'success', 'failed': 'failure', 'refused': 'denied',
             'cancelled': 'cancelled'}.get(state, 'unknown')
            if isinstance(state, str) else 'unknown')
        if result == 'failure':
            failure = 'tool_error'
    elif event == 'tool.dispatch.blocked':
        category = 'tool_call'
        reason = data.get('reason')
        result = 'cancelled' if reason in ('cancelled', 'steered') else 'denied'
        if result == 'denied':
            failure = 'policy'
    elif event == 'tool.effect.uncertain':
        category = 'tool_result'  # explicitly NOT a confirmed success/failure
    elif event == 'turn.rollback':
        category = 'rollback'  # session transcript rollback != external undo
        rollback = 'unknown'
    else:
        return None
    receipt = {'event': category, 'result': result}
    if failure != 'unknown':
        receipt['failure_category'] = failure
    if category == 'rollback':
        receipt['rollback_result'] = rollback
    return receipt


def _scheduler_observations(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Single bounded pass; admission/return observations never enter quality counters."""
    refusals: Counter[str] = Counter()
    connections: Counter[str] = Counter()
    retries = progress = started = returned = 0
    pairs: dict[tuple, list[bool]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        event, data = row.get('event'), row.get('data')
        if event == 'cardinal.scheduler.admission':
            if (reason := observed_refusal_reason(data)) is not None:
                refusals[reason] += 1
        elif event == 'cardinal.scheduler.connection':
            if (phase := observed_connection_refusal_phase(data)) is not None:
                connections[phase] += 1
        elif event == 'cardinal.scheduler.retry':
            retries += int(observed_retry_refusal(data))
        elif event == 'cardinal.scheduler.progress':
            progress += int(observed_progress_refusal(data))
        elif (event in ('agent.subagent.provider_started', 'agent.subagent.provider_completed')
              and isinstance(data, dict) and data.get('reasoning_adjusted') is True
              and data.get('stage') == 'analysis'
              and type(data.get('step')) is int and 2 <= data['step'] <= 12):
            is_start = event == 'agent.subagent.provider_started'
            started += int(is_start)
            returned += int(not is_start)
            # Legacy/partial rows remain observations, not inferred pairs. Scope
            # stays local; only aggregate counts cross the Gaia boundary.
            scope = (row.get('session_id'), row.get('turn_id'), row.get('run_id'), data.get('task_id'))
            attempt = data.get('attempt')
            if (all(isinstance(v, str) and 0 < len(v) <= 256 for v in scope)
                    and type(attempt) is int and 1 <= attempt <= 64):
                pairs.setdefault((*scope, data['step'], attempt), []).append(is_start)

    out: dict[str, Any] = {}
    def observation(field: str, grade: str, **counts: Any) -> None:
        out[field] = {**counts, 'evidence_grade': grade, 'signed_receipt': False,
                      'quality_proof': False, 'eligible_for_sv_ssv': False}

    if refusals:
        observation('scheduler_admission_v1', 'local_admission_only',
                    refusal_observations=sum(refusals.values()), reason_counts=dict(refusals))
    if connections:
        observation('scheduler_connection_v2', 'local_connection_observation_only',
                    refusal_observations=sum(connections.values()), phase_counts=dict(connections))
    if retries:
        observation('scheduler_retry_v3', 'local_admission_only', refusal_observations=retries,
                    reason_counts={'peer_initial_slot_reserved': retries})
    if progress:
        observation('scheduler_progress', 'local_admission_only', refusal_observations=progress,
                    reason_counts={'peer_continuation_slot_reserved': progress})
    if returned:
        observation('scheduler_reasoning', 'local_provider_return_only', adjusted_rounds_returned=returned)
    if started or returned:
        # Only one ordered start and return within the retained window counts
        # as paired. Duplicate, reversed or missing rows are never guessed.
        paired = sum(sequence == [True, False] for sequence in pairs.values())
        observation('scheduler_reasoning_lifecycle', 'local_invocation_window_only',
                    started_observations=started, returned_observations=returned,
                    paired_observations=paired, unpaired_started=started-paired,
                    unpaired_returned=returned-paired)
    return out


def snapshot(home: Path, digest: Any) -> dict[str, Any]:
    """Summarize recent Core events through Gaia's existing v1 category counter.

    `digest` is the verified, enabled Gaia `execution_trace_digest_v1` function;
    its output is explicitly *unverified_input* regardless of source.
    """
    base: dict[str, Any] = {
        'status': 'not_connected', 'source': 'Core RuntimeTraceStore (local metadata)',
        'schema': 1, 'attestation': 'none', 'signed_receipt': False,
        'quality_proof': False, 'eligible_for_sv_ssv': False,
        'sample_window': _MAX_ROWS, 'events': 0,
        'event_types': {}, 'results': {}, 'failure_categories': {},
        'rollback_results': {},
    }
    if trace_mode() == 'off':
        return {**base, 'status': 'tracing_disabled'}
    path = home / 'data' / 'runtime_trace' / 'events.jsonl'
    try:
        # Never follow a redirected trace file or a redirected trace directory.
        if path.is_symlink() or path.parent.is_symlink() or path.parent.parent.is_symlink():
            return {**base, 'status': 'source_unavailable'}
        if not path.exists():
            return {**base, 'status': 'no_retained_events'}
        if not path.is_file() or path.stat().st_size > _MAX_BYTES:
            return {**base, 'status': 'source_unavailable'}
        rows = RuntimeTraceStore(path=path).recent(_MAX_ROWS)
        base.update(_scheduler_observations(rows))
        receipts = [item for row in rows if (item := _mapped_receipt(row)) is not None]
        if not receipts:
            return {**base, 'status': 'no_relevant_events'}
        # Compute the expected bounded counters before handing the receipts
        # to plugin code. Even a valid-looking digest must not fabricate or
        # mutate the Core observation. These remain unsigned local metadata.
        expected = {
            field: dict(Counter(row[key] for row in receipts if key in row))
            for field, key in (("event_types", "event"), ("results", "result"),
                               ("failure_categories", "failure_category"),
                               ("rollback_results", "rollback_result"))
        }
        receipt_count = len(receipts)
        summary = digest(receipts)
        if not isinstance(summary, dict) or summary.get('schema') != 1 or (
            summary.get('status') != 'unverified_input'):
            return {**base, 'status': 'source_unavailable'}
        # Explicit key/value allowlist. A future or compromised plugin must not
        # smuggle payloads into UI or the ACP-native semantic tool response.
        counters = _safe_counters(summary, receipt_count)
        if counters != expected:
            return {**base, 'status': 'source_unavailable'}
        return {**base, 'status': 'core_trace_unattested',
                'events': receipt_count, **counters}

    except Exception:
        # An optional Gaia digest or malformed local trace must never interrupt
        # Crew, the BYO App, or an ordinary Agent turn.
        return {**base, 'status': 'source_unavailable'}
