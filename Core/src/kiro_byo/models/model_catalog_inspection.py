"""Opt-in read-only full inventory for a configured BYO provider instance.

This intentionally lives outside provider_admin's configuration-write path.
It never sends a completion request, persists a model, or changes a Mode/Type.
"""
from __future__ import annotations

from typing import Any

from ..config import ConfigError
from ..credential_store import CredentialStore, CredentialStoreError, decode_provider_secrets
from .discovery import DiscoveryError
from ..provider_catalog import provider_preset


def inspect_provider_model_inventory(
    provider_id: str, *, store: CredentialStore | None = None,
) -> dict[str, Any]:
    """Read-only, opt-in full model catalogue (no inference/probing/config writes).

    This exposes task classification for ALL discovered models, including
    non-chat tasks. It does not change the ACP model picker or Mode/Type rules.
    Endpoint secrets are used only for the configured discovery request, never
    included in the returned payload.
    """
    # Lazy reference avoids a circular import: provider_admin re-exports this
    # stable public entry point for the App and localhost UI.
    from . import provider_admin as admin

    store = store or admin._store()
    provider = admin._find_provider_row(admin._read_raw(), provider_id)
    if not isinstance(provider, dict):
        raise ConfigError(f"unknown provider {provider_id!r}")
    base_url = str(provider.get("base_url") or "").strip()
    preset = provider_preset(str(provider.get("preset_id") or "custom")) or provider_preset("custom")
    assert preset is not None
    secret = ""
    ref = str(provider.get("credential_ref") or "").strip()
    if ref:
        saved = store.get(ref)
        if saved is None:
            raise CredentialStoreError(f"provider {provider_id!r} has no configured credentials")
        secret = decode_provider_secrets(saved).api_key
    try:
        _family, _name, models = admin._discover_for_preset(
            preset, base_url, secret, include_non_agent=True, refresh_public_metadata=True,
        )
    except DiscoveryError as exc:
        message = str(exc)
        if secret:
            message = message.replace(secret, "[REDACTED]")
        raise DiscoveryError(message) from exc
    limit = 2000
    return {
        "provider_id": provider_id,
        "read_only": True,
        "inference_requests": 0,
        "total": len(models),
        "truncated": len(models) > limit,
        "agent_candidates": sum(m.agent_candidate is True for m in models),
        "models": [
            {
                "id": m.id,
                "name": m.name,
                "invocation_target": m.wire_model_id,
                "invocation_target_kind": m.invocation_target_kind,
                "task_types": list(m.task_types),
                "agent_candidate": m.agent_candidate,
                "classification_evidence": m.classification_evidence,
                "classification_conflict": m.classification_conflict,
                "input_modalities": list(m.input_modalities),
                "output_modalities": list(m.output_modalities),
                "tool_use": m.tool_use,
                "reasoning_supported": m.reasoning_supported,
                "effort_supported_levels": list(m.effort_supported_levels),
                "effort_requires_thinking": m.effort_requires_thinking,
                "capability_evidence": dict(m.capability_evidence),
                "capability_conflicts": list(m.capability_conflicts),
                "native_reasoning_options": list(m.native_reasoning_options),
                "native_reasoning_default": m.native_reasoning_default,
                "catalog_source": m.catalog_source,
            }
            for m in models[:limit]
        ],
    }


