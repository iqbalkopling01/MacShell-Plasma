#!/usr/bin/env python3
"""Explicit SDDM theme transaction. Never restarts a service or changes sessions/PAM."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from datetime import datetime, timezone

THEME = Path('/usr/share/sddm/themes/macshell-plasma')
CONFIG = Path('/etc/sddm.conf.d/zz-macshell-plasma.conf')
STATE = Path('/var/lib/macshell-plasma-login')
CONTENT = '[Theme]\nCurrent=macshell-plasma\n'

def digest(path):
    if not path.exists():
        return None
    entries = sorted(path.rglob('*')) if path.is_dir() else [path]
    h = hashlib.sha256()
    for p in entries:
        if p.is_symlink():
            raise RuntimeError('Refusing symbolic link: ' + str(p))
        if p.is_file():
            h.update(str(p.relative_to(path) if path.is_dir() else p.name).encode())
            h.update(p.read_bytes())
    return h.hexdigest()

def copy(source, target):
    if source.is_dir(): shutil.copytree(source, target)
    else: shutil.copy2(source, target)

def remove(path):
    if path.is_dir(): shutil.rmtree(path)
    elif path.exists(): path.unlink()

def apply(source):
    source = source.resolve()
    digest(source)
    if not (source / 'Main.qml').is_file(): raise RuntimeError('Theme source missing')
    for p in [THEME, CONFIG, STATE, THEME.parent, CONFIG.parent]:
        if p.is_symlink(): raise RuntimeError('Refusing symbolic link: ' + str(p))
    # /etc/sddm.conf overrides drop-ins; do not silently edit it.
    import configparser
    config = configparser.ConfigParser(interpolation=None); config.read('/etc/sddm.conf')
    if config.has_option('Theme', 'Current'): raise RuntimeError('/etc/sddm.conf overrides theme drop-ins; inspect manually')
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    backup = STATE / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    backup.mkdir(mode=0o700)
    entries = []
    for key, path in [('theme', THEME), ('config', CONFIG)]:
        digest(path)
        exists = path.exists()
        if exists: copy(path, backup / key)
        entries.append(dict(key=key, path=str(path), existed=exists))
    (backup / 'manifest.json').write_text(json.dumps(entries, indent=2))
    try:
        THEME.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.macshell-stage-', dir=THEME.parent) as td:
            staged = Path(td) / 'theme'; copy(source, staged)
            for p in [staged, *staged.rglob('*')]: p.chmod(0o755 if p.is_dir() else 0o644)
            remove(THEME); staged.replace(THEME)
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        temp = CONFIG.with_suffix('.tmp'); temp.write_text(CONTENT); temp.chmod(0o644); temp.replace(CONFIG)
    except BaseException:
        for e in reversed(entries):
            path = Path(e['path']); remove(path)
            if e['existed']: copy(backup / e['key'], path)
        raise
    for e in entries: e['applied'] = digest(Path(e['path']))
    (backup / 'manifest.json').write_text(json.dumps(entries, indent=2))
    (STATE / 'LATEST').write_text(str(backup)+'\n')
    print('Applied theme; display manager was not restarted. Recovery: ' + str(backup))

def restore():
    backup = Path((STATE / 'LATEST').read_text().strip())
    if backup.parent != STATE: raise RuntimeError('Invalid recovery path')
    entries = json.loads((backup / 'manifest.json').read_text())
    for e in entries:
        if e['path'] not in [str(THEME), str(CONFIG)]: raise RuntimeError('Invalid recovery target')
        if digest(Path(e['path'])) != e['applied']: raise RuntimeError('External change preserved: ' + e['path'])
    for e in reversed(entries):
        path = Path(e['path']); remove(path)
        if e['existed']: copy(backup / e['key'], path)
    (STATE / 'LATEST').unlink()
    print('Restored previous theme selection; all backups retained; no service restarted.')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['plan','apply','restore'])
    p.add_argument('--source', type=Path, default=Path(__file__).resolve().parent.parent/'themes/sddm-macshell')
    a = p.parse_args()
    if a.action == 'plan':
        print('Copy '+str(a.source)+' to '+str(THEME)+'\nWrite '+str(CONFIG)+'\nBack up to '+str(STATE)+'\nNo service restart, autologin or session removal.')
        return
    if os.geteuid() != 0: raise RuntimeError('Explicit administrator approval is required; use pkexec or sudo after review.')
    if a.action == 'apply': apply(a.source)
    else: restore()

if __name__ == '__main__':
    try: main()
    except (OSError, RuntimeError) as e: raise SystemExit(str(e))
