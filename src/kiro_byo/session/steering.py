"""Protocol-neutral steering admission and receipt transaction.

Crew owns the durable queue. Callers provide wire callbacks; Session owns the
in-memory queue, event-log checkpoint, and receipt state. No provider call.
"""
from __future__ import annotations
from typing import Any, Callable
from .session_events import append_lifecycle, append_message
from ..errors import DurableCheckpointError

def queue_steer(
    session: Any, message: str, message_id: str, *, unwrap: Callable[[str], str],
    emit: Callable[..., Any], origin: str = "user"
) -> tuple[bool, str]:
    """Admit a single Crew-owned steering receipt without duplicate delivery.

    The true/false return remains Crew's queued acknowledgement; status is
    diagnostic only. A completed receipt is retained across turn boundaries
    so a retried messageId cannot be executed a second time.
    """
    # Keep the exact client payload for receipt correlation. Only the
    # provider-facing copy is normalized; Crew may match the original echo.
    wire_text = str(message or "")
    text = unwrap(wire_text)
    if not text:
        return False, "empty"
    with session.state_lock:
        prior = session.steer_receipts.get(message_id)
        if prior is not None:
            previous_text, status = prior
            if previous_text != wire_text:
                return False, "conflicting_message_id"
            return status in {"queued", "injected"}, f"duplicate_{status}"
        if (not session.active_turn or not session.steer_accepting or session.cancel_event.is_set()
                or getattr(session, "retired", False) or getattr(session, "replacing", False)):
            return False, "session_not_accepting"
        # Only a small number of pending corrections should be buffered
        # inside a running turn. The durable, unbounded queue belongs to Crew.
        if len(session.steer_queue) >= 64:
            return False, "steer_queue_full"
        if len(session.steer_receipts) >= 256:
            old_id = next((key for key, value in session.steer_receipts.items()
                           if value[1] != "queued"
                           and key not in session.turn_injected_steer_ids), "")
            if not old_id:
                return False, "steer_receipts_full"
            del session.steer_receipts[old_id]
        session.steer_queue.append(
            "[LIVE STEERING - New message from host application]\n" + text
            if origin == "automation" else text
        )
        session.steer_pending_ids.append(message_id)
        session.steer_receipts[message_id] = (wire_text, "queued")
        # Order the queued event before a worker can observe the interrupt
        # and report injected; both actions are serialized by state_lock.
        try:
            emit(session, "steering_queued", wire_text, message_id)
        finally:
            # A failed wire notification must not strand an admitted queue.
            session.steer_event.set()
    return True, "queued"


def clear_steers(session: Any, *, emit: Callable[..., Any], notify: bool = True) -> bool:
    """Clear only unconsumed steering, recording that it was NOT injected."""
    with session.state_lock:
        pending = tuple(session.steer_pending_ids)
        had_pending = bool(session.steer_queue) or session.steer_event.is_set()
        for message_id in pending:
            prior = session.steer_receipts.get(message_id)
            if prior is not None and prior[1] == "queued":
                session.steer_receipts[message_id] = (prior[0], "cleared")
        session.steer_pending_ids.clear()
        session.steer_queue.clear()
        session.steer_event.clear()
        session.steer_accepting = False
        session.steer_restart_pending = False
        if had_pending and notify:
            emit(session, "steering_cleared", message_ids=pending)
    return had_pending


def consume_queued_steers(
    session: Any, partial_assistant: str = "", *, close_if_empty: bool = False,
    persist: Callable[..., Any], apply_language: Callable[..., Any], emit_consumed: Callable[..., Any]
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
        if any(session.steer_receipts.get(mid, ("", "queued"))[1] == "cleared"
               for mid in session.steer_pending_ids):
            raise DurableCheckpointError("steer_injection")
        steers = [
            (message_id, text, session.steer_receipts.get(message_id, (text, "queued"))[0])
            for message_id, text in zip(session.steer_pending_ids, session.steer_queue)
        ]
        # Snapshot the local projection before the transaction. A failure
        # must not leave an unconsumed correction visible to a later turn or
        # a best-effort terminal projection. If disk committed despite an
        # exception, the existing storage revision fence rejects a stale write.
        prior_messages = list(session.messages)
        prior_events = list(session.events)
        try:
            if partial_assistant:
                append_message(session, {"role": "assistant", "content": partial_assistant})
            for message_id, steer_text, wire_text in steers:
                append_message(session, {"role": "user", "content": steer_text})
                append_lifecycle(session, "turn/steer", {
                    "chars": len(steer_text), "message_id": message_id,
                })
            # Commit before promoting receipts or draining the queue.
            if persist(session) is False:
                raise DurableCheckpointError("steer_injection")
        except BaseException as exc:
            session.messages[:] = prior_messages
            session.events[:] = prior_events
            session.steer_accepting = False
            for message_id, _, wire_text in steers:
                session.steer_receipts[message_id] = (wire_text, "cleared")
            # Retain pending IDs for the normal terminal clear notification.
            if isinstance(exc, Exception) and not isinstance(exc, DurableCheckpointError):
                raise DurableCheckpointError("steer_injection") from exc
            raise
        for message_id, _, wire_text in steers:
            session.steer_receipts[message_id] = (wire_text, "injected")
            session.turn_injected_steer_ids.append(message_id)
        session.steer_queue.clear()
        session.steer_pending_ids.clear()
        session.steer_event.clear()
        session.steer_restart_pending = False
        for message_id, steer_text, wire_text in steers:
            apply_language(
                session,
                str(getattr(session, "reasoning_language_preference", "auto") or "auto"),
                steer_text,
            )
            emit_consumed(session, wire_text, message_id)
    return True

def rollback_injected_steers(session: Any, *, emit: Callable[..., Any]) -> None:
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
        emit(session, "steering_cleared", message_id=message_id)

def confirm_injected_steers(session: Any) -> None:
    """Confirm this turn's injected steers after a clean turn end."""
    with session.state_lock:
        session.turn_injected_steer_ids.clear()


def retract_queued_steers(session: Any, *, acknowledge: Callable[[], None], emit: Callable[..., Any]) -> None:
    with session.state_lock:
        pending = tuple(session.steer_pending_ids)
        if pending:
            for message_id in pending:
                prior = session.steer_receipts.get(message_id)
                if prior is not None and prior[1] == "queued":
                    session.steer_receipts[message_id] = (prior[0], "cleared")
            session.steer_pending_ids.clear()
            session.steer_queue.clear()
            # A provider round may already have seen the interrupt. Its
            # empty-queue interruption must resume, not end the task.
            session.steer_restart_pending = session.steer_event.is_set()
            session.steer_event.clear()
        acknowledge()
        if pending:
            emit(session, "AgentExecutionUserMessageCleared", message_ids=pending)

