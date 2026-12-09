"""Shared, passive wire-encoding eligibility facts for BYO runtime and UI.

Model declarations are NOT endpoint conformance, OAuth entitlement or paid
probe evidence. The same result is used by Type routing preflight and the
model drawer, avoiding a second vendor-specific policy inside the frontend.
This module makes no network calls and never rewrites persisted configuration.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .capabilities import responses_capabilities, anthropic_thinking_capabilities

_QWEN_RESPONSES_NONE = frozenset({
    "qwen4-max", "qwen3.8-flash", "qwen3.8-max", "qwen3.8-max-0902",
    "qwen3.8-27b", "qwen3.8-2.4t-a95b",
})


@dataclass(frozen=True)
class WireOffContract:
    state: str  # encodable | unmapped | unknown | not_applicable
    parameter: str = ""
    reason: str = ""

    def public(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "parameter": self.parameter,
            "reason": self.reason,
            "source": "installed_adapter_contract",
            "deployment_verified": False,
        }


def responses_off_effort(transport: str, wire_model_id: str, declared_disable: str) -> str:
    """Values that the installed Responses encoder can actually serialize.

    This is intentionally narrower than the model's advertised ability to
    disable thinking. An unknown model or third-party relay gets no guessed
    vendor-specific value.
    """
    if str(declared_disable or "").strip().lower() == "none":
        return "none"
    if (transport == "qwen-responses" and
            str(wire_model_id or "").strip().lower() in _QWEN_RESPONSES_NONE):
        return "none"
    return responses_capabilities(transport).reasoning_off_value


def native_chat_off_value(transport: str, model: Any) -> str:
    """Same Off literal used by the installed encoder and route preflight.

    A model's declared literal is not live endpoint proof. Cohere has a
    documented default; Mistral requires an explicit model-specific value.
    """
    if (model is None or getattr(model, "reasoning_supported", None) is not True
            or getattr(model, "reasoning_can_disable", None) is not True):
        return ""
    value = str(getattr(model, "reasoning_disable_value", "") or "").strip()
    if transport == "mistral-chat-v1":
        return value
    if transport == "cohere-v2":
        return value or "disabled"
    return ""



def gemini_on_level(model: Any, effort: str = "") -> str:
    """Choose only a declared native level, never an Off sentinel as On."""
    if model is None:
        return ""
    allowed = {"minimal", "low", "medium", "high", "xhigh"}
    off = str(getattr(model, "reasoning_disable_value", "") or "").lower()
    declared = tuple(str(v).lower() for v in getattr(model, "effort_supported_levels", ()))
    if effort:
        # An explicit level (including minimal for fixed-on models) remains
        # authoritative, but cannot contradict a real On switch.
        return effort.lower() if effort.lower() in declared and effort.lower() in allowed and effort.lower() != off else ""
    for raw in (getattr(model, "reasoning_enable_value", ""), getattr(model, "effort_default_level", ""), *declared):
        value = str(raw or "").lower()
        if value in allowed and value != off:
            return value
    return ""


def bedrock_adaptive_policy(wire_id: str):
    """Documented Converse Claude deployments only; reuse Messages policy."""
    import re
    match = re.fullmatch(r"(?:(?:global|us|eu|apac)\.)?anthropic\.(claude-(?:opus|sonnet|haiku|fable|mythos)-[0-9]+(?:-[0-9]+)?)(?:-v1(?::0)?)?", wire_id or "")
    if not match:
        return None
    name = match.group(1)
    if name not in {"claude-opus-4-6", "claude-sonnet-4-6", "claude-opus-4-7", "claude-opus-4-8",
                    "claude-opus-5", "claude-sonnet-5", "claude-fable-5", "claude-mythos-5",
                    "claude-fable-5-1", "claude-mythos-5-1", "claude-fable-5-2", "claude-mythos-5-2",
                    "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"}:
        return None
    return anthropic_thinking_capabilities(name)

def reasoning_off_contract(transport: str, model: Any) -> WireOffContract:
    """Can this *installed encoder* express a requested thinking-off state?

    `encodable` does not mean the current endpoint, subscription, tenant or
    API key has accepted this request. It is safe only as a preflight syntax
    check. Unknown model capability is not treated as a negative assertion.
    """
    if model is None or getattr(model, "reasoning_supported", None) is None:
        return WireOffContract("unknown", reason="model_reasoning_unknown")
    if model.reasoning_supported is False:
        return WireOffContract("not_applicable", reason="model_reasoning_unsupported")
    if getattr(model, "reasoning_can_disable", None) is not True:
        return WireOffContract("not_applicable", reason="model_has_no_declared_off_switch")
    tid = str(transport or "").strip().lower()
    disable = str(getattr(model, "reasoning_disable_value", "") or "").strip()
    wire_id = str(getattr(model, "wire_model_id", "") or getattr(model, "model_id", "") or "")
    if tid in {"openai-compatible", "openai-chat-completions"}:
        if disable.lower() == "none":
            return WireOffContract("encodable", "reasoning_effort=none", "model_declared_effort_none")
        return WireOffContract("unmapped", reason="generic_chat_no_verified_off_mapping")
    if tid in {"mistral-chat-v1", "cohere-v2"}:
        value = native_chat_off_value(tid, model)
        field = "reasoning_effort" if tid == "mistral-chat-v1" else "thinking.type"
        return (WireOffContract("encodable", f"{field}={value}", "native_chat_off_mapping")
                if value else WireOffContract("unmapped", reason="native_chat_off_value_unknown"))
    if tid == "qwen-chat-v1":
        return WireOffContract("encodable", "enable_thinking=false", "native_chat_toggle")
    if tid.endswith("-responses"):
        caps = responses_capabilities(tid)
        if caps.reasoning_wire == "thinking-toggle":
            return WireOffContract("encodable", "thinking.type", "native_responses_toggle")
        off = responses_off_effort(tid, wire_id, disable)
        return (WireOffContract("encodable", f"reasoning.effort={off}", "responses_effort_mapping")
                if off else WireOffContract("unmapped", reason="responses_no_off_effort_mapping"))
    if tid == "anthropic-messages":
        # Native Claude policy is model-generation aware; relay IDs must not
        # inherit a Claude generation's disable semantics.
        policy = anthropic_thinking_capabilities(wire_id)
        if policy is not None:
            return (WireOffContract("encodable", "thinking.type", "native_messages_policy")
                    if policy.off_value is not None else
                    WireOffContract("unmapped", reason="claude_off_not_permitted"))
        return (WireOffContract("encodable", "thinking.type", "declared_messages_toggle")
                if disable else WireOffContract("unmapped", reason="messages_toggle_unknown"))
    if tid == "minimax-messages":
        if disable == "__omit__":
            return WireOffContract("encodable", "omit_thinking", "minimax_native_omit")
        return (WireOffContract("encodable", "thinking.type", "declared_messages_toggle")
                if disable else WireOffContract("unmapped", reason="messages_toggle_unknown"))
    if tid == "bedrock-converse":
        policy = bedrock_adaptive_policy(wire_id)
        if policy and policy.off_value:
            return WireOffContract("encodable", "additionalModelRequestFields.thinking.type", "native_messages_policy")
        return WireOffContract("unmapped", reason="converse_off_mapping_unknown")
    if tid == "gemini-generate-content":
        if disable == "0":
            return WireOffContract("encodable", "generationConfig.thinkingConfig.thinkingBudget=0", "declared_budget_zero")
        return WireOffContract("unmapped", reason="gemini_off_level_unknown")
    if tid == "gemini-interactions":
        return (WireOffContract("encodable", "generation_config.thinking_level", "native_level_value")
                if disable.lower() in {"off", "none", "disabled"} else WireOffContract("unmapped", reason="gemini_off_level_unknown"))
    if tid in {"zhipu-chat-v4", "xiaomi-mimo-chat", "moonshot-chat-v1"}:
        return (WireOffContract("encodable", "thinking.type", "native_chat_toggle")
                if disable else WireOffContract("unmapped", reason="native_chat_off_value_unknown"))
    return WireOffContract("unmapped", reason="transport_no_off_contract")


def negotiate_soft_thinking(
    transport: str, model: Any, requested: str, *, effort: str = "", hard_lock: bool = False, preference: str | None = None
) -> tuple[str, str]:
    """Apply a Type's soft AUTO hint only when its wire encoding is safe.

    Never relax a user's model-scoped hard On/Off lock. A compatibility relay
    that lacks a native enable switch cannot guarantee ON for a model known to
    default OFF; the soft hint may instead use the provider default. A genuine
    configured effort level is already a serialized On request for the generic
    Chat encoder, so it does not need the binary toggle fallback.
    """
    if hard_lock or (preference if preference is not None else getattr(model, "thinking_preference", "auto")) != "auto":
        return requested, ""
    tid = str(transport or "").strip().lower()
    if (requested == "off" and getattr(model, "reasoning_can_disable", None) is True
            and reasoning_off_contract(tid, model).state == "unmapped"):
        return "", "soft_thinking_off_unmapped_used_provider_default"
    if (requested == "on" and tid in {"openai-compatible", "openai-chat-completions"}
            and getattr(model, "reasoning_can_disable", None) is True
            and getattr(model, "reasoning_default_enabled", None) is not True
            and not effort):
        return "", "soft_thinking_on_unmapped_used_provider_default"
    return requested, ""
