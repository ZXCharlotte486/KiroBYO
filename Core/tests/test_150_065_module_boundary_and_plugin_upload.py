"""0.6.5: optional RSI handlers and plugin uploads keep host behavior unchanged."""
import asyncio
from pathlib import Path

import pytest

from Core.backend.plugin_upload import read_bounded_zip


class _Chunks:
    def __init__(self, data):
        self.data = data
        self.reads = 0

    async def iter_chunked(self, size):
        assert size == 64 * 1024
        for part in self.data:
            self.reads += 1
            yield part


class _Request:
    def __init__(self, chunks, length=None):
        self.content = _Chunks(chunks)
        self.content_length = length


def test_bounded_upload_reads_valid_zip_and_empty_data_without_disk_writes():
    request = _Request([b'PK', b'\x03\x04'])
    assert asyncio.run(read_bounded_zip(request, limit=8, too_large='too big')) == b'PK\x03\x04'
    assert request.content.reads == 2
    assert asyncio.run(read_bounded_zip(_Request([], length=0), limit=8,
                                        too_large='too big')) == b''


def test_bounded_upload_rejects_oversized_content_length_before_read():
    request = _Request([b'password'], length=13)
    with pytest.raises(ValueError, match='too big'):
        asyncio.run(read_bounded_zip(request, limit=12, too_large='too big'))
    assert request.content.reads == 0


def test_bounded_upload_rejects_lying_content_length_and_streamed_overflow():
    request = _Request([b'12345', b'67890'], length=2)
    with pytest.raises(ValueError, match='too big'):
        asyncio.run(read_bounded_zip(request, limit=9, too_large='too big'))
    assert request.content.reads == 2


def test_rsi_module_is_lazy_without_losing_public_route_contract():
    root = Path(__file__).resolve().parents[1]
    text = (root / 'backend/routes.py').read_text(encoding='utf-8')
    implementation = (root / 'backend/rsi_endpoints.py').read_text(encoding='utf-8')
    assert 'from . import rsi_endpoints' in text
    assert text.index('from . import rsi_endpoints') > text.index('async def _rsi_endpoint(')
    for name in ('get_rsi_insights', 'post_rsi_candidate_import',
                 'get_rsi_ssv', 'post_rsi_candidate_decision',
                 'install_rsi_plugin', 'uninstall_rsi_plugin'):
        assert f'@guarded\nasync def {name}(request:' in text
        assert f'async def {name}(request:' in implementation
        assert f'_rsi_endpoint("{name}", request, ctx)' in text
    # On-demand module must not loosen the Core/Gaia authorization boundary.
    assert 'rsi_governance.signed_action' in implementation
    assert "except PermissionError:" in implementation
    assert 'rsi_governance.approval_challenge' in implementation
    assert 'from .plugin_upload import read_bounded_zip' in implementation
    assert 'from .plugin_upload import read_bounded_zip' in text
