#!/usr/bin/env python3
"""Scoped KDE Appearance integration. No scheduler, shell interpolation or global theme apply."""
from __future__ import annotations
import argparse
import base64
import hashlib
import configparser
import fcntl
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile


class AppearanceError(RuntimeError):
    pass


def config_root():
    return Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config')))


def state_root():
    return Path(os.environ.get('MACSHELL_PLASMA_CONFIG_DIR', str(config_root() / 'macshell-plasma')))


def run(argv):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AppearanceError(str(e)) from e
    if p.returncode:
        raise AppearanceError((p.stderr or p.stdout).strip() or f'{argv[0]} failed')
    return p.stdout.strip()


def read_ini(path):
    p = configparser.RawConfigParser(strict=False, delimiters=('=',), interpolation=None)
    p.optionxform = str
    if path.exists():
        p.read(path, encoding='utf-8')
    return {(s, k): v for s in p.sections() for k, v in p.items(s)}


def get(file, group, key, default=''):
    values = read_config(file)
    if file in ('kdeglobals', 'kwinrc'):
        inherited = read_ini(config_root() / 'kdedefaults' / file)
        inherited.update(values)
        values = inherited
    return values.get((group, key), default)


def write(file, group, key, value):
    if file == '@dconf':
        if group != '/org/gnome/desktop/interface/' or key not in ('gtk-theme', 'color-scheme'):
            raise AppearanceError('Unexpected dconf restore scope')
        run(['dconf', 'reset', group + key] if value is None else ['dconf', 'write', group + key, value])
        return
    if file in RAW_KEYS:
        path = raw_path(file)
        lines = path.read_text().splitlines(keepends=True) if path.exists() else []
        pattern = re.compile(r'^' + re.escape(key) + r'(?:\s|=)')
        lines = [line for line in lines if not pattern.match(line)]
        if value is not None:
            lines.append(key + ('=' if file == '@gtk2' else ' ') + value + '\n')
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.appearance-')
        with os.fdopen(fd, 'w') as f:
            f.write(''.join(lines))
        os.replace(temporary, path)
        return
    argv = ['kwriteconfig6', '--file', str(config_root() / file)]
    for subgroup in group.split(']['):
        argv.extend(['--group', subgroup])
    argv.extend(['--key', key, '--notify'])
    run(argv + (['--delete'] if value is None else [str(value)]))


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(data, f, indent=2)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def load_json(path, default):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default
    except (ValueError, OSError) as e:
        raise AppearanceError(f'Cannot read {path}: {e}') from e


def preferences():
    return dict({'mode': 'dark', 'sync': True, 'macosButtons': True},
                **load_json(state_root() / 'appearance.json', {}))


def data_roots():
    return [Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share')))] + [
        Path(x) for x in os.environ.get('XDG_DATA_DIRS', '/usr/local/share:/usr/share').split(':')]


def asset(relative):
    return next((root / relative for root in data_roots() if (root / relative).exists()), None)


def session_owner():
    desktops = os.environ.get('XDG_CURRENT_DESKTOP', '').upper().split(':')
    if 'KDE' not in desktops:
        return False
    try:
        return dbus('org.freedesktop.DBus', '/org/freedesktop/DBus',
                    'org.freedesktop.DBus', 'NameHasOwner', 's', 'org.kde.KWin') == 'b true'
    except AppearanceError:
        return False


def require_session():
    if not session_owner():
        raise AppearanceError('Native appearance writes require the active KDE/KWin session.')


def session_journal():
    identity = '|'.join(os.environ.get(k, '') for k in
                        ('XDG_SESSION_ID', 'WAYLAND_DISPLAY', 'DBUS_SESSION_BUS_ADDRESS'))
    return state_root() / ('appearance-session-' + hashlib.sha256(identity.encode()).hexdigest()[:16] + '.json')


def drift():
    entries = load_json(session_journal(), {'keys': []})['keys']
    current = {f: read_config(f) for f in {e['file'] for e in entries}}
    conflicts = [e for e in entries if current[e['file']].get((e['group'], e['key'])) != e['after']]
    if preferences().get('profileEnabled', False):
        profile = load_json(state_root() / 'appearance-profile.json', {'keys': []})
        matches = receipt_matches(profile) if profile.get('version') == 2 else set()
        for e in (profile_entries(profile) if profile.get('version') == 2 else profile['keys']):
            value = read_config(e['file']).get((e['group'], e['key']))
            if value not in (e['before'], e['after']) and e not in conflicts and e['file'] not in matches:
                conflicts.append(e)
        for name, item in profile.get('assets', {}).items():
            if name in ('@darkly', '@css3', '@css4') and receipt_hash(name) != item['sha256'] and name not in matches:
                conflicts.append(dict(file=name, group='', key='asset', before=item['sha256'], after=item['sha256']))
    return conflicts


def resolve_conflict(choice=None):
    if choice not in (None, 'keep', 'apply'):
        raise AppearanceError('conflictChoice must be keep or apply')
    conflicts = drift()
    if not conflicts:
        return
    if choice is None:
        raise AppearanceError('Native appearance changed outside MacShell. Choose keep to adopt it, or apply to explicitly replace conflicting keys.')
    # Relinquish changed keys before a new explicit operation: its rollback base
    # must be the external choice, not an older MacShell value.
    path = session_journal()
    journal = load_json(path, {'keys': []})
    journal['keys'] = [e for e in journal['keys'] if e not in conflicts]
    atomic_json(path, journal)
    if choice == 'keep':
        profile_path = state_root() / 'appearance-profile.json'
        profile = load_json(profile_path, {'keys': []})
        identities = {(e['file'], e['group'], e['key']) for e in conflicts}
        profile['keys'] = [e for e in profile['keys'] if (e['file'], e['group'], e['key']) not in identities]
        if profile.get('version') == 2:
            relinquished = {tuple(k) for k in profile.get('relinquishedKeys', [])}
            relinquished.update(k for k in identities if k[2] != 'asset')
            profile['relinquishedKeys'] = sorted(relinquished)
        profile['assets'] = {name: item for name, item in profile.get('assets', {}).items() if (name, '', 'asset') not in identities}
        if profile_path.exists():
            atomic_json(profile_path, profile)


def themes():
    saved = preferences().get('colorSchemes', {})
    current = get('kdeglobals', 'General', 'ColorScheme')
    colors = {}
    for mode in ('light', 'dark'):
        candidates = [saved.get(mode, '')]
        if mode == system_mode():
            candidates.insert(0, current)
        # Reuse the current family if it has a verified counterpart. Darkly has
        # no installed light sibling: explicit Light may use KDE BreezeLight.
        family = [('WhiteSur', 'WhiteSurDark'), ('BreezeLight', 'BreezeDark')]
        for pair in family:
            if current in pair:
                candidates.append(pair[mode == 'dark'])
        candidates += ['BreezeLight' if mode == 'light' else 'BreezeDark',
                       'WhiteSur' if mode == 'light' else 'WhiteSurDark']
        colors[mode] = next((n for n in candidates if n and asset('color-schemes/' + n + '.colors')), '')
    decorations = {}
    for mode, candidates in [('dark', ['McSur-dark', 'WhiteSur-dark']), ('light', ['McSur', 'WhiteSur'])]:
        decorations[mode] = next((n for n in candidates if all(
            asset(f'aurorae/themes/{n}/{f}') for f in ['decoration.svg', 'close.svg', 'minimize.svg', 'maximize.svg'])), '')
    return colors, decorations


def system_mode():
    # Palette luminance handles arbitrary third-party schemes, missing scheme IDs,
    # and names containing neither "dark" nor "light".
    value = get('kdeglobals', 'Colors:Window', 'BackgroundNormal', '239,240,241')
    try:
        r, g, b = [int(x) for x in value.split(',')[:3]]
        return 'dark' if .2126*r + .7152*g + .0722*b < 128 else 'light'
    except (ValueError, TypeError):
        return 'dark' if 'dark' in get('kdeglobals', 'General', 'ColorScheme').lower() else 'light'


def status():
    prefs = preferences()
    colors, decorations = themes()
    effective = system_mode() if prefs['sync'] or prefs['mode'] == 'auto' else prefs['mode']
    result = dict(prefs, ok=True, effectiveMode=effective, requestedMode=prefs['mode'],
                mode=effective if prefs['sync'] and prefs['mode'] != 'auto' else prefs['mode'],
                colorScheme=get('kdeglobals', 'General', 'ColorScheme', '(custom palette)'),
                decoration=get('kwinrc', 'org.kde.kdecoration2', 'theme'),
                nativeAutomatic=get('kdeglobals', 'KDE', 'AutomaticLookAndFeel', 'false') == 'true',
                autoDescription='Follow the current KDE system appearance and its existing automatic switching; MacShell runs no scheduler.',
                capabilities={'colors': colors, 'decorations': decorations,
                              'nativeApply': bool(shutil.which('plasma-apply-colorscheme'))}, warnings=[])
    try:
        import csd
        result.update(csd.status())
    except ImportError:
        result.update(csdEnabled=False, csdInstalled=False, csdStatus='Native GTK caption helper is unavailable.')
    result['sessionOwned'] = session_owner()
    result['appearanceConflicts'] = [dict(file=e['file'], group=e['group'], key=e['key']) for e in drift()]
    result['conflictChoices'] = ['keep', 'apply'] if result['appearanceConflicts'] else []
    return result


FILES = ('kdeglobals', 'kwinrc', 'kcminputrc', 'gtk-3.0/settings.ini', 'gtk-4.0/settings.ini', '@dconf', 'xsettingsd/xsettingsd.conf', '@gtk2')
RAW_KEYS = {'xsettingsd/xsettingsd.conf': ('Net/ThemeName',), '@gtk2': ('gtk-theme-name',)}


def raw_path(file):
    return Path.home() / '.gtkrc-2.0' if file == '@gtk2' else config_root() / file


def read_config(file):
    if file == '@dconf':
        if not shutil.which('dconf'):
            return {}
        result = {}
        for key in ('gtk-theme', 'color-scheme'):
            try:
                value = run(['dconf', 'read', '/org/gnome/desktop/interface/' + key])
                if value: result[('/org/gnome/desktop/interface/', key)] = value
            except AppearanceError:
                pass
        return result
    if file in RAW_KEYS:
        path = raw_path(file)
        lines = path.read_text().splitlines() if path.exists() else []
        result = {}
        for key in RAW_KEYS[file]:
            pattern = re.compile(r'^' + re.escape(key) + r'(?:\s+|=)(.*)$')
            for line in lines:
                match = pattern.match(line)
                if match: result[('', key)] = match.group(1)
        return result
    return read_ini(config_root() / file)



def snapshot():
    return {file: read_config(file) for file in FILES}


def record_delta(before, owned=None):
    _record_delta(before, state_root() / 'appearance-rollback.json', owned)
    _record_delta(before, session_journal(), owned)


def _record_delta(before, path, owned=None):
    journal = load_json(path, {'version': 1, 'keys': []})
    indexed = {(e['file'], e['group'], e['key']): e for e in journal['keys']}
    for file, old in before.items():
        new = read_config(file)
        for group, key in old.keys() | new.keys():
            previous, applied = old.get((group, key)), new.get((group, key))
            if previous == applied:
                continue
            ident = (file, group, key)
            if owned is not None and (ident not in owned or applied != owned[ident]):
                continue
            if ident not in indexed:
                indexed[ident] = dict(file=file, group=group, key=key, before=previous)
            indexed[ident]['after'] = applied
    journal['keys'] = list(indexed.values())
    atomic_json(path, journal)


def dbus(service, path, interface, method, signature='', *args):
    argv = ['busctl', '--user', '--timeout=5s', 'call', service, path, interface, method]
    return run(argv + ([signature, *args] if signature else []))



def gtk_sync(mode):
    """Follow only the user's recognized existing GTK theme family via KDE."""
    try:
        import csd
        if (state_root() / 'csd-state.json').exists() and csd.wanted() and primary_kde_session():
            csd._sync_session_unlocked(target_mode=mode)
            return []
    except (ImportError, AppearanceError) as e:
        if not isinstance(e, ImportError):
            return ['Native GTK CSD sync unavailable: ' + str(e)]
    current = get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name')
    pair = next((p for p in [('adw-gtk3', 'adw-gtk3-dark'), ('macshell-gtk', 'macshell-gtk-dark')] if current in p), None)
    if pair is None:
        return []  # Preserve every unrecognized custom family and app preference.
    desired = pair[1] if mode == 'dark' else pair[0]
    if desired == current:
        return []
    roots = [Path.home()/'.themes'] + [r/'themes' for r in data_roots()]
    if not all(any((r/name/'gtk-3.0/gtk.css').is_file() for r in roots) for name in pair):
        return ['GTK theme sync skipped: the existing ' + pair[0] + ' light/dark pair is not fully installed.']
    try:
        dbus('org.kde.GtkConfig', '/GtkConfig', 'org.kde.GtkConfig', 'setGtkTheme', 's', desired)
        return []
    except AppearanceError as e:
        return ['Native GTK theme sync unavailable: ' + str(e)]


def reconfigure():
    dbus('org.kde.KWin', '/KWin', 'org.kde.KWin', 'reconfigure')


def decoration(mode):
    _, installed = themes()
    name = installed[mode]
    if not name:
        raise AppearanceError('No verified macOS decoration installed for ' + mode)
    changed = False
    for key, value in {'library': 'org.kde.kwin.aurorae.v2', 'theme': '__aurorae__svg__' + name,
                       'ButtonsOnLeft': 'XIA', 'ButtonsOnRight': ''}.items():
        if get('kwinrc', 'org.kde.kdecoration2', key, None) != value:
            write('kwinrc', 'org.kde.kdecoration2', key, value)
            changed = True
    if changed:
        reconfigure()


def restore_buttons():
    # Toggling off restores only our decoration keys, with conflict protection.
    journal = load_json(state_root() / 'appearance-rollback.json', {'keys': []})
    changed = False
    for e in journal['keys']:
        if e['file'] == 'kwinrc' and e['group'] == 'org.kde.kdecoration2':
            if get(e['file'], e['group'], e['key'], None) == e['after']:
                write(e['file'], e['group'], e['key'], e['before'])
                changed = True
    if changed:
        reconfigure()


def apply(mode=None, sync=None, macos_buttons=None, conflict_choice=None):
    local_only = sync is False and macos_buttons is None
    if not local_only:
        require_session()
    state_root().mkdir(parents=True, exist_ok=True)
    with (state_root() / 'appearance.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        conflicts = drift() if conflict_choice == 'apply' and not local_only else []
        resolve_conflict('keep' if local_only else conflict_choice)
        if conflict_choice == 'keep':
            return status()
        if conflict_choice == 'apply' and not local_only:
            if preferences().get('profileEnabled', False):
                profile = load_json(state_root() / 'appearance-profile.json', {})
                if profile.get('version') == 2:
                    resume_receipted_profile(profile, force=True)
                else:
                    _resume_profile(force=True)
            elif conflicts:
                _resume_profile(force=True, entries=conflicts)
        return _apply(mode, sync, macos_buttons)



def set_csd(enabled):
    require_session()
    if not isinstance(enabled, bool):
        raise AppearanceError('CSD enabled must be a boolean')
    import csd
    with csd._appearance_lock():
        (csd.enable if enabled else csd.disable)()
    return status()


def _apply(mode=None, sync=None, macos_buttons=None):
    prefs = preferences()
    if mode is not None:
        if mode not in ('light', 'dark', 'auto'):
            raise AppearanceError('Appearance mode must be light, dark or auto')
        prefs['mode'] = mode
    if sync is not None:
        if not isinstance(sync, bool):
            raise AppearanceError('sync must be a boolean')
        if sync is False and prefs['sync'] and mode is None and prefs['mode'] != 'auto':
            prefs['mode'] = system_mode()
        prefs['sync'] = sync
    if macos_buttons is not None:
        if not isinstance(macos_buttons, bool):
            raise AppearanceError('macos_buttons must be a boolean')
        prefs['macosButtons'] = macos_buttons
    palettes = dict(prefs.get('colorSchemes', {}))
    current_scheme = get('kdeglobals', 'General', 'ColorScheme')
    if current_scheme and asset('color-schemes/' + current_scheme + '.colors'):
        palettes[system_mode()] = current_scheme
    prefs['colorSchemes'] = palettes
    before = snapshot()
    warnings = []
    try:
        if prefs['sync'] and prefs['mode'] != 'auto' and (mode is not None or sync is True) and prefs['mode'] != system_mode():
            colors, _ = themes()
            scheme = colors[prefs['mode']]
            if not scheme:
                raise AppearanceError('No verified installed ' + prefs['mode'] + ' color scheme is available')
            # KDE's global-theme scheduler can otherwise undo an explicit choice.
            # KConfig --notify informs its existing KConfigWatcher; never load a global theme.
            write('kdeglobals', 'KDE', 'AutomaticLookAndFeel', 'false')
            run(['plasma-apply-colorscheme', scheme])
        if prefs['sync']:
            warnings.extend(gtk_sync(system_mode()))
        if prefs['macosButtons'] and (prefs['sync'] or macos_buttons is True):
            decoration(system_mode())
        elif macos_buttons is False:
            restore_buttons()
        atomic_json(state_root() / 'appearance.json', prefs)
    finally:
        # Also journal a partially failed native operation so recovery remains possible.
        record_delta(before)
    if prefs.get('profileEnabled', False):
        _save_profile()
    result = status()
    result['warnings'].extend(warnings)
    return result


# Receipt scope is deliberately fixed: no caller-provided config or asset paths.
RECEIPT_SCOPES = {
    'apply-gtk-theme.sh': ('kdeglobals', 'gtk-3.0/settings.ini', 'gtk-4.0/settings.ini',
                           '@darkly', '@css3', '@css4'),
    'switchwall.sh': ('@dconf',),
}


def receipt_path(name):
    return {'@darkly': data_roots()[0] / 'color-schemes/Darkly.colors',
            '@css3': config_root() / 'gtk-3.0/gtk.css',
            '@css4': config_root() / 'gtk-4.0/gtk.css'}.get(name, config_root() / name)


def receipt_hash(name):
    if name == '@dconf':
        data = json.dumps(sorted((list(k), v) for k, v in read_config(name).items())).encode()
    else:
        path = receipt_path(name)
        if path.is_symlink():
            raise AppearanceError('Symlinked appearance receipt scope refused')
        data = path.read_bytes() if path.exists() else None
        if data is not None and name in ('@css3', '@css4'):
            import csd
            cleaned, only_managed = csd.strip_managed_import_bytes(data)
            data = None if only_managed else cleaned
    return hashlib.sha256(data).hexdigest() if data is not None else 'absent'


def primary_kde_session():
    return session_owner() and os.environ.get('MACSHELL_NESTED_REFRACTION') != '1' and os.environ.get('WAYLAND_DISPLAY') != 'macshell-refraction-nested'


def profile_key_owned(file, group, key):
    return (file == 'kdeglobals' and (group.startswith(('Colors:', 'ColorEffects:')) or group == 'WM' or
        (group, key) in (('General','ColorScheme'), ('General','ColorSchemeHash'), ('KDE','widgetStyle')))) or (
        file == 'kwinrc' and group == 'org.kde.kdecoration2' and key in ('library','theme','ButtonsOnLeft','ButtonsOnRight')) or (
        file.startswith('gtk-') and key in ('gtk-theme-name','gtk-application-prefer-dark-theme','gtk-decoration-layout')) or (
        file in ('@dconf', '@gtk2', 'xsettingsd/xsettingsd.conf'))


def profile_entries(profile):
    # Exact scoped keyset: receipt-proven generator additions must not leave a
    # mixed palette. Unrelated font/icon/application keys are never deleted.
    entries = list(profile['keys'])
    identities = {(e['file'], e['group'], e['key']) for e in entries}
    identities.update(tuple(k) for k in profile.get('relinquishedKeys', []))
    for file in ('kdeglobals',):
        for (group, key), value in read_config(file).items():
            if (file, group, key) not in identities and profile_key_owned(file, group, key):
                entries.append(dict(file=file, group=group, key=key, before=None, after=None))
    return entries


def capture_profile():
    state_root().mkdir(parents=True, exist_ok=True)
    with (state_root() / 'appearance.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _capture_profile()


def _capture_profile():
    """Explicit private baseline capture; never applies a native setting or enables it."""
    if not primary_kde_session():
        raise AppearanceError('Profile capture requires the primary KDE session')
    entries = []
    for file in FILES:
        values = read_config(file)
        if file in ('kdeglobals', 'kwinrc'):
            inherited = read_ini(config_root() / 'kdedefaults' / file)
            inherited.update(values)
            values = inherited
        for (group, key), value in values.items():
            allowed = profile_key_owned(file, group, key)
            if allowed:
                raw = read_config(file).get((group, key))
                entries.append(dict(file=file, group=group, key=key, before=raw, after=raw, capturedEffective=value))
    assets = {}
    for name in ('@darkly', '@css3', '@css4'):
        path = receipt_path(name)
        digest = receipt_hash(name)
        raw_bytes = path.read_bytes() if digest != 'absent' and path.exists() else None
        if raw_bytes is not None and name in ('@css3', '@css4'):
            import csd
            raw_bytes, _ = csd.strip_managed_import_bytes(raw_bytes)
        assets[name] = dict(sha256=digest, data=base64.b64encode(raw_bytes).decode() if raw_bytes is not None else None)
    writers = {}
    for name in RECEIPT_SCOPES:
        path = config_root() / 'quickshell/inir/scripts/colors' / name
        if path.is_file() and not path.is_symlink():
            writers[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    guard = config_root() / 'quickshell/inir/scripts/lib/macshell-session-guard.sh'
    guard_hash = hashlib.sha256(guard.read_bytes()).hexdigest() if guard.is_file() and not guard.is_symlink() else None
    profile = dict(version=2, profileId=os.urandom(16).hex(), keys=entries, assets=assets, writers=writers, guardSha256=guard_hash)
    atomic_json(state_root() / 'appearance-profile.json', profile)
    return {'ok': True, 'capturedKeys': len(entries), 'capturedAssets': list(assets), 'recognizedWriters': list(writers), 'enabled': False}


def niri_receipt_owner():
    if any(x in os.environ.get('XDG_CURRENT_DESKTOP','').upper().split(':') for x in ('KDE','PLASMA')):
        return False
    runtime = Path(os.environ.get('XDG_RUNTIME_DIR','/nonexistent')).resolve()
    socket = Path(os.environ.get('NIRI_SOCKET','/nonexistent'))
    try:
        if socket.parent.resolve() != runtime or not socket.is_socket() or socket.stat().st_uid != os.getuid():
            return False
        run(['timeout', '2', 'niri', 'msg', 'version'])
        return True
    except (OSError, AppearanceError):
        return False


def writer_receipt(writer, token=None, expected_name=None, expected_sha256=None, expected_mode=None):
    """Called by the audited guard before/after successful Niri writes only."""
    if expected_mode is not None:
        if writer != 'switchwall.sh' or expected_mode not in ('dark', 'light'):
            return {'ok': False}
        values = {('/org/gnome/desktop/interface/', 'gtk-theme'): repr('adw-gtk3-dark' if expected_mode == 'dark' else 'adw-gtk3'),
                  ('/org/gnome/desktop/interface/', 'color-scheme'): repr('prefer-' + expected_mode)}
        expected_name = '@dconf'
        expected_sha256 = hashlib.sha256(json.dumps(sorted((list(k), v) for k, v in values.items())).encode()).hexdigest()
    if writer not in RECEIPT_SCOPES or not niri_receipt_owner() or not preferences().get('profileEnabled'):
        return {'ok': False, 'token': None}
    profile = load_json(state_root() / 'appearance-profile.json', {})
    path = config_root() / 'quickshell/inir/scripts/colors' / writer
    guard = config_root() / 'quickshell/inir/scripts/lib/macshell-session-guard.sh'
    if guard.is_symlink() or not guard.is_file() or hashlib.sha256(guard.read_bytes()).hexdigest() != profile.get('guardSha256'):
        return {'ok': False, 'token': None}
    if path.is_symlink() or not path.is_file():
        return {'ok': False, 'token': None}
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if profile.get('version') != 2 or profile.get('writers',{}).get(writer) != digest:
        return {'ok': False, 'token': None}
    state_root().mkdir(parents=True, exist_ok=True)
    with (state_root() / 'appearance.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = {name: receipt_hash(name) for name in RECEIPT_SCOPES[writer]}
        if token is None:
            token = os.urandom(16).hex()
            atomic_json(state_root() / ('receipt-pending-' + token + '.json'),
                        dict(profileId=profile['profileId'], writer=writer, sha256=digest, before=current))
            return {'ok': True, 'token': token}
        if not re.fullmatch('[0-9a-f]{32}', token):
            return {'ok': False}
        pending_path = state_root() / ('receipt-pending-' + token + '.json')
        pending = load_json(pending_path, {})
        if (pending.get('profileId'), pending.get('writer'), pending.get('sha256')) != (profile['profileId'], writer, digest):
            return {'ok': False}
        if expected_name is not None:
            if expected_name not in RECEIPT_SCOPES[writer] or not re.fullmatch('[0-9a-f]{64}', expected_sha256 or ''):
                return {'ok': False}
            pending.setdefault('expected', {})[expected_name] = expected_sha256
            atomic_json(pending_path, pending)
            return {'ok': True}
        pending_path.unlink(missing_ok=True)
        target = state_root() / 'appearance-niri-receipt.json'
        receipt = load_json(target, {})
        if receipt.get('profileId') != profile['profileId']:
            receipt = dict(version=1, profileId=profile['profileId'], files={})
        for name, after in current.items():
            if after != pending.get('before',{}).get(name) and after == pending.get('expected', {}).get(name):
                receipt['files'][name] = dict(sha256=after, writer=writer, writerSha256=digest)
        atomic_json(target, receipt)
        return {'ok': True}


def receipt_matches(profile):
    try:
        receipt = load_json(state_root() / 'appearance-niri-receipt.json', {})
        if receipt.get('profileId') != profile.get('profileId') or receipt.get('version') != 1:
            return set()
        matches = set()
        for name, item in receipt.get('files',{}).items():
            writer = item.get('writer')
            if name not in RECEIPT_SCOPES.get(writer, ()) or item.get('writerSha256') != profile.get('writers',{}).get(writer):
                continue
            if receipt_hash(name) == item.get('sha256'):
                matches.add(name)
        return matches
    except (AppearanceError, OSError, AttributeError, TypeError):
        return set()


def resume_receipted_profile(profile, force=False):
    """All-or-nothing preflight; unknown/manual edits leave the baseline unapplied."""
    if not primary_kde_session():
        return False
    matches = receipt_matches(profile)
    pending = [e for e in profile_entries(profile) if read_config(e['file']).get((e['group'],e['key'])) != e['after']]
    assets = {name: item for name, item in profile.get('assets',{}).items()
              if name in ('@darkly','@css3','@css4') and receipt_hash(name) != item['sha256']}
    if not force and (any(e['file'] not in matches for e in pending) or any(name not in matches for name in assets)):
        return False
    for name, item in assets.items():
        data = base64.b64decode(item['data'], validate=True) if item['data'] is not None else None
        if (hashlib.sha256(data).hexdigest() if data is not None else 'absent') != item['sha256']:
            raise AppearanceError('Profile asset checksum mismatch')
    # Re-read after preflight, before any mutation. A change invalidates the whole attempt.
    if not force and not ({e['file'] for e in pending} | set(assets)).issubset(receipt_matches(profile)):
        return False
    # Durable session recovery for the exact assets before any writes.
    recovery = {}
    for name in assets:
        path = receipt_path(name)
        recovery[name] = base64.b64encode(path.read_bytes()).decode() if path.exists() else None
    if recovery:
        atomic_json(state_root() / ('appearance-assets-' + profile['profileId'] + '.json'), recovery)
    for name, item in assets.items():
        if not force and name not in receipt_matches(profile):
            return False
        path = receipt_path(name)
        if item['data'] is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            _write_bytes(path, base64.b64decode(item['data'], validate=True))
    before = snapshot()
    owned = {}
    try:
        for file in dict.fromkeys(e['file'] for e in pending):
            validated = read_config(file)
            if not force and file not in receipt_matches(profile):
                return False
            for e in (e for e in pending if e['file'] == file):
                key = (e['group'], e['key'])
                if not force and read_config(file).get(key) != validated.get(key):
                    return False
                write(e['file'], e['group'], e['key'], e['after'])
                owned[(file, *key)] = e['after']
        if pending:
            theme = next((e['after'] for e in pending if (e['file'], e['group'], e['key']) ==
                         ('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name')), None)
            if theme:
                side_effects = {('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name'): theme,
                                ('gtk-4.0/settings.ini', 'Settings', 'gtk-theme-name'): theme,
                                ('@dconf', '/org/gnome/desktop/interface/', 'gtk-theme'): repr(theme),
                                ('xsettingsd/xsettingsd.conf', '', 'Net/ThemeName'): '"' + theme + '"',
                                ('@gtk2', '', 'gtk-theme-name'): '"' + theme + '"'}
                for (file, group, key), desired in side_effects.items():
                    expected = owned.get((file,group,key), before[file].get((group,key)))
                    if read_config(file).get((group,key)) != expected:
                        return False  # A late edit outside pending keys is still a conflict.
                baseline = {(e['file'],e['group'],e['key']):e['after'] for e in profile['keys']}
                if all(baseline.get(key) == value for key,value in side_effects.items()):
                    # Only refresh a deliberately homogeneous captured family.
                    # Mixed/absent toolkit choices must not be homogenized by GtkConfig.
                    owned.update(side_effects)
                    dbus('org.kde.GtkConfig', '/GtkConfig', 'org.kde.GtkConfig', 'setGtkTheme', 's', theme)
            reconfigure()
            run(['dbus-send', '--session', '--type=signal', '/KGlobalSettings',
                 'org.kde.KGlobalSettings.notifyChange', 'int32:0', 'int32:0'])
    finally:
        record_delta(before, owned)
    (state_root() / 'appearance-niri-receipt.json').unlink(missing_ok=True)
    return True


def _save_profile():
    # Keep only keys this integration has actually changed, never whole files.
    old = load_json(state_root() / 'appearance-profile.json', {'keys': []})
    entries = {(e['file'], e['group'], e['key']): e for e in old['keys']}
    if not entries:
        # Explicit opt-in may seed keys owned by the previous installation.
        for e in load_json(state_root() / 'appearance-rollback.json', {'keys': []})['keys']:
            current = read_config(e['file']).get((e['group'], e['key']))
            if current == e['after']:
                entries[(e['file'], e['group'], e['key'])] = e
    for e in load_json(session_journal(), {'keys': []})['keys']:
        if old.get('version') != 2 or read_config(e['file']).get((e['group'], e['key'])) == e['after']:
            entries[(e['file'], e['group'], e['key'])] = e
            old['relinquishedKeys'] = [k for k in old.get('relinquishedKeys', []) if tuple(k) != (e['file'],e['group'],e['key'])]
    old.update(keys=list(entries.values()))
    old.setdefault('version', 1)
    atomic_json(state_root() / 'appearance-profile.json', old)


def set_profile(enabled):
    if not isinstance(enabled, bool):
        raise AppearanceError('profile enabled must be a boolean')
    if enabled:
        require_session()
    state_root().mkdir(parents=True, exist_ok=True)
    with (state_root() / 'appearance.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if enabled:
            resolve_conflict()
            _save_profile()
            journal = load_json(session_journal(), {'keys': []})
            journal['profileStarted'] = True
            atomic_json(session_journal(), journal)
        prefs = preferences()
        prefs['profileEnabled'] = enabled
        atomic_json(state_root() / 'appearance.json', prefs)
    return status()


def _resume_profile(force=False, entries=None):
    if entries is None:
        entries = load_json(state_root() / 'appearance-profile.json', {'keys': []})['keys']
    current = {f: read_config(f) for f in {e['file'] for e in entries}}
    if not force and any(current[e['file']].get((e['group'], e['key'])) not in (e['before'], e['after']) for e in entries):
        return  # Unknown changes are reported by status, never silently replaced.
    pending = [e for e in entries if current[e['file']].get((e['group'], e['key'])) != e['after']]
    if not pending:
        return
    before = snapshot()
    try:
        for e in pending:
            if (e['file'], e['group'], e['key']) == ('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name') and e['after']:
                dbus('org.kde.GtkConfig', '/GtkConfig', 'org.kde.GtkConfig', 'setGtkTheme', 's', e['after'])
        for e in pending:
            write(e['file'], e['group'], e['key'], e['after'])
        reconfigure()
        run(['dbus-send', '--session', '--type=signal', '/KGlobalSettings',
             'org.kde.KGlobalSettings.notifyChange', 'int32:0', 'int32:0'])
    finally:
        record_delta(before)


def resume_profile():
    # Called once per bridge start. Disabled/missing preference is read-only.
    if preferences().get('profileEnabled', False) and primary_kde_session():
        state_root().mkdir(parents=True, exist_ok=True)
        with (state_root() / 'appearance.lock').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            journal = load_json(session_journal(), {'keys': []})
            if not journal.get('profileStarted', False):
                journal['profileStarted'] = True
                atomic_json(session_journal(), journal)
                profile = load_json(state_root() / 'appearance-profile.json', {})
                if profile.get('version') == 2:
                    resume_receipted_profile(profile)
                else:
                    _resume_profile()
    return status()


def reconcile():
    """External events are observation only: never fight another desktop writer."""
    return status()



def migrate_baseline(restore_widget_style=False):
    require_session()
    """Explicit, journaled recovery of audited icons/cursor; never run at startup."""
    state_root().mkdir(parents=True, exist_ok=True)
    warnings = []
    with (state_root() / 'appearance.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        before = snapshot()
        try:
            if not asset('icons/WhiteSur/index.theme'):
                raise AppearanceError('Audited WhiteSur icons are not installed')
            cursor = asset('icons/WhiteSur-cursors/index.theme') or (Path.home() / '.icons/WhiteSur-cursors/index.theme')
            if not cursor.exists():
                raise AppearanceError('Audited WhiteSur-cursors are not installed')
            write('kdeglobals', 'Icons', 'Theme', 'WhiteSur')
            run(['dbus-send', '--session', '--type=signal', '/KGlobalSettings',
                 'org.kde.KGlobalSettings.notifyChange', 'int32:4', 'int32:0'])
            command = ['plasma-apply-cursortheme', 'WhiteSur-cursors']
            size = get('kcminputrc', 'Mouse', 'cursorSize')
            if size.isdigit():
                command.extend(['--size', size])
            run(command)
            if restore_widget_style:
                plugins = [Path('/usr/lib/qt6/plugins/styles/libkvantum.so'), Path('/usr/lib64/qt6/plugins/styles/libkvantum.so')]
                if not any(p.exists() for p in plugins):
                    raise AppearanceError('Kvantum Qt6 style plugin is not installed')
                write('kdeglobals', 'KDE', 'widgetStyle', 'kvantum')
                run(['dbus-send', '--session', '--type=signal', '/KGlobalSettings',
                     'org.kde.KGlobalSettings.notifyChange', 'int32:2', 'int32:0'])
            else:
                warnings.append('Kvantum style was not restored: its separate selected MaterialAdw theme may override the system palette. Native Qt style is preserved.')
        finally:
            record_delta(before)
    result = status()
    result['warnings'].extend(warnings)
    return result


def restore(session_only=False):
    require_session()
    """Undo only keys still equal to our last write; retain subsequent user changes."""
    state_root().mkdir(parents=True, exist_ok=True)
    with (state_root() / 'appearance.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = session_journal() if session_only else state_root() / 'appearance-rollback.json'
        journal = load_json(path, {'keys': []})
        skipped, restored = [], []
        gtk_restore_safe = all(get(e['file'], e['group'], e['key'], None) in (e['before'], e['after']) for e in journal['keys'] if e['file'] in ('gtk-3.0/settings.ini', 'gtk-4.0/settings.ini', '@dconf', '@gtk2', 'xsettingsd/xsettingsd.conf'))
        for e in journal['keys']:
            if gtk_restore_safe and (e['file'], e['group'], e['key']) == ('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name') and e['before'] is not None and get(e['file'], e['group'], e['key'], None) == e['after']:
                dbus('org.kde.GtkConfig', '/GtkConfig', 'org.kde.GtkConfig', 'setGtkTheme', 's', e['before'])
        for e in journal['keys']:
            ident = f"{e['file']} [{e['group']}] {e['key']}"
            if get(e['file'], e['group'], e['key'], None) == e['before']:
                continue
            if get(e['file'], e['group'], e['key'], None) != e['after']:
                skipped.append(ident)
                continue
            write(e['file'], e['group'], e['key'], e['before'])
            restored.append(ident)
        if restored:
            reconfigure()
            # KDE's native palette-change notification after scoped key restoration.
            run(['dbus-send', '--session', '--type=signal', '/KGlobalSettings',
                 'org.kde.KGlobalSettings.notifyChange', 'int32:0', 'int32:0'])
        prefs = preferences()
        prefs['sync'] = False
        prefs['macosButtons'] = False
        atomic_json(state_root() / 'appearance.json', prefs)
        result = dict(ok=True, restored=restored, skipped=skipped)
    if not session_only:
        result['cssRecovery'] = restore_gtk_css()
        result['menuChromeRestore'] = _load_portal_menu_consistency().restore(portal=False, menu_chrome=True)
    return result



def _write_bytes(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.appearance-css-')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(content); f.flush(); os.fsync(f.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary): os.unlink(temporary)


def legacy_css_block(text):
    """Match the entire known iNiR generator, never guess from just a banner."""
    template = (Path(__file__).with_name('legacy-inir-gtk3.css.in')).read_text()
    pieces = []; end = 0; known = set()
    for token in re.finditer(r'\$\{([A-Z_]+)\}', template):
        pieces.append(re.escape(template[end:token.start()]))
        name = token.group(1)
        pieces.append('(?P=' + name + ')' if name in known else '(?P<' + name + '>#[0-9a-fA-F]{3,8})')
        known.add(name); end = token.end()
    pieces.append(re.escape(template[end:]))
    return re.match(''.join(pieces), text)


def migrate_gtk_css():
    """Remove only the recognized generated GTK3 block. Unknown GTK4 CSS remains."""
    require_session()
    state_root().mkdir(parents=True, exist_ok=True)
    with (state_root() / 'appearance.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = config_root() / 'gtk-3.0/gtk.css'
        if path.is_symlink():
            raise AppearanceError('Refusing symlinked user CSS; inspect its owner/source first')
        if not path.exists(): return {'ok': True, 'changed': False, 'reason': 'No GTK3 user CSS'}
        before = path.read_bytes(); text = before.decode('utf-8')
        match = legacy_css_block(text)
        if not match:
            return {'ok': True, 'changed': False, 'reason': 'No exact recognized iNiR-generated block; custom CSS preserved'}
        after = text[match.end():].encode('utf-8')
        journal_path = state_root() / 'gtk-css-rollback.json'
        if journal_path.exists():
            prior = load_json(journal_path, {})
            if prior.get('afterSha256') != hashlib.sha256(before).hexdigest():
                raise AppearanceError('An earlier CSS migration exists; preserve its recovery before a second migration')
        journal = dict(version=1, file='gtk-3.0/gtk.css', beforeBase64=base64.b64encode(before).decode(),
                       beforeSha256=hashlib.sha256(before).hexdigest(), afterSha256=hashlib.sha256(after).hexdigest(),
                       removedBytes=match.end(), provenance='Exact legacy-inir-gtk3.css.in generated structure with consistent color substitutions')
        # Recovery is durable before touching the CSS; compare again immediately.
        atomic_json(journal_path, journal)
        if path.read_bytes() != before: raise AppearanceError('CSS changed concurrently; no migration applied')
        _write_bytes(path, after)
        return {'ok': True, 'changed': True, 'file': str(path), 'removedBytes': match.end(),
                'preservedBytes': len(after), 'backup': str(journal_path),
                'warnings': ['GTK4 custom stylesheet provenance is not exact; it remains unchanged. Existing GTK applications may require restart to reload user CSS.']}


def restore_gtk_css():
    require_session()
    state_root().mkdir(parents=True, exist_ok=True)
    with (state_root() / 'appearance.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        journal = load_json(state_root() / 'gtk-css-rollback.json', None)
        if journal is None: return {'ok': True, 'restored': False}
        if journal.get('file') != 'gtk-3.0/gtk.css': raise AppearanceError('Unexpected CSS recovery scope')
        path = config_root() / journal['file']
        if path.is_symlink(): raise AppearanceError('Refusing changed/symlinked CSS')
        current = path.read_bytes() if path.exists() else b''
        before = base64.b64decode(journal['beforeBase64'], validate=True)
        if hashlib.sha256(before).hexdigest() != journal['beforeSha256']: raise AppearanceError('CSS recovery checksum mismatch')
        if hashlib.sha256(current).hexdigest() == journal['beforeSha256']: return {'ok': True, 'restored': False, 'reason': 'Already restored'}
        if hashlib.sha256(current).hexdigest() != journal['afterSha256']:
            return {'ok': True, 'restored': False, 'skipped': str(path), 'reason': 'Later user CSS edits preserved'}
        _write_bytes(path, before)
        return {'ok': True, 'restored': True, 'file': str(path)}


def _load_portal_menu_consistency():
    import importlib.util
    import sys
    mod = sys.modules.get('portal_menu_consistency')
    if mod is not None:
        return mod
    import importlib.util
    helper_path = Path(__file__).resolve().with_name('portal_menu_consistency.py')
    spec = importlib.util.spec_from_file_location('portal_menu_consistency', helper_path)
    if spec is None or spec.loader is None:
        raise AppearanceError(f'Unable to load {helper_path}')
    mod = importlib.util.module_from_spec(spec)
    sys.modules['portal_menu_consistency'] = mod
    spec.loader.exec_module(mod)
    return mod


def consistency_status():
    return _load_portal_menu_consistency().status()


def portal_enable():
    return _load_portal_menu_consistency().enable_portal()


def portal_restore():
    return _load_portal_menu_consistency().restore(portal=True, menu_chrome=False)


def menu_chrome_enable():
    return _load_portal_menu_consistency().enable_menu_chrome()


def menu_chrome_restore():
    return _load_portal_menu_consistency().restore(portal=False, menu_chrome=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=[
        'status', 'apply', 'reconcile', 'restore', 'restore-session',
        'migrate_baseline', 'migrate_gtk_css', 'restore_gtk_css',
        'capture_profile', 'writer_receipt',
        'consistency-status', 'portal-enable', 'portal-restore',
        'menu-chrome-enable', 'menu-chrome-restore',
    ])
    p.add_argument('--mode', choices=['light', 'dark', 'auto'])
    p.add_argument('--sync', choices=['true', 'false'])
    p.add_argument('--macos-buttons', choices=['true', 'false'])
    p.add_argument('--conflict-choice', choices=['keep', 'apply'])
    p.add_argument('--writer', choices=list(RECEIPT_SCOPES))
    p.add_argument('--token')
    p.add_argument('--expected-name')
    p.add_argument('--expected-sha256')
    p.add_argument('--expected-mode', choices=['dark', 'light'])
    args = p.parse_args()
    try:
        if args.action == 'writer_receipt':
            print(json.dumps(writer_receipt(args.writer, args.token, args.expected_name, args.expected_sha256, args.expected_mode)))
            return 0
        action_map = {
            'consistency-status': consistency_status,
            'portal-enable': portal_enable,
            'portal-restore': portal_restore,
            'menu-chrome-enable': menu_chrome_enable,
            'menu-chrome-restore': menu_chrome_restore,
        }
        if args.action in action_map:
            print(json.dumps(action_map[args.action]()))
            return 0
        value = apply(args.mode, None if args.sync is None else args.sync == 'true',
                      None if args.macos_buttons is None else args.macos_buttons == 'true', args.conflict_choice) if args.action == 'apply' else (restore(session_only=True) if args.action == 'restore-session' else globals()[args.action]())
        print(json.dumps(value))
        return 0
    except (AppearanceError, OSError, ValueError) as error:
        print(json.dumps({'ok': False, 'error': str(error)}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
