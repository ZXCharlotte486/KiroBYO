"""Provider-scoped supplemental model metadata, never runtime capability proof.

This deliberately remains separate from the nine routed capability fields. Values
are user claims until verified by a provider and an executable Adapter.
An explicitly saved specialist protocol may select an implemented wire adapter,
but does not prove server entitlement, voice validity or successful execution.
"""
from __future__ import annotations
import re
from datetime import date
from typing import Any
from ..config import ConfigError
from .model_manual_overrides import _model_binding
from ..specialist_contracts import IMPLEMENTED_TASK_PROTOCOLS, MEDIA_PROTOCOLS

PROFILE_FIELDS = {
    "parallel_tool_calls": "bool", "structured_outputs": "bool",
    "json_mode": "bool", "computer_use": "bool",
    "temperature_adjustable": "bool", "top_p_adjustable": "bool",
    "seed_supported": "bool", "logprobs_supported": "bool",
    "streaming": "bool", "batch_api": "bool", "prompt_cache": "bool",
    "open_weights": "bool",
    "reasoning_budget_max": "int", "requests_per_minute": "int",
    "tokens_per_minute": "int",
    "input_price_per_million": "decimal", "output_price_per_million": "decimal",
    "price_currency": "currency",
    "api_mode": "api", "speech_protocol": "speech", "transcription_protocol": "asr", "video_protocol": "video", "media_protocol": "media", "version_status": "status",
    "release_date": "date", "deprecation_date": "date",
    "replacement_model": "name", "license": "name",
    "benchmark_note": "note",
}
_ALLOWED = {
    "api": {"chat", "responses", "messages", "embedding", "rerank", "image", "audio", "video", "other"},
    "status": {"active", "preview", "legacy", "deprecated", "retired", "unknown"},
    "speech": IMPLEMENTED_TASK_PROTOCOLS["speech_synthesis"],
    "asr": IMPLEMENTED_TASK_PROTOCOLS["transcription"],
    "video": IMPLEMENTED_TASK_PROTOCOLS["video_generation"],
    "media": MEDIA_PROTOCOLS,
}
_DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,8})?\Z")

def validate_profile_value(field: str, value: Any) -> Any:
    kind = PROFILE_FIELDS.get(field)
    if kind is None:
        raise ValueError("unrecognized supplemental model profile field")
    if kind == "bool" and type(value) is bool:
        return value
    if kind == "int" and type(value) is int and 0 < value <= 2**32 - 1:
        return value
    if kind == "decimal" and isinstance(value, str) and _DECIMAL.fullmatch(value):
        return value
    if kind == "currency" and isinstance(value, str) and re.fullmatch(r"[A-Z]{3}", value):
        return value
    if kind in _ALLOWED and isinstance(value, str) and value in _ALLOWED[kind]:
        return value
    if kind == "date" and isinstance(value, str) and len(value) == 10:
        try:
            if date.fromisoformat(value).isoformat() == value:
                return value
        except ValueError:
            pass
    if kind in ("name", "note") and isinstance(value, str) and value.strip() == value and 1 <= len(value) <= (1000 if kind == "note" else 160) and not any(ord(c) < 32 for c in value):
        return value
    raise ValueError("invalid supplemental model profile value")

def validate_profile_changes(changes: Any) -> list[dict[str, Any]]:
    if not isinstance(changes, list) or len(changes) > len(PROFILE_FIELDS):
        raise ConfigError("invalid supplemental profile changes")
    result = []
    names = set()
    for change in changes:
        if not isinstance(change, dict) or set(change) - {"field", "mode", "value"}:
            raise ConfigError("invalid supplemental profile change")
        field, mode = change.get("field"), change.get("mode")
        if field not in PROFILE_FIELDS or field in names or mode not in {"manual", "auto"}:
            raise ConfigError("invalid or duplicate supplemental profile field")
        names.add(field)
        if mode == "auto":
            if "value" in change:
                raise ConfigError("auto mode cannot supply a supplemental profile value")
            result.append({"field": field, "mode": "auto"})
        else:
            try:
                value = validate_profile_value(field, change.get("value"))
            except ValueError as exc:
                raise ConfigError(str(exc)) from exc
            result.append({"field": field, "mode": "manual", "value": value})
    return result

def public_profile(provider: dict[str, Any], model: dict[str, Any], transport: str,
                   credential_record: str | None) -> dict[str, Any]:
    saved = model.get("profile_notes")
    if not isinstance(saved, dict) or saved.get("schema_version") != 1 or not isinstance(saved.get("fields"), dict):
        return {"fields": {}, "field_status": {}, "source": "user-declared-unverified"}
    binding = _model_binding(provider, model, transport, credential_record)
    fields, statuses = {}, {}
    for field, row in saved["fields"].items():
        if field not in PROFILE_FIELDS or not isinstance(row, dict):
            continue
        try:
            value = validate_profile_value(field, row.get("value"))
        except ValueError:
            continue
        fields[field] = value
        statuses[field] = "active" if binding and row.get("binding") == binding else "stale"
    return {"fields": fields, "field_status": statuses, "source": "user-declared-unverified"}

def write_profile_changes(provider: dict[str, Any], model_id: str, changes: list[dict[str, Any]],
                          *, public: dict[str, Any], credential_record: str | None) -> None:
    validated = validate_profile_changes(changes)
    if not validated:
        return
    raw_model = next((m for m in provider.get("models", []) if isinstance(m, dict) and m.get("id") == model_id), None)
    public_model = next((m for m in public.get("models", []) if m.get("id") == model_id), None)
    if raw_model is None or public_model is None:
        raise ConfigError("model not available for supplemental profile edit")
    binding = _model_binding(provider, {"id": model_id, "invocation_target": public_model.get("invocation_target")},
                             public_model.get("transport", ""), credential_record)
    if not binding:
        raise ConfigError("deployment credentials unavailable")
    existing = raw_model.get("profile_notes")
    records = dict(existing.get("fields", {})) if isinstance(existing, dict) and existing.get("schema_version") == 1 and isinstance(existing.get("fields"), dict) else {}
    for change in validated:
        if change["mode"] == "auto":
            records.pop(change["field"], None)
        else:
            records[change["field"]] = {"value": change["value"], "binding": binding}
    if records:
        raw_model["profile_notes"] = {"schema_version": 1, "fields": records}
    else:
        raw_model.pop("profile_notes", None)
