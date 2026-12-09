"""Installing private executable code must not silently enable it."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile

import pytest

from kiro_byo import native_specs
from kiro_byo.governance import rsi_extension
from kiro_byo.paths import use_app_home


def _synthetic_bundle() -> bytes:
    files = {name: b'# intentionally inert test-only code\n' for name in rsi_extension._MANDATORY}
    manifest = {'id': 'gaia-evolution', 'api_version': 1, 'version': '0.0.1',
                'files': {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}
    files['manifest.json'] = json.dumps(manifest).encode('utf-8')
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as z:
        for name, content in files.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, content)
    return stream.getvalue()


def test_private_zip_requires_second_explicit_enable_and_keeps_data(tmp_path):
    with use_app_home(tmp_path):
        marker = tmp_path / 'data' / 'older-approval.txt'
        marker.parent.mkdir(parents=True)
        marker.write_text('unchanged', encoding='utf-8')
        state = rsi_extension.install(_synthetic_bundle())
        assert state['installed'] and state['enabled'] is False
        assert 'rsi_semantic_query' not in native_specs.advertised_native_tool_names()
        rsi_extension.set_enabled(True)
        assert rsi_extension.status()['enabled'] is True
        assert 'rsi_semantic_query' in native_specs.advertised_native_tool_names()
        rsi_extension.set_enabled(False)
        assert 'rsi_semantic_query' not in native_specs.advertised_native_tool_names()
        rsi_extension.uninstall()
        assert marker.read_text(encoding='utf-8') == 'unchanged'


def test_corrupted_private_module_cannot_be_reenabled(tmp_path):
    with use_app_home(tmp_path):
        rsi_extension.install(_synthetic_bundle())
        module = tmp_path / 'extensions/gaia-evolution/current/gaia_private/rsi_views.py'
        module.write_text('# tampered', encoding='utf-8')
        with pytest.raises(rsi_extension.ExtensionError, match='校验失败'):
            rsi_extension.set_enabled(True)
        assert rsi_extension.status()['enabled'] is False
