"""One owner for ACP prompt admission, session locks and response settlement.

The session layer owns the transaction; the harness supplies the actual turn.
Keep the wire response buffered until both locks have been released. No new
queue, event loop, worker or persistence mechanism is introduced.
"""
from __future__ import annotations

import time
from contextlib import ExitStack
from typing import Any
from ..state_io import _file_transaction_lock


class PromptAdmissionMixin:

    def _handle_prompt_request(self, req_id: Any, params: dict[str, Any], *, received_at: float | None = None) -> None:
        t_prompt = time.perf_counter() if received_at is None else received_at
        session_id = str(params.get("sessionId") or "")
        session = self._get_session(session_id)
        if session is None:
            self.error(req_id, -32602, "unknown session")
            return
        if not session.turn_lock.acquire(blocking=False):
            # Crew owns prompt queuing. Recovery keeps the same busy status
            # after a turn-lock race as at the public recovery entry point.
            if str(params.get("_kiro_recovery_strategy") or "").strip():
                self.error(req_id, -32002, "session is busy; wait before resuming a durable run")
            else:
                self.error(req_id, -32000, "session busy; use the advertised _session/steer extension or let the client queue the message")
            return
        # One owner for both locks, including admission errors and unexpected
        # setup faults. No helper may release locks it did not acquire.
        try:
            with ExitStack() as guards:
                guards.callback(session.turn_lock.release)
                self._begin_prompt_response_buffer(req_id)
                with self._sessions_lock:
                    unavailable = session.retired or session.replacing or self.sessions.get(session_id) is not session
                if session.host_options_pending:
                    self.error(req_id, -32002, "Crew session options have not been confirmed")
                    return
                if unavailable:
                    self.error(req_id, -32002, "session is being replaced or has been closed")
                    return
                if self._is_kirocrew_background_session(session) and not session.model:
                    self.error(req_id, -32602, "Choose a BYO background model or form before running background tasks")
                    return
                try:
                    with self._durable_run_store().history_fence():
                        guards.enter_context(_file_transaction_lock(
                            self._session_path(session_id).with_suffix(".turn"), timeout=0.01,
                        ))
                    self._assert_session_current(session)
                except (TimeoutError, OSError, RuntimeError) as exc:
                    self.error(req_id, -32002, f"session cannot start a turn: {exc}")
                    return

                from ..session.work_link_control import admit_prompt_work_link
                if not admit_prompt_work_link(self, req_id, params, session):
                    return

                # Retirement may have happened during disk admission or work
                # binding. Do not clear a cancellation belonging to retirement.
                with session.state_lock:
                    if session.retired or self._host_disconnected.is_set():
                        self.result(req_id, {"stopReason": "cancelled"})
                        return
                    if session.cancel_requested_at < t_prompt:
                        session.cancel_event.clear()
                        session.cancel_source = ""
                        session.cancel_requested_at = 0.0
                    session.steer_event.clear()
                    session.steer_restart_pending = False
                    session.steer_queue.clear()
                    session.steer_pending_ids.clear()
                    session.steer_accepting = not session.cancel_event.is_set()
                    session.turn_started_at = t_prompt
                    session.active_turn = True
                try:
                    resume_run_id = str(params.get("_kiro_resume_run_id") or "")
                    recovery_strategy = str(params.get("_kiro_recovery_strategy") or "")
                    if session.cancel_event.is_set() or session.retired:
                        self.result(req_id, {"stopReason": "cancelled"})
                    else:
                        from ..diagnostics.utility_purpose import admitted_utility_purpose
                        session.active_utility_purpose = admitted_utility_purpose(session, params)
                        self._execute_prompt_request_locked(
                            req_id, params, session, session_id, t_prompt, resume_run_id, recovery_strategy,
                        )
                finally:
                    with session.state_lock:
                        session.active_turn = False
                        session.active_utility_purpose = ""
                        session.active_turn_id = ""
                        session.pending_mcp_images.clear()
                        session.cancel_event.clear()
                        session.steer_accepting = False
                        session.turn_started_at = 0.0
                        session.cancel_requested_at = 0.0
                        session.cancel_source = ""
                    # Both locks remain owned during steering settlement.
                    try:
                        self._clear_steers(session)
                    finally:
                        self._confirm_turn_injected_steers(session)
        except BaseException:
            # A dispatcher error must not be swallowed by an orphaned response
            # buffer. The outer ACP handler supplies its own terminal error.
            self._take_prompt_response_buffer(req_id)
            raise
        finally:
            # ExitStack releases disk then local ownership before any terminal
            # response is visible, including rejected or cancelled admission.
            terminal_payload = self._take_prompt_response_buffer(req_id)
            if terminal_payload is not None:
                self.send(terminal_payload)

