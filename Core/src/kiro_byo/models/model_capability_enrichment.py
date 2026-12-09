"""Optional evidence enrichment for BYO provider catalogue discovery.

Separates the provider-facing discovery protocol from untrusted public model
specifications and native loopback metadata.  No cost-bearing calls.
"""
from __future__ import annotations

from .discovery import DiscoveredModel
from .model_metadata_sources import enrich_official_models, public_catalogues
from ..native_local_metadata import enrich_loopback_models


def enrich_connection_models(
    models: list[DiscoveredModel], *, preset_id: str, base_url: str,
    api_key: str = "", official_endpoint: bool = False, refresh: bool = False,
) -> list[DiscoveredModel]:
    if not models:
        return models
    if official_endpoint:
        # Public snapshots contain no BYO credentials or customer model IDs.
        models = enrich_official_models(models, preset_id, public_catalogues(refresh=refresh))
    if refresh:
        # Native reads are only sent to a configured loopback origin.  An
        # arbitrary remote OpenAI-compatible gateway is never probed here.
        models = enrich_loopback_models(models, base_url, api_key=api_key)
    return models


def enrich_fallback_models(
    fallback: tuple[str, str, list[DiscoveredModel]], preset_id: str,
    base_url: str, api_key: str, refresh: bool,
) -> tuple[str, str, list[DiscoveredModel]]:
    """A provider-declared static fallback still receives current evidence."""
    identity, name, models = fallback
    # _fallback_catalogue only returns a snapshot for a verified official URL.
    return identity, name, enrich_connection_models(
        models, preset_id=preset_id, base_url=base_url,
        api_key=api_key, official_endpoint=True, refresh=refresh,
    )
