"""Small, explicit extension boundary for the optional private Gaia RSI bundle.

No global sys.path mutation, .pth, MonkeyPatch, backend injection or daemon.
A disabled/uninstalled extension never changes the Core routing quality roles.
All writes/installations go through the explicit App management surface.
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import re
import shutil
import stat
import sys
import threading
import uuid
import zipfile
from io import BytesIO
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import Any

from ..paths import app_home

_ID = 'gaia-evolution'
_API = 1
_MAX_UPLOAD = 8 * 1024 * 1024
_MAX_EXPANDED = 25 * 1024 * 1024
_MAX_ITEMS = 40
_ALLOWED = frozenset({
    'gaia_private/__init__.py', 'gaia_private/gaia_rsi.py',
    'gaia_private/rsi_evals.py', 'gaia_private/rsi_research.py',
    'gaia_private/rsi_views.py',
})
_MANDATORY = frozenset(_ALLOWED)
_LOCK = threading.RLock()
_LOADED: dict[tuple[str, str], ModuleType] = {}
_LOADED_ROOTS: dict[str, str] = {}


def _forget_loaded(root: Path) -> None:
    """Drop cached code after disable/removal, including same-version reinstalls."""
    path = str(root.resolve())
    for namespace, owner in tuple(_LOADED_ROOTS.items()):
        if owner != path:
            continue
        for key in tuple(_LOADED):
            if key[0] == namespace:
                _LOADED.pop(key, None)
        for name in tuple(sys.modules):
            if name == namespace or name.startswith(namespace + '.'):
                sys.modules.pop(name, None)
        _LOADED_ROOTS.pop(namespace, None)


def _verify_on_disk_code(root: Path, manifest: dict[str, Any]) -> None:
    """Verify code bytes at first import, not only at the Enable button."""
    _guard_root(root)
    current = root / 'current'
    package = current / 'gaia_private'
    if package.is_symlink() or (hasattr(package, 'is_junction') and package.is_junction()):
        raise ExtensionError('RSI 插件代码文件不完整或包含重定向')
    files = _manifest_hashes(manifest)
    total = 0
    for name in sorted(_MANDATORY):
        item = current / name
        if (item.is_symlink() or (hasattr(item, 'is_junction') and item.is_junction())
                or not item.is_file()):
            raise ExtensionError('RSI 插件代码文件不完整或包含重定向')
        try:
            if item.stat().st_size > _MAX_EXPANDED - total:
                raise ExtensionError('RSI 插件代码超过容量限制')
            digest = hashlib.sha256()
            with item.open('rb') as stream:
                while block := stream.read(min(65536, _MAX_EXPANDED - total + 1)):
                    total += len(block)
                    if total > _MAX_EXPANDED:
                        raise ExtensionError('RSI 插件代码超过容量限制')
                    digest.update(block)
            if digest.hexdigest() != files[name]:
                raise ExtensionError('插件 ZIP 完整性校验失败')
        except OSError as exc:
            raise ExtensionError('RSI 插件代码文件读取失败') from exc


class ExtensionError(ValueError):
    """An invalid local extension operation; safe to show to the user."""


def _root(home: Path | None = None) -> Path:
    return (home or app_home()).expanduser() / 'extensions' / _ID


def _guard_root(root: Path) -> None:
    # Refuse symlink/reparse redirections before touching user-owned directories.
    for path in (root.parent, root, root / 'current', root / 'state.json'):
        if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
            raise ExtensionError('RSI 插件目录存在重定向，已拒绝操作')


def _state(root: Path) -> dict[str, Any]:
    _guard_root(root)
    path = root / 'state.json'
    if not path.exists():
        return {'enabled': False}
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ExtensionError('RSI 插件状态文件损坏，请先人工恢复备份') from exc
    if not isinstance(value, dict) or not isinstance(value.get('enabled'), bool):
        raise ExtensionError('RSI 插件状态数据格式错误')
    return value


def _write_state(root: Path, value: dict[str, Any]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    temp = root / ('.state-' + uuid.uuid4().hex)
    try:
        with temp.open('x', encoding='utf-8') as fh:
            json.dump(value, fh, ensure_ascii=False, sort_keys=True)
            fh.flush()
            import os
            os.fsync(fh.fileno())
        temp.replace(root / 'state.json')
    finally:
        temp.unlink(missing_ok=True)


def _versioned_manifest(root: Path) -> dict[str, Any] | None:
    path = root / 'current' / 'manifest.json'
    if not path.is_file() or path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
        return None
    try:
        size = path.stat().st_size
        if size > _MAX_UPLOAD:
            raise ExtensionError('RSI 插件清单超过容量限制')
        with path.open('rb') as stream:
            data = stream.read(size + 1)
        if len(data) != size:
            raise ExtensionError('RSI 插件清单超过容量限制')
        raw = json.loads(data.decode('utf-8'))
    except (OSError, ValueError) as exc:
        raise ExtensionError('RSI 插件清单损坏') from exc
    if not isinstance(raw, dict) or raw.get('id') != _ID or raw.get('api_version') != _API:
        raise ExtensionError('RSI 插件清单不兼容')
    return raw


def status(home: Path | None = None) -> dict[str, Any]:
    root = _root(home)
    state = _state(root)
    manifest = _versioned_manifest(root)
    if (root / 'current').exists() and manifest is None:
        raise ExtensionError('RSI 插件文件不完整；已拒绝启用')
    return {
        'id': _ID, 'installed': manifest is not None,
        'enabled': bool(state['enabled'] and manifest),
        'version': manifest.get('version') if manifest else None,
        'api_version': _API, 'restart_recommended': True,
        'data_preserved': True,
    }


def _manifest_hashes(manifest: Any) -> dict[str, str]:
    if not isinstance(manifest, dict):
        raise ExtensionError('缺少有效的 RSI manifest.json')
    if manifest.get('id') != _ID or manifest.get('api_version') != _API:
        raise ExtensionError('仅支持 Gaia Evolution / Extension API v1')
    version = manifest.get('version')
    if not isinstance(version, str) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?', version):
        raise ExtensionError('RSI 插件版本号不合法')
    files = manifest.get('files')
    if not isinstance(files, dict) or set(files) != _MANDATORY:
        raise ExtensionError('插件文件清单与固定的 Gaia API v1 不匹配')
    for name, expected in files.items():
        if not isinstance(expected, str) or not re.fullmatch('[a-f0-9]{64}', expected):
            raise ExtensionError('插件文件哈希格式错误')
    return files


def _check_manifest(manifest: Any, entries: dict[str, bytes]) -> None:
    files = _manifest_hashes(manifest)
    if set(entries) != _MANDATORY | {'manifest.json'}:
        raise ExtensionError('插件文件清单与固定的 Gaia API v1 不匹配')
    for name, expected in files.items():
        if hashlib.sha256(entries[name]).hexdigest() != expected:
            raise ExtensionError('插件 ZIP 完整性校验失败')


def _parse_zip(data: bytes) -> tuple[dict[str, Any], dict[str, bytes]]:
    if not data or len(data) > _MAX_UPLOAD:
        raise ExtensionError('请选择不超过 8 MB 的 RSI ZIP 安装包')
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            records = archive.infolist()
            if len(records) > _MAX_ITEMS:
                raise ExtensionError('RSI ZIP 文件过多')
            entries: dict[str, bytes] = {}
            total = 0
            seen: set[str] = set()
            for info in records:
                name = info.filename
                # A fixed allowlist must reject directory records too; silently
                # skipping them allowed extra path entries in an otherwise valid ZIP.
                if info.is_dir():
                    raise ExtensionError('RSI ZIP 不允许目录条目或其他未声明文件')
                p = PurePosixPath(name)
                # No nested wrapping folder: one explicit, auditable structure.
                if name.startswith('/') or '\\' in name or ':' in name or any(part in ('.', '..', '') for part in p.parts) or p.is_absolute():
                    raise ExtensionError('RSI ZIP 包含越界文件路径')
                if name not in _ALLOWED | {'manifest.json'} or name.casefold() in seen:
                    raise ExtensionError('RSI ZIP 包含未声明、重复或不安全文件')
                seen.add(name.casefold())
                unix_mode = (info.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(unix_mode) or (unix_mode and not stat.S_ISREG(unix_mode)):
                    raise ExtensionError('RSI ZIP 不允许链接或特殊文件')
                total += info.file_size
                if total > _MAX_EXPANDED:
                    raise ExtensionError('RSI ZIP 解压总量超出限制')
                with archive.open(info) as fh:
                    content = fh.read(info.file_size + 1)
                if len(content) != info.file_size:
                    raise ExtensionError('RSI ZIP 条目长度不匹配')
                entries[name] = content
            try:
                manifest = json.loads(entries['manifest.json'].decode('utf-8'))
            except (KeyError, UnicodeError, ValueError) as exc:
                raise ExtensionError('缺少有效的 manifest.json') from exc
            _check_manifest(manifest, entries)
            return manifest, entries
    except (zipfile.BadZipFile, EOFError, RuntimeError, OSError) as exc:
        raise ExtensionError('无效或损坏的 RSI ZIP 文件') from exc


def install(data: bytes, home: Path | None = None) -> dict[str, Any]:
    """Verify everything before changing the active code; new installs are OFF."""
    manifest, entries = _parse_zip(data)
    root = _root(home)
    with _LOCK:
        _guard_root(root)
        # Upgrades are deliberately not in v1; existing package remains intact.
        if (root / 'current').exists():
            raise ExtensionError('已安装 RSI，请先卸载旧版本（原有数据会保留）')
        root.mkdir(parents=True, exist_ok=True)
        stage = root / ('.stage-' + uuid.uuid4().hex)
        try:
            stage.mkdir()
            for name, content in entries.items():
                path = stage / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('xb') as fh:
                    fh.write(content)
            _check_manifest(manifest, {name: (stage / name).read_bytes() for name in entries})
            # State is written first with disabled flag. If promotion fails,
            # Core continues without RSI rather than enabling partial code.
            _write_state(root, {'enabled': False})
            stage.rename(root / 'current')
            _forget_loaded(root)
            # Private code is enabled only by an explicit owner action.
        finally:
            if stage.exists():
                shutil.rmtree(stage)
    return status(home)


def set_enabled(enabled: bool, home: Path | None = None) -> dict[str, Any]:
    root = _root(home)
    with _LOCK:
        _guard_root(root)
        if _versioned_manifest(root) is None:
            raise ExtensionError('尚未安装 RSI 插件')
        if enabled:
            # Verify stored files on every explicit enable (not per token/turn).
            manifest = _versioned_manifest(root)
            _verify_on_disk_code(root, manifest)
        _write_state(root, {'enabled': bool(enabled)})
        if not enabled:
            _forget_loaded(root)
    return status(home)


def uninstall(home: Path | None = None) -> dict[str, Any]:
    """Remove installed code only; retain Gaia ledger and extension history."""
    root = _root(home)
    with _LOCK:
        _guard_root(root)
        _write_state(root, {'enabled': False})
        current = root / 'current'
        if current.exists():
            for path in current.rglob('*'):
                if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
                    raise ExtensionError('RSI 插件目录存在链接，拒绝卸载')
            shutil.rmtree(current)
        _forget_loaded(root)
    return status(home)


def _module(part: str) -> ModuleType | None:
    root = _root()
    st = status()
    if not st['enabled']:
        return None
    manifest = _versioned_manifest(root)
    assert manifest is not None
    fingerprint = hashlib.sha256(str(root.resolve()).encode() + json.dumps(manifest, sort_keys=True).encode()).hexdigest()[:20]
    namespace = '_kiro_gaia_' + fingerprint
    path = root / 'current' / 'gaia_private'
    with _LOCK:
        key = (namespace, part)
        existing = _LOADED.get(key)
        if existing is not None:
            return existing
        if (not path.is_dir() or path.is_symlink()
                or (hasattr(path, 'is_junction') and path.is_junction())
                or not (path / '__init__.py').is_file()):
            raise ExtensionError('RSI 插件安装目录不完整或包含重定向')
        _verify_on_disk_code(root, manifest)
        if namespace not in sys.modules:
            spec = importlib.util.spec_from_file_location(namespace, path / '__init__.py', submodule_search_locations=[str(path)])
            if spec is None or spec.loader is None:
                raise ExtensionError('RSI 插件加载失败')
            pkg = importlib.util.module_from_spec(spec)
            sys.modules[namespace] = pkg
            try:
                spec.loader.exec_module(pkg)
            except Exception:
                sys.modules.pop(namespace, None)
                raise
        full = namespace + '.' + part
        result = importlib.import_module(full)
        _LOADED[key] = result
        _LOADED_ROOTS[namespace] = str(root.resolve())
        return result


def gaia_module() -> ModuleType | None:
    return _module('gaia_rsi')


def views_module() -> ModuleType | None:
    return _module('rsi_views')


def evals_module() -> ModuleType | None:
    return _module('rsi_evals')


def research_module() -> ModuleType | None:
    return _module('rsi_research')


def approved_quality_roles() -> dict[tuple[str, str], str]:
    """Fail closed: extension absence/errors never certify strong quality."""
    try:
        mod = gaia_module()
        return mod.approved_quality_roles() if mod is not None else {}
    except (OSError, ValueError, ImportError):
        return {}


def observe_sv(turn: Any) -> None:
    """Best-effort post-turn observer; never obstruct Provider/ACP execution."""
    try:
        mod = gaia_module()
        if mod is not None:
            mod.observe_sv(turn)
    except Exception:
        # Observer errors must not affect primary execution.
        return
