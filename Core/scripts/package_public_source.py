#!/usr/bin/env python3
"""Reproducible public source archive; never include the private Gaia tree.

This is deliberately distinct from the four-directory private source builder.
Reuse the existing source path, special-file and credential allowlist checks.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import runpy
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_PARTS = ('Core', 'Tiga', 'Dyna')
ROOT_FILES = ('README.md', 'CHANGELOG.md', 'SECURITY.md', '.gitignore',
              '.gitattributes', 'DEVELOPMENT.md', 'repo.py', '.github/workflows/source-check.yml')
OPTIONAL_ROOT_FILES = ('LICENSE',)


def collect(root: Path):
    gate = runpy.run_path(str(root / 'Core/scripts/package_clean_source.py'))
    items = []
    for name in (*ROOT_FILES, *(n for n in OPTIONAL_ROOT_FILES if (root / n).exists() or (root / n).is_symlink())):
        path = root / name
        if any(p.is_symlink() or (hasattr(p, "is_junction") and p.is_junction())
               for p in (path, *[a for a in path.parents if a != root and a.is_relative_to(root)])) or not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError(f'unsafe public root file: {name}')
        items.append((name, path))
    for part in PUBLIC_PARTS:
        for path in gate['iter_files'](root / part, ignore=gate['IGNORED_DIRS'], skip_top={'data'} if part == 'Core' else set()):
            name = path.relative_to(root).as_posix()
            gate['validate_name'](name)
            items.append((name, path))
    case_paths = {}
    for name, _ in items:
        gate['register_case_path'](case_paths, name)
    required = {x for x in gate['REQUIRED'] if not x.startswith('Gaia/')}
    missing = required - {x for x, _ in items}
    if missing:
        raise ValueError(f'missing required public sources: {sorted(missing)}')
    info = json.loads((root / 'Core/BUILD_INFO.json').read_text(encoding='utf-8'))
    if info.get('release_approved') is not False:
        raise ValueError('unverified source cannot claim release approval')
    return sorted(items)


def build(root: Path, output: Path):
    root, output = root.resolve(), output.resolve()
    if output.is_relative_to(root):
        raise ValueError('output ZIP must be outside source root')
    items = collect(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, path in items:
            zi = zipfile.ZipInfo(name, (2026, 12, 9, 0, 0, 0))
            zi.create_system = 3
            zi.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(zi, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
        assert archive.namelist() == [name for name, _ in items]
    return {'files': len(items), 'bytes': output.stat().st_size,
            'sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
            'release_approved': False, 'public_parts': list(PUBLIC_PARTS)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.source_root, args.output), ensure_ascii=False, indent=2))
