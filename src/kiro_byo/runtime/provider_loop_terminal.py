"""Finalize provider, cancellation and internal outcomes after recovery policy."""
from __future__ import annotations

import time
from typing import Any

from ..diagnostics.runtime_trace import provider_error_detail
from ..host.crew_session_options import options_for
from ..errors import DurableCheckpointError
from .turn_state import TurnPhase
from .turn_loop_types import _LoopDirective
from ..session.session_events import append_lifecycle
from ..session.session_affinity import settle_turn_affinity
from ..diagnostics.telemetry import now_timestamp
from .turn_telemetry_builder import (build_turn_telemetry, background_accounting_allowed,
                                     build_background_accounting_telemetry)


class ProviderLoopTerminalMixin:
    def _finish_interrupted_provider_round(
        self, req_id: Any, session: Any, state: Any,
        interruption: Any, *, history_start: int,
        t_prompt: float, routing_decision: Any,
    ) -> _LoopDirective:
        """Resolve cancellation/steer before any network recovery is allowed."""
        try:
            return self._finish_interrupted_provider_round_impl(
                req_id, session, state, interruption, history_start=history_start,
                t_prompt=t_prompt, routing_decision=routing_decision,
            )
        except DurableCheckpointError:
            if not getattr(state.turn_state, "complete", False):
                self._advance_turn_phase(session, state.turn_state, TurnPhase.COMPLETE,
                                         reason="session_checkpoint_failed")
            self._finish_failed_recovery_checkpoint(req_id, session, state, t_prompt=t_prompt,
                                                    routing_decision=routing_decision)
            return _LoopDirective.RETURN
        except Exception as exc:
            # A host cancel/close can race the finalize and tear down a
            # provider socket or session resource mid-teardown. That secondary
            # failure must not promote a clean control cancellation into an
            # "internal" AttributeError in the Run ledger. Seal the already
            # host-requested cancellation instead of re-raising to the loop's
            # generic internal-error handler.
            self._seal_control_outcome_after_teardown_race(
                req_id, session, state, exc, origin="interrupted_round",
            )
            return _LoopDirective.RETURN

    def _finish_interrupted_provider_round_impl(
        self, req_id: Any, session: Any, state: Any,
        interruption: Any, *, history_start: int,
        t_prompt: float, routing_decision: Any,
    ) -> _LoopDirective:
        action = self._handle_provider_interruption(
            session, history_start=history_start, interruption=interruption,
            preserve_side_effects=state.side_effect_risk_seen,
        )
        if action == "continue":
            self._advance_turn_phase(
                session, state.turn_state, TurnPhase.CONTINUE,
                reason="steer_after_interrupt",
            )
            return _LoopDirective.STEER_AFTER_INTERRUPT
        if action == "checkpoint_failed":
            self._advance_turn_phase(
                session, state.turn_state, TurnPhase.COMPLETE,
                reason="session_checkpoint_failed",
            )
            self._finish_failed_recovery_checkpoint(
                req_id, session, state, t_prompt=t_prompt,
                routing_decision=routing_decision,
            )
            return _LoopDirective.RETURN
        cancelled = action == "cancelled"
        self._advance_turn_phase(
            session, state.turn_state, TurnPhase.COMPLETE,
            reason="provider_cancelled" if cancelled else "provider_interrupted",
        )
        sealed = self._record_provider_turn_telemetry(
            session, state, outcome="cancelled" if cancelled else "interrupted",
            t_prompt=t_prompt, routing_decision=routing_decision,
            error_category="control",
        )
        if sealed:
            self.result(req_id, self._provider_prompt_result(state, "cancelled" if cancelled else "end_turn"))
        else:
            self._report_terminal_receipt_failure(req_id)
        return _LoopDirective.RETURN

    def _finish_provider_loop_cancelled_before_invoke(
        self, req_id: Any, session: Any, state: Any, *,
        history_start: int, t_prompt: float, routing_decision: Any,
    ) -> None:
        try:
            self._finish_provider_loop_cancelled_before_invoke_impl(
                req_id, session, state, history_start=history_start,
                t_prompt=t_prompt, routing_decision=routing_decision,
            )
        except DurableCheckpointError:
            if not getattr(state.turn_state, "complete", False):
                self._advance_turn_phase(session, state.turn_state, TurnPhase.COMPLETE,
                                         reason="session_checkpoint_failed")
            self._finish_failed_recovery_checkpoint(req_id, session, state, t_prompt=t_prompt,
                                                    routing_decision=routing_decision)
        except Exception as exc:
            # Same teardown-race guard as the interrupted-round path: a cancel
            # that races session teardown must seal as cancelled, never as an
            # internal AttributeError.
            self._seal_control_outcome_after_teardown_race(
                req_id, session, state, exc, origin="cancelled_before_invoke",
            )

    def _finish_provider_loop_cancelled_before_invoke_impl(
        self, req_id: Any, session: Any, state: Any, *,
        history_start: int, t_prompt: float, routing_decision: Any,
    ) -> None:
        recovered = self._recover_current_turn(
            session,
            history_start,
            reason="cancelled_before_invoke",
            preserve_side_effects=state.side_effect_risk_seen,
        )
        if recovered is False:
            self._advance_turn_phase(
                session, state.turn_state, TurnPhase.COMPLETE,
                reason="session_checkpoint_failed",
            )
            self._finish_failed_recovery_checkpoint(
                req_id, session, state, t_prompt=t_prompt,
                routing_decision=routing_decision,
            )
            return
        # A cancelled turn must not report a previously consumed steer.
        self._rollback_turn_injected_steers(session)
        self._advance_turn_phase(
            session, state.turn_state, TurnPhase.COMPLETE,
            reason="cancelled_before_invoke",
        )
        sealed = self._record_provider_turn_telemetry(
            session, state, outcome="cancelled", t_prompt=t_prompt,
            routing_decision=routing_decision, error_category="control",
        )
        if sealed:
            self.result(req_id, self._provider_prompt_result(state, "cancelled"))
        else:
            self._report_terminal_receipt_failure(req_id)

    def _seal_control_outcome_after_teardown_race(
        self, req_id: Any, session: Any, state: Any, exc: Exception, *,
        origin: str,
    ) -> None:
        """Seal a host-requested cancel/interrupt whose finalize hit a secondary
        teardown-race failure, instead of letting it surface as an internal error.

        A host cancel or session close can tear down a provider socket or
        session resource while this turn is still finalizing. The resulting
        secondary exception (historically a stray ``AttributeError`` on the
        ~45s host deadline) is NOT a turn failure: the host already asked to
        stop. Record a metadata-only diagnostic and seal the already-committed
        intent. A session the host asked to cancel or close seals as cancelled;
        only a bare steer interruption with no cancel request seals as
        interrupted. Durability is still fail-closed: if the canonical Run
        cannot be confirmed sealed, the caller gets the ambiguous-receipt
        error, never a false terminal acknowledgement.
        """
        cancel_event = getattr(session, "cancel_event", None)
        cancel_requested = (
            bool(getattr(session, "cancel_source", "") or "")
            or (cancel_event is not None and cancel_event.is_set())
        )
        outcome = "cancelled" if cancel_requested else "interrupted"
        # Metadata only: no prompt, model response, endpoint or secrets.
        try:
            self.trace(
                f"control teardown-race absorbed origin={origin} "
                f"outcome={outcome} error={type(exc).__name__}"
            )
        except Exception:
            pass
        try:
            self._runtime_event(
                "turn.control_teardown_race", session,
                data={
                    "origin": origin,
                    "outcome": outcome,
                    "error_type": type(exc).__name__,
                    "cancel_source": str(getattr(session, "cancel_source", "") or ""),
                },
            )
        except Exception:
            pass
        # Ensure the turn is marked complete so the Run is not left open. The
        # phase machine forbids re-entering COMPLETE, so tolerate an already
        # completed turn.
        try:
            if not getattr(getattr(state, "turn_state", None), "complete", False):
                self._advance_turn_phase(
                    session, state.turn_state, TurnPhase.COMPLETE,
                    reason=f"{origin}_teardown_race",
                )
        except Exception:
            pass
        sealed = False
        try:
            sealed = self._record_provider_turn_telemetry(
                session, state, outcome=outcome, t_prompt=time.perf_counter(),
                routing_decision=None, error_category="control",
            )
        except Exception:
            # The projection prefix itself raced teardown again. Fall through
            # to the fail-closed receipt: never claim a cancelled seal we could
            # not confirm durable.
            sealed = False
        if sealed:
            self.result(req_id, self._provider_prompt_result(
                state, "cancelled" if outcome == "cancelled" else "end_turn"))
        else:
            self._report_terminal_receipt_failure(req_id)

    def _finish_provider_loop_provider_error(
        self, req_id: Any, session_id: str, session: Any,
        state: Any, exc: Exception, *,
        history_start: int, t_prompt: float, t_ready: float,
        routing_decision: Any,
    ) -> None:
        error_category = str(getattr(exc, "category", "provider") or "provider")
        recovered = self._recover_current_turn(
            session,
            history_start,
            reason=f"{error_category}_error",
            preserve_side_effects=state.side_effect_risk_seen,
        )
        if recovered is False:
            if not state.turn_state.complete:
                self._advance_turn_phase(
                    session, state.turn_state, TurnPhase.COMPLETE,
                    reason="session_checkpoint_failed",
                )
            self._finish_failed_recovery_checkpoint(
                req_id, session, state, t_prompt=t_prompt,
                routing_decision=routing_decision,
            )
            return
        if not state.turn_state.complete:
            self._advance_turn_phase(
                session, state.turn_state, TurnPhase.COMPLETE,
                reason="provider_error",
            )
        if getattr(exc, "outcome_unknown", False):
            from ..providers.base import ProviderTransportError, ProviderTimeoutError
            phase = {"open": "request opening", "stream_read": "stream read", "body_read": "response body"}.get(
                getattr(exc, "transport_phase", ""), "provider response")
            if isinstance(exc, ProviderTimeoutError):
                cause = f"Timeout during {phase}. "
            elif getattr(exc, "reason_code", "") == "missing_completion_marker":
                cause = "Stream closed before the model confirmed completion. "
            elif isinstance(exc, ProviderTransportError):
                cause = f"Transport failure during {phase}. "
            else:
                cause = ""
            detail = cause + "Upstream execution outcome unknown; verify provider usage and results before resubmitting."
        else:
            detail = provider_error_detail(exc, state.provider)
        self.emit_runtime_error(session_id, detail)
        sealed = self._record_provider_turn_telemetry(
            session,
            state,
            outcome="error",
            t_prompt=t_prompt,
            routing_decision=routing_decision,
            error_kind=type(exc).__name__,
            error_category=error_category,
        )
        if not sealed:
            self._report_terminal_receipt_failure(req_id)
        elif error_category == "request_budget":
            self.result(req_id, self._provider_prompt_result(state, "max_turn_requests"))
        else:
            self.error(req_id, -32010, f"{error_category}: {detail}")
        t_end = time.perf_counter()
        self.trace(
            f"session/prompt ERROR total={(t_end-t_prompt)*1000:.0f}ms "
            f"pre_upstream={(t_ready-t_prompt)*1000:.0f}ms "
            f"mcp_wait={state.mcp_wait_ms:.0f}ms upstream={state.upstream_ms:.0f}ms tool={state.tool_ms:.0f}ms "
            f"provider_rounds={state.provider_rounds_total} tool_calls={state.tool_calls_total} native_calls={state.native_tool_calls_total} "
            f"tool_search_calls={state.tool_search_calls_total} "
            f"loaded_tools={len(session.loaded_tool_names)} model={state.model.model_id} "
            f"error_category={error_category} side_effects={sorted(state.side_effect_classes_seen)} error={type(exc).__name__}"
        )

    def _finish_provider_loop_internal_error(
        self, req_id: Any, session_id: str, session: Any,
        state: Any, exc: Exception, *,
        history_start: int, t_prompt: float, routing_decision: Any,
    ) -> None:
        recovered = self._recover_current_turn(
            session,
            history_start,
            reason="internal_error",
            preserve_side_effects=state.side_effect_risk_seen,
        )
        if recovered is False:
            if not state.turn_state.complete:
                self._advance_turn_phase(
                    session, state.turn_state, TurnPhase.COMPLETE,
                    reason="session_checkpoint_failed",
                )
            self._finish_failed_recovery_checkpoint(
                req_id, session, state, t_prompt=t_prompt,
                routing_decision=routing_decision,
            )
            return
        if not state.turn_state.complete:
            self._advance_turn_phase(
                session, state.turn_state, TurnPhase.COMPLETE,
                reason="internal_error",
            )
        # Preserve a metadata-only location for otherwise opaque failures
        # such as AttributeError. Never store traceback locals or secrets.
        import traceback
        frames = traceback.extract_tb(exc.__traceback__)
        last_frame = frames[-1] if frames else None
        error_site = (
            f"{last_frame.filename.replace(chr(92), '/').rsplit('/', 1)[-1]}:{last_frame.lineno}:{last_frame.name}"
            if last_frame is not None else ""
        )
        self._runtime_event(
            "runtime.internal_error",
            session,
            data={
                "error": type(exc).__name__,
                "site": error_site,
                "provider_id": state.served_provider_id,
                "model": state.served_model_id,
                "side_effects": sorted(state.side_effect_classes_seen),
            },
        )
        self.trace(
            f"recovered internal turn error session={session_id} "
            f"{type(exc).__name__} at {error_site or 'unknown site'}"
        )
        self.emit_runtime_error(
            session_id,
            f"Kiro BYO runtime error ({type(exc).__name__}). The session was recovered and can continue.",
        )
        sealed = self._record_provider_turn_telemetry(
            session,
            state,
            outcome="error",
            t_prompt=t_prompt,
            routing_decision=routing_decision,
            error_kind=type(exc).__name__,
            error_category="internal",
            error_site=error_site,
        )
        if sealed:
            self.error(req_id, -32603, f"Kiro BYO runtime error ({type(exc).__name__})")
        else:
            self._report_terminal_receipt_failure(req_id)

    def _finish_failed_recovery_checkpoint(
        self, req_id: Any, session: Any, state: Any, *,
        t_prompt: float, routing_decision: Any,
    ) -> None:
        """Close an ambiguous recovery as a non-resumable error, never success."""
        sealed = self._record_provider_turn_telemetry(
            session, state, outcome="error", t_prompt=t_prompt,
            routing_decision=routing_decision,
            error_kind="SessionCheckpointFailed", error_category="session_checkpoint",
        )
        if not sealed:
            self._report_terminal_receipt_failure(req_id)
        else:
            self.error(
                req_id, -32603,
                "Recovery session checkpoint could not be saved. Execution may "
                "already have occurred; inspect the Run ledger before retrying.",
            )

    def _report_terminal_receipt_failure(self, req_id: Any) -> None:
        """Never acknowledge an ACP terminal state without its durable seal.

        A network/tool side effect may already have occurred; caller must not
        automatically reissue the task on this ambiguous failure.
        """
        self.error(
            req_id, -32603,
            "Durable Run finalization failed. Execution may already have occurred; "
            "inspect the Run ledger before retrying.",
        )

    def _record_provider_turn_telemetry(
        self,
        session: Any,
        state: Any,
        *,
        outcome: str,
        t_prompt: float,
        routing_decision: Any = None,
        error_kind: str = "",
        error_category: str = "",
        error_site: str = "",
    ) -> bool:
        """Record terminal projections only after the Durable Run is sealed.

        Return True for a committed record (or low-level legacy calls without
        a Run), False when the canonical ledger rejected finalization.
        """
        if state.telemetry_recorded:
            return bool(getattr(state, "terminal_record_committed", False))
        state.telemetry_recorded = True
        # Durable Run owns execution completion. Its fenced disk commit must
        # succeed before session/Agent projections announce a terminal turn.
        # Otherwise a failed fsync can leave a completed transcript and plan
        # pointing at a still-running attempt that must be reviewed on restart.
        committed = self._finish_durable_run(
            session,
            outcome=outcome,
            error_kind=error_kind,
            error_category=error_category,
            provider_id=state.served_provider_id,
            model_id=state.served_model_id,
            side_effect_risk=state.side_effect_risk_seen,
        )
        # A host-managed ACP turn must have a canonical Run. Legacy isolated
        # helper calls may lack both identities, but active ACP work may not
        # silently accept an absent receipt.
        sealed = committed is True or (
            committed is None and not str(getattr(session, "active_turn_id", "") or "")
        )
        state.terminal_record_committed = sealed
        if not sealed:
            # The ledger is still nonterminal. Do not emit a successful
            # turn.completed event or persist misleading terminal telemetry.
            self.emit_runtime_error(
                session.session_id,
                "The turn ended, but durable completion could not be recorded. "
                "Check the run ledger before retrying tools or trusting recovery.",
            )
            return False
        # The canonical Durable Run is now sealed. Optional affinity, agent
        # projection, diagnostics and event writers may not turn a successfully
        # sealed ACP turn into a second -32603. Each stage is isolated so one
        # broken projection cannot suppress all subsequent best-effort records.
        # Never catch BaseException (shutdown/interrupt must remain effective).
        def project(stage: str, operation: Any) -> None:
            try:
                operation()
            except Exception as exc:
                # Metadata only: no prompt, model response, endpoint or secrets.
                try:
                    self.trace(f"post-seal projection skipped stage={stage} error={type(exc).__name__}")
                except Exception:
                    pass
                if stage == "telemetry":
                    try:
                        self._runtime_event(
                            "turn.telemetry.failed", session,
                            turn_id=str(getattr(state, "turn_trace_id", "") or ""),
                            run_id=str(getattr(state, "turn_run_id", "") or ""),
                            data={"stage": "telemetry", "error_type": type(exc).__name__},
                        )
                    except Exception:
                        pass

        project("affinity", lambda: settle_turn_affinity(
            session, routing_decision, state.provider, state.model, outcome, error_category
        ))
        terminal_event = (
            "turn/failed" if outcome == "error"
            else "turn/cancelled" if outcome == "cancelled"
            else "turn/interrupted" if outcome == "interrupted"
            else ""
        )
        if terminal_event:
            details = {
                "outcome": outcome,
                "error_kind": error_kind,
                "error_category": error_category,
                "cancel_source": str(getattr(session, "cancel_source", "") or ""),
            }
            project("lifecycle_terminal", lambda: append_lifecycle(session, terminal_event, details))
            project("event_terminal", lambda: self._runtime_event(
                terminal_event.replace("/", "."), session,
                data={**details, "provider_id": state.served_provider_id,
                      "model": state.served_model_id},
            ))

        def finalize_plan() -> None:
            try:
                self._finalize_agent_plan(
                    session, outcome,
                    provider_id=state.served_provider_id,
                    model_id=state.served_model_id,
                )
            except Exception:
                # Never preserve a stale successful graph result after a
                # failed projection; Gaia must regard this join as unconfirmed.
                session.active_agent_join_status = "not_observed"
                raise

        project("agent_plan", finalize_plan)
        project("lifecycle_end", lambda: append_lifecycle(
            session, "turn/end",
            {
                "outcome": outcome,
                "error_kind": error_kind,
                "error_category": error_category,
                "provider_id": state.served_provider_id,
                "model": state.served_model_id,
                "tool_calls": state.tool_calls_total,
                "provider_rounds": state.provider_rounds_total,
            },
        ))
        now = time.perf_counter()
        first_ms = (
            (state.first_visible_at - t_prompt) * 1000.0
            if state.first_visible_at is not None
            else -1.0
        )

        def record_optional_telemetry() -> None:
            completed_at = now_timestamp()
            total_ms = (now - t_prompt) * 1000.0
            turn = build_turn_telemetry(
                session, state, outcome=outcome, completed_at=completed_at,
                total_ms=total_ms, first_ms=first_ms,
                routing_decision=routing_decision, error_kind=error_kind,
                error_category=error_category, error_site=error_site,
                reasoning_summary=self._reasoning_summary,
            )
            self.telemetry.record(turn)
            # A separate best-effort receipt distinguishes a completed write call from
            # a failed projection without logging its contents or replaying it.
            project("telemetry_receipt", lambda: self._runtime_event(
                "turn.telemetry.write_completed", session,
                turn_id=state.turn_trace_id, run_id=state.turn_run_id,
                data={"stage": "telemetry"},
            ))

        if options_for(session).allows_learning:
            project("telemetry", record_optional_telemetry)
        elif (background_accounting_allowed(session) and state.provider_rounds_total > 0):
            # No new grant or memory/evidence write; a separate minimal receipt
            # from the already sealed provider turn. Never call a model here.
            project("telemetry", lambda: self.telemetry.record(
                build_background_accounting_telemetry(
                    session, state, outcome=outcome, completed_at=now_timestamp(),
                    total_ms=(now - t_prompt) * 1000.0)))
        project("event_completed", lambda: self._runtime_event(
            "turn.completed",
            session,
            turn_id=state.turn_trace_id,
            run_id=state.turn_run_id,
            data={
                "outcome": outcome,
                "error_kind": error_kind,
                "error_category": error_category,
                "provider_id": state.served_provider_id,
                "requested_model": session.model,
                "served_model": state.served_model_id,
                "tool_calls": state.tool_calls_total,
                "provider_rounds": state.provider_rounds_total,
                "execution_guard_tool_calls": state.execution_guard.tool_calls_seen,
                "execution_guard_halted": state.execution_guard_halted,
                "execution_guard_reason": state.execution_guard_reason,
                "total_ms": (now - t_prompt) * 1000.0,
            },
        ))
        # The critical transcript checkpoint is performed before sealing, in
        # TurnRunner. This is only the final diagnostic/session projection.
        project("session_projection", lambda: self._persist_session(session))
        return True
