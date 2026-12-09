"""Plugin version numbers are internal technical metadata, not UI decorations."""
from pathlib import Path


def test_plugin_management_hides_plugin_versions():
    ui=(Path(__file__).resolve().parents[1] / 'ui/index.mjs').read_text(encoding='utf-8')
    assert "`RSI v${rsiInfo.version||'—'}`" not in ui
    assert "`版本 ${plugin.version||'—'}`" not in ui
    assert "tr('plugin.gaia_name')" in ui
    assert "tr('plugin.mode_installed')" in ui
    assert "tr('plugin.install_gaia')" in ui
    assert "Tiga.zip" in ui and "Dyna.zip" in ui


def test_internal_versions_remain_required_for_zip_validation():
    from kiro_byo import mode_plugin_install
    from kiro_byo.governance import rsi_extension
    import inspect
    assert "invalid Mode version" in inspect.getsource(mode_plugin_install._unpack)
    # Test the real ZIP validation boundary, not a particular function body.
    import hashlib
    import json
    import pytest
    entries = {name: b"fixture" for name in rsi_extension._MANDATORY}
    manifest = {"id": rsi_extension._ID, "api_version": rsi_extension._API,
                "version": "1.2.3", "files": {name: hashlib.sha256(data).hexdigest()
                                              for name, data in entries.items()}}
    entries["manifest.json"] = json.dumps(manifest).encode()
    rsi_extension._check_manifest(manifest, entries)
    for version in (None, "", "invalid", 123):
        bad = {**manifest, "version": version}
        bad_entries = {**entries, "manifest.json": json.dumps(bad).encode()}
        with pytest.raises(rsi_extension.ExtensionError, match="RSI 插件版本号不合法"):
            rsi_extension._check_manifest(bad, bad_entries)
