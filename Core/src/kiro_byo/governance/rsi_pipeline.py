"""Opt-in RSI evidence and proposal *observation* layer.

No provider calls, schedulers, agent jobs, approval grants, policy overrides, or
writes to Crew/Provider/Mode plugin state. All counterfactuals are score-only
sensitivity estimates, NOT a full route replay or model quality proof.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
from typing import Any

from . import rsi_extension
from ..paths import use_app_home
from ..policy_packs import execution_policy_sha256, get_policy_pack
from .rsi_replay import replay
from ..diagnostics.telemetry import TurnTelemetryStore
from ..state_io import _file_transaction_lock

_MODES = {'tiga': frozenset({'sky', 'multi', 'power', 'glitter'}),
          'dyna': frozenset({'miracle', 'flash', 'strong'})}
_TASKS = frozenset({'casual', 'code', 'tool', 'long_context', 'research'})
_CANDIDATE_ID = re.compile(r'^[a-z0-9][a-z0-9._-]{2,79}$')
_MAX_CANDIDATES = 60
_LOCK = threading.RLock()


def _ensure_enabled(home: Path) -> None:
    if not rsi_extension.status(home).get('enabled'):
        raise ValueError('Gaia must be explicitly enabled for RSI observation')


def _rows() -> list[dict[str, Any]]:
    return TurnTelemetryStore().recent(500)


def rsi_evidence_eligible(row: dict[str, Any]) -> bool:
    """Conservative evidence partition: not a claim of trusted task acceptance."""
    if not isinstance(row, dict) or row.get('is_background_role') is not False:
        return False  # missing provenance is unknown, not foreground
    if row.get('request_source') == 'form_decision':
        return False  # Decision probes are not execution-quality evidence.
    if row.get('outcome') not in {'success', 'error', 'failed', 'cancelled', 'interrupted'}:
        return False
    if not isinstance(row.get('provider_id'), str) or not row['provider_id']:
        return False
    if not isinstance(row.get('served_model'), str) or not row['served_model']:
        return False
    # Evidence stays available for operational diagnostics even when routing
    # signals are insufficient for a counterfactual evaluation.
    return True


def _baseline_capsule(row: dict[str, Any]) -> dict[str, Any] | None:
    if not rsi_evidence_eligible(row) or row.get('outcome') != 'success':
        return None
    pack, form = row.get('mode_pack'), row.get('mode_type')
    task = row.get('task_profile')
    if not all(isinstance(value, str) for value in (pack, form, task)):
        return None
    if task not in _TASKS or form not in _MODES.get(pack, ()):
        return None
    if (row.get('specialist_execution_state') not in ('not_observed', None, '')
            or row.get('agent_join_status') in ('failed', 'cancelled')
            or row.get('overlay_sha256')):
        return None
    capsule = row.get('route_replay_snapshot')
    policy_sha = row.get('policy_execution_sha256')
    if (not isinstance(capsule, dict) or not isinstance(policy_sha, str) or not policy_sha
            or capsule.get('overlay_sha256')
            or capsule.get('selected') != [row['provider_id'], row['served_model']]
            or (capsule.get('pack'), capsule.get('form'), capsule.get('task_profile')) != (pack, form, task)
            or capsule.get('effective_policy_sha256') != policy_sha):
        return None
    return capsule


def rsi_replay_eligible(row: dict[str, Any]) -> bool:
    """Use only a complete frozen baseline whose actual selection is replayable."""
    capsule = _baseline_capsule(row)
    return capsule is not None and replay(capsule).get('status') == 'frozen_score_replay'


def _sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def _policy(pack: str, form: str):
    if pack not in _MODES or form not in _MODES[pack]:
        raise ValueError('unsupported form')
    p = get_policy_pack(pack)
    if p is None or not p.enabled:
        raise ValueError('selected policy pack is not installed/enabled')
    policy = p.policy(form)
    if policy is None:
        raise ValueError('selected policy form not found')
    return policy


def _policy_weights(policy: Any) -> dict[str, float]:
    routing = policy.execution.routing
    return {key: float(getattr(routing, key)) for key in ('quality', 'speed', 'economy')}


def overview(home: Path, *, _shared_rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    with use_app_home(home):
        _ensure_enabled(home)
        rows = _shared_rows if _shared_rows is not None else _rows()
        eligible = [r for r in rows if rsi_evidence_eligible(r)]
        replay = [r for r in eligible if rsi_replay_eligible(r)]
        background = sum(r.get('is_background_role') is True for r in rows)
        candidates = _read_candidates(home)
        return {'schema': 1, 'mode': 'observe', 'authority': 'external_signature_only',
                'approval_available': False, 'production_policy_writable': False,
                'automatic_execution': False, 'extra_provider_calls': 0,
                'data': {'retained_turns': len(rows), 'foreground_evidence': len(eligible),
                         'background_excluded': background, 'strict_score_snapshots': len(replay),
                         'frozen_route_snapshots': sum(bool(r.get('route_replay_snapshot')) for r in eligible)},
                'candidates': {'count': len(candidates),
                               'observed': sum(bool(c.get('report')) for c in candidates)},
                'blockers': ['external_ssv_signature_required', 'legacy_route_history_incomplete',
                             'independent_quality_unverified'],
                'next_action': 'collect_evidence' if len(replay) < 8 else 'import_observation_candidate'}


def forms(home: Path, *, _shared_rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    with use_app_home(home):
        _ensure_enabled(home)
        grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for r in (_shared_rows if _shared_rows is not None else _rows()):
            if rsi_evidence_eligible(r) and r.get('mode_pack') in _MODES and r.get('mode_type') in _MODES[r['mode_pack']]:
                grouped[(r['mode_pack'], r['mode_type'])].append(r)
        result = []
        for pack, names in _MODES.items():
            for name in sorted(names):
                entries = grouped[(pack, name)]
                try:
                    policy = _policy(pack, name)
                    weights = _policy_weights(policy)
                    baseline = execution_policy_sha256(pack, policy)
                    installed = True
                except ValueError:
                    weights, baseline, installed = None, None, False
                result.append({'pack': pack, 'form': name, 'installed': installed,
                               'weights': weights, 'baseline_sha256': baseline,
                               'observed_turns': len(entries),
                               'fallback_events': sum(max(0, int(r.get('fallbacks') or 0)) for r in entries),
                               'task_profiles': dict(sorted(Counter(str(r.get('task_profile') or 'unknown') for r in entries).items())),
                               'evidence_level': 'insufficient' if len(entries) < 8 else 'operational_only'})
        return {'schema': 1, 'forms': result, 'not_a_quality_proof': True}


def profiles(home: Path, *, _shared_rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    with use_app_home(home):
        _ensure_enabled(home)
        groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
        for r in (_shared_rows if _shared_rows is not None else _rows()):
            if rsi_evidence_eligible(r):
                groups[(r['provider_id'], r['served_model'], str(r.get('task_profile') or 'unknown'))].append(r)
        result = []
        for (provider, model, task), entries in sorted(groups.items()):
            elapsed = sorted(float(r['total_ms']) for r in entries if isinstance(r.get('total_ms'), (int, float)) and
                             math.isfinite(r['total_ms']) and r['total_ms'] > 0 and r.get('outcome') == 'success')
            stamp = max(float(r.get('timestamp') or 0) for r in entries)
            result.append({'provider_id': provider, 'model': model, 'task_profile': task,
                           'samples': len(entries), 'completed': sum(r['outcome'] == 'success' for r in entries),
                           'observed_success_rate': round(sum(r['outcome'] == 'success' for r in entries)/len(entries), 4),
                           'median_total_ms': (elapsed[(len(elapsed)-1)//2]+elapsed[len(elapsed)//2])/2 if elapsed else None,
                           'latest_at': stamp, 'source': 'runtime_not_quality',
                           'selection_provenance': dict(sorted(Counter(str(r.get('selection_kind') or 'unknown')
                                                                       for r in entries).items()))})
        return {'schema': 1, 'profiles': result[:150], 'truncated': len(result) > 150,
                'not_a_quality_proof': True, 'background_excluded': True}


def digest(home: Path, *, _shared_rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    with use_app_home(home):
        _ensure_enabled(home)
        events: Counter[tuple[str, str, str]] = Counter()
        for r in (_shared_rows if _shared_rows is not None else _rows()):
            if not rsi_evidence_eligible(r):
                continue
            category = str(r.get('error_category') or '').strip()[:48]
            kind = str(r.get('error_kind') or '').strip()[:48]
            # Never copy arbitrary provider messages, paths or user content.
            category = category if re.fullmatch(r'[A-Za-z0-9_-]{1,48}', category) else 'other'
            kind = kind if re.fullmatch(r'[A-Za-z0-9_-]{1,48}', kind) else 'other'
            # error_site is intentionally omitted from digest to avoid absolute
            # paths and host-specific identifiers being copied to analyzers.
            if r.get('outcome') in {'error', 'failed'} or category or kind:
                events[(str(r.get('outcome') or 'unknown'), category or 'uncategorized', kind or 'unspecified')] += 1
            if int(r.get('fallbacks') or 0) > 0:
                events[('fallback', 'provider', 'switched')] += 1
            if int(r.get('transport_retries') or 0) > 0:
                events[('retry', 'transport', 'attempted')] += 1
        rows = [{'outcome': o, 'category': c, 'kind': k, 'count': n,
                 'action': 'investigate' if n >= 2 else 'observe'}
                for (o,c,k), n in sorted(events.items())]
        return {'schema': 1, 'events': rows, 'readiness_threshold': 2,
                'note': 'Operational failure hints only; severe safety faults need immediate independent review',
                'contains_prompt_or_chat_content': False}


def dashboard(home: Path) -> dict[str, Any]:
    """One on-demand sanitized RSI snapshot, reading Turn history only once.

    Uses exactly the existing individual views and evaluation rules. Nothing
    is scheduled, approved, written or sent to a provider by this endpoint.
    """
    with use_app_home(home):
        _ensure_enabled(home)
        shared = _rows()
        return {
            'overview': overview(home, _shared_rows=shared),
            'forms': forms(home, _shared_rows=shared),
            'profiles': profiles(home, _shared_rows=shared),
            'digest': digest(home, _shared_rows=shared),
            'candidates': candidates(home),
        }


def _candidate_file(home: Path) -> Path:
    path = home / 'data' / 'rsi' / 'observation_candidates_v1.json'
    # Validate before requesting the cross-process lock: acquiring a lock
    # itself creates a sidecar file and must not follow a redirected parent.
    for entry in (home / 'data', path.parent, path):
        if entry.is_symlink() or (hasattr(entry, 'is_junction') and entry.is_junction()):
            raise ValueError('redirected RSI candidate storage')
    return path


def _read_candidates(home: Path) -> list[dict[str, Any]]:
    path = _candidate_file(home)
    for parent in (home / 'data', path.parent):
        if parent.is_symlink() or (hasattr(parent, 'is_junction') and parent.is_junction()):
            raise ValueError('redirected RSI state directory')
    if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
        raise ValueError('redirected RSI candidate path')
    if not path.exists():
        return []
    if path.stat().st_size > 256 * 1024:
        raise ValueError('RSI candidate ledger exceeds size limit')
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('schema') != 1 or not isinstance(data.get('candidates'), list):
        raise ValueError('invalid RSI candidate ledger')
    return data['candidates']


def _write_candidates(home: Path, candidates: list[dict[str, Any]]) -> None:
    path = _candidate_file(home)
    for parent in (home / 'data', path.parent):
        if parent.is_symlink() or (hasattr(parent, 'is_junction') and parent.is_junction()):
            raise ValueError('redirected RSI state directory')
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
        raise ValueError('redirected RSI candidate path')
    payload = json.dumps({'schema': 1, 'candidates': candidates[-_MAX_CANDIDATES:]},
                         ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
    temp = path.with_name(f'.{path.name}.{uuid.uuid4().hex}.tmp')
    try:
        with temp.open('xb') as out:
            out.write(payload)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _validate_candidate(body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict) or set(body) != {'schema', 'candidate_id', 'reason', 'changes'}:
        raise ValueError('candidate schema fields must match exactly')
    ident, reason, changes = body['candidate_id'], body['reason'], body['changes']
    if type(body['schema']) is not int or body['schema'] != 1:
        raise ValueError('unsupported candidate schema')
    if not isinstance(ident, str) or not _CANDIDATE_ID.fullmatch(ident):
        raise ValueError('invalid candidate ID')
    if not isinstance(reason, str) or not 5 <= len(reason) <= 360 or any(ord(c) < 32 for c in reason):
        raise ValueError('invalid candidate reason')
    if not isinstance(changes, list) or not 1 <= len(changes) <= 2:
        raise ValueError('candidate may change one or two forms')
    seen = set()
    sanitized = []
    for change in changes:
        if not isinstance(change, dict) or set(change) != {'pack','form','weights'}:
            raise ValueError('invalid change fields')
        pack, form = change['pack'], change['form']
        if not isinstance(pack, str) or not isinstance(form, str):
            raise ValueError('invalid form identity')
        if (pack, form) in seen:
            raise ValueError('duplicate form change')
        seen.add((pack, form))
        p = _policy(pack, form)
        weights = change['weights']
        if not isinstance(weights, dict) or set(weights) != {'quality', 'speed', 'economy'}:
            raise ValueError('candidate may change Q/S/E only')
        if any(type(v) not in {int, float} or not math.isfinite(v) or v < 0 or v > 1 for v in weights.values()):
            raise ValueError('candidate weight out of bounds')
        if abs(sum(weights.values()) - 1.0) > 1e-6:
            raise ValueError('candidate weights must sum to one')
        baseline = _policy_weights(p)
        if any(abs(weights[k] - baseline[k]) > .0800001 for k in baseline):
            raise ValueError('candidate weight delta exceeds 0.08')
        sanitized.append({'pack': pack, 'form': form,
                          'weights': {k: round(float(weights[k]), 6) for k in ('quality','speed','economy')},
                          'baseline_weights': baseline,
                          'baseline_sha256': execution_policy_sha256(pack, p)})
    return {'schema': 1, 'candidate_id': ident, 'reason': reason, 'changes': sanitized}


def import_candidate(home: Path, body: dict[str, Any]) -> dict[str, Any]:
    with use_app_home(home):
        _ensure_enabled(home)
        validated = _validate_candidate(body)
        with _LOCK, _file_transaction_lock(_candidate_file(home)):
            candidates = _read_candidates(home)
            if any(c.get('candidate_id') == validated['candidate_id'] for c in candidates):
                raise ValueError('duplicate candidate ID')
            candidates.append({**validated, 'status': 'drafted', 'report': None,
                               'created_at': int(time.time()), 'author_attested': False,
                               'approval_nonce': uuid.uuid4().hex})
            _write_candidates(home, candidates)
        return {'candidate_id': validated['candidate_id'], 'status': 'drafted',
                'approval_available': False}


def candidates(home: Path) -> dict[str, Any]:
    with use_app_home(home):
        _ensure_enabled(home)
        return {'schema': 1, 'mode': 'observe', 'candidates': list(reversed(_read_candidates(home))),
                'approval_available': False}


def _simulate(change: dict[str, Any], records: list[dict[str, Any]]) -> dict[str, Any]:
    """Reweight frozen score vectors, without touching the live router.

    This cannot replicate dynamic candidate eligibility, adaptive blending,
    session affinity, ranking probes, or tool/reviewer plans. Mark it as such.
    """
    from ..cardinal.mode_router import _weights_from_routing
    p = _policy(change['pack'], change['form'])
    expected_sha = execution_policy_sha256(change['pack'], p)
    if expected_sha != change['baseline_sha256']:
        return {'status': 'blocked', 'reason': 'baseline_policy_changed'}
    routing = p.execution.routing
    new_route = replace(routing, **change['weights'])
    applicable = [r for r in records if (r.get('mode_pack'), r.get('mode_type')) == (change['pack'], change['form'])]
    results = []
    for row in applicable:
        capsule = _baseline_capsule(row)
        if capsule is None or capsule['effective_policy_sha256'] != expected_sha:
            continue
        try:
            new_weights = _weights_from_routing(
                new_route, float(capsule['complexity']), capsule['task_profile'],
            )
        except (TypeError, ValueError, KeyError, OverflowError):
            continue
        result = replay(capsule, new_weights)
        if result.get('status') == 'frozen_score_replay':
            results.append(result)
    changed = sum(result['changed'] for result in results)
    return {'status': 'sensitivity_only' if results else 'blocked',
            'reason': 'not_full_route_replay' if results else 'missing_complete_frozen_snapshots',
            'observed_turns': len(applicable), 'eligible_snapshots': len(results),
            'ranking_change_count': changed,
            'ranking_change_fraction': round(changed/len(results), 6) if results else None,
            'snapshot_sha256': _sha([result['snapshot_sha256'] for result in results])}


def run_observation(home: Path, candidate_id: str) -> dict[str, Any]:
    with use_app_home(home):
        _ensure_enabled(home)
        if not isinstance(candidate_id, str) or not _CANDIDATE_ID.fullmatch(candidate_id):
            raise ValueError('invalid candidate ID')
        with _LOCK, _file_transaction_lock(_candidate_file(home)):
            stored = _read_candidates(home)
            item = next((c for c in stored if c.get('candidate_id') == candidate_id), None)
            if item is None:
                raise ValueError('candidate not found')
            # Revalidate the immutable candidate envelope without trusting disk.
            _validate_candidate({'schema': 1, 'candidate_id': item['candidate_id'],
                                 'reason': item['reason'],
                                 'changes': [{k: ch[k] for k in ('pack','form','weights')}
                                             for ch in item['changes']]})
            rows = [r for r in _rows() if rsi_evidence_eligible(r)]
            results = [_simulate(ch, rows) for ch in item['changes']]
            report = {'schema': 1, 'candidate_id': candidate_id, 'mode': 'observe',
                      'evaluation': 'score_sensitivity_not_full_replay',
                      'results': results,
                      'gates': {'G0': 'pass' if all(r.get('eligible_snapshots', 0) >= 8 for r in results) else 'insufficient_data',
                                'G1': 'pass', 'G2': 'unverified_full_route_constraints',
                                'G3': 'unverified_regression', 'G4': 'not_enforced_in_observe'},
                      'approval_available': False, 'quality_proof': False,
                      'extra_provider_calls': 0,
                      'evaluator_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
            frozen = []
            for change in item['changes']:
                for row in rows:
                    if (row.get('mode_pack'),row.get('mode_type')) != (change['pack'],change['form']):
                        continue
                    capsule = row.get('route_replay_snapshot')
                    if capsule and len(frozen) < 100:
                        frozen.append(replay(capsule))
            report['frozen_baselines'] = frozen[:100]
            report['replay_kind'] = 'frozen_score_baseline; counterfactual is sensitivity, not full router execution'
            report['report_sha256'] = _sha(report)
            item['status'] = 'observed'
            item['report'] = report
            _write_candidates(home, stored)
            return report


def reject_approval(*_args: Any, **_kwargs: Any) -> None:
    """There is no App-local actor attestation; approval remains impossible."""
    raise PermissionError('RSI policy approval requires a trusted host identity; app-local is not sufficient')
