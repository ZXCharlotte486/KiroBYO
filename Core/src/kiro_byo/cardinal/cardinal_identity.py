"""Provider-neutral catalogue identity; resolve before task admission.

No credentials, provider requests, configuration writes or policy decisions.
Display IDs retain their historic form unless they collide with a real key,
another label or a reserved ACP selector.
"""
from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, Callable, Sequence

from ..protocol import MODEL_ECHO, MODEL_UPPER, TYPE_SELECTION_PREFIXES

if TYPE_CHECKING:
    from ..config import ModelSpec, ProviderSpec


def _reserved(value: str) -> bool:
    value = value.strip().lower()
    return value in {'auto', MODEL_ECHO, MODEL_UPPER} or value.startswith(TYPE_SELECTION_PREFIXES)


def public_model_ids(models: Sequence[ModelSpec]) -> dict[str, str]:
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
    if raw_allowed is None:
        return None
    raw = [(p, m) for p, m in rows if key == m.model_id and raw_allowed(m)]
    return raw[0] if len(raw) == 1 else None
