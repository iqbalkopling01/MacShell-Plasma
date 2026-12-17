#!/usr/bin/env python3
"""Migrate only the legacy top bar and bottom task dock; keep KDE's native tray."""
import argparse
import json
from pathlib import Path
import dbus
import recovery


def plasma():
    return dbus.Interface(dbus.SessionBus().get_object('org.kde.plasmashell', '/PlasmaShell'), 'org.kde.PlasmaShell')


def inventory(api):
    result = api.evaluateScript('print(JSON.stringify(panels().map(p => ({id:p.id,location:p.location,height:p.height,hiding:p.hiding,screen:p.screen,widgets:p.widgets().map(w=>({id:w.id,type:w.type}))}))))')
    return json.loads(str(result))


def ensure_notification_shortcut(api, panel_id):
    # A separate native applet gives the MacBar a stable way to open KDE's
    # notification history. The existing native tray keeps the other services.
    script = '''
        var p = panelById(%d);
        var n = p.widgets().filter(w => w.type === 'org.kde.plasma.notifications')[0];
        if (!n) n = p.addWidget('org.kde.plasma.notifications');
        n.globalShortcut = 'Meta+N';
        print(n.id);
    ''' % panel_id
    print('Native notification applet:', str(api.evaluateScript(script)).strip())


def apply(backup):
    recovery.verify(backup)
    api = plasma()
    statefile = backup / 'panel-migration.json'
    if statefile.exists() and not json.loads(statefile.read_text()).get('restored'):
        state = json.loads(statefile.read_text())
        ensure_notification_shortcut(api, state['supportPanel'])
        print('Panel migration already applied.'); return
    current = inventory(api)
    top = [p for p in current if p['location'] == 'top' and any(w['type'] == 'org.kde.plasma.systemtray' for w in p['widgets'])]
    bottom = [p for p in current if p['location'] == 'bottom' and len(p['widgets']) == 1 and p['widgets'][0]['type'] == 'org.kde.plasma.icontasks']
    if len(top) != 1 or len(bottom) != 1:
        raise RuntimeError('Layout differs from the audited top-tray and bottom-task-dock layout; no changes made.')
    (backup / 'panels-before-migration.js').write_bytes(bytes(api.dumpCurrentLayoutJS()))
    state = {'supportPanel': top[0]['id'], 'removedDock': bottom[0]['id'], 'restored': False}
    statefile.write_text(json.dumps(state, indent=2) + '\n')
    script = '''
        var p = panelById(%d);
        p.widgets().forEach(w => { if (w.type !== 'org.kde.plasma.systemtray') w.remove(); });
        p.location = 'right'; p.alignment = 'center';
        p.height = 32; p.lengthMode = 'fit';
        p.floating = false; p.hiding = 'autohide';
        p.currentConfigGroup = ['MacShellPlasma']; p.writeConfig('SupportTray', true);
        panelById(%d).remove();
        print('MacShell support tray ready');
    ''' % (state['supportPanel'], state['removedDock'])
    print(api.evaluateScript(script))
    ensure_notification_shortcut(api, state['supportPanel'])
    after = inventory(api)
    if any(p['location'] in ('top','bottom') for p in after):
        raise RuntimeError('Unexpected top/bottom panel remains; inspect and restore if needed.')
    print(json.dumps(after, indent=2))


def restore(backup):
    recovery.verify(backup)
    statefile = backup / 'panel-migration.json'
    if not statefile.exists() or json.loads(statefile.read_text()).get('restored'):
        print('No active panel migration to restore.'); return
    state = json.loads(statefile.read_text())
    api = plasma()
    script = (backup / 'panels-before-migration.js').read_text()
    marker = 'plasma.loadSerializedLayout(layout);'
    if script.count(marker) != 1:
        raise RuntimeError('Unexpected saved Plasma layout format')
    # The native serializer remaps nested system-tray IDs. Preserve desktops.
    script = script.replace(marker, 'layout.desktops = []; ' + marker)
    before = "var old = panelById(%d); if (old) { old.widgets().forEach(w => w.globalShortcut = ''); old.remove(); }\n" % state['supportPanel']
    print(api.evaluateScript(before + script))
    state['restored'] = True
    statefile.write_text(json.dumps(state, indent=2) + '\n')
    print(json.dumps(inventory(api), indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['apply', 'restore', 'status'])
    p.add_argument('--backup', type=Path)
    a = p.parse_args()
    backup = a.backup or Path((Path.home() / '.local/state/macshell-plasma-recovery/LATEST').read_text().strip())
    if a.action == 'status': print(json.dumps(inventory(plasma()), indent=2))
    elif a.action == 'apply': apply(backup)
    else: restore(backup)


if __name__ == '__main__':
    main()
