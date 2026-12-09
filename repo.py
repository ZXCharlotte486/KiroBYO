#!/usr/bin/env python3
"""One public-source workflow. No install, API calls, Git push or user-data writes."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(root, script, *args):
    subprocess.run([sys.executable, str(root / script), *map(str, args)], cwd=root, check=True)


def git_scope(allowed):
    """Check tracked and non-ignored untracked paths, not ignored local state."""
    if not (ROOT / '.git').exists():
        print('No Git metadata: checking extracted public source only.')
        return
    def paths(*args):
        raw = subprocess.check_output(['git', '-C', str(ROOT), 'ls-files', '-z', *args])
        return {os.fsdecode(p) for p in raw.split(b'\0') if p}
    extra = (paths('--cached') | paths('--others', '--exclude-standard')) - allowed
    if extra:
        raise ValueError('Files outside public source allowlist: ' + ', '.join(sorted(extra)))


def verify_zip(path):
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError(f'corrupt archive: {path.name}')


def workflow(action, releases=False):
    gate = runpy.run_path(str(ROOT / 'Core/scripts/package_public_source.py'))
    items = gate['collect'](ROOT)
    git_scope({name for name, _ in items})
    version = (ROOT / 'Core/VERSION').read_text(encoding='utf-8').strip()
    with tempfile.TemporaryDirectory(prefix='kiro-byo-repo-') as temp:
        tmp = Path(temp)
        stage = tmp / 'source'
        output = tmp / 'output'
        for name, src in items:
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
        # Existing builders write metadata and policy ZIPs. Isolate those writes.
        run(stage, 'Core/scripts/build_cardinal_modules.py', '--output-dir', output / 'modules')
        run(stage, 'Core/scripts/verify_locales.py')
        run(stage, 'Core/scripts/build_release.py', '--output-dir', output / 'core', '--skip-wheel')
        for mode in ('Tiga', 'Dyna'):
            run(stage, f'{mode}/build.py')
            (output / 'plugins').mkdir(exist_ok=True)
            shutil.move(stage / mode / f'{mode}.zip', output / 'plugins' / f'{mode}.zip')
        gallery_dir = f'Core/docs/release-{version}'
        gallery = f'{gallery_dir}/Kiro_BYO_Account_Gallery_Aligned.html'
        run(stage, f'{gallery_dir}/generate_account_gallery.py')
        generated = ('Core/cardinal_module_manifest.json', 'Core/BUILD_INFO.json', gallery)
        stale = [name for name in generated if (stage / name).read_bytes() != (ROOT / name).read_bytes()]
        if action == 'refresh':
            for name in stale:
                shutil.copyfile(stage / name, ROOT / name)
                print(f'Refreshed {name}; review and commit the diff.')
            print('Refresh complete; no source archive or installation produced.')
            return
        if stale:
            raise ValueError('Generated source is stale: ' + ', '.join(stale) + '. Run python repo.py refresh and review the changes.')
        # Only one public source archive; discard the redundant Core-only source ZIP.
        (output / 'core' / f'Kiro_BYO_{version}-source.zip').unlink()
        public = output / 'source' / f'Kiro_BYO_{version}_GitHub_Source.zip'
        gate['build'](stage, public)
        with zipfile.ZipFile(public) as archive:
            expected = {name: sha(src) for name, src in items}
            observed = {n: hashlib.sha256(archive.read(n)).hexdigest() for n in archive.namelist()}
            if expected != observed:
                raise ValueError('Public archive differs from checkout')
        info = json.loads((stage / 'Core/BUILD_INFO.json').read_text(encoding='utf-8'))
        manifest = {'core_version': version, 'build_id': info['build_id'],
                    'release_approved': info['release_approved'],
                    'plugins': {m: json.loads((stage / m / 'manifest.json').read_text())['version'] for m in ('Tiga', 'Dyna')},
                    'artifacts': {}}
        for path in sorted(output.rglob('*.zip')):
            verify_zip(path)
            manifest['artifacts'][path.relative_to(output).as_posix()] = sha(path)
        (output / 'SHA256SUMS.txt').write_bytes(''.join(f'{v}  {k}\n' for k, v in manifest['artifacts'].items()).encode('utf-8'))
        (output / 'manifest.json').write_bytes((json.dumps(manifest, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))
        if action == 'build' and releases:
            if ROOT.name != 'GitHub':
                raise ValueError('--releases requires the local GitHub/ workspace layout')
            dest = ROOT.parent / 'GitHub Releases'
            if dest.exists() or dest.is_symlink():
                raise ValueError(f'Output exists: {dest}. Move the old release folder aside before rebuilding.')
            # Publish only the six reviewed installation/maintenance artifacts.
            reviewed = {f'core/Kiro_BYO_{version}-release.zip', 'plugins/Tiga.zip', 'plugins/Dyna.zip',
                        'modules/BYOM.zip', 'modules/Format_Module.zip', 'modules/Tool_Module.zip'}
            if set(manifest['artifacts']) != reviewed | {f'source/Kiro_BYO_{version}_GitHub_Source.zip'}:
                raise ValueError('Unexpected public release artifact set')
            assets = {Path(name).name: name for name in sorted(reviewed)}
            release_manifest = dict(manifest, artifacts={name: manifest['artifacts'][path] for name, path in sorted(assets.items())},
                                    bundle_scope='Public installation and maintenance archives only; source is distributed via GitHub repository.')
            stage_release = tmp / 'release-assets'
            stage_release.mkdir()
            for name, path in assets.items():
                shutil.copyfile(output / path, stage_release / name)
            (stage_release / 'SHA256SUMS.txt').write_bytes(''.join(f'{v}  {k}\n' for k, v in release_manifest['artifacts'].items()).encode('utf-8'))
            (stage_release / 'manifest.json').write_bytes((json.dumps(release_manifest, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))
            shutil.copytree(stage_release, dest)
            print(f'Release assets: {dest}')
        elif action == 'build':
            dest = ROOT / 'dist' / version
            # Do not replace existing output or follow redirected output paths.
            for path in (ROOT / 'dist', dest):
                if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
                    raise ValueError(f'unsafe output path: {path}')
            if dest.exists():
                raise ValueError(f'Output exists: {dest}. Move it aside before rebuilding.')
            dest.parent.mkdir(exist_ok=True)
            shutil.copytree(output, dest)
            print(f'Artifacts: {dest}')
        print(f'Source consistency PASS: {len(items)} files, {len(manifest["artifacts"])} archives, {info["build_id"]}')
        print('Not a full regression, Windows host certification, or release approval.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('check', 'build', 'refresh'))
    parser.add_argument('--releases', action='store_true', help='Export public install assets to sibling GitHub Releases/ (build only)')
    args = parser.parse_args()
    if args.releases and args.action != 'build':
        parser.error('--releases requires build')
    workflow(args.action, args.releases)


if __name__ == '__main__':
    main()
