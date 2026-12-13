"""Provider-neutral catalogue identity; resolve before task admission.

No credentials, provider requests, configuration writes or policy decisions.
Display IDs retain their historic form unless they collide with a real key,
another label or a reserved ACP selector.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import re
from typing import TYPE_CHECKING, Callable, Sequence

from ..protocol import MODEL_ECHO, MODEL_UPPER, TYPE_SELECTION_PREFIXES

if TYPE_CHECKING:
    from ..resource_contracts import ModelSpec, ProviderSpec


def _reserved(value: str) -> bool:
    value = value.strip().lower()
    return value in {'auto', MODEL_ECHO, MODEL_UPPER} or value.startswith(TYPE_SELECTION_PREFIXES)


def _legacy_public_model_ids(models: Sequence[ModelSpec]) -> dict[str, str]:
    counts = Counter(model.name for model in models)
    keys = {model.key for model in models}
    result: dict[str, str] = {}
    used: set[str] = set()
    for model in models:
        def available(label: str) -> bool:
            return (bool(label) and not _reserved(label) and label not in used
                    and (label not in keys or label == model.key))

        candidate = (model.name if counts[model.name] == 1
                     else f'{model.name} ({model.provider_name})')
        if not available(candidate):
            candidate = f'{model.name} ({model.provider_id})'
        if not available(candidate):
            candidate = f'{candidate} [{model.model_id}]'
        if not available(candidate):
            base = f'Model [{model.key}]'
            candidate = base
            suffix = 2
            while not available(candidate):
                candidate = f'{base} #{suffix}'
                suffix += 1
        used.add(candidate)
        result[model.key] = candidate
    return result



def _host_fold(value: str) -> str:
    """Conservative Crew RC1 collision comparison, never a routing lookup."""
    value = value.strip().lower()
    value = re.sub(r"^(?:(?:global|us|eu|apac)\.)?anthropic\.", "", value)
    value = re.sub(r"\[[^\[\]]+\]$", "", value)
    return re.sub(r"[-.]1m$", "", value).replace(".", "-")


def public_model_ids(models: Sequence[ModelSpec]) -> dict[str, str]:
    """Keep unambiguous historic IDs; fence colliding deployments by owner."""
    legacy = _legacy_public_model_ids(models)
    owners: dict[str, set[str]] = {}
    for model in models:
        for value in (model.model_id, model.name, legacy[model.key], model.key):
            owners.setdefault(_host_fold(value), set()).add(model.key)
    qualified = {m.key for m in models if any(
        len(owners[_host_fold(value)]) > 1
        for value in (m.model_id, m.name, legacy[m.key], m.key))}
    result = {m.key: legacy[m.key] for m in models if m.key not in qualified}
    used = {_host_fold(value) for value in result.values()}
    for model in sorted(models, key=lambda m: m.key):
        if model.key not in qualified:
            continue
        candidate = model.key
        # Native host bounds and effort-suffix parsing must not merge owners.
        if (_reserved(candidate) or len(candidate) > 256 or '[' in candidate or ']' in candidate
                or len(owners[_host_fold(candidate)]) > 1
                or _host_fold(candidate) in used):
            candidate = 'kiro-byo-model:' + hashlib.sha256(model.key.encode()).hexdigest()
            while _host_fold(candidate) in used or _host_fold(candidate) in owners:
                candidate = 'kiro-byo-model:' + hashlib.sha256(candidate.encode()).hexdigest()
        result[model.key] = candidate
        used.add(_host_fold(candidate))
    return result

def resolve_identity(providers: Sequence[ProviderSpec], labels: dict[str, str], key: str,
                     *, raw_allowed: Callable[[ModelSpec], bool] | None = None
                     ) -> tuple[ProviderSpec, ModelSpec] | None:
    """Canonical keys and unique public labels precede optional legacy raw IDs.

    Resolve against the complete catalogue, not a filtered candidate list.
    A subsequent eligibility rejection must never resolve to a different model.
    """
    key = str(key or '').strip()
    if not key or _reserved(key):
        return None
    rows = [(p, m) for p in providers for m in p.models]
    exact = [(p, m) for p, m in rows if key == m.key or key == labels.get(m.key)]
    if exact:
        return exact[0] if len(exact) == 1 else None
    # Accept old qualified labels only when they still name one deployment.
    legacy = _legacy_public_model_ids(tuple(m for _, m in rows))
    aliases = [(p, m) for p, m in rows if key == legacy.get(m.key)]
    if len(aliases) == 1:
        owner, model = aliases[0]
        if not any(other.key != model.key and _host_fold(key) in
                   {_host_fold(other.name), _host_fold(other.model_id),
                    _host_fold(legacy[other.key]), _host_fold(other.key)} for _, other in rows):
            return owner, model
    if raw_allowed is None:
        return None
    raw = [(p, m) for p, m in rows if key == m.model_id and raw_allowed(m)]
    if len(raw) != 1:
        return None
    # A native spelling alias must not silently select one of two owners.
    if any(other.key != raw[0][1].key and raw_allowed(other) and
           _host_fold(key) in {_host_fold(other.name), _host_fold(other.model_id)}
           for _, other in rows):
        return None
    return raw[0]
