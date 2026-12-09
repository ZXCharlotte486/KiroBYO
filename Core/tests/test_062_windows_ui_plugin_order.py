"""RC3 source-contract regressions (not proof of a Windows host integration run)."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import zipfile

import pytest

from kiro_byo import mode_plugin_install
from kiro_byo.models import provider_admin
from kiro_byo.governance import rsi_extension
from kiro_byo.config import ConfigError
from kiro_byo.paths import use_app_home
from kiro_byo.plugin_archive_names import require_archive_name

ROOT = Path(__file__).resolve().parents[2]


def _archive(files: dict[str, bytes]) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as output:
        for name, payload in files.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            output.writestr(info, payload, compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()


def _mode_zip(kind: str = 'Tiga') -> bytes:
    root = ROOT / kind
    return _archive({name: (root / name).read_bytes() for name in ('manifest.json', 'policy.json')})


def _gaia_zip() -> bytes:
    root = ROOT / 'Gaia'
    if not (root / 'manifest.json').is_file():
        pytest.skip('private Gaia source not distributed publicly')
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    return _archive({'manifest.json': (root / 'manifest.json').read_bytes(),
                     **{name: (root / name).read_bytes() for name in manifest['files']}})


def test_model_order_compare_and_swap_preserves_untouched_rows(tmp_path, monkeypatch):
    home = tmp_path / 'byo'
    home.mkdir()
    models = [{'id': 'a', 'provider_id': 'p', 'hidden': False, 'features': {'tokens': 99}},
              {'id': 'hidden', 'provider_id': 'p', 'hidden': True},
              {'id': 'b', 'provider_id': 'p', 'enabled': True}]
    other = [{'id': 'd'}, {'id': 'c'}]
    raw = {'providers': [{'id': 'p', 'models': models}, {'id': 'q', 'models': other}]}
    saves = []
    monkeypatch.setattr(provider_admin, '_read_raw', lambda: raw)
    monkeypatch.setattr(provider_admin, '_write_raw', lambda data: saves.append(json.loads(json.dumps(data))))
    monkeypatch.setattr(provider_admin, '_safe_provider', lambda data, store: data)
    monkeypatch.setattr(provider_admin, 'config_path', lambda: home / 'providers.json')
    with use_app_home(home):
        result = provider_admin.reorder_provider_models(
            'p', ['b', 'hidden', 'a'], expected_model_ids=['a', 'hidden', 'b'], store=object())
        assert [m['id'] for m in result['models']] == ['b', 'hidden', 'a']
        assert result['models'][2]['features'] == {'tokens': 99}
        assert raw['providers'][1]['models'] == other
        assert len(saves) == 1
        with pytest.raises(ConfigError, match='changed on disk'):
            provider_admin.reorder_provider_models(
                'p', ['a', 'hidden', 'b'], expected_model_ids=['a', 'hidden', 'b'], store=object())
        assert len(saves) == 1
        # Legacy clients that do not supply expected_model_ids remain compatible.
        provider_admin.reorder_provider_models('p', ['a', 'hidden', 'b'], store=object())
        assert len(saves) == 2


def test_plugin_filename_compatibility_contract():
    for name, id in [('Tiga.zip', 'tiga'), ('Dyna.zip', 'dyna'), ('Gaia.zip', 'gaia-evolution')]:
        require_archive_name(id, name)
        with pytest.raises(ValueError):
            require_archive_name(id, name.lower())
        with pytest.raises(ValueError):
            require_archive_name(id, '../' + name)
        with pytest.raises(ValueError):
            require_archive_name(id, None)


def test_mode_zip_installer_keeps_previous_install_on_rejections(tmp_path):
    with use_app_home(tmp_path):
        first = mode_plugin_install.install('tiga', _mode_zip())
        assert first['plugins'][0]['installed']
        saved = (tmp_path / 'data/mode_plugins/tiga.json').read_bytes()
        state = (tmp_path / 'data/mode_plugins/state.json').read_bytes()
        for invalid in (b'NOT A ZIP',
                        _archive({'manifest.json': b'{}', 'policy.json': b'{}'}),
                        _archive({'manifest.json': (ROOT / 'Tiga/manifest.json').read_bytes(),
                                  'policy.json': b'tampered'}),
                        _archive({'../manifest.json': b'{}', 'policy.json': b'{}'})):
            with pytest.raises(mode_plugin_install.ModePluginInstallError):
                mode_plugin_install.install('tiga', invalid)
            assert (tmp_path / 'data/mode_plugins/tiga.json').read_bytes() == saved
            assert (tmp_path / 'data/mode_plugins/state.json').read_bytes() == state
        # A repeat install is a verified replacement, never an app/Core reset.
        mode_plugin_install.install('tiga', _mode_zip())
        assert (tmp_path / 'data/mode_plugins/tiga.json').read_bytes() == saved
        marker = tmp_path / 'data/sessions.txt'
        marker.write_text('keep history')
        mode_plugin_install.uninstall('tiga')
        assert not mode_plugin_install.status()['plugins'][0]['installed']
        assert marker.read_text() == 'keep history'


def test_dyna_zip_installs_and_uninstalls_without_touching_tiga(tmp_path):
    with use_app_home(tmp_path):
        state = mode_plugin_install.install('dyna', _mode_zip('Dyna'))
        assert next(row for row in state['plugins'] if row['id'] == 'dyna')['installed']
        assert not next(row for row in state['plugins'] if row['id'] == 'tiga')['installed']
        mode_plugin_install.uninstall('dyna')
        assert not next(row for row in mode_plugin_install.status()['plugins'] if row['id'] == 'dyna')['installed']


def test_gaia_valid_zip_stays_disabled_and_failed_repeat_preserves_code_and_history(tmp_path):
    bundle = _gaia_zip()
    initial = rsi_extension.install(bundle, home=tmp_path)
    assert initial['installed'] and initial['enabled'] is False
    marker = tmp_path / 'data/gaia-ledger.txt'
    marker.parent.mkdir(exist_ok=True)
    marker.write_text('keep')
    current = tmp_path / 'extensions/gaia-evolution/current'
    digest = sha256((current / 'manifest.json').read_bytes()).hexdigest()
    with pytest.raises(rsi_extension.ExtensionError, match='已安装'):
        rsi_extension.install(bundle, home=tmp_path)
    assert sha256((current / 'manifest.json').read_bytes()).hexdigest() == digest
    for invalid in (b'bad zip',
                    _archive({'../manifest.json': b'{}'}),
                    _archive({'manifest.json': b'{}'})):
        with pytest.raises(rsi_extension.ExtensionError):
            rsi_extension.install(invalid, home=tmp_path)
    assert not rsi_extension.status(home=tmp_path)['enabled']
    rsi_extension.uninstall(home=tmp_path)
    assert not rsi_extension.status(home=tmp_path)['installed']
    assert marker.read_text() == 'keep'


def test_frontend_source_uses_visible_native_zip_control_and_nonblocking_order():
    ui = (ROOT / 'Core/ui/index.mjs').read_text(encoding='utf-8')
    assert "type:'file',className:'ka-plugin-zip-native'" in ui
    assert "accept:'.zip'" in ui
    assert 'onDragOver:event=>' in ui and 'onDrop:event=>' in ui
    assert "event.currentTarget.value=''" in ui
    assert "if(state.target)placeModel" in ui
    assert "await onReload()\n      notifyCrewModeChanged('models')" not in ui[ui.index('const placeModel='):ui.index('const scrollTarget=')]
    assert 'requestAnimationFrame(()=>animateDrag(state))' in ui
    assert 'edgeScrollVelocity(state.cy' in ui


def test_gaia_zip_rejects_undeclared_directory_members(tmp_path):
    if not (ROOT / 'Gaia/manifest.json').is_file():
        pytest.skip('private Gaia source not distributed publicly')
    manifest = json.loads((ROOT / 'Gaia/manifest.json').read_text(encoding='utf-8'))
    members = {'manifest.json': (ROOT / 'Gaia/manifest.json').read_bytes(),
               **{name: (ROOT / 'Gaia' / name).read_bytes() for name in manifest['files']}}
    for forbidden in ('gaia_private/', '../other/'):
        with pytest.raises(rsi_extension.ExtensionError, match='目录条目'):
            rsi_extension.install(_archive({forbidden: b'', **members}), home=tmp_path)
    assert not rsi_extension.status(home=tmp_path)['installed']


def test_gaia_import_rechecks_code_digest_and_clears_cache_on_disable(tmp_path):
    import sys
    with use_app_home(tmp_path):
        archive = _gaia_zip()
        rsi_extension.install(archive)
        rsi_extension.set_enabled(True)
        first = rsi_extension.views_module()
        assert first is not None
        full = first.__name__
        assert full in sys.modules
        rsi_extension.set_enabled(False)
        assert full not in sys.modules
        assert rsi_extension.views_module() is None
        rsi_extension.set_enabled(True)
        second = rsi_extension.views_module()
        assert second is not first
        rsi_extension.uninstall()
        assert full not in sys.modules
        # Reinstall of an identical manifest may not resurrect a stale module.
        rsi_extension.install(archive)
        rsi_extension.set_enabled(True)
        assert rsi_extension.views_module() is not second

    other = tmp_path / 'tampered'
    with use_app_home(other):
        rsi_extension.install(_gaia_zip())
        rsi_extension.set_enabled(True)
        path = other / 'extensions/gaia-evolution/current/gaia_private/rsi_views.py'
        path.write_bytes(path.read_bytes() + b'\n# tampered after enable\n')
        with pytest.raises(rsi_extension.ExtensionError, match='完整性校验失败'):
            rsi_extension.views_module()
