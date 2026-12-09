"""Core-only semantic registry: fake private payload, no real RSI or host writes."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from kiro_byo import native_specs
from kiro_byo.governance import rsi_extension, rsi_semantic_registry as registry
from kiro_byo.runtime.native_tool_dispatch import _native_autoapproved
from kiro_byo.native_tools import NativePermissionEngine, NativeToolRuntime, PermissionDecision, ToolValidationError
from kiro_byo.paths import use_app_home


def _private_zip() -> bytes:
    entries = {name: b"# synthetic owner-only test fixture\n" for name in rsi_extension._MANDATORY}
    manifest = {"id": "gaia-evolution", "api_version": 1, "version": "0.0.1",
                "files": {name: hashlib.sha256(content).hexdigest() for name, content in entries.items()}}
    entries["manifest.json"] = json.dumps(manifest, sort_keys=True).encode("utf-8")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content)
    return output.getvalue()


def test_registry_catalog_contains_only_gaia_evolution_and_four_stages(tmp_path):
    with use_app_home(tmp_path):
        catalog = registry.query("catalog")
        assert catalog["plugin"]["enabled"] is False
        assert [item["id"] for item in catalog["concepts"]] == ["gaia-evolution"]
        assert registry.CONCEPT_IDS == frozenset({"gaia-evolution"})
        assert native_specs.RSI_SEMANTIC_QUERY_SPEC.input_schema["properties"]["key"]["enum"] == [
            "gaia-evolution", "v1", "v2", "sv", "ssv"]
        assert [item["id"] for item in catalog["stages"]] == ["v1", "v2", "sv", "ssv"]
        assert catalog["scope"] == "entire_byo"
        assert catalog["guardrails"]["auto_approve"] is False
        assert catalog["guardrails"]["modify_production_config"] is False
        assert registry.query("evidence")["evidence"]["state"] == "disabled"
        assert not (tmp_path / "data").exists()  # metadata lookup creates no RSI ledger


def test_registry_validates_operations_and_only_provides_bounded_static_data(tmp_path):
    with use_app_home(tmp_path):
        assert registry.query("concept", "gaia-evolution")["concept"]["authority"] == "proposal_only"
        assert registry.query("stage", "ssv")["stage"]["production_authority"] is False
        for op, key in [("evidence", "v1"), ("concept", "fake"), ("stage", "invalid"), ("write", "")]:
            with pytest.raises(ValueError):
                registry.query(op, key)



@pytest.mark.parametrize("parts", [
    ("photon", "trail"), ("ultra", "eye"), ("color", "timer"),
    ("car", "dinal"), ("fixer", "beam"), ("access", "flash"),
    ("cosmos", "protocol"),
])
def test_removed_concept_is_explicitly_rejected(tmp_path, parts):
    # Assemble legacy IDs to avoid republishing retired names in the registry.
    old_key = "-".join(parts) if len(parts) == 2 and parts[0] != "car" else "".join(parts)
    with use_app_home(tmp_path):
        with pytest.raises(ValueError, match="unknown semantic key"):
            registry.query("concept", old_key)
        rsi_extension.install(_private_zip())
        rsi_extension.set_enabled(True)
        with pytest.raises(ToolValidationError, match="unknown RSI concept ID"):
            NativeToolRuntime(tmp_path).validate(
                "rsi_semantic_query", {"operation": "concept", "key": old_key})

def test_tool_is_hidden_when_private_rsi_missing_or_disabled(tmp_path):
    with use_app_home(tmp_path):
        assert "rsi_semantic_query" not in native_specs.advertised_native_tool_names()
        assert not NativeToolRuntime(tmp_path).has_tool("rsi_semantic_query")
        rsi_extension.install(_private_zip())
        assert rsi_extension.status()["enabled"] is False
        rsi_extension.set_enabled(True)
        assert "rsi_semantic_query" in native_specs.advertised_native_tool_names()
        assert NativeToolRuntime(tmp_path).has_tool("rsi_semantic_query")
        rsi_extension.set_enabled(False)
        assert "rsi_semantic_query" not in native_specs.advertised_native_tool_names()
        rsi_extension.uninstall()
        assert registry.query("status")["plugin"]["enabled"] is False


def test_tool_uses_normal_host_gate_no_autoapproval_and_rechecks_lifecycle(tmp_path):
    with use_app_home(tmp_path):
        rsi_extension.install(_private_zip())
        assert rsi_extension.status()["enabled"] is False
        rsi_extension.set_enabled(True)
        runtime = NativeToolRuntime(tmp_path)
        invocation = runtime.validate("rsi_semantic_query", {"operation": "concept", "key": "gaia-evolution"})
        assert runtime.preflight(invocation) == ("rsi:semantic-metadata",)
        assert runtime.required_scope_roots(invocation) == ()
        assert NativePermissionEngine(runtime.policy).evaluate(invocation) is PermissionDecision.HOST_GATE
        session = SimpleNamespace(host_tool_approval_required=False,
                                  agent=SimpleNamespace(auto_approves_native=lambda name: True))
        assert _native_autoapproved(session, invocation) is False
        result = json.loads(runtime.execute(invocation).text)
        assert result["concept"]["id"] == "gaia-evolution"
        for args in ({"operation": "stage", "key": "wrong"},
                     {"operation": "evidence", "path": "../private"},
                     {"operation": "concept"}, {"operation": "status", "key": "v1"}):
            with pytest.raises(ToolValidationError):
                runtime.validate("rsi_semantic_query", args)
        rsi_extension.set_enabled(False)
        with pytest.raises(Exception, match="not enabled"):
            runtime.execute(invocation)


def test_evidence_projection_rejects_unverified_tampered_private_code(tmp_path, monkeypatch):
    with use_app_home(tmp_path):
        rsi_extension.install(_private_zip())
        assert rsi_extension.status()["enabled"] is False
        rsi_extension.set_enabled(True)
        monkeypatch.setattr(rsi_extension, "views_module", lambda: SimpleNamespace(
            semantic_evidence_snapshot_v1=lambda: {"schema_version": 1, "sources": [
                {"id": "telemetry", "record_count": 27},
                {"id": "gaia-ledger", "record_count": 2},
            ], "stages": [{"id": "v1", "record_count": 27}, {"id": "sv", "record_count": 2}]}))
        data = registry.query("evidence")["evidence"]
        assert data["state"] == "available"
        assert data["sources"] == [{"id": "telemetry", "record_count": 27, "evidence_level": "metadata_only"},
                                   {"id": "gaia-ledger", "record_count": 2, "evidence_level": "metadata_only"}]
        assert data["approval_granted_by_registry"] is False
        assert [row["id"] for row in data["stages"]] == ["v1", "sv"]
        private_file = tmp_path / "extensions" / "gaia-evolution" / "current" / "gaia_private" / "rsi_views.py"
        private_file.write_text("tampered", encoding="utf-8")
        assert "rsi_semantic_query" not in native_specs.advertised_native_tool_names()
        assert registry.query("status")["plugin"]["state"] == "integrity_failed"
        failure = registry.query("evidence")["evidence"]
        assert failure["state"] == "unavailable"
        assert failure["sources"] == []


def test_unknown_or_faulty_private_evidence_is_not_recast_as_zero_or_quality(tmp_path, monkeypatch):
    with use_app_home(tmp_path):
        rsi_extension.install(_private_zip())
        assert rsi_extension.status()["enabled"] is False
        rsi_extension.set_enabled(True)
        monkeypatch.setattr(rsi_extension, "views_module", lambda: SimpleNamespace())
        assert registry.query("evidence")["evidence"]["state"] == "unsupported_by_plugin"
        monkeypatch.setattr(rsi_extension, "views_module", lambda: SimpleNamespace(
            semantic_evidence_snapshot_v1=lambda: {"schema_version": 1, "sources": [
                {"id": "gaia-ledger", "record_count": True}]}))
        assert registry.query("evidence")["evidence"]["state"] == "unavailable"
        monkeypatch.setattr(rsi_extension, "views_module", lambda: SimpleNamespace(
            semantic_evidence_snapshot_v1=lambda: 1/0))
        assert registry.query("evidence")["evidence"]["state"] == "unavailable"
