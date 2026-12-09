"""Current Crew RC6+ semantic integration. The internal module name is stable;
no pre-RC6 host adapter is selected. Every required owner must converge before writes.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass

from . import crew_current_patch as base
from . import crew_provider_labels as labels
from . import crew_knowledge_patch as knowledge
from . import crew_pin_effort_patch as pins
from . import crew_asset_delivery as delivery
from . import crew_background_budget as background
from . import crew_utility_identity as utility
from .crew_patch_common import PatchError

TARGET_FILES = (*base.TARGET_FILES, labels.OWNER, knowledge.OWNER, knowledge.SESSION_OWNER, *pins.OWNERS, delivery.OWNER, background.OWNER, *utility.OWNERS, *utility.EXTRA_OWNERS)
_SESSION_LOAD = "src/kiro_crew/acp/runtime_session_load.py"


def _load_session(text: str) -> str:
    tree = ast.parse(text)
    func = next((n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)
                 and n.name == "load_session"), None)
    if func is None or func.end_lineno is None:
        raise PatchError("Crew current load_session owner moved")
    lines = text.splitlines(keepends=True)
    body = "".join(lines[func.lineno - 1:func.end_lineno])
    # rc.3 must preserve the SAME permission, projection and MCP setup on
    # session/load as on session/new. A matching KAS if-guard alone is not
    # proof of a safe resume path; abort before touching Crew files when any
    # of these independent lifecycle edges moves.
    required_resume_edges = (
        "await handle.apply_session_permission_routing()",
        "self._harness.record_session_projection(",
        "await self.terminate_session(resume_sid)",
        "self._start_mount_check(",
    )
    missing = [edge for edge in required_resume_edges if edge not in body]
    if missing:
        raise PatchError("Crew current session/load safety edges moved: " + ", ".join(missing))
    # The RC2/RC3 formatting of both the acp.types import and the KAS
    # projection guard may change without changing semantics. The shared
    # implementation proves the exact AST comparison and host projection call
    # before patching only the expression. Never replace entire lines based
    # on indentation, and never broaden another KAS branch.
    return base._load(text)


def patch_text(relative: str, text: str) -> str:
    relative = relative.replace("\\", "/")
    if relative == background.OWNER:
        return utility.patch_background(text)
    if relative in (*utility.OWNERS, *utility.EXTRA_OWNERS):
        return utility.patch_owner(relative, text)
    if relative == delivery.OWNER:
        return delivery.patch_owner(text)
    if relative in pins.OWNERS:
        return pins.patch_owner(relative, text)
    if relative == knowledge.OWNER:
        return knowledge.patch_owner(text)
    if relative == knowledge.SESSION_OWNER:
        return knowledge.patch_session_owner(text)
    if relative == labels.OWNER:
        return labels.patch_owner(text)
    if relative == labels.TYPES:
        if not labels.split_layout(text):
            raise PatchError("Crew current provider label split owner required")
        return labels.patch_facade(text)
    if relative == _SESSION_LOAD:
        return _load_session(text)
    if relative not in TARGET_FILES:
        raise PatchError(f"Crew current has no audited transform for {relative}")
    # Do not clone 0.11 patch code; the reused semantic method itself fails
    # if upstream changes its anchor or any BYO-owned precondition.
    return base.patch_text(relative, text)


@dataclass(frozen=True)
class TransformInspection:
    state: str
    detail: str = ""


def inspect(relative: str, text: str) -> TransformInspection:
    try:
        updated = patch_text(relative, text)
        if updated == text:
            return TransformInspection("patched", "current exact owned fixed point")
        if relative == knowledge.OWNER and knowledge._MARK in text and patch_text(relative, updated) == updated:
            return TransformInspection("upgradeable", "verified current Knowledge fallback migration")
        if "kiro_byo" in text.lower() or "kirobyo" in text.lower():
            if relative in (*pins.OWNERS, delivery.OWNER, background.OWNER, *utility.OWNERS, *utility.EXTRA_OWNERS) and patch_text(relative, updated) == updated:
                # The owner transform accepts only its exact old owned block or exact native seams.
                return TransformInspection("upgradeable", "verified BYO pin/delivery schema migration")
            # Only independently AST-proven BYO-owned migrations are accepted.
            # Each must independently prove that Crew-owned AST is untouched.
            if relative.replace("\\", "/") in {
                "src/kiro_crew/agent_sdk/backends_mcp.py",
                "src/kiro_crew/agent_sdk/backends_routing.py",
                "src/kiro_crew/acp/types.py",
                "src/kiro_crew/dashboard/handlers/agents.py",
                "src/kiro_crew/dashboard/chat_api/slot_effort.py",
                "src/kiro_crew/providers/mirrors/registry.py",
                "src/kiro_crew/config/loader_builders.py",
            }:
                prior = base.inspect(relative, text)
                if prior.state == "upgradeable" and patch_text(relative, updated) == updated:
                    return TransformInspection("upgradeable", prior.detail)
            return TransformInspection("incompatible", "unrecognized partial BYO current patch")
        if patch_text(relative, updated) != updated:
            return TransformInspection("incompatible", "current transform did not converge")
        compile(updated, relative, "exec")
        return TransformInspection("clean", "current source transform converges")
    except (PatchError, SyntaxError, ValueError) as exc:
        return TransformInspection("incompatible", str(exc))
