"""Turn-scoped transcript recovery and steering receipts. No new persistence or ACP control plane."""
from __future__ import annotations

from typing import Any

from .session_events import append_lifecycle, append_message, truncate_messages
from ..runtime.tool_transcript_repair import MISSING_TOOL_RESULT, missing_tail_tool_results
from ..runtime.turn_loop_types import DurableCheckpointError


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

    def _consume_queued_steers_for_turn(
        self, session: Any, partial_assistant: str = "", *, close_if_empty: bool = False
    ) -> bool:
        """Inject a batch at a model boundary with an atomic admission fence.

        Incoming steering races against provider completion. If no correction
        is pending at the final candidate, close admission while holding the
        same state lock as _queue_steer; Crew can then queue late messages for
        the next turn instead of receiving a false queued=True receipt.
        """
        with session.state_lock:
            if session.cancel_event.is_set():
                return False
            if not session.steer_queue:
                if close_if_empty:
                    session.steer_accepting = False
                return False
            # Queue and id list are updated under the same state lock. A steer
            # can only be acknowledged after both entries have been created.
            # Legacy/in-process steering callers may have placed plain strings
            # in steer_queue without ACP message ids. Normal ACP requests always
            # provide matching IDs; fill missing IDs for compatibility only.
            while len(session.steer_pending_ids) < len(session.steer_queue):
                session.steer_pending_ids.append(f"legacy-{len(session.steer_pending_ids)}")
            if len(session.steer_pending_ids) != len(session.steer_queue):
                raise RuntimeError("steering receipt ledger out of sync")
            steers = [
                (message_id, text, session.steer_receipts.get(message_id, (text, "queued"))[0])
                for message_id, text in zip(session.steer_pending_ids, session.steer_queue)
            ]
            if partial_assistant:
                append_message(session, {"role": "assistant", "content": partial_assistant})
            for message_id, steer_text, wire_text in steers:
                append_message(session, {"role": "user", "content": steer_text})
                append_lifecycle(session, "turn/steer", {
                    "chars": len(steer_text), "message_id": message_id,
                })
                session.steer_receipts[message_id] = (wire_text, "injected")
                # Mid-turn consumption is only PROVISIONALLY injected: a clean
                # turn end confirms it, a cancelled turn rolls it back to
                # "cleared" (official steer-loss-recovery semantics).
                session.turn_injected_steer_ids.append(message_id)
            session.steer_queue.clear()
            session.steer_pending_ids.clear()
            session.steer_event.clear()
            session.steer_restart_pending = False
            # A consumed receipt cannot outpace its persisted transcript. If disk
            # writes fail, do not acknowledge consumption or send a new provider
            # round with an uncommitted steer. Crew still owns its queued input.
            if self._persist_session(session) is False:
                raise DurableCheckpointError("steer_injection")
            for message_id, steer_text, wire_text in steers:
                self._apply_reasoning_language_policy(
                    session,
                    str(getattr(session, "reasoning_language_preference", "auto") or "auto"),
                    steer_text,
                )
                self._emit_steer_consumed(session, wire_text, message_id)
        return True

    def _rollback_turn_injected_steers(self, session: Any) -> None:
        """Roll back this turn's provisionally-injected steers on cancellation.

        Official KiroCrew/kiro-cli report a steer consumed only when its turn
        ends cleanly; a cancelled turn hands the steer back to the caller. BYO
        consumes at a mid-turn model boundary, so on a cancelled turn each steer
        marked "injected" this turn is rolled back to "cleared" and a
        steering_cleared info event is emitted, matching that contract instead
        of leaving a false "injected" receipt behind.
        """
        with session.state_lock:
            ids = list(session.turn_injected_steer_ids)
            session.turn_injected_steer_ids.clear()
            rolled: list[str] = []
            for message_id in ids:
                prior = session.steer_receipts.get(message_id)
                if prior is not None and prior[1] == "injected":
                    session.steer_receipts[message_id] = (prior[0], "cleared")
                    rolled.append(message_id)
        for message_id in rolled:
            self._emit_steer_info(session, "steering_cleared", message_id=message_id)

    def _confirm_turn_injected_steers(self, session: Any) -> None:
        """Confirm this turn's injected steers after a clean turn end."""
        with session.state_lock:
            session.turn_injected_steer_ids.clear()
