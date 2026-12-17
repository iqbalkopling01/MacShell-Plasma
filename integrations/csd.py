#!/usr/bin/env python3
"""Install and enforce reversible native GTK3/GTK4 traffic-light captions in KDE sessions.

Never edits browser profiles/launchers and never mutates non-KDE sessions (Niri/Hyprland).
"""
from __future__ import annotations
import argparse
import configparser
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import appearance

PAIRS = {'macshell-gtk': 'adw-gtk3', 'macshell-gtk-dark': 'adw-gtk3-dark'}
POLICY_DIRS = tuple(Path(p) for p in ('/etc/opt/chrome/policies/managed', '/etc/chromium/policies/managed', '/etc/helium/policies/managed'))
SOURCE = Path(__file__).resolve().parent.parent / 'newthemes'
BUTTON_LAYOUT = 'close,minimize,maximize:'
MANAGED_CSS_NAME = 'macshell-traffic-lights.css'
MANAGED_IMPORT_LINE = '@import url("macshell-traffic-lights.css"); /* macshell-plasma-csd */'
_LOCK_LOCAL = threading.local()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def destination():
    return Path(os.environ.get('XDG_DATA_HOME', str(Path.home()/'.local/share'))) / 'themes'


@contextmanager
def _appearance_lock():
    if getattr(_LOCK_LOCAL, 'held', False):
        yield
        return
    appearance.state_root().mkdir(parents=True, exist_ok=True)
    with (appearance.state_root()/'appearance.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _LOCK_LOCAL.held = True
        try:
            yield
        finally:
            _LOCK_LOCAL.held = False


def base_path(name):
    roots = [Path.home()/'.themes', destination(), Path('/usr/local/share/themes'), Path('/usr/share/themes')]
    for root in roots:
        path = root/name
        if all((path/f'gtk-{v}/gtk.css').is_file() for v in ('3.0', '4.0')):
            return path.resolve()
    raise appearance.AppearanceError('Required GTK3/GTK4 base theme not found: ' + name)


def validate_source():
    required = ['index.theme', 'gtk-4.0/palette.css', 'COPYING.adw-gtk3', 'THIRD_PARTY_NOTICES']
    for version in ('3.0', '4.0'):
        required.extend(f'gtk-{version}/{name}' for name in ('gtk.css', 'gtk-dark.css'))
        required.extend(f'gtk-{version}/assets/{action}-{state}.svg'
                        for action in ('close', 'minimize', 'maximize', 'restore')
                        for state in ('normal', 'hover', 'active', 'backdrop'))
    missing = [str(SOURCE/name/relative) for name in PAIRS for relative in required
               if not (SOURCE/name/relative).is_file() or (SOURCE/name/relative).stat().st_size == 0]
    if missing:
        raise appearance.AppearanceError('Incomplete CSD theme package; no theme selected. Missing/empty: ' + ', '.join(missing))


def _atomic_write_bytes(path: Path, data: bytes, mode: int = 0o644) -> bool:
    if path.is_symlink():
        raise appearance.AppearanceError('Refusing symlinked GTK path: ' + str(path))
    if path.is_file() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.csd-')
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return True


def strip_managed_import_bytes(raw: bytes) -> tuple[bytes, bool]:
    """Remove only our managed @import line from gtk.css bytes.

    Returns (cleaned_bytes, only_managed) where only_managed is True iff the
    file consisted solely of our managed import line.
    """
    text = raw.decode('utf-8', errors='surrogateescape')
    lines = text.splitlines(keepends=True)
    kept = [line for line in lines if line.strip() != MANAGED_IMPORT_LINE]
    if len(kept) == len(lines):
        return raw, False
    cleaned = ''.join(kept)
    only_managed = cleaned.strip() == ''
    return cleaned.encode('utf-8', errors='surrogateescape'), only_managed


def _user_traffic_light_css(version: str, theme_name: str) -> bytes:
    assets_dir = (destination() / theme_name / f'gtk-{version}/assets').resolve()
    assets_uri = assets_dir.as_uri()
    source_css = (destination() / theme_name / f'gtk-{version}/gtk.css').read_text(encoding='utf-8')
    rules = [
        '/* Managed by MacShell Plasma CSD integration. Removed on csd disable / uninstall. */',
    ]
    for line in source_css.splitlines():
        if line.startswith('@import ') or line.startswith('/*'):
            continue
        rules.append(line.replace('url("assets/', f'url("{assets_uri}/'))
    return ('\n'.join(rules) + '\n').encode('utf-8')


def _apply_user_css(theme_name: str, state: dict) -> bool:
    changed = False
    meta = state.setdefault('userCss', {})
    for version in ('3.0', '4.0'):
        gtk_dir = appearance.config_root() / f'gtk-{version}'
        helper_path = gtk_dir / MANAGED_CSS_NAME
        gtk_css = gtk_dir / 'gtk.css'
        if gtk_css.is_symlink():
            raise appearance.AppearanceError('Refusing symlinked user GTK CSS: ' + str(gtk_css))
        if version not in meta:
            existed = gtk_css.exists()
            raw_initial = gtk_css.read_bytes() if existed else b''
            meta[version] = {
                'existed': existed,
                'hadTrailingNewline': (not existed) or raw_initial.endswith(b'\n') or len(raw_initial) == 0,
            }
        if _atomic_write_bytes(helper_path, _user_traffic_light_css(version, theme_name)):
            changed = True
        current_raw = gtk_css.read_bytes() if gtk_css.exists() else b''
        current_text = current_raw.decode('utf-8', errors='surrogateescape')
        lines = current_text.splitlines(keepends=True)
        non_empty = [ln.strip() for ln in lines if ln.strip()]
        if non_empty and non_empty[-1] == MANAGED_IMPORT_LINE and sum(1 for ln in lines if ln.strip() == MANAGED_IMPORT_LINE) == 1:
            continue
        kept = [ln for ln in lines if ln.strip() != MANAGED_IMPORT_LINE]
        base_text = ''.join(kept)
        if gtk_css.exists() and kept:
            meta[version]['existed'] = True
            meta[version]['hadTrailingNewline'] = base_text.endswith('\n')
        if base_text and not base_text.endswith('\n'):
            new_text = base_text + '\n' + MANAGED_IMPORT_LINE + '\n'
        else:
            new_text = base_text + MANAGED_IMPORT_LINE + '\n'
        if _atomic_write_bytes(gtk_css, new_text.encode('utf-8', errors='surrogateescape')):
            changed = True
    return changed


def _unapply_user_css(state: dict) -> bool:
    changed = False
    meta = state.get('userCss', {})
    for version in ('3.0', '4.0'):
        gtk_dir = appearance.config_root() / f'gtk-{version}'
        helper_path = gtk_dir / MANAGED_CSS_NAME
        gtk_css = gtk_dir / 'gtk.css'
        if helper_path.exists() and not helper_path.is_symlink():
            helper_path.unlink()
            changed = True
        if gtk_css.exists() and not gtk_css.is_symlink():
            raw = gtk_css.read_bytes()
            cleaned, only_managed = strip_managed_import_bytes(raw)
            if cleaned != raw:
                info = meta.get(version, {})
                if only_managed and not info.get('existed', True):
                    gtk_css.unlink()
                else:
                    if not info.get('hadTrailingNewline', True) and cleaned.endswith(b'\n'):
                        cleaned = cleaned[:-1]
                    _atomic_write_bytes(gtk_css, cleaned)
                changed = True
    state.pop('userCss', None)
    return changed


def _update_gtk_ini(rel_path: str, updates: dict[str, str | None]) -> bool:
    path = appearance.config_root() / rel_path
    if path.is_symlink():
        raise appearance.AppearanceError('Refusing symlinked GTK settings: ' + str(path))
    parser = configparser.RawConfigParser(strict=False, delimiters=('=',), interpolation=None)
    parser.optionxform = str
    if path.exists():
        parser.read(path, encoding='utf-8')
    if not parser.has_section('Settings'):
        if all(v is None for v in updates.values()):
            return False
        parser.add_section('Settings')
    dirty = False
    for key, value in updates.items():
        current = parser.get('Settings', key, fallback=None)
        if value is None:
            if current is not None:
                parser.remove_option('Settings', key)
                dirty = True
        elif current != value:
            parser.set('Settings', key, value)
            dirty = True
    if not dirty:
        return False
    lines = []
    for section in parser.sections():
        lines.append(f'[{section}]\n')
        for k, v in parser.items(section):
            lines.append(f'{k}={v}\n')
    return _atomic_write_bytes(path, ''.join(lines).encode('utf-8'))


def _dconf_read(key: str) -> str:
    try:
        return appearance.run(['dconf', 'read', key])
    except appearance.AppearanceError:
        return ''


def _dconf_write(key: str, value: str | None) -> bool:
    current = _dconf_read(key)
    target = value or ''
    if current == target:
        return False
    try:
        if value is None or value == '':
            appearance.run(['dconf', 'reset', key])
        else:
            appearance.run(['dconf', 'write', key, value])
        return True
    except appearance.AppearanceError:
        return False


def _update_raw_key(path: Path, key: str, separator: str, value: str | None) -> bool:
    if not path.exists() or path.is_symlink():
        return False
    text = path.read_text(encoding='utf-8', errors='surrogateescape')
    lines = text.splitlines(keepends=True)
    pattern = re.compile(r'^' + re.escape(key) + r'(?:\s+|=)(.*)$')
    current = None
    for line in lines:
        m = pattern.match(line.rstrip('\r\n'))
        if m:
            current = m.group(1)
    if current == value:
        return False
    kept = [line for line in lines if not pattern.match(line.rstrip('\r\n'))]
    if value is not None:
        if kept and not kept[-1].endswith('\n'):
            kept[-1] += '\n'
        kept.append(f'{key}{separator}{value}\n')
    return _atomic_write_bytes(path, ''.join(kept).encode('utf-8', errors='surrogateescape'))


def wanted() -> bool:
    state_path = appearance.state_root() / 'csd-state.json'
    if state_path.exists():
        state = appearance.load_json(state_path, {})
        return state.get('enabled', True) is not False
    return appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name') in PAIRS


def _capture_baseline(state: dict) -> bool:
    dirty = False
    current = appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name')
    if current and current not in PAIRS and state.get('previousTheme') != current and 'previousTheme' not in state:
        state['previousTheme'] = current
        dirty = True
    for field, file, key in (
        ('previousLayout3', 'gtk-3.0/settings.ini', 'gtk-decoration-layout'),
        ('previousLayout4', 'gtk-4.0/settings.ini', 'gtk-decoration-layout'),
    ):
        if field not in state and (appearance.config_root() / file).exists():
            val = appearance.get(file, 'Settings', key, None)
            state[field] = val if val != '' else None
            dirty = True
    if 'previousDconfTheme' not in state:
        val = _dconf_read('/org/gnome/desktop/interface/gtk-theme')
        if val not in ("'macshell-gtk'", "'macshell-gtk-dark'"):
            state['previousDconfTheme'] = val
            dirty = True
    if 'previousDconfButtonLayout' not in state:
        state['previousDconfButtonLayout'] = _dconf_read('/org/gnome/desktop/wm/preferences/button-layout')
        dirty = True
    return dirty


def _enforce_state(state: dict, *, target_mode: str | None = None, strict_dbus: bool = False) -> bool:
    changed = False
    if not all((destination()/n/'gtk-3.0/gtk.css').is_file() and (destination()/n/'gtk-4.0/gtk.css').is_file() for n in PAIRS):
        install()
        changed = True
    mode = target_mode if target_mode in ('dark', 'light') else appearance.system_mode()
    theme = 'macshell-gtk-dark' if mode == 'dark' else 'macshell-gtk'
    prefer_dark = 'true' if mode == 'dark' else 'false'
    color_scheme = "'prefer-dark'" if mode == 'dark' else "'prefer-light'"

    cur3 = appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name')
    cur4 = appearance.get('gtk-4.0/settings.ini', 'Settings', 'gtk-theme-name')
    if strict_dbus or cur3 != theme or cur4 != theme:
        try:
            appearance.dbus('org.kde.GtkConfig', '/GtkConfig', 'org.kde.GtkConfig', 'setGtkTheme', 's', theme)
            if cur3 != theme or cur4 != theme:
                changed = True
        except appearance.AppearanceError:
            if strict_dbus:
                raise

    ini_updates = {
        'gtk-theme-name': theme,
        'gtk-decoration-layout': BUTTON_LAYOUT,
        'gtk-application-prefer-dark-theme': prefer_dark,
    }
    if _update_gtk_ini('gtk-3.0/settings.ini', ini_updates):
        changed = True
    if _update_gtk_ini('gtk-4.0/settings.ini', ini_updates):
        changed = True
    if _dconf_write('/org/gnome/desktop/interface/gtk-theme', f"'{theme}'"):
        changed = True
    if _dconf_write('/org/gnome/desktop/wm/preferences/button-layout', f"'{BUTTON_LAYOUT}'"):
        changed = True
    if _dconf_write('/org/gnome/desktop/interface/color-scheme', color_scheme):
        changed = True
    xsettings = appearance.config_root() / 'xsettingsd/xsettingsd.conf'
    if _update_raw_key(xsettings, 'Net/ThemeName', ' ', f'"{theme}"'):
        changed = True
    if _update_raw_key(xsettings, 'Gtk/DecorationLayout', ' ', f'"{BUTTON_LAYOUT}"'):
        changed = True
    gtk2 = Path(os.environ.get('HOME', str(Path.home()))) / '.gtkrc-2.0'
    if _update_raw_key(gtk2, 'gtk-theme-name', '=', f'"{theme}"'):
        changed = True
    if _apply_user_css(theme, state):
        changed = True
    return changed


def refresh_selected_theme(selected):
    """Invalidate GTK's cached CSS after an owned update; always attempt restoration."""
    appearance.require_session()
    alternate = next(name for name in PAIRS if name != selected)
    errors = []
    def select(theme, restoring=False):
        before = None
        try:
            before = appearance.snapshot()
        except Exception as error:
            errors.append('Snapshot failed: ' + str(error))
            if not restoring:
                return
        try:
            appearance.dbus('org.kde.GtkConfig', '/GtkConfig', 'org.kde.GtkConfig', 'setGtkTheme', 's', theme)
        except Exception as error:
            prefix = 'Restoring original GTK theme ' + selected + ' failed: ' if restoring else 'Reload transition failed: '
            errors.append(prefix + str(error))
        finally:
            if before is not None:
                try:
                    appearance.record_delta(before)
                except Exception as error:
                    errors.append('Theme transition journal failed: ' + str(error))
    try:
        select(alternate)
    finally:
        select(selected, restoring=True)
    if errors:
        raise appearance.AppearanceError('CSD assets updated, but native GTK cache refresh failed: ' + '; '.join(errors))


def install():
    """Add only owned files; refuse conflicting existing content, preserve updates for rollback."""
    validate_source()
    journal_path = appearance.state_root()/'csd-assets.json'
    journal = appearance.load_json(journal_path, {'version': 1, 'files': {}})
    planned = []
    changed_owned = False
    for name, base in PAIRS.items():
        base = base_path(base)
        for source in sorted((SOURCE/name).rglob('*')):
            if not source.is_file(): continue
            target = destination()/name/source.relative_to(SOURCE/name)
            data = source.read_bytes().replace(b'@BASE@', base.as_uri().encode())
            previous = journal['files'].get(str(target))
            if target.exists() and (not previous or digest(target) != previous['sha256']):
                raise appearance.AppearanceError('Refusing to overwrite unowned/modified CSD asset: ' + str(target))
            if previous and target.is_file() and target.read_bytes() != data:
                changed_owned = True
            planned.append((target, data))
    for target, data in planned:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix='.csd-')
        os.fchmod(fd, 0o644)
        with os.fdopen(fd, 'wb') as f: f.write(data)
        os.replace(tmp, target)
        journal['files'][str(target)] = {'sha256': digest(target)}
        appearance.atomic_json(journal_path, journal)
    selected = appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name') if changed_owned else None
    refreshed = changed_owned and selected in PAIRS and appearance.session_owner()
    if refreshed:
        refresh_selected_theme(selected)
    return {'installed': list(PAIRS), 'directory': str(destination()), 'cacheRefreshed': refreshed}


def enable():
    appearance.require_session()
    install()
    before = appearance.snapshot()
    current = appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name')
    state_path = appearance.state_root()/'csd-state.json'
    state = appearance.load_json(state_path, {})
    if current and current not in PAIRS:
        state['previousTheme'] = current
    _capture_baseline(state)
    state['enabled'] = True
    try:
        _enforce_state(state, strict_dbus=False)
        appearance.atomic_json(state_path, state)
    finally:
        appearance.record_delta(before)
    return status()


def _sync_session_unlocked(auto_enable: bool = False, target_mode: str | None = None) -> dict:
    desktops = os.environ.get('XDG_CURRENT_DESKTOP', '').upper().split(':')
    if 'KDE' not in desktops or not appearance.primary_kde_session():
        return {'ok': True, 'changed': False, 'skipped': 'non-kde'}
    state_path = appearance.state_root() / 'csd-state.json'
    state = appearance.load_json(state_path, {})
    if auto_enable and state.get('enabled') is not False:
        if not appearance.preferences().get('macosButtons', True):
            return {'ok': True, 'changed': False, 'skipped': 'macos-buttons-disabled'}
        _capture_baseline(state)
        if state.get('enabled') is not True:
            state['enabled'] = True
            appearance.atomic_json(state_path, state)
    if not wanted():
        return {'ok': True, 'changed': False, 'skipped': 'csd-disabled'}
    state_dirty = _capture_baseline(state)
    if state.get('enabled') is not True:
        state['enabled'] = True
        state_dirty = True
    changed = _enforce_state(state, target_mode=target_mode, strict_dbus=False)
    if changed or state_dirty:
        appearance.atomic_json(state_path, state)
    return {'ok': True, 'changed': changed, 'csdEnabled': status()['csdEnabled']}


def sync_session(auto_enable: bool = False, target_mode: str | None = None) -> dict:
    desktops = os.environ.get('XDG_CURRENT_DESKTOP', '').upper().split(':')
    if 'KDE' not in desktops or not appearance.primary_kde_session():
        return {'ok': True, 'changed': False, 'skipped': 'non-kde'}
    with _appearance_lock():
        return _sync_session_unlocked(auto_enable=auto_enable, target_mode=target_mode)


def status():
    selected = appearance.get('gtk-3.0/settings.ini','Settings','gtk-theme-name')
    blocked = []
    for directory in POLICY_DIRS:
        for path in sorted(directory.glob('*.json')):
            try:
                policy = json.loads(path.read_text())
                if isinstance(policy, dict) and 'BrowserThemeColor' in policy:
                    blocked.append(str(path))
            except (OSError, ValueError):
                pass
    return {'csdEnabled': selected in PAIRS,
            'csdStatus': 'Native GTK caption theme selected. GTK3/GTK4, Electron and Chromium/Helium CSD traffic lights active.' if selected in PAIRS else 'Native GTK caption theme is not selected.',
            'chromeThemePolicyBlocked': bool(blocked), 'chromeThemePolicyFiles': blocked,
            'chromeStatus': 'Chrome BrowserThemeColor policy blocks GTK caption styling.' if blocked else 'No conflicting managed BrowserThemeColor policy detected.',
            'csdInstalled': all((destination()/n/'gtk-3.0/gtk.css').exists() for n in PAIRS)}


def disable():
    state_path = appearance.state_root()/'csd-state.json'
    state = appearance.load_json(state_path, {})
    current = appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name')
    if current not in PAIRS:
        if state:
            _unapply_user_css(state)
            state['enabled'] = False
            appearance.atomic_json(state_path, state)
        return status()  # A later user selection is preserved.
    appearance.require_session()
    previous = state.get('previousTheme')
    if not previous or previous in PAIRS:
        raise appearance.AppearanceError('No previous GTK theme recorded; choose a GTK theme in KDE Appearance.')
    before = appearance.snapshot()
    try:
        _unapply_user_css(state)
        if (appearance.config_root() / 'gtk-3.0/settings.ini').exists():
            updates3 = {'gtk-theme-name': previous}
            if 'previousLayout3' in state:
                updates3['gtk-decoration-layout'] = state['previousLayout3']
            _update_gtk_ini('gtk-3.0/settings.ini', updates3)
        if (appearance.config_root() / 'gtk-4.0/settings.ini').exists():
            updates4 = {'gtk-theme-name': previous}
            if 'previousLayout4' in state:
                updates4['gtk-decoration-layout'] = state['previousLayout4']
            _update_gtk_ini('gtk-4.0/settings.ini', updates4)
        if 'previousDconfTheme' in state:
            _dconf_write('/org/gnome/desktop/interface/gtk-theme', state['previousDconfTheme'] or f"'{previous}'")
        if 'previousDconfButtonLayout' in state:
            _dconf_write('/org/gnome/desktop/wm/preferences/button-layout', state['previousDconfButtonLayout'] or None)
        xsettings = appearance.config_root() / 'xsettingsd/xsettingsd.conf'
        _update_raw_key(xsettings, 'Net/ThemeName', ' ', f'"{previous}"')
        gtk2 = Path(os.environ.get('HOME', str(Path.home()))) / '.gtkrc-2.0'
        _update_raw_key(gtk2, 'gtk-theme-name', '=', f'"{previous}"')
        try:
            appearance.dbus('org.kde.GtkConfig', '/GtkConfig', 'org.kde.GtkConfig', 'setGtkTheme', 's', previous)
        except appearance.AppearanceError:
            if not (appearance.config_root() / 'gtk-3.0/settings.ini').exists():
                raise
        state['enabled'] = False
        appearance.atomic_json(state_path, state)
    finally:
        appearance.record_delta(before)
    return status()


def remove():
    """Restore appearance first with disable / appearance.py restore, then remove unchanged owned assets."""
    selected = appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name')
    if selected in PAIRS:
        raise appearance.AppearanceError('Restore/select a different GTK theme before removing active CSD assets')
    path = appearance.state_root()/'csd-assets.json'
    journal = appearance.load_json(path, {'version': 1, 'files': {}})
    retained = {}
    for name, entry in journal['files'].items():
        target = Path(name)
        if not target.is_relative_to(destination()) or target.parts[len(destination().parts)] not in PAIRS:
            raise appearance.AppearanceError('Invalid asset journal scope')
        if target.exists() and digest(target) != entry['sha256']:
            retained[name] = entry
        else:
            target.unlink(missing_ok=True)
    for pair_name in PAIRS:
        root = destination() / pair_name
        if root.is_dir():
            for subdir in sorted(root.rglob('*'), reverse=True):
                if subdir.is_dir() and not any(subdir.iterdir()):
                    subdir.rmdir()
            if not any(root.iterdir()):
                root.rmdir()
    appearance.atomic_json(path, {'version': 1, 'files': retained})
    return {'retainedModifiedFiles': list(retained)}


def cleanup_for_uninstall() -> dict:
    """Reversibly disable active CSD traffic lights, restore user CSS/theme, and remove owned assets."""
    with _appearance_lock():
        state_path = appearance.state_root() / 'csd-state.json'
        state = appearance.load_json(state_path, {})
        current = appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name')
        if current in PAIRS:
            previous = state.get('previousTheme') or ('adw-gtk3-dark' if appearance.system_mode() == 'dark' else 'adw-gtk3')
            if not state.get('previousTheme'):
                state['previousTheme'] = previous
                appearance.atomic_json(state_path, state)
            if appearance.session_owner():
                disable()
            else:
                _unapply_user_css(state)
                if (appearance.config_root() / 'gtk-3.0/settings.ini').exists():
                    _update_gtk_ini('gtk-3.0/settings.ini', {'gtk-theme-name': previous})
                if (appearance.config_root() / 'gtk-4.0/settings.ini').exists():
                    _update_gtk_ini('gtk-4.0/settings.ini', {'gtk-theme-name': previous})
                state['enabled'] = False
                appearance.atomic_json(state_path, state)
        elif state:
            _unapply_user_css(state)
            state['enabled'] = False
            appearance.atomic_json(state_path, state)
        removed = remove() if (appearance.state_root() / 'csd-assets.json').exists() else {'retainedModifiedFiles': []}
        return {'ok': True, **removed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['install', 'enable', 'disable', 'remove', 'status', 'sync', 'cleanup'])
    parser.add_argument('--auto-enable', action='store_true')
    args = parser.parse_args()
    try:
        if args.action == 'status':
            result = status()
        elif args.action == 'sync':
            result = sync_session(auto_enable=args.auto_enable)
        elif args.action == 'cleanup':
            result = cleanup_for_uninstall()
        else:
            # Library callers hold this lock already; only CLI dispatch acquires it.
            with _appearance_lock():
                result = globals()[args.action]()
        print(json.dumps(result, indent=2))
    except (appearance.AppearanceError, OSError) as error:
        parser.exit(1, str(error)+'\n')

if __name__ == '__main__': main()
