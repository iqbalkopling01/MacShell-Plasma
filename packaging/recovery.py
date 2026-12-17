#!/usr/bin/env python3
"""Verify or restore a private pre-change backup; displaced files are retained."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile


def verify(backup):
    meta = json.loads((backup / 'manifest.json').read_text())
    checks = json.loads((backup / 'files.sha256.json').read_text())
    archive = backup / 'baseline.tar.gz'
    with archive.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != meta['archive_sha256']:
            raise RuntimeError('Backup archive checksum mismatch')
    seen = set()
    with tarfile.open(archive) as t:
        for member in t:
            path = Path(member.name)
            if path.is_absolute() or '..' in path.parts:
                raise RuntimeError('Unsafe archive path')
            if member.isfile():
                with t.extractfile(member) as f:
                    digest = hashlib.file_digest(f, 'sha256').hexdigest()
                if digest != checks.get(member.name):
                    raise RuntimeError('Backup file checksum mismatch: ' + member.name)
                seen.add(member.name)
    if seen != set(checks):
        raise RuntimeError('Incomplete backup archive')
    if Path(meta['home']) != Path.home():
        raise RuntimeError('This backup belongs to a different home directory')
    return meta


def restore(backup):
    meta = verify(backup)
    home = Path.home()
    rescue = backup / ('displaced-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
    rescue.mkdir(mode=0o700)
    launcher = home / '.local/bin/macshell-plasma'
    if launcher.exists():
        subprocess.run([str(launcher), 'stop'], check=True)
    # An exact restoration of Plasma's files requires its writer to be stopped.
    # Normal panel migration never stops plasmashell; this is recovery only.
    unit = 'plasma-plasmashell.service'
    subprocess.run(['systemctl', '--user', 'stop', unit], check=True)
    try:
        with tempfile.TemporaryDirectory(dir=backup, prefix='restore-') as tmp:
            with tarfile.open(backup / 'baseline.tar.gz') as t:
                t.extractall(tmp, filter='data')
            for entry in meta['entries']:
                rel = entry['path']
                if rel.startswith('Downloads/'):
                    continue  # preserve development checkouts
                target = home / rel
                if target.exists() or target.is_symlink():
                    saved = rescue / rel
                    saved.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(target), saved)
                if entry['present']:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(Path(tmp) / rel), target)
    finally:
        subprocess.run(['systemctl', '--user', 'start', unit], check=True)
    subprocess.run(['qdbus6', 'org.kde.KWin', '/KWin', 'reconfigure'], check=False)
    if meta.get('restart_macshell', False) and launcher.exists():
        subprocess.run([str(launcher), 'start'], check=True)
    print('Baseline restored. Displaced files retained at:', rescue)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backup', type=Path)
    p.add_argument('--restore', action='store_true', help='Stop MacShell and restore desktop; restart plasmashell')
    a = p.parse_args()
    backup = a.backup or Path((Path.home() / '.local/state/macshell-plasma-recovery/LATEST').read_text().strip())
    meta = verify(backup)
    print('Verified backup:', backup)
    if a.restore:
        restore(backup)
    else:
        print('Verification only. Use --restore to restore the previous desktop.')
        print('Entries:', len(meta['entries']))


if __name__ == '__main__':
    main()
