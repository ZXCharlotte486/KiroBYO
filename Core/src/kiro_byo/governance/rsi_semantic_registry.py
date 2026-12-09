"""Read-only, bounded vocabulary for the optional owner-only Gaia RSI plugin.

This is a semantic *index*, not a second ledger, evaluator, approval engine or
source of routing quality. Private evidence is summarized only through an
optional versioned interface on a verified installed RSI plugin.
"""
from __future__ import annotations

from typing import Any

SCHEMA_VERSION = 1
SCOPE = "entire_byo"

# Source IDs are semantic references, not assertions that data exists.
SOURCES = (
    ("telemetry", "V1 telemetry and non-content execution observations"),
    ("core-runtime-trace", "Unsigned, bounded local Core execution event metadata; not task-quality proof"),
    ("gaia-ledger", "SV reviews and SSV approval history"),
    ("learned-tiers", "V2 operational speed/reliability statistics, not quality proof"),
    ("audit", "Host/Core decision and tool-call audit metadata"),
    ("research-registry", "Curated research methods and explicit limitations"),
    ("evaluation-suite", "Paired human-reviewed evaluation cases"),
    ("evolution-evidence-report", "Offline comparison and regression evidence"),
    ("acp-conformance", "Local protocol test results; not Windows host certification"),
)
SOURCE_IDS = frozenset(name for name, _ in SOURCES)

CONCEPTS = (
    ("gaia-evolution", "Gaia Evolution", "Evidence-backed hypotheses and experiments, not autonomous evolution",
     ("research-registry", "evaluation-suite", "evolution-evidence-report"), "proposal_only", "DeepMind AlphaEvolve"),
)
STAGES = (
    ("v1", "V1 Telemetry", "Observed run metadata; not verified task quality", ("telemetry", "audit", "core-runtime-trace")),
    ("v2", "V2 Adaptive", "Bounded speed/reliability learning; not strong promotion", ("learned-tiers",)),
    ("sv", "SV Verification", "Independent human-reviewed task outcome evidence", ("gaia-ledger", "evaluation-suite")),
    ("ssv", "SSV Governance", "Human-approved, expiring, revocable role proposals only", ("gaia-ledger", "audit")),
)
CONCEPT_IDS = frozenset(row[0] for row in CONCEPTS)
STAGE_IDS = frozenset(row[0] for row in STAGES)

GUARDRAILS = {
    "read_only": True,
    "auto_approve": False,
    "auto_execute_experiments": False,
    "modify_production_config": False,
    "modify_host_permissions": False,
    "auto_promote_strong": False,
    "speed_or_tokens_are_quality_proof": False,
    "human_approval_required_for_production_change": True,
    "rsi_uninstall_preserves_ledgers": True,
    "core_runtime_trace_signed": False,
    "core_runtime_trace_is_sv_ssv_evidence": False,
}


def _verified_private_files() -> bool:
    """Check owner-installed code integrity without executing plugin code."""
    from . import rsi_extension as extension
    try:
        root = extension._root()
        extension._guard_root(root)
        manifest_file = root / "current" / "manifest.json"
        if not manifest_file.is_file() or manifest_file.stat().st_size > extension._MAX_UPLOAD:
            return False
        manifest = extension._versioned_manifest(root)
        package_dir = root / "current" / "gaia_private"
        if (manifest is None or package_dir.is_symlink()
                or (hasattr(package_dir, "is_junction") and package_dir.is_junction())):
            return False
        extension._verify_on_disk_code(root, manifest)
        return True
    except Exception:
        return False


def _status() -> dict[str, Any]:
    from . import rsi_extension
    try:
        value = rsi_extension.status()
        enabled = bool(value.get("enabled"))
        valid = not enabled or _verified_private_files()
        return {
            "installed": bool(value.get("installed")),
            "enabled": bool(enabled and valid),
            "version": value.get("version") if isinstance(value.get("version"), str) else None,
            "state": "integrity_failed" if not valid else "enabled" if enabled else "disabled",
        }
    except (OSError, ValueError, RuntimeError):
        return {"installed": False, "enabled": False, "version": None,
                "state": "unavailable", "error_code": "plugin_state_unavailable"}


def private_plugin_healthy() -> bool:
    """Native advertisement guard; no static tool after uninstall or tamper."""
    return _status()["enabled"]


def _concept(row: tuple) -> dict[str, Any]:
    ident, name, meaning, sources, boundary, inspiration = row
    return {"id": ident, "name": name, "meaning": meaning,
            "evidence_sources": list(sources), "authority": boundary,
            "method_inspiration": inspiration, "inspiration_is_proof": False}


def _stage(row: tuple) -> dict[str, Any]:
    ident, name, meaning, sources = row
    return {"id": ident, "name": name, "meaning": meaning,
            "evidence_sources": list(sources), "production_authority": False}


def _private_evidence_snapshot() -> dict[str, Any]:
    """Trust only a verified owner-installed API v1 extension and typed counts.

    An older private RSI ZIP may not implement the optional semantic view. In
    that case report *unknown*, not zero or 'verified'. Never expose prompts,
    user paths, credential fields, model rankings, or raw approval records.
    """
    from . import rsi_extension as extension
    if not _verified_private_files():
        return {"state": "unavailable", "reason": "integrity_check_failed", "sources": []}
    try:
        view = extension.views_module()
        getter = getattr(view, "semantic_evidence_snapshot_v1", None) if view else None
        if not callable(getter):
            return {"state": "unsupported_by_plugin", "sources": []}
        raw = getter()
        if not isinstance(raw, dict) or type(raw.get("schema_version")) is not int or raw["schema_version"] != SCHEMA_VERSION:
            raise ValueError("invalid semantic view schema")
        items = raw.get("sources")
        if not isinstance(items, list) or len(items) > len(SOURCE_IDS):
            raise ValueError("invalid semantic evidence source list")
        cleaned: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in items:
            if not isinstance(item, dict) or item.get("id") not in SOURCE_IDS or item["id"] in seen:
                raise ValueError("unknown or duplicate semantic evidence source")
            count = item.get("record_count")
            if type(count) is not int or not 0 <= count <= 1_000_000_000:
                raise ValueError("invalid semantic evidence count")
            seen.add(item["id"])
            cleaned.append({"id": item["id"], "record_count": count,
                            "evidence_level": "metadata_only"})
        stages = raw.get("stages", [])
        if not isinstance(stages, list) or len(stages) > len(STAGE_IDS):
            raise ValueError("invalid stage evidence list")
        stage_counts: list[dict[str, Any]] = []
        seen_stages: set[str] = set()
        for stage in stages:
            if not isinstance(stage, dict) or stage.get("id") not in STAGE_IDS or stage["id"] in seen_stages:
                raise ValueError("invalid or duplicate stage evidence")
            count = stage.get("record_count")
            if type(count) is not int or not 0 <= count <= 1_000_000_000:
                raise ValueError("invalid stage evidence count")
            seen_stages.add(stage["id"])
            stage_counts.append({"id": stage["id"], "record_count": count,
                                 "evidence_level": "metadata_only"})
        return {"state": "available", "sources": cleaned, "stages": stage_counts,
                "verified_quality_claim": False, "approval_granted_by_registry": False}
    except Exception:
        # Owner-only plugin code is a separate trust domain; its failures must
        # not propagate into an ordinary ACP turn or bypass governance.
        return {"state": "unavailable", "reason": "evidence_projection_failed", "sources": []}


def query(operation: str, key: str = "") -> dict[str, Any]:
    """Stable JSON-ready v1 query used by an ACP-native *host-gated* tool."""
    if operation not in {"catalog", "concept", "stage", "status", "evidence"}:
        raise ValueError("unsupported semantic operation")
    if operation in {"concept", "stage"}:
        choices = CONCEPT_IDS if operation == "concept" else STAGE_IDS
        if key not in choices:
            raise ValueError("unknown semantic key")
    elif key:
        raise ValueError("key is only valid with concept or stage")
    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION, "namespace": "gaia-rsi",
        "scope": SCOPE, "operation": operation, "plugin": _status(),
        "guardrails": dict(GUARDRAILS),
        "not_a_quality_certification": True,
    }
    if operation == "catalog":
        result["concepts"] = [_concept(row) for row in CONCEPTS]
        result["stages"] = [_stage(row) for row in STAGES]
        result["sources"] = [{"id": name, "meaning": meaning} for name, meaning in SOURCES]
    elif operation == "concept":
        result["concept"] = _concept(next(row for row in CONCEPTS if row[0] == key))
    elif operation == "stage":
        result["stage"] = _stage(next(row for row in STAGES if row[0] == key))
    elif operation == "evidence":
        result["sources"] = [{"id": name, "meaning": meaning} for name, meaning in SOURCES]
        result["evidence"] = (_private_evidence_snapshot() if result["plugin"]["enabled"]
                              else {"state": "unavailable", "reason": "plugin_integrity_or_state_failed", "sources": []}
                              if result["plugin"]["state"] in {"integrity_failed", "unavailable"}
                              else {"state": "disabled", "sources": []})
    if operation == "evidence" and result["plugin"]["enabled"]:
        # Host-gated, on-demand read only. Reuse the *same* verified Gaia v1
        # category digest as the App RSI workspace, not another evidence store.
        try:
            from . import rsi_extension
            from ..paths import app_home
            from .rsi_execution_evidence import snapshot as core_trace_snapshot
            views = rsi_extension.views_module()
            digest = getattr(views, "execution_trace_digest_v1", None) if views else None
            if callable(digest):
                result["core_execution"] = core_trace_snapshot(app_home(), digest)
        except Exception:
            result["core_execution"] = {"status": "source_unavailable",
                                         "attestation": "none", "quality_proof": False,
                                         "eligible_for_sv_ssv": False}
    return result
