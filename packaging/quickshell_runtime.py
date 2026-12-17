#!/usr/bin/env python3
"""Explicit per-MacShell runtime staging/selection. Never changes system PATH."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def qt_version() -> str:
    for candidate in ('qtpaths6', '/usr/lib/qt6/bin/qtpaths', '/usr/lib64/qt6/bin/qtpaths'):
        tool = shutil.which(candidate)
        if tool:
            try:
                p = subprocess.run([tool, '--qt-version'], capture_output=True, text=True, timeout=5)
            except (OSError, subprocess.SubprocessError) as error:
                raise RuntimeError('Cannot query current Qt runtime version.') from error
            value = p.stdout.strip()
            if p.returncode == 0 and re.fullmatch(r'6\.\d+\.\d+', value):
                return value
    raise RuntimeError('Cannot verify current Qt runtime version; matched Quickshell remains disabled.')


def atomic(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.qs-runtime-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name): os.unlink(name)


def validate(runtime: Path) -> str:
    if not runtime.is_absolute() or runtime.is_symlink():
        raise RuntimeError('Matched runtime must be an absolute, regular directory.')
    manifest = runtime / 'runtime.json'
    if manifest.is_symlink(): raise RuntimeError('Runtime manifest must not be a symlink.')
    try:
        meta = json.loads(manifest.read_text())
        binary = runtime / 'bin/qs'
        if meta['schema'] != 1 or binary.is_symlink() or not binary.is_file():
            raise ValueError('Invalid runtime layout')
        if meta['qtBuildVersion'] != qt_version():
            raise RuntimeError('Selected Quickshell was built for a different Qt version. Rebuild/revalidate it or explicitly return to the system runtime.')
        if digest(binary) != meta['binarySha256']:
            raise RuntimeError('Selected Quickshell changed after validation; refusing startup.')
        if not os.access(binary, os.X_OK): raise RuntimeError('Selected Quickshell is not executable.')
        return str(binary)
    except (KeyError, TypeError, ValueError, OSError) as error:
        raise RuntimeError('Matched Quickshell metadata is missing or invalid.') from error


def selected(config: Path) -> str | None:
    selection = config / 'quickshell-runtime.json'
    if not selection.exists() and not selection.is_symlink():
        return shutil.which('qs') or shutil.which('quickshell')
    if selection.is_symlink(): raise RuntimeError('Runtime selection must not be a symlink.')
    try:
        data = json.loads(selection.read_text())
        if data['schema'] != 1: raise ValueError('schema')
        return validate(Path(data['runtime']))
    except (KeyError, TypeError, ValueError, OSError) as error:
        raise RuntimeError('Invalid MacShell runtime selection.') from error


def stage(prefix: Path, evidence: Path, data_home: Path) -> Path:
    meta = json.loads(evidence.read_text())
    binary = (prefix / 'bin/qs').resolve(strict=True)
    prefix = prefix.resolve()
    if prefix not in binary.parents:
        raise RuntimeError('Runtime binary escapes the supplied prefix.')
    probe = meta.get('privateOffscreenProbe', {})
    if meta.get('status') != 'verified-private-build' or probe.get('importsPass') is not True or probe.get('exit') != 0 or probe.get('qtMismatchWarning') is not False:
        raise RuntimeError('A passing private compatibility probe is required.')
    if meta.get('currentQt') != qt_version() or digest(binary) != meta.get('binarySha256'):
        raise RuntimeError('Build evidence does not match this binary/current Qt.')
    version = meta.get('version', '')
    if not re.fullmatch(r'\d+\.\d+\.\d+', version): raise RuntimeError('Invalid Quickshell version.')
    target = data_home / 'macshell-plasma-runtimes' / ('quickshell-' + version + '-qt-' + meta['currentQt'] + '-' + meta['binarySha256'][:12])
    if target.exists():
        validate(target)
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix='.qs-stage-', dir=target.parent))
    try:
        # Quickshell statically embeds its QML plugins/resources. The exact
        # standalone binary passed the private probe without QML path overrides.
        (temp / 'bin').mkdir();shutil.copy2(binary, temp / 'bin/qs')
        license_file = prefix / 'share/licenses/quickshell/LICENSE'
        if not license_file.is_file(): raise RuntimeError('Quickshell license is required.')
        shutil.copy2(license_file, temp / 'LICENSE.quickshell')
        info = {'schema': 1, 'version': version, 'qtBuildVersion': meta['currentQt'],
                'sourceCommit': meta['sourceCommit'], 'sourceURL': meta['sourceURL'],
                'sourceArchiveSha256': meta['sourceArchiveSha256'], 'binarySha256': meta['binarySha256']}
        (temp / 'runtime.json').write_text(json.dumps(info, indent=2) + '\n')
        validate(temp)
        temp.rename(target)
    finally:
        if temp.exists(): shutil.rmtree(temp)
    return target


def select(config: Path, state: Path, runtime: Path | None) -> Path:
    if runtime is not None: validate(runtime)
    path = config / 'quickshell-runtime.json'
    if path.is_symlink(): raise RuntimeError('Refusing a symlink runtime selection.')
    before = path.read_bytes() if path.exists() else None
    after = (json.dumps({'schema': 1, 'runtime': str(runtime)}, indent=2) + '\n').encode() if runtime else None
    backup = state / 'runtime-selection' / uuid.uuid4().hex
    backup.mkdir(parents=True, mode=0o700)
    if before is not None: (backup / 'before.json').write_bytes(before)
    record = {'schema': 1, 'target': str(path), 'before': before is not None,
              'afterSha256': hashlib.sha256(after).hexdigest() if after else None}
    atomic(backup / 'rollback.json', json.dumps(record).encode())
    if (path.read_bytes() if path.exists() else None) != before:
        raise RuntimeError('Runtime selection changed during update.')
    if after is None: path.unlink(missing_ok=True)
    else: atomic(path, after)
    return backup


def restore(config: Path, backup: Path):
    record = json.loads((backup / 'rollback.json').read_text())
    path = config / 'quickshell-runtime.json'
    if record.get('schema') != 1 or record.get('target') != str(path) or path.is_symlink():
        raise RuntimeError('Rollback does not match this configuration.')
    if (digest(path) if path.exists() else None) != record['afterSha256']:
        raise RuntimeError('Runtime selection changed after this operation; preserving the later choice.')
    if record['before']: atomic(path, (backup / 'before.json').read_bytes())
    else: path.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest='action', required=True)
    a = s.add_parser('stage');a.add_argument('--prefix', type=Path, required=True);a.add_argument('--evidence', type=Path, required=True)
    a = s.add_parser('select');a.add_argument('runtime', type=Path)
    s.add_parser('system')
    a = s.add_parser('restore');a.add_argument('backup', type=Path)
    s.add_parser('status')
    args = p.parse_args()
    import macshell_plasma as launcher
    paths = launcher.Paths.discover()
    try:
        if args.action == 'stage': print(stage(args.prefix, args.evidence, launcher.xdg_path('XDG_DATA_HOME', '.local/share')))
        elif args.action == 'select': print(select(paths.config, paths.state, args.runtime.absolute()))
        elif args.action == 'system': print(select(paths.config, paths.state, None))
        elif args.action == 'restore': restore(paths.config, args.backup)
        else: print(json.dumps({'binary': selected(paths.config), 'qtRuntimeVersion': qt_version()}))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
        p.exit(1, str(error) + '\n')

if __name__ == '__main__': main()
