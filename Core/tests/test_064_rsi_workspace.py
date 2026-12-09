"""KiroCrew-owned execution; BYO RSI dashboard remains opt-in and read-only."""
from __future__ import annotations

import json
from pathlib import Path

from kiro_byo.governance import rsi_extension, rsi_workspace
from kiro_byo.paths import use_app_home


CORE = Path(__file__).resolve().parents[1]
ROOT = CORE.parent


def test_rsi_insights_disabled_never_imports_private_plugin(tmp_path, monkeypatch):

    def forbidden():
        raise AssertionError('Gaia code must not load when plugin is disabled')

    monkeypatch.setattr(rsi_extension, 'views_module', forbidden)
    result = rsi_workspace.snapshot(tmp_path)
    assert result['plugin']['enabled'] is False
    assert result['stages'] == {}
    assert result['automatic_execution'] is False
    assert result['quality_proof'] is False
    assert not (tmp_path / 'data').exists()


def test_rsi_insights_uses_existing_gaia_projection_without_crew_execution(tmp_path):
    from zipfile import ZipFile
    from io import BytesIO

    package = ROOT / 'Gaia'
    if not (package / "manifest.json").is_file():
        import pytest
        pytest.skip("private Gaia source not distributed publicly")
    manifest = json.loads((package / 'manifest.json').read_text('utf-8'))
    buffer = BytesIO()
    with ZipFile(buffer, 'w') as archive:
        for name in ('manifest.json', *sorted(manifest['files'])):
            archive.write(package / name, arcname=name)
    with use_app_home(tmp_path):
        rsi_extension.install(buffer.getvalue(), tmp_path)
        disabled = rsi_workspace.snapshot(tmp_path)
        assert not disabled['plugin']['enabled']
        rsi_extension.set_enabled(True, tmp_path)
        result = rsi_workspace.snapshot(tmp_path)
        assert result['plugin']['enabled'] is True
        assert {'V1', 'V2', 'SV', 'SSV', 'RESEARCH', 'CORE_EXECUTION'} <= set(result['stages'])
        assert result['stages']['V2']['quality_proof'] is False
        assert result['stages']['CORE_EXECUTION']['status'] == 'no_retained_events'
        assert not result['automatic_execution']
        assert not result['quality_proof']
        assert 'observations' in result['stages']['V1']  # read only, not a pass rate
        rsi_extension.set_enabled(False, tmp_path)
        assert rsi_workspace.snapshot(tmp_path)['stages'] == {}


def test_rsi_ui_lazy_and_host_boundaries_are_preserved():
    ui = (CORE / 'ui' / 'index.mjs').read_text('utf-8')
    routes = (CORE / 'backend' / 'routes.py').read_text('utf-8')
    assert "const rsiPage=section==='rsi'?h(RsiWorkspace):null" in ui
    assert "api('/rsi/insights')" in ui
    assert "AppRoute(\"GET\", \"/rsi/insights\", get_rsi_insights)" in routes
    endpoints = (CORE / 'backend' / 'rsi_endpoints.py').read_text('utf-8')
    assert 'asyncio.to_thread(rsi_workspace.snapshot, home)' in endpoints
    assert '_rsi_endpoint("get_rsi_insights", request, ctx)' in routes
    assert 'quality_proof\': False' in (CORE / 'src/kiro_byo/governance/rsi_workspace.py').read_text('utf-8')
    assert 'automatic_execution\': False' in (CORE / 'src/kiro_byo/governance/rsi_workspace.py').read_text('utf-8')
    for disallowed in ('AppRoute("POST", "/rsi/insights"', 'AppRoute("PUT", "/rsi/insights"'):
        assert disallowed not in routes
