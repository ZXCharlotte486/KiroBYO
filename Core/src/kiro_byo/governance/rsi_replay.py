"""Content-free frozen routing decisions for deterministic historical comparison.

A capture is a *complete scored candidate set*, not a reconstructed conversation.
Legacy telemetry cannot be upgraded into historical snapshots. Replaying these
scores is deterministic, but is NOT a full re-execution of eligibility, adaptive
history and exploration decisions, and never certifies a change in answer quality.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def capture(decision: Any) -> dict[str, Any] | None:
    """Capture only finite metadata at route time; never prompt/history/secrets."""
    from ..cardinal.mode_router import RouteDecision, _weights_from_routing
    from ..policy_packs import execution_policy_sha256, PolicyDefinition, UserPolicySemantics
    if not isinstance(decision, RouteDecision) or not 1 <= len(decision.candidates) <= 128:
        return None
    semantics = UserPolicySemantics('', '', '', '')
    baseline = PolicyDefinition(decision.policy, semantics, decision.policy_definition)
    w = _weights_from_routing(decision.execution_intent.routing,
        decision.signals.complexity, decision.signals.task_profile)
    candidates = []
    for row in decision.candidates:
        nums = (row.score, row.quality, row.speed, row.economy)
        if not all(math.isfinite(float(x)) for x in nums):
            return None
        candidates.append({
            'provider_id': row.provider.id, 'model': row.model.model_id,
            'score': float(row.score), 'quality': float(row.quality),
            'speed': float(row.speed), 'economy': float(row.economy),
            'runtime_samples': int(row.runtime_samples),
        })
    base = {
        'schema': 1, 'kind': 'frozen_scored_candidates',
        'pack': decision.pack, 'form': decision.policy,
        'effective_policy_sha256': execution_policy_sha256(decision.pack, baseline),
        'overlay_sha256': str(getattr(decision, 'overlay_sha256', '') or ''),
        'complexity': float(decision.signals.complexity),
        'task_profile': str(decision.signals.task_profile),
        'selection_source': str(decision.selection_source),
        'selected': [decision.provider.id, decision.model.model_id],
        'candidate_count': len(candidates), 'weights': [float(x) for x in w],
        'candidates': candidates,
        'ranked': [[r.provider.id, r.model.model_id] for r in decision.candidates],
        'execution_fallbacks': [[r.provider.id, r.model.model_id]
                                for r in decision.execution_fallbacks],
        'exclusion_count': len(decision.exclusions),
    }
    base['snapshot_sha256'] = digest(base)
    return base


def replay(snapshot: dict[str, Any], new_weights: tuple[float, float, float] | None = None) -> dict[str, Any]:
    """Bounded exact verification of frozen baseline, Q/S/E sensitivity only.

    Eligibility and dynamic evidence are *frozen*. A candidate plan cannot
    claim full counterfactual-route correctness from these inputs alone.
    """
    if not isinstance(snapshot, dict) or snapshot.get('schema') != 1 or snapshot.get('kind') != 'frozen_scored_candidates':
        return {'status':'blocked', 'reason':'legacy_snapshot_not_replayable'}
    payload = {k:v for k,v in snapshot.items() if k != 'snapshot_sha256'}
    try:
        checksum = digest(payload)
    except (ValueError, TypeError, OverflowError, RecursionError):
        return {'status':'blocked', 'reason':'invalid_snapshot'}
    if checksum != snapshot.get('snapshot_sha256'):
        return {'status':'blocked', 'reason':'snapshot_integrity_mismatch'}
    rows = snapshot.get('candidates')
    if not isinstance(rows, list) or len(rows) != snapshot.get('candidate_count') or not 1 <= len(rows) <= 128:
        return {'status':'blocked', 'reason':'incomplete_candidate_set'}
    try:
        old = tuple(float(x) for x in snapshot['weights'])
        if len(old) != 3 or not all(math.isfinite(x) and x >= 0 for x in old) or abs(sum(old)-1) > .00001:
            raise ValueError()
        new = old if new_weights is None else tuple(float(x) for x in new_weights)
        if len(new) != 3 or any(not math.isfinite(x) or x < 0 for x in new) or abs(sum(new)-1) > .00001:
            raise ValueError()
        scored = []
        for r in rows:
            key=(r['provider_id'],r['model'])
            if not all(isinstance(x,str) and x for x in key):
                raise ValueError()
            items=(float(r['score']),float(r['quality']),float(r['speed']),float(r['economy']))
            if any(not math.isfinite(x) for x in items):
                raise ValueError()
            residual=items[0]-sum(a*b for a,b in zip(old,items[1:]))
            new_score = items[0] if new == old else residual + sum(a*b for a,b in zip(new, items[1:]))
            if not math.isfinite(new_score):
                raise ValueError()
            scored.append((key,items[0],new_score))
        if len({x[0] for x in scored}) != len(scored):
            raise ValueError()
        ranked = snapshot.get('ranked')
        selected = snapshot.get('selected')
        if (not isinstance(ranked, list) or len(ranked) != len(scored)
                or not isinstance(selected, list) or len(selected) != 2
                or any(not isinstance(key, list) or len(key) != 2 for key in ranked)):
            raise ValueError()
        declared = [tuple(key) for key in ranked]
        chosen = tuple(selected)
        if chosen not in [x[0] for x in scored]:
            raise ValueError()
    except (ValueError,KeyError,TypeError,OverflowError):
        return {'status':'blocked','reason':'invalid_frozen_scores'}
    baseline=sorted(scored,key=lambda x:(-x[1],*x[0]))
    if [x[0] for x in baseline] != declared:
        return {'status':'blocked','reason':'baseline_ranking_mismatch'}
    candidate=sorted(scored,key=lambda x:(-x[2],*x[0]))
    # Cold-start/affinity/relay and fallback choices need more than score rows.
    selection_source=snapshot.get('selection_source')
    is_direct=selection_source == 'policy_ranked' and chosen == baseline[0][0]
    return {
        'status': 'frozen_score_replay' if is_direct else 'baseline_verified_selection_unreplayable',
        'reason': 'not_full_dynamic_route_replay',
        'baseline_verified': True,
        'baseline_winner': list(baseline[0][0]),
        'actually_selected': list(chosen),
        'candidate_winner': list(candidate[0][0]),
        'changed': candidate[0][0] != baseline[0][0],
        'eligible_candidates': len(scored),
        'snapshot_sha256': snapshot['snapshot_sha256'],
        'quality_proof': False,
    }
