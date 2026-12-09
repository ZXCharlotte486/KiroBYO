"""Configuration loading for Kiro BYO.

Provider metadata intentionally lives outside the installed runtime. The
installer records ``KIRO_BYO_HOME`` and the runtime reads
``config/providers.json`` from there. Live secrets are resolved through
``CredentialStore`` and are not part of normal JSON configuration. Updating the
runtime therefore does not overwrite provider metadata or OS-stored credentials.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

from .credential_store import CredentialStore
from .paths import app_home
from .policy_packs import PolicyPackError, configured_mode_selection, default_pack, resolve_policy
from .provider_catalog import legacy_official_base_urls, product_base_urls, regional_catalog_endpoint
from .cardinal.reasoning_language import normalize_reasoning_language
from .models.model_intelligence import agent_chat_exclusion
from .cardinal.cardinal_capability import chat_admission_exclusion
from .cardinal.cardinal_identity import public_model_ids, resolve_identity
from .specialist_contracts import MediaJsonRoute


class ConfigError(RuntimeError):
    """Raised when providers.json exists but is invalid."""


_ALLOWED_TRANSPORTS = {
    "openai-compatible",
    "openai-chat-completions",
    "openai-responses",
    "deepseek-responses",
    "ark-responses",
    "xai-responses",
    "groq-responses",
    "anthropic-messages",
    "gemini-interactions",
    "gemini-generate-content",
    "cohere-v2",
    "bedrock-converse",
    "qwen-chat-v1",
    "qwen-responses",
    "hunyuan-responses",
    "mistral-chat-v1",
    "moonshot-chat-v1",
    "xiaomi-mimo-chat",
    "minimax-messages",
    "qianfan-responses",
    "zhipu-chat-v4",
}


@dataclass(frozen=True)
class ModelSpec:
    provider_id: str
    provider_name: str
    model_id: str
    name: str
    context_window: int | None = None
    max_output_tokens: int | None = None
    input_modalities: tuple[str, ...] = ()
    output_modalities: tuple[str, ...] = ()
    effort_supported_levels: tuple[str, ...] = ()
    effort_default_level: str = ""
    # None is the legacy conservative contract: effort requires Thinking unless
    # the model has no Thinking capability. False permits independent intensity.
    effort_requires_thinking: bool | None = None
    reasoning_mode: str = "unknown"
    reasoning_supported: bool | None = None
    reasoning_can_disable: bool | None = None
    reasoning_default_enabled: bool | None = None
    reasoning_disable_value: str = ""
    reasoning_enable_value: str = ""
    reasoning_auto_value: str = ""
    reasoning_supports_auto: bool | None = None
    reasoning_fixed_level: str = ""
    # Per-model user policy. "auto" delegates enablement to the active Type;
    # "on"/"off" are hard locks. This is distinct from reasoning effort.
    thinking_preference: str = "auto"
    capability_source: str = "provider"
    tool_use: bool | None = None
    transport: str = ""
    # Catalogue identity is stable UI/routing identity. The wire target may be
    # an endpoint/deployment/inference-profile id on managed platforms.
    invocation_target: str = ""
    invocation_target_kind: str = "model"
    lifecycle: str = "active"
    catalog_source: str = "provider"
    routing_quality: float | None = None
    routing_speed: float | None = None
    routing_economy: float | None = None
    routing_source: str = "unknown"
    routing_confidence: str = "unknown"
    routing_provenance: tuple[tuple[str, str, str], ...] = ()
    # A model may serve more than one routing role. For example a flagship
    # "ultraspeed" endpoint can be both strong and fast, while a near-flagship
    # value model can participate in both balanced and strong pools. This is
    # deliberately many-to-many: a Tiga Type is a model *pool/strategy*, never
    # a one-Type-to-one-model binding.
    routing_tiers: tuple[str, ...] = ()
    # Backward-compatible singular manual tier. Existing configs keep working;
    # new metadata should prefer routing.tiers.
    tier: str = ""
    # A user tool declaration remains unverified, but it must never be silently
    # overridden by automatic probe promotion (even when stale).
    manual_tool_override_present: bool = False
    # Active, deployment-bound user statements. Never treat these as provider-
    # verified facts; the routing gates may use them, with explicit provenance.
    manual_capability_fields: tuple[str, ...] = ()
    # Credential/deployment-bound supplemental facts from the same ability drawer.
    # These are user assertions, NEVER proof of adapter or model quality.
    active_profile: tuple[tuple[str, Any], ...] = ()
    task_types: tuple[str, ...] = ("unknown",)
    # Catalogue classification is separate from capability claims. A specialist
    # is excluded from the main runtime catalogue, not just the ACP picker.
    agent_candidate: bool | None = None

    @property
    def selectable_effort_levels(self) -> tuple[str, ...]:
        """Provider-declared effort values that are actually user-selectable.

        Thinking mode and reasoning effort are orthogonal capabilities. A model
        can use adaptive/toggle/future thinking semantics while independently
        exposing effort levels. A single declared value is a valid explicit
        pin (as distinct from inheriting the provider default). No declaration
        means no control; a Type owns its strategy separately.
        """
        return tuple(dict.fromkeys(self.effort_supported_levels))

    @property
    def key(self) -> str:
        return f"{self.provider_id}/{self.model_id}"

    @property
    def wire_model_id(self) -> str:
        """Identifier sent to the provider inference endpoint."""
        return self.invocation_target or self.model_id

    @property
    def display_name(self) -> str:
        # Human-facing model name returned by the provider.  Provider/model IDs
        # are transport details and should stay out of the normal picker UI.
        return self.name


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    name: str
    type: str
    base_url: str
    api_key: str
    models: tuple[ModelSpec, ...]
    credential_ref: str = ""
    default_model: str = ""
    timeout_seconds: float = 120.0
    stream: bool = True
    chat_completions_path: str = "/chat/completions"
    headers: dict[str, str] = field(default_factory=dict)
    extra_body: dict[str, Any] = field(default_factory=dict)
    temperature: float | None = None
    preset_id: str = "custom"
    # Commercial connection identity is deliberately independent of the wire
    # adapter in ``type``. New plans/regions update these fields/profile data
    # instead of creating another provider adapter class.
    platform_id: str = "custom"
    product_id: str = "compatible-endpoint"
    profile_id: str = "default"
    entitlement: str = "relay"
    connection_revision: str = ""
    media_json_routes: tuple[tuple[str, MediaJsonRoute], ...] = ()
    media_json_route_state: str = "not_configured"

    def model(self, model_id: str) -> ModelSpec | None:
        for model in self.models:
            if model.model_id == model_id:
                return model
        return None


def _default_mode_pack_id() -> str:
    try:
        return default_pack().id
    except PolicyPackError:
        return ""


def _default_mode_policy_id() -> str:
    try:
        return default_pack().default_policy
    except PolicyPackError:
        return ""


@dataclass(frozen=True)
class KiroByoConfig:
    providers: tuple[ProviderSpec, ...]
    default_model: str = ""
    mode_pack: str = field(default_factory=_default_mode_pack_id)
    mode_type: str = field(default_factory=_default_mode_policy_id)
    # Presentation language for provider-visible reasoning/thinking. ``auto``
    # follows the current user conversation; this is independent of model
    # Thinking enablement and reasoning-effort controls.
    reasoning_language: str = "auto"
    response_language: str = "auto"
    # When answer language is Auto, a fixed UI language supplies the default
    # for all BYO-authored natural language; explicit per-turn requests win.
    ui_language: str = "auto"
    # Explicit opt-in only. Verified probe evidence never changes Type effort.
    verified_tool_routing: bool = False
    # Metadata-only identity reservations for disabled instances, in saved order.
    identity_catalogue: tuple[ProviderSpec, ...] = ()
    # Exploration is separate from normal evidence-informed scheduling.
    exploration_enabled: bool = False
    # Existing user ceiling, captured with the same catalogue snapshot.
    context_limit: int | None = None
    # Independent tool pool: never a source of Agent candidates.
    tool_only: bool = False
    form_decision_mode: str = "local"
    form_decision_model: str = ""

    @property
    def models(self) -> tuple[ModelSpec, ...]:
        return tuple(model for provider in self.providers for model in provider.models)

    @cached_property
    def _public_model_id_map(self) -> dict[str, str]:
        """Index ACP display ids once per immutable config, not per selection."""
        return public_model_ids(tuple(m for p in (self.identity_catalogue or self.providers) for m in p.models))

    def _public_model_ids(self) -> dict[str, str]:
        """Compatibility view; callers cannot mutate the cached index."""
        return dict(self._public_model_id_map)

    def public_model_id(self, model: ModelSpec) -> str:
        return self._public_model_id_map.get(model.key, model.name)

    @property
    def public_models(self) -> tuple[tuple[str, ModelSpec], ...]:
        ids = self._public_model_id_map
        return tuple((ids.get(model.key, model.name), model)
                     for provider in self.providers for model in provider.models
                     if not chat_admission_exclusion(provider, model))

    def resolve_model(self, key: str) -> tuple[ProviderSpec, ModelSpec] | None:
        return self._resolve_model(key, require_available=True)

    def _resolve_model(self, key: str, *, require_available: bool) -> tuple[ProviderSpec, ModelSpec] | None:
        resolved = self._active_identity(key, allow_raw=True)
        if resolved is None:
            return None
        provider, model = resolved
        exclusion = (chat_admission_exclusion(provider, model) if require_available
                     else agent_chat_exclusion(model))
        return None if exclusion else resolved

    def resolve_catalogue_identity(self, key: str) -> tuple[ProviderSpec, ModelSpec] | None:
        """Resolve a specialist pin before narrowing to a task's eligible models."""
        return self._active_identity(key)

    def _active_identity(self, key: str, *, allow_raw: bool = False) -> tuple[ProviderSpec, ModelSpec] | None:
        resolved = resolve_identity(self.identity_catalogue or self.providers, self._public_model_id_map, key,
                                    raw_allowed=(lambda m: not agent_chat_exclusion(m)) if allow_raw else None)
        if resolved is None:
            return None
        owner, model = resolved
        # A catalogue identity is not execution authority. Return only the
        # exact currently active model object, even for a narrowed config.
        for provider in self.providers:
            if provider.id == owner.id:
                active = provider.model(model.model_id)
                return (provider, active) if active is not None else None
        return None


def home_dir() -> Path:
    """Backward-compatible alias for the portable Kiro BYO home resolver."""

    return app_home()


def config_path() -> Path:
    return home_dir() / "config" / "providers.json"


def _require_nonempty_string(value: Any, *, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{field_name} must be a non-empty string")
    return value.strip()


def official_endpoint_for_preset(preset: Any, base_url: str) -> bool:
    """Single source of truth for 'is this base_url a preset's official endpoint'.

    This decision previously existed in four places (config loading and
    provider_admin, inline and as a helper). Keeping it here -- next to provider
    loading, which both callers already depend on -- means a native wire
    transport is only ever enabled for a verified official endpoint, and the
    rule cannot drift between the admin API and the runtime loader.
    """
    if preset is None or str(getattr(preset, "id", "custom")) == "custom":
        return False
    current = str(base_url or "").rstrip("/")
    official = {
        str(getattr(preset, "default_base_url", "") or "").rstrip("/"),
        *(str(value or "").rstrip("/") for value in (getattr(preset, "official_base_urls", ()) or ())),
        *(str(value or "").rstrip("/") for value in product_base_urls(str(getattr(preset, "id", "custom")))),
        *legacy_official_base_urls(preset),
    }
    official.discard("")
    return current in official or bool(regional_catalog_endpoint(getattr(preset, "transport", ""), current))


# Historical private entry points retained for compatibility. The optional
# module owns provider decoding and vault access; Core owns shared data types.
def _byom_configuration():
    from .cardinal_modules.catalog import installed
    if not installed("byom"):
        raise ConfigError("BYOM module is not installed")
    from .cardinal_modules.byom import configuration
    return configuration


def _load_model(*args: Any, **kwargs: Any) -> ModelSpec:
    return _byom_configuration()._load_model(*args, **kwargs)


def _provider_models(*args: Any, **kwargs: Any):
    return _byom_configuration()._provider_models(*args, **kwargs)


def _load_provider(
    raw: Any,
    credential_store: CredentialStore | None = None,
    *,
    allow_legacy_plaintext: bool = False,
    resolve_credentials: bool = True,
) -> ProviderSpec:
    return _byom_configuration()._load_provider(
        raw, credential_store, allow_legacy_plaintext=allow_legacy_plaintext,
        resolve_credentials=resolve_credentials)


def _load_config_from_path(
    path: Path,
    credential_store: CredentialStore | None = None,
    *,
    resolve_credentials: bool,
    tool_only: bool = False,
) -> KiroByoConfig:
    if not path.exists():
        return KiroByoConfig(providers=(), mode_pack="", mode_type="", tool_only=True) if tool_only else KiroByoConfig(providers=())
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"could not read {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("providers.json root must be an object")
    from .cardinal_modules.catalog import installed
    byom_installed = installed("byom")
    providers_raw = raw.get("providers", []) if byom_installed or tool_only else []
    if not isinstance(providers_raw, list):
        raise ConfigError("providers must be an array")
    try:
        credential_schema_version = int(raw.get("credential_schema_version") or 0)
    except (TypeError, ValueError):
        raise ConfigError("credential_schema_version must be an integer")
    allow_legacy_plaintext = credential_schema_version < 1 and not tool_only
    if tool_only:
        from .models.connection_configuration import _load_provider as decode_provider
    else:
        decode_provider = _load_provider
    catalogue = []
    active = []
    excluded_models = []
    for row in providers_raw:
        if not isinstance(row, dict):
            raise ConfigError("each provider must be an object")
        enabled = row.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ConfigError("provider.enabled must be a boolean")
        resolve_row = resolve_credentials and enabled
        if not tool_only and resolve_row:
            # Legacy tool-only connections may still live in the persisted
            # inventory. Do not let their missing secrets break main inference.
            metadata = decode_provider(row, credential_store,
                                       allow_legacy_plaintext=allow_legacy_plaintext,
                                       resolve_credentials=False)
            if not any(not agent_chat_exclusion(m) for m in metadata.models):
                resolve_row = False
        provider = decode_provider(row, credential_store,
                                  allow_legacy_plaintext=allow_legacy_plaintext,
                                  resolve_credentials=resolve_row)
        if tool_only:
            from dataclasses import replace
            provider = replace(provider, models=tuple(replace(model, agent_candidate=False) for model in provider.models))
        if not tool_only:
            from dataclasses import replace
            retained = tuple(model for model in provider.models if not agent_chat_exclusion(model))
            excluded_models.extend(model for model in provider.models if agent_chat_exclusion(model))
            provider = replace(provider, models=retained,
                               default_model=provider.default_model if any(
                                   m.model_id == provider.default_model for m in retained) else "")
        catalogue.append(provider)
        if enabled:
            active.append(provider)
    providers = tuple(active)
    ids = [provider.id for provider in catalogue]
    if len(ids) != len(set(ids)):
        raise ConfigError("provider ids must be unique")

    model_keys = [model.key for provider in catalogue for model in provider.models]
    if len(model_keys) != len(set(model_keys)):
        raise ConfigError("provider/model keys must be unique")

    if tool_only:
        # Tool backend configuration is independent of Type plugins and main
        # mode preferences. Do not parse or select a main execution strategy.
        return KiroByoConfig(providers=providers, mode_pack="", mode_type="", tool_only=True,
                             identity_catalogue=tuple(catalogue) if len(catalogue) != len(providers) else ())
    default_raw = raw.get("default_model", "") if byom_installed else ""
    default_model = default_raw.strip() if isinstance(default_raw, str) else ""
    router_raw = raw.get("mode") if isinstance(raw.get("mode"), dict) else {}
    try:
        fallback_pack = default_pack()
    except PolicyPackError as exc:
        raise ConfigError(f"mode router has no usable policy pack: {exc}") from exc
    mode_pack, requested_policy = configured_mode_selection(router_raw, fallback_pack)
    try:
        pack, policy = resolve_policy(mode_pack, requested_policy or (fallback_pack.default_policy if mode_pack == fallback_pack.id else ""))
    except PolicyPackError:
        # If the selected pack exists but policy is omitted, use that pack's own
        # default. Explicit invalid ids still fail closed instead of silently
        # changing the user's execution policy.
        from .policy_packs import get_policy_pack
        selected_pack = get_policy_pack(mode_pack)
        if selected_pack is None:
            # An uninstalled first-party plugin must not prevent Core ACP
            # startup; keep the persisted preference for future reinstallation.
            if mode_pack in {"tiga", "dyna"}:
                pack, policy = resolve_policy(fallback_pack.id, fallback_pack.default_policy)
                mode_pack, requested_policy = pack.id, ""
                selected_pack = pack
            else:
                raise ConfigError(f"mode.id {mode_pack!r} is not installed")
        if not selected_pack.enabled:
            raise ConfigError(f"mode.id {mode_pack!r} is not available yet")
        if requested_policy:
            raise ConfigError(f"mode.type {requested_policy!r} is not present in pack {mode_pack!r}")
        pack, policy = resolve_policy(mode_pack, selected_pack.default_policy)
    mode_pack = pack.id
    mode_type = policy.id
    preferences_raw = raw.get("preferences") if isinstance(raw.get("preferences"), dict) else {}
    from .cardinal.cardinal_context import normalize_context_limit
    try:
        context_limit = normalize_context_limit(preferences_raw.get("context_limit"))
    except ValueError as exc:
        raise ConfigError(str(exc)) from exc
    reasoning_language = normalize_reasoning_language(preferences_raw.get("reasoning_language", "auto"))
    from .cardinal.reasoning_language import normalize_supported_language
    try:
        response_language = normalize_supported_language(preferences_raw.get("response_language", "auto"))
    except ValueError:
        response_language = "auto"
    from .i18n import normalize_ui_language
    try:
        ui_language = normalize_ui_language(preferences_raw.get("ui_language", "auto"))
    except ValueError:
        ui_language = "auto"
    from .cardinal.form_decision import settings_from_preferences
    form_decision_mode, form_decision_model = settings_from_preferences(preferences_raw)
    config = KiroByoConfig(
        form_decision_mode=form_decision_mode, form_decision_model=form_decision_model,
        providers=providers,
        default_model=default_model,
        mode_pack=mode_pack,
        mode_type=mode_type,
        reasoning_language=reasoning_language,
        response_language=response_language,
        ui_language=ui_language,
        verified_tool_routing=(preferences_raw.get("verified_tool_routing") is True),
        exploration_enabled=(preferences_raw.get("exploration_enabled") is True),
        context_limit=context_limit,
        tool_only=tool_only,
        identity_catalogue=tuple(catalogue) if len(catalogue) != len(providers) else (),
    )
    # An unavailable saved default is still a valid catalogue reference.
    # Runtime selection falls back to an available model without rewriting it.
    if default_model and config._resolve_model(default_model, require_available=False) is None:
        reserved = resolve_identity(catalogue, config._public_model_id_map, default_model, raw_allowed=lambda m: not agent_chat_exclusion(m))
        if reserved and reserved[0].id not in {p.id for p in providers}:
            from dataclasses import replace
            return replace(config, default_model="")
        if any(default_model in {m.key, m.model_id, m.name} for m in excluded_models):
            from dataclasses import replace
            return replace(config, default_model="")
        raise ConfigError(f"default_model {default_model!r} is not present in providers[].models")
    return config


def load_config(credential_store: CredentialStore | None = None) -> KiroByoConfig:
    """Load runtime configuration and resolve provider credentials."""

    return _load_config_from_path(
        config_path(),
        credential_store,
        resolve_credentials=True,
    )


def load_catalog_config(path: Path | None = None) -> KiroByoConfig:
    """Load provider/model metadata without reading any live credential.

    The KiroCrew dashboard model picker runs inside the long-lived gateway. Model
    discovery must not depend on that process having access to Windows Credential
    Manager/Keychain/Secret Service; it only needs the persisted model catalog.
    An explicit *path* lets the host pass its authoritative app data directory and
    avoids ambient ``KIRO_BYO_HOME`` or import-provenance differences entirely.
    """

    target = Path(path) if path is not None else config_path()
    return _load_config_from_path(
        target,
        None,
        resolve_credentials=False,
    )
