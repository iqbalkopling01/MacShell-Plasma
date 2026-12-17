#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Optional native Dolphin presentation preset; never applied by installation."""
import argparse
import fcntl
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import appearance

SCHEMA = Path('/usr/share/config.kcfg/dolphin_generalsettings.kcfg')
PRESET = {'AlwaysShowTabBar': 'true', 'ShowZoomSlider': 'true', 'EditableUrl': 'false'}
FILE, GROUP = 'dolphinrc', 'General'


def journal_path():
    return appearance.state_root() / 'dolphin-profile-rollback.json'


def validate_schema():
    root = ET.parse(SCHEMA).getroot()
    ns = {'k': 'http://www.kde.org/standards/kcfg/1.0'}
    entries = {entry.get('name'): entry.get('type') for group in root.findall('k:group', ns)
               if group.get('name') == GROUP for entry in group.findall('k:entry', ns)}
    if any(entries.get(key) != 'Bool' for key in PRESET):
        raise appearance.AppearanceError('Installed Dolphin schema does not support this preset')


def plan():
    validate_schema()
    values = appearance.read_ini(appearance.config_root()/FILE)
    journal = appearance.load_json(journal_path(), {'version': 1, 'keys': {}})
    return {'ok': True, 'optional': True, 'file': str(appearance.config_root()/FILE),
            'schema': str(SCHEMA), 'changes': [dict(group=GROUP, key=key,
                current=values.get((GROUP, key)), proposed=value,
                owned=key in journal['keys']) for key, value in PRESET.items()],
            'activation': 'Native Dolphin settings notification; reopen an owned test window if a setting is not refreshed live.'}


def update(operation):
    if operation not in ('apply', 'restore'):
        raise appearance.AppearanceError('Unknown Dolphin profile operation')
    appearance.require_session()
    if operation == 'apply': validate_schema()
    state = appearance.state_root(); state.mkdir(parents=True, exist_ok=True)
    with (state/'.dolphin-profile.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        journal = appearance.load_json(journal_path(), {'version': 1, 'keys': {}})
        changed, conflicts = [], []
        for key in PRESET:
            current = appearance.read_ini(appearance.config_root()/FILE).get((GROUP, key))
            entry = journal['keys'].get(key)
            if operation == 'apply':
                if entry and current != entry['applied']:
                    conflicts.append(key); continue
                if not entry:
                    if current == PRESET[key]: continue # no ownership of pre-existing preferences
                    entry = {'before': current, 'applied': PRESET[key]}
                    journal['keys'][key] = entry
                    # Persist recovery before the native per-key mutation.
                    appearance.atomic_json(journal_path(), journal)
                if current != entry['applied']:
                    appearance.write(FILE, GROUP, key, entry['applied']); changed.append(key)
            elif entry:
                if current == entry['applied']:
                    appearance.write(FILE, GROUP, key, entry['before']); changed.append(key)
                elif current != entry['before']:
                    conflicts.append(key); continue
                del journal['keys'][key]
                appearance.atomic_json(journal_path(), journal)
        return {'ok': not conflicts, 'operation': operation, 'changed': changed,
                'preservedExternalEdits': conflicts, 'journal': str(journal_path())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('plan', 'apply', 'restore'))
    args = parser.parse_args()
    try:
        result = plan() if args.operation == 'plan' else update(args.operation)
    except (appearance.AppearanceError, OSError, ET.ParseError) as error:
        result = {'ok': False, 'error': str(error)}
    print(json.dumps(result))
    return 0 if result['ok'] else 1

if __name__ == '__main__':
    raise SystemExit(main())
