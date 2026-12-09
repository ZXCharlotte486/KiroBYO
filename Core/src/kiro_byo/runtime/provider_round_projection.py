"""Provider-round state and stream projection for the ACP turn engine.

No transport, routing or permission ownership lives here. It only builds the
provider-loop state and records state/visible stream metrics and events.
"""
from __future__ import annotations

import time
from typing import Any

from .turn_state import TurnPhase, TurnState
from .turn_loop_types import _ProviderLoopState
from ..cardinal.cardinal_reasoning import concrete_round_effort
from ..cardinal.reasoning_options import ReasoningOptionsMixin


class ProviderRoundProjectionMixin:
    def _advance_turn_phase(
        self,
        session: Any,
        state: TurnState,
        target: TurnPhase,
        *,
        reason: str,
    ) -> None:
        """Advance the live provider-neutral Turn Engine lifecycle."""
        if state.phase is target:
            return
        state.transition(target, reason=reason)
        transition = state.transitions[-1]
        self._runtime_event(
            "turn.phase",
            session,
            data={
                "from": transition.source.value,
                "to": transition.target.value,
                "reason": transition.reason,
                "round_index": state.round_index,
                "provider_rounds": state.provider_rounds,
                "tool_batches": state.tool_batches,
            },
        )

    def _build_provider_loop_state(
        self,
        session: Any,
        provider: Any,
        model: Any,
        *,
        mode_fallbacks: list[tuple[Any, Any]] | None,
        primary_effort: str,
        primary_thinking: str,
        relay: Any,
        reasoning_profile: Any,
        routing_signals: Any,
    ) -> _ProviderLoopState:
        """Create the single mutable state object for one provider/tool loop."""
        if reasoning_profile is not None:
            turn_thinking, turn_effort = self._cardinal().resolve_reasoning(
                model, session, reasoning_profile, routing_signals,
                role="lead", stage="planning",
            )
        else:
            # Compatibility for direct/internal callers that pre-resolved the
            # legacy coarse intent.
            turn_thinking = primary_thinking
            turn_effort = concrete_round_effort(model, session, turn_thinking, primary_effort)
        state = _ProviderLoopState(
            provider=provider,
            model=model,
            mode_fallbacks=list(mode_fallbacks or []),
            relay=relay,
            turn_effort=turn_effort,
            turn_thinking=turn_thinking,
            turn_run_id=str(getattr(session, "active_run_id", "") or ""),
            turn_trace_id=str(getattr(session, "active_turn_id", "") or ""),
            served_model_id=model.model_id,
            served_provider_id=provider.id,
            requested_effort_mode=("manual" if getattr(session, "effort_user_set", False)
                                   else "auto" if reasoning_profile is not None
                                   else "background" if getattr(session, "selection_source", "") == "background_type"
                                   else "default"),
            requested_effort_level=(str(getattr(session, "effort", "") or "")
                                    if getattr(session, "effort_user_set", False)
                                    else "" if reasoning_profile is not None
                                    else ReasoningOptionsMixin._background_type_effort_default(model)
                                    if getattr(session, "selection_source", "") == "background_type"
                                    else ReasoningOptionsMixin._effort_default(model)),
        )
        self._advance_turn_phase(session, state.turn_state, TurnPhase.ROUTE, reason="turn_ready")
        return state

    @staticmethod
    def _reasoning_summary(values: set[str]) -> str:
        if not values:
            return "default"
        if len(values) == 1:
            return next(iter(values))
        return "mixed"

    @staticmethod
    def _provider_prompt_result(state: _ProviderLoopState, stop_reason: str) -> dict[str, Any]:
        # Crew 0.9 reads these exact PromptResponse fields as per-turn
        # billing/token usage. Cache read/write are separate dimensions.
        receipt = getattr(state, "decision_usage", {})
        return {
            "stopReason": stop_reason,
            "inputTokens": int(state.input_tokens) + receipt.get("input_tokens", 0),
            "outputTokens": int(state.output_tokens) + receipt.get("output_tokens", 0),
            "cachedReadTokens": int(state.cached_tokens) + receipt.get("cached_tokens", 0),
            "cachedWriteTokens": int(state.cache_write_tokens) + receipt.get("cache_write_tokens", 0),
            "reasoningTokens": int(state.reasoning_tokens) + receipt.get("reasoning_tokens", 0),
        }

    @staticmethod
    def _mark_provider_visible(state: _ProviderLoopState) -> None:
        """Mark ACP acceptance of a *reply* chunk, never provider reasoning.

        Crew UI paint is outside this process; the actual rendered timestamp
        requires a timestamp/ack from the host, which ACP does not supply.
        """
        now = time.perf_counter()
        if state.first_visible_at is None:
            state.first_visible_at = now
        if state.previous_visible_at is not None:
            state.max_gap_ms = max(
                state.max_gap_ms, (now - state.previous_visible_at) * 1000.0
            )
        state.previous_visible_at = now
        state.last_visible_at = now

    def _emit_provider_text(
        self, session: Any, state: _ProviderLoopState, chunk: str
    ) -> None:
        if not chunk:
            return
        # Provider content is not automatically "thinking". A tool-calling
        # round may later prove to be an internal draft, while a no-tool round is
        # the final answer, so buffer it until the round outcome is known.
        if state.turn_state.phase is TurnPhase.INVOKE:
            self._advance_turn_phase(
                session, state.turn_state, TurnPhase.STREAM,
                reason="provider_text_stream",
            )
        state.stream_chunks += 1
        state.stream_chars += len(chunk)
        state.max_chunk_chars = max(state.max_chunk_chars, len(chunk))
        state.round_text_parts.append(chunk)
        self._runtime_event(
            "provider.stream.delta",
            session,
            data={"step": state.step, "chars": len(chunk)},
            content={"text": chunk},
        )

    def _emit_provider_reasoning(
        self,
        session_id: str,
        session: Any,
        state: _ProviderLoopState,
        chunk: str,
    ) -> None:
        if not chunk:
            return
        if state.turn_state.phase is TurnPhase.INVOKE:
            self._advance_turn_phase(
                session, state.turn_state, TurnPhase.STREAM,
                reason="provider_reasoning_stream",
            )
        state.round_reasoning_emitted = True
        self.emit_text(session_id, chunk, is_thinking=True)
        self._runtime_event(
            "provider.stream.reasoning_delta",
            session,
            data={"step": state.step, "chars": len(chunk)},
            content={"text": chunk},
        )
