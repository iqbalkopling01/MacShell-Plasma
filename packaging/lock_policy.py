#!/usr/bin/env python3
"""Explicit, reversible change of KDE's RequirePassword key; no PAM changes."""
import argparse
import configparser
import fcntl
import json
import os
from pathlib import Path
import subprocess


def command(*args):
    return subprocess.check_output(list(args), text=True).strip()


def apply(mode):
    config = Path(os.environ.get('XDG_CONFIG_HOME', Path.home()/'.config'))/'kscreenlockerrc'
    state = Path(os.environ.get('XDG_STATE_HOME', Path.home()/'.local/state'))/'macshell-plasma-lock-policy'
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    journal = state/'lease.json'
    with (state/'policy.lock').open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        current = command('kreadconfig6', '--file', 'kscreenlockerrc', '--group', 'Daemon', '--key', 'RequirePassword', '--default', 'true').lower()
        if mode == 'status':
            return {'passwordRequired': current == 'true', 'rollbackAvailable': journal.exists()}
        if mode == 'enable':
            if not journal.exists():
                parser = configparser.ConfigParser(interpolation=None, strict=False)
                parser.optionxform = str
                parser.read(config)
                original = parser.get('Daemon', 'RequirePassword', fallback=None)
                temporary = journal.with_suffix('.new')
                temporary.write_text(json.dumps({'original': original, 'applied': 'true'}, indent=2)+'\n')
                temporary.chmod(0o600)
                temporary.replace(journal)
            command('kwriteconfig6', '--file', 'kscreenlockerrc', '--group', 'Daemon', '--key', 'RequirePassword', '--type', 'bool', 'true')
        else:
            if not journal.exists():
                return {'restored': False, 'reason': 'No managed policy change'}
            saved = json.loads(journal.read_text())
            if current != saved['applied']:
                return {'restored': False, 'reason': 'External policy change preserved'}
            args = ['kwriteconfig6', '--file', 'kscreenlockerrc', '--group', 'Daemon', '--key', 'RequirePassword']
            command(*(args + (['--delete'] if saved['original'] is None else [saved['original']])))
        command('qdbus6', 'org.freedesktop.ScreenSaver', '/ScreenSaver', 'org.kde.screensaver.configure')
        if mode == 'restore':
            journal.unlink()
        return {'changed': True, 'mode': mode, 'onlyKey': 'Daemon/RequirePassword'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['status', 'enable', 'restore'])
    print(json.dumps(apply(parser.parse_args().mode)))
