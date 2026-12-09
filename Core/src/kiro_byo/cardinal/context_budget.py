"""A bounded wire projection of an immutable session transcript.

The estimate reserves output space and charges a per-image allowance. Native
tokenizers and server-side accounting remain authoritative for each provider.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..host.crew_context_probe import crew_profile_reference
from ..providers.base import ProviderError
from ..runtime.mcp_result_media import media_token_allowance


class ContextBudgetExceeded(ProviderError):
    category = "context_limit"


SUMMARY_PREFIX = "Compacted conversation summary:\n"
_MIN_TOOL_EXCERPT_CHARS = 256


@dataclass(frozen=True)
class ContextProjection:
    messages: list[dict[str, Any]]
    input_budget: int
    before: int
    after: int
    omitted: int
    clipped_tools: int
    before_breakdown: dict[str, int] | None = None
    after_breakdown: dict[str, int] | None = None


def _token_estimate(value: Any) -> int:
    if isinstance(value, str):
        if value.isascii():
            return (len(value) + 2) // 3
        # Preserve the exact estimate without allocating a full UTF-8 copy.
        # Python str slicing uses code-point boundaries, including surrogates.
        chunk_chars = 16 * 1024
        byte_count = sum(len(value[start:start + chunk_chars].encode("utf-8", errors="replace"))
                         for start in range(0, len(value), chunk_chars))
        return (byte_count + 1) // 2
    if isinstance(value, dict):
        return 4 + sum(_token_estimate(k) + (1024 if k == "image_url" else
                       sum(media_token_allowance(mime) for mime, _ in v) if k == "_kiro_inline_mcp_images" and isinstance(v, tuple)
                       else _token_estimate(v)) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return 2 + sum(_token_estimate(item) for item in value)
    return 2


def _clip_tool(row: dict[str, Any], limit: int) -> dict[str, Any]:
    content = row.get("content")
    if row.get("role") != "tool" or not isinstance(content, str) or len(content) <= limit:
        return row
    kept = limit // 2
    return {**row, "content": content[:kept] + "\n[Older tool output shortened for context]\n" + content[-kept:]}


def _without_continuation(row: dict[str, Any]) -> dict[str, Any]:
    context = row.get("_kiro_provider_context")
    data = context.get("data") if isinstance(context, dict) else None
    if not isinstance(data, dict) or not {"response_id", "interaction_id"}.intersection(data):
        return row
    # Signed thinking and function blocks still belong to their assistant row.
    local = {key: value for key, value in data.items() if key not in {"response_id", "interaction_id"}}
    return {**row, "_kiro_provider_context": {**context, "data": local}}


def context_input_budget(context_window: int, max_output_tokens: int | None) -> int:
    """Same output reservation for preflight routing and wire projection."""
    reserve = max_output_tokens or min(2048, max(1, context_window // 8))
    return max(0, context_window - reserve)


def project_context(
    messages: list[dict[str, Any]], tools: list[dict[str, Any]], *,
    context_window: int, max_output_tokens: int | None, active_from: int,
    retain_crew_session_context: bool = False,
) -> ContextProjection:
    """Keep instructions and the whole active Turn, then retain recent groups.

    Historical groups start at user messages. Tool calls and their results stay
    together. Once history is altered, replay as a stateless transcript so a
    provider continuation pointer cannot restore the discarded context.
    """
    budget = context_input_budget(context_window, max_output_tokens)
    tool_cost = _token_estimate(tools)
    overhead = 16 + tool_cost
    costs = [8 + _token_estimate(row) for row in messages]
    before = overhead + sum(costs)

    def empty_breakdown() -> dict[str, int]:
        return {"framing": 16, "tool_schemas": tool_cost, "system_messages": 0,
                "historical_messages": 0, "active_messages": 0,
                "historical_tool_results": 0, "active_tool_results": 0}

    def account(parts: dict[str, int], index: int, row: dict[str, Any], cost: int) -> None:
        role = row.get("role")
        if role == "system":
            key = "system_messages"
        elif role == "tool":
            key = "active_tool_results" if index >= active_from else "historical_tool_results"
        else:
            key = "active_messages" if index >= active_from else "historical_messages"
        parts[key] += cost

    before_breakdown = empty_breakdown()
    for index, (row, cost) in enumerate(zip(messages, costs)):
        account(before_breakdown, index, row, cost)
    if before <= budget:
        return ContextProjection(messages, budget, before, before, 0, 0,
                                 before_breakdown, before_breakdown.copy())

    pinned = {index for index, row in enumerate(messages)
              if index >= active_from or row.get("role") == "system"}
    stateless = [_without_continuation(row) for row in messages]
    def row_cost(index: int, row: dict[str, Any]) -> int:
        # The transcript is immutable during projection. Only transformed
        # rows need a new estimate; no cache survives this invocation.
        return costs[index] if row is messages[index] else 8 + _token_estimate(row)

    after = overhead + sum(row_cost(index, stateless[index]) for index in pinned)
    if after > budget:
        raise ContextBudgetExceeded("Current instructions, input and tools exceed this model's context budget.")
    profile_fallback: tuple[int, dict[str, Any], int] | None = None
    if retain_crew_session_context:
        # Crew's initial user-role ACP message may include [SESSION CONTEXT]
        # (user profile, scoped memories and skills). Dropping that entire
        # historical message when context is tight can make the agent lose its
        # identity even though the current turn fits. Prefer the MOST RECENT
        # authentic-looking session envelope, without changing its role,
        # altering Crew scoping, or letting a giant envelope starve a turn.
        # Marker shape is only a retention hint, never an identity proof.
        for index in range(active_from - 1, -1, -1):
            row = stateless[index]
            if row.get("role") != "user" or not isinstance(row.get("content"), str):
                continue
            content = row["content"]
            if ("[SESSION CONTEXT" not in content[:32000]
                    or "[END OF SESSION CONTEXT]" not in content):
                continue
            cost = row_cost(index, row)
            if cost <= min(int(budget * 0.35), 16000) and after + cost <= budget:
                pinned.add(index)
                after += cost
            else:
                profile = crew_profile_reference(content)
                if profile:
                    reference = {"role": "user", "content": (
                        "[Earlier Crew profile and memory reference]\n" + profile
                    )}
                    cost = 8 + _token_estimate(reference)
                    if cost <= min(budget // 5, budget - after):
                        profile_fallback = index, reference, cost
                        after += cost
            break

    # Preserve the latest compacted task state before allocating space to
    # ordinary recent history, but never starve the active turn or host context.
    for index in range(min(active_from, len(messages)) - 1, -1, -1):
        row = stateless[index]
        content = row.get("content")
        if row.get("role") == "user" and isinstance(content, str) and content.startswith(SUMMARY_PREFIX):
            cost = row_cost(index, row)
            if index not in pinned and cost <= budget // 3 and after + cost <= budget:
                pinned.add(index)
                after += cost
            break

    starts = [0]
    starts.extend(index for index in range(1, active_from) if messages[index].get("role") == "user")
    kept = pinned.copy()
    clipped = 0
    for start, end in reversed(list(zip(starts, [*starts[1:], active_from]))):
        indexes = [index for index in range(start, end) if index not in pinned]
        rows = [stateless[index] for index in indexes]
        cost = sum(row_cost(index, row) for index, row in zip(indexes, rows))
        # Retain the full recent group whenever it fits. Only shorten older
        # tool output when the group would otherwise have to be omitted.
        if after + cost > budget:
            # Find the largest uniform excerpt cap that fits the remaining
            # budget. A fixed 4K-character cap wastes long windows and can
            # drop an entire tool group unnecessarily on small windows.
            largest = max((len(row["content"]) for row in rows
                           if row.get("role") == "tool" and isinstance(row.get("content"), str)), default=0)
            if largest <= _MIN_TOOL_EXCERPT_CHARS:
                break
            # The estimator charges at least one token per three retained
            # characters. Even the largest clipped row alone cannot fit
            # above this cap (rounding down to an even number of chars).
            # Avoid building enormous impossible candidates on tight windows.
            low, high = _MIN_TOOL_EXCERPT_CHARS, min(largest - 1, 3 * (budget - after) + 1)
            best = None
            while low <= high:
                cap = (low + high) // 2
                candidate = [_clip_tool(row, cap) for row in rows]
                candidate_cost = sum(row_cost(index, row) for index, row in zip(indexes, candidate))
                if after + candidate_cost <= budget:
                    best = candidate, candidate_cost
                    low = cap + 1
                else:
                    high = cap - 1
            if best is None:
                break
            rows, cost = best
        for index, row in zip(indexes, rows):
            clipped += int(row is not stateless[index])
            stateless[index] = row
        kept.update(indexes)
        after += cost
    projected = [stateless[index] for index in sorted(kept)]
    after_breakdown = empty_breakdown()
    for index in kept:
        account(after_breakdown, index, stateless[index], row_cost(index, stateless[index]))
    if profile_fallback is not None:
        index, reference, cost = profile_fallback
        if index in kept:
            after -= cost
        else:
            projected.insert(sum(i < index for i in kept), reference)
            account(after_breakdown, index, reference, cost)
    return ContextProjection(projected, budget, before, after, len(messages) - len(kept), clipped,
                             before_breakdown, after_breakdown)
