"""Crew11 Dashboard JS extraction: packaged resource and byte-stable host patch.

Expected hashes refreshed for the 0.9.2 BotFix2 scoped hint adapter.
They pin the rendered output, not only Python AST shape.
"""
from __future__ import annotations

import hashlib
from importlib.resources import files
from pathlib import Path

from kiro_byo.host import model_labels as crew11_model_labels


_LABELS = {"kiro-byo-type:tiga:sky": {
    "full": "Tiga · Sky", "type": "Sky", "group": "形态",
}}
_BASELINE = {
    "empty": "6ce8eccc7627203e728af192f5fd1b8058df0639704a8df3635dc02d3eb39156",
    "labels": "515e1fcca087e5a89d68091136775da9fc26c81305f3920e897a64ea74dab6c7",
    "custom_asset": "515e1fcca087e5a89d68091136775da9fc26c81305f3920e897a64ea74dab6c7",
    "block_empty": "1180abf48e4ff5eb51a4d4f34b95b9309c950cd2362c6e8e0d638a49a51cd0d2",
    "block_labels": "9c16d5dc5fe8a5531e65d1bc416faf13bdd782480e1218b20c704c00932c65ce",
}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_legacy_dashboard_js_is_separate_packaged_resource():
    asset = files("kiro_byo").joinpath("assets", "crew11_model_labels.js")
    template = asset.read_text(encoding="utf-8")
    assert template.count("__LABELS__") == 1
    assert template.count("__PROVIDER_GROUPS__") == 1
    assert template.count("__CLIENT_LATENCY__") == 1
    assert "<script" not in template and "</script>" not in template
    assert len(template.splitlines()) > 1000


def test_dashboard_patch_bytes_match_reviewed_092_botfix2_snapshot():
    assert _sha(crew11_model_labels._script({})) == _BASELINE["empty"]
    assert _sha(crew11_model_labels._script(_LABELS)) == _BASELINE["labels"]
    assert _sha(crew11_model_labels.block({})) == _BASELINE["block_empty"]


def test_explicit_app_resource_path_uses_same_template():
    asset = Path(__file__).resolve().parents[1] / "src" / "kiro_byo" / "assets" / "crew11_ui_timing.js"
    assert _sha(crew11_model_labels._script(_LABELS, timing_asset=asset)) == _BASELINE["custom_asset"]
    assert _sha(crew11_model_labels.block(_LABELS, timing_asset=asset)) == _BASELINE["block_labels"]
