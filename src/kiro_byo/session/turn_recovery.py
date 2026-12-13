"""Turn-scoped transcript recovery and steering receipts. No new persistence or ACP control plane."""
from __future__ import annotations

from typing import Any

from .session_events import append_lifecycle, append_message, truncate_messages
from ..session.tool_transcript_repair import MISSING_TOOL_RESULT, missing_tail_tool_results
from .steering import consume_queued_steers, rollback_injected_steers, confirm_injected_steers
from ..errors import DurableCheckpointError


class TurnRecoveryMixin:
    @staticmethod
    def _rollback_current_turn(session: Any, history_start: int, *, reason: str = "turn_failure") -> None:
        with session.state_lock:
            truncate_messages(session, history_start, reason="turn_rollback")
            append_lifecycle(
                session, "turn/rollback",
                {"history_start": int(history_start), "reason": str(reason or "turn_failure")},
            )

    def _recover_current_turn(
        self, session: Any, history_start: int, *, reason: str, preserve_side_effects: bool,
        partial_text: str = "",
    ) -> bool:
        """Recover a failed/cancelled turn; return whether its snapshot committed.

        Read-only/pristine turns can be transactionally truncated. Once a tool
        with possible external side effects has been admitted, the transcript is
        retained so a later turn can see what was already attempted instead of
        blindly replaying it. A hidden system boundary warns the next model not
        to repeat mutations automatically.
        """
        if not preserve_side_effects:
            self._rollback_current_turn(session, history_start, reason=reason)
            self._runtime_event(
                "turn.rollback", session,
                data={"history_start": int(history_start), "reason": reason, "preserved_side_effects": False},
            )
        else:
            with session.state_lock:
                append_lifecycle(
                    session, "turn/recovery_preserved",
                    {"history_start": int(history_start), "reason": str(reason or "turn_failure")},
                )
                # Persist any provider text the user already saw before the
                # interruption, so a cancel does not silently erase it from the
                # transcript. Only on the preserve path -- a rollback turn is
                # transactionally truncated and the partial text goes with it.
                for call_id in missing_tail_tool_results(session.messages):
                    append_message(
                        session,
                        {"role": "tool", "tool_call_id": call_id, "content": MISSING_TOOL_RESULT},
                    )
                if partial_text.strip():
                    append_message(
                        session,
                        {"role": "assistant", "content": partial_text},
                    )
                append_message(
                    session,
                    {
                        "role": "system",
                        "content": (
                            "Recovery boundary: the previous turn stopped after one or more tools with "
                            "possible external side effects were admitted. Treat completed tool results "
                            "above as authoritative and do not automatically repeat mutating actions. "
                            "If an attempted action has no result, verify its real-world state before retrying."
                        ),
                    },
                )
            self._runtime_event(
                "turn.recovery_preserved", session,
                data={"history_start": int(history_start), "reason": reason, "preserved_side_effects": True},
            )
        # A transcript/steer rollback only exists on restart if its Session
        # snapshot was committed. False is an explicit disk I/O failure; it
        # must not be projected as a safely recovered turn in the Run ledger.
        committed = self._persist_session(session) is not False
        # A durable transcript rollback also withdraws current-turn steer
        # receipts. Do not withdraw a previous turn or an unconfirmed rollback.
        if committed and not preserve_side_effects and getattr(session, "turn_injected_steer_ids", ()):
            self._rollback_turn_injected_steers(session)
        return committed

    def _consume_queued_steers_for_turn(self, session: Any, partial_assistant: str = "", *, close_if_empty: bool = False) -> bool:
        return consume_queued_steers(session, partial_assistant, close_if_empty=close_if_empty,
                                    persist=self._persist_session,
                                    apply_language=lambda *a: self._apply_reasoning_language_policy(*a),
                                    emit_consumed=lambda *a: self._emit_steer_consumed(*a))

    def _rollback_turn_injected_steers(self, session: Any) -> None:
        rollback_injected_steers(session, emit=self._emit_steer_info)

    def _confirm_turn_injected_steers(self, session: Any) -> None:
        confirm_injected_steers(session)
