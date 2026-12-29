#!/usr/bin/env python3
"""Isolated HOME tests: never reach the live session D-Bus or apply a real palette."""
import configparser
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import appearance as a


def emulate_kwriteconfig6(argv):
    """Test-only KConfig INI writer used only when headless CI lacks kwriteconfig6."""
    file_path, groups, key, delete, value = None, [], None, False, None
    i = 1
    while i < len(argv):
        arg = argv[i]
        if arg == '--file':
            file_path = Path(argv[i + 1]); i += 2
        elif arg == '--group':
            groups.append(argv[i + 1]); i += 2
        elif arg == '--key':
            key = argv[i + 1]; i += 2
        elif arg == '--type':
            i += 2
        elif arg == '--notify':
            i += 1
        elif arg == '--delete':
            delete = True; i += 1
        else:
            value = arg; i += 1
    section = ']['.join(groups)
    parser = configparser.RawConfigParser(strict=False, delimiters=('=',), interpolation=None)
    parser.optionxform = str
    if file_path.exists():
        parser.read(file_path, encoding='utf-8')
    if delete:
        if parser.has_section(section):
            parser.remove_option(section, key)
            if not parser.options(section):
                parser.remove_section(section)
    else:
        if not parser.has_section(section):
            parser.add_section(section)
        parser.set(section, key, value)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open('w', encoding='utf-8') as handle:
        parser.write(handle, space_around_delimiters=False)


def _synthetic_niri_kdeglobals_bytes():
    palette_keys = (
        'BackgroundAlternate', 'BackgroundNormal', 'DecorationFocus', 'DecorationHover',
        'ForegroundActive', 'ForegroundInactive', 'ForegroundLink', 'ForegroundNegative',
        'ForegroundNeutral', 'ForegroundNormal', 'ForegroundPositive', 'ForegroundVisited',
    )
    palette_sections = (
        'Colors:Button', 'Colors:Selection', 'Colors:Tooltip', 'Colors:View',
        'Colors:Window', 'Colors:Complementary', 'Colors:Header',
        'Colors:Header][Inactive', 'Colors:Menu',
    )
    lines = [
        '# Synthetic values; exact generate_kdeglobals section/key structure.',
        '# Audited writer SHA256 59472cdfe2964bd43b9ab61c71ea23fab0febbadf0bc8ccede746969607d077a',
        '[ColorEffects:Disabled]',
        'Color=#345678', 'ColorAmount=0.5', 'ColorEffect=3',
        'ContrastAmount=0', 'ContrastEffect=0', 'IntensityAmount=0', 'IntensityEffect=0', '',
        '[ColorEffects:Inactive]',
        'ChangeSelectionColor=true', 'Color=#345678', 'ColorAmount=0.025', 'ColorEffect=0',
        'ContrastAmount=0.1', 'ContrastEffect=0', 'Enable=false',
        'IntensityAmount=0', 'IntensityEffect=0', '',
    ]
    for section in palette_sections:
        lines.append(f'[{section}]')
        lines.extend(f'{key}=#345678' for key in palette_keys)
        lines.append('')
    lines.extend([
        '[General]', 'font=FixtureFont,11', 'ColorScheme=Darkly', '',
        '[Icons]', 'Theme=FixtureIcons', '',
        '[KDE]', 'widgetStyle=Darkly', '',
        '[WM]',
        'activeBackground=#345678', 'activeBlend=#345678', 'activeForeground=#345678',
        'inactiveBackground=#345678', 'inactiveBlend=#345678', 'inactiveForeground=#345678',
    ])
    return ('\n'.join(lines) + '\n').encode('utf-8')


class AppearanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {'HOME': str(self.root), 'XDG_CONFIG_HOME': str(self.root/'config'),
            'XDG_DATA_HOME': str(self.root/'data'), 'XDG_DATA_DIRS': str(self.root/'system'),
            'MACSHELL_PLASMA_CONFIG_DIR': str(self.root/'state')})
        self.env.start()
        self.root.joinpath('config').mkdir()
        self.root.joinpath('config/kdeglobals').write_text('[General]\nColorScheme=Original\nfont=Keep Me\n[Colors:Window]\nBackgroundNormal=239,240,241\n[KDE]\nAutomaticLookAndFeel=true\n')
        self.root.joinpath('config/kwinrc').write_text('[org.kde.kdecoration2]\nlibrary=old\ntheme=old-theme\nBorderSize=Large\n[Unrelated]\nKeep=42\n')
        for scheme in ['WhiteSur', 'WhiteSurDark']:
            path = self.root/f'data/color-schemes/{scheme}.colors'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        for theme in ['McSur-dark', 'WhiteSur']:
            for file in ['decoration.svg','close.svg','minimize.svg','maximize.svg']:
                path = self.root/f'data/aurorae/themes/{theme}/{file}'
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
        self.calls = []
        self.runner = patch.object(a, 'run', side_effect=self.command)
        self.runner.start()
        self.owner = patch.object(a, "session_owner", return_value=True)
        self.owner.start()

    def tearDown(self):
        self.owner.stop()
        self.runner.stop()
        self.env.stop()
        self.temp.cleanup()

    def command(self, argv):
        self.calls.append(argv)
        if argv[0] == 'kwriteconfig6':
            if shutil.which('kwriteconfig6'):
                # Test the actual KConfig writer against only the isolated HOME.
                result = subprocess.run(argv, capture_output=True, text=True,
                    env=dict(os.environ, DBUS_SESSION_BUS_ADDRESS='unix:path=/nonexistent'))
                if result.returncode:
                    raise a.AppearanceError(result.stderr)
            else:
                emulate_kwriteconfig6(argv)
        elif argv[0] == 'plasma-apply-colorscheme':
            a.write('kdeglobals', 'General', 'ColorScheme', argv[1])
            a.write('kdeglobals', 'Colors:Window', 'BackgroundNormal', '30,30,30' if argv[1].endswith('Dark') else '245,245,245')
        return ''

    def test_profile_known_baseline_restores_once_per_session(self):
        a.apply('dark', True, True)
        a.set_profile(True)
        profile=a.load_json(a.state_root()/'appearance-profile.json', {})
        for e in profile['keys']:
            a.write(e['file'], e['group'], e['key'], e['before'])
        with patch.dict(os.environ, {'XDG_SESSION_ID': 'next-login'}):
            a.resume_profile()
            self.assertEqual(a.get('kdeglobals','General','ColorScheme'),'WhiteSurDark')
            a.write('kdeglobals','General','ColorScheme','Original')
            self.calls.clear();a.resume_profile()
            self.assertEqual(a.get('kdeglobals','General','ColorScheme'),'Original')
            self.assertFalse(self.calls)

    def test_profile_unknown_external_writer_requires_choice(self):
        a.apply('dark', True, True);a.set_profile(True)
        a.write('kdeglobals','General','ColorScheme','ExternallyGenerated')
        with patch.dict(os.environ, {'XDG_SESSION_ID': 'other-login'}):
            self.calls.clear();result=a.resume_profile()
            self.assertTrue(result['appearanceConflicts'])
            self.assertFalse(self.calls)
            a.apply(conflict_choice='keep')
            self.assertFalse(a.status()['appearanceConflicts'])
            self.assertEqual(a.get('kdeglobals','General','ColorScheme'),'ExternallyGenerated')

    def test_apply_conflict_restores_owned_value_without_profile(self):
        a.apply('dark', True, True)
        a.write('kwinrc','org.kde.kdecoration2','theme','external')
        a.apply(conflict_choice='apply')
        self.assertEqual(a.get('kwinrc','org.kde.kdecoration2','theme'),'__aurorae__svg__McSur-dark')
        journal=a.load_json(a.session_journal(), {})
        entry=next(e for e in journal['keys'] if e['file']=='kwinrc' and e['key']=='theme')
        self.assertEqual(entry['before'],'external')

    def test_profile_absent_is_read_only(self):
        self.calls.clear();a.resume_profile()
        self.assertFalse(self.calls)
        self.assertFalse(a.session_journal().exists())

    def test_other_desktop_rejects_native_writes(self):
        with patch.object(a, 'session_owner', return_value=False):
            with self.assertRaises(a.AppearanceError): a.apply('dark')
            with self.assertRaises(a.AppearanceError): a.restore()
        self.assertFalse(self.calls)

    def test_native_darkly_same_mode_preserved_and_inherited(self):
        defaults = self.root/'config/kdedefaults'; defaults.mkdir()
        (defaults/'kdeglobals').write_text('[General]\nColorScheme=Darkly\n')
        (self.root/'data/color-schemes/Darkly.colors').write_text('[General]\nName=Darkly\n')
        (self.root/'config/kdeglobals').write_text('[Colors:Window]\nBackgroundNormal=30,30,30\n[KDE]\nwidgetStyle=Breeze\n')
        a.apply('dark', True, True)
        self.assertEqual(a.status()['colorScheme'], 'Darkly')
        self.assertEqual(a.preferences()['colorSchemes']['dark'], 'Darkly')
        self.assertFalse(any(c[0]=='plasma-apply-colorscheme' for c in self.calls))
        self.assertEqual(a.get('kdeglobals','KDE','widgetStyle'), 'Breeze')

    def test_external_overwrite_requires_explicit_choice(self):
        a.apply('dark', True, True)
        (self.root/'config/kdeglobals').write_text('[General]\nColorScheme=Darkly\n[Colors:Window]\nBackgroundNormal=23,24,25\n[KDE]\nwidgetStyle=Darkly\n')
        self.calls.clear(); a.reconcile()
        self.assertFalse(any(c[0] != 'dconf' for c in self.calls))
        with self.assertRaises(a.AppearanceError): a.apply('light', True)
        a.apply(conflict_choice='keep')
        self.assertEqual(a.status()['appearanceConflicts'], [])
        self.assertEqual(a.get('kdeglobals','KDE','widgetStyle'), 'Darkly')

    def test_session_restore_does_not_use_historical_journal(self):
        a.apply('dark', True, True)
        historical=(a.state_root()/'appearance-rollback.json').read_bytes()
        with patch.dict(os.environ, {'XDG_SESSION_ID':'another-session'}):
            result=a.restore(session_only=True)
            self.assertEqual(result['restored'], [])
        self.assertEqual((a.state_root()/'appearance-rollback.json').read_bytes(), historical)

    def test_native_apply_and_scoped_rollback(self):
        result = a.apply('dark', True, True)
        self.assertEqual(result['effectiveMode'], 'dark')
        self.assertIn(['plasma-apply-colorscheme','WhiteSurDark'], self.calls)
        self.assertEqual(a.get('kwinrc','org.kde.kdecoration2','theme'), '__aurorae__svg__McSur-dark')
        self.assertEqual(a.get('kwinrc','org.kde.kdecoration2','BorderSize'), 'Large')
        self.assertEqual(a.get('kdeglobals','KDE','AutomaticLookAndFeel'), 'false')
        a.write('kdeglobals','General','font','User changed font')
        # Conflicting user edits survive rollback; unrelated user edits survive too.
        a.write('kwinrc','org.kde.kdecoration2','ButtonsOnRight','User')
        result = a.restore()
        self.assertTrue(any('ButtonsOnRight' in s for s in result['skipped']))
        self.assertEqual(a.get('kwinrc','org.kde.kdecoration2','theme'), 'old-theme')
        self.assertEqual(a.get('kdeglobals','General','font'), 'User changed font')
        self.assertEqual(a.get('kdeglobals','KDE','AutomaticLookAndFeel'), 'true')

    def test_unsynced_selection_has_no_system_writes(self):
        a.apply('dark', False)
        self.assertEqual(a.status()['effectiveMode'], 'dark')
        self.assertEqual([c for c in self.calls if c[:2] != ['dconf', 'read']], [])
        self.assertEqual(a.get('kdeglobals','General','ColorScheme'), 'Original')

    def test_auto_has_no_scheduler_or_palette_apply(self):
        a.apply('auto', True, False)
        self.assertFalse(any(c[0]=='plasma-apply-colorscheme' for c in self.calls))
        self.assertEqual(a.get('kdeglobals','KDE','AutomaticLookAndFeel'), 'true')
        self.assertEqual(a.status()['effectiveMode'], 'light')

    def test_external_scheme_is_adopted_without_fightback(self):
        a.apply('dark', True, True)
        a.write('kdeglobals','Colors:Window','BackgroundNormal','240,240,240')
        self.calls.clear()
        result = a.reconcile()
        self.assertEqual(result['effectiveMode'], 'light')
        self.assertEqual(result['mode'], 'light')
        self.assertEqual(result['requestedMode'], 'dark')
        self.assertEqual(result['decoration'], '__aurorae__svg__McSur-dark')
        self.assertTrue(result['appearanceConflicts'])
        self.assertFalse(any(c[0]=='plasma-apply-colorscheme' for c in self.calls))
        self.calls.clear()
        a.reconcile()
        self.assertEqual([c for c in self.calls if c[:2] != ['dconf', 'read']], [])

    def test_missing_asset_fails_without_changing_mode(self):
        (self.root/'data/color-schemes/WhiteSurDark.colors').unlink()
        with self.assertRaises(a.AppearanceError):
            a.apply('dark', True)
        self.assertEqual(a.get('kdeglobals','KDE','AutomaticLookAndFeel'), 'true')

    def test_native_gtk_pair_and_custom_family_preserved(self):
        for name in ('adw-gtk3', 'adw-gtk3-dark'):
            file = self.root/f'data/themes/{name}/gtk-3.0/gtk.css'
            file.parent.mkdir(parents=True); file.touch()
        a.write('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name', 'adw-gtk3-dark')
        calls=[]
        def native(*args):
            calls.append(args)
            if args[3] == 'setGtkTheme':
                a.write('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name', args[-1])
        with patch.object(a, 'dbus', side_effect=native):
            a.apply('light', True, False)
            self.assertTrue(any(x[3:] == ('setGtkTheme','s','adw-gtk3') for x in calls))
            self.assertEqual(a.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name'), 'adw-gtk3')
            journal=json.loads((self.root/'state/appearance-rollback.json').read_text())
            self.assertTrue(any(e['key']=='gtk-theme-name' and e['before']=='adw-gtk3-dark' for e in journal['keys']))
            a.write('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name', 'CustomUserTheme')
            a.apply(conflict_choice='keep')
            calls.clear(); a.apply('dark', True, False)
            self.assertFalse(any(x[3] == 'setGtkTheme' for x in calls))
            self.assertEqual(a.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name'), 'CustomUserTheme')

    def test_sync_off_adopts_external_mode_and_auto_retains_policy(self):
        a.apply('dark', True, False)
        a.write('kdeglobals', 'Colors:Window', 'BackgroundNormal', '240,240,240')
        self.assertEqual(a.status()['mode'], 'light')
        self.assertEqual(a.apply(sync=False)['mode'], 'light')
        self.assertEqual(a.apply('auto', True, False)['mode'], 'auto')

    def test_scoped_native_side_effect_keys(self):
        file=self.root/'config/xsettingsd/xsettingsd.conf'
        file.parent.mkdir(); file.write_text('Net/ThemeName "old"\nNet/IconThemeName "UserIcons"\n')
        self.assertEqual(a.get('xsettingsd/xsettingsd.conf', '', 'Net/ThemeName'), '"old"')
        a.write('xsettingsd/xsettingsd.conf', '', 'Net/ThemeName', '"new"')
        self.assertIn('Net/IconThemeName "UserIcons"', file.read_text())
        a.write('xsettingsd/xsettingsd.conf', '', 'Net/ThemeName', None)
        self.assertNotIn('Net/ThemeName', file.read_text())
        a.write('@dconf', '/org/gnome/desktop/interface/', 'gtk-theme', None)
        self.assertIn(['dconf','reset','/org/gnome/desktop/interface/gtk-theme'], self.calls)
        with self.assertRaises(a.AppearanceError):
            a.write('@dconf', '/unrelated/', 'key', 'value')

    def test_csd_family_is_preserved_and_not_selected_implicitly(self):
        for name in ('macshell-gtk', 'macshell-gtk-dark'):
            file=self.root/f'data/themes/{name}/gtk-3.0/gtk.css'
            file.parent.mkdir(parents=True); file.touch()
        a.write('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name', 'macshell-gtk-dark')
        with patch.object(a, 'dbus') as native:
            self.assertEqual(a.gtk_sync('light'), [])
            native.assert_called_once_with('org.kde.GtkConfig','/GtkConfig','org.kde.GtkConfig','setGtkTheme','s','macshell-gtk')
        a.write('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name', 'CustomTheme')
        with patch.object(a, 'dbus') as native:
            a.gtk_sync('dark'); native.assert_not_called()

    def test_generated_css_scoped_migration_and_cas_restore(self):
        template=Path(a.__file__).with_name('legacy-inir-gtk3.css.in').read_text()
        import re
        generated=re.sub(r'\$\{[A-Z_]+\}', '#123456', template)
        file=self.root/'config/gtk-3.0/gtk.css'; file.parent.mkdir(parents=True)
        extra="@import 'colors.css';\n/* user's added rule */\nlabel { opacity: 0.9; }\n"
        file.write_text(generated+extra)
        self.assertTrue(a.migrate_gtk_css()['changed'])
        self.assertEqual(file.read_text(),extra)
        file.write_text(extra+'/* later edit */')
        self.assertFalse(a.restore_gtk_css()['restored'])
        file.write_text(extra)
        self.assertTrue(a.restore_gtk_css()['restored'])
        self.assertEqual(file.read_text(),generated+extra)
        # A custom rule inside the generated banner must prevent recognition.
        file.write_text(generated.replace('headerbar {','headerbar {\n opacity:0.9;')+extra)
        self.assertFalse(a.migrate_gtk_css()['changed'])

    def test_csd_watcher_contract_and_boolean_validation(self):
        import appearance_watch
        engine=appearance_watch.Engine(a)
        with patch.object(a, 'set_csd', return_value={}) as setter:
            result=engine.process({'op':'csd','enabled':True})
            self.assertTrue(result['ok']); setter.assert_called_once_with(True)
            setter.reset_mock()
            result=engine.process({'op':'csd','enabled':'yes'})
            self.assertFalse(result['ok']); setter.assert_not_called()

    def test_csd_real_pipe_parser_dispatch_emits_busy_and_result(self):
        import appearance_watch
        from collections import deque
        from concurrent.futures import Future
        from types import SimpleNamespace
        bridge=appearance_watch.Bridge.__new__(appearance_watch.Bridge)
        bridge.closed=False; bridge.running=False; bridge.input=bytearray(); bridge.queue=deque()
        bridge.engine=appearance_watch.Engine(a); bridge.engine.last=a.status()
        emissions=[]; bridge.emit=emissions.append
        def submit(fn, request):
            future=Future(); future.set_result(fn(request)); return future
        bridge.pool=SimpleNamespace(submit=submit)
        bridge.GLib=SimpleNamespace(idle_add=lambda fn,*args:fn(*args))
        reader,writer=os.pipe()
        try:
            with patch.object(a, 'set_csd', return_value={}) as setter:
                os.write(writer,b'{"op":"csd","enabled":')
                self.assertTrue(bridge.read_input(reader,0)); setter.assert_not_called()
                os.write(writer,b'true}\n')
                self.assertTrue(bridge.read_input(reader,0)); setter.assert_called_once_with(True)
                self.assertTrue(emissions[0]['busy'])
                self.assertTrue(emissions[-1]['ok']); self.assertFalse(emissions[-1]['busy'])
                setter.reset_mock(); emissions.clear()
                os.write(writer,b'{"op":"csd","enabled":"yes"}\n')
                bridge.read_input(reader,0); setter.assert_not_called()
                self.assertFalse(emissions[-1]['ok'])
                self.assertIn('boolean',emissions[-1]['error'])
        finally:
            os.close(reader); os.close(writer)

    def test_csd_file_change_refreshes_but_unrelated_file_does_not(self):
        import appearance_watch
        from types import SimpleNamespace
        bridge=appearance_watch.Bridge.__new__(appearance_watch.Bridge)
        changed=[]; bridge.schedule=lambda:changed.append(True)
        for path in [a.state_root()/'csd-state.json', a.state_root()/'csd-assets.json', a.config_root()/'gtk-3.0/settings.ini']:
            bridge.changed(None,SimpleNamespace(get_path=lambda p=path:str(p)),None,None)
        self.assertEqual(len(changed),3)
        bridge.changed(None,SimpleNamespace(get_path=lambda:str(a.config_root()/'unrelated')),None,None)
        self.assertEqual(len(changed),3)

    def test_invalid_input(self):
        with self.assertRaises(a.AppearanceError):
            a.apply('dark; rm -rf /')
        with self.assertRaises(a.AppearanceError):
            a.apply(sync='true')

    def test_status_read_only_and_palette_luminance(self):
        self.assertEqual(a.status()['effectiveMode'], 'light')
        self.assertFalse((self.root/'state').exists())
        self.assertEqual([c for c in self.calls if c[:2] != ['dconf', 'read']], [])


class ReceiptTests(unittest.TestCase):
    setUp = AppearanceTests.setUp
    tearDown = AppearanceTests.tearDown
    command = AppearanceTests.command
    def prepare_receipt(self):
        self.root.joinpath('config/kdeglobals').write_text('[General]\nColorScheme=Darkly\n[Colors:Window]\nBackgroundNormal=21,22,23\n[KDE]\nwidgetStyle=Breeze\n')
        dark = self.root/'data/color-schemes/Darkly.colors'; dark.write_text('original Darkly asset')
        writer = self.root/'config/quickshell/inir/scripts/colors/apply-gtk-theme.sh'
        writer.parent.mkdir(parents=True); writer.write_text('# audited synthetic writer')
        guard=self.root/'config/quickshell/inir/scripts/lib/macshell-session-guard.sh';guard.parent.mkdir(parents=True);guard.write_text('# audited guard')
        with patch.object(a, 'primary_kde_session', return_value=True):
            a.capture_profile()
        a.atomic_json(a.state_root()/'appearance.json', {'profileEnabled':True})
        return writer, dark

    def emit_overwrite(self):
        with patch.object(a, 'niri_receipt_owner', return_value=True):
            token=a.writer_receipt('apply-gtk-theme.sh')['token']
            generated='[General]\nColorScheme=Darkly\n[Colors:Window]\nBackgroundNormal=55,66,77\n[KDE]\nwidgetStyle=Breeze\n'
            a.writer_receipt('apply-gtk-theme.sh',token,'kdeglobals',a.hashlib.sha256(generated.encode()).hexdigest())
            a.writer_receipt('apply-gtk-theme.sh',token,'@darkly',a.hashlib.sha256(b'Niri output').hexdigest())
            self.root.joinpath('config/kdeglobals').write_text(generated)
            self.root.joinpath('data/color-schemes/Darkly.colors').write_text('Niri output')
            self.assertTrue(a.writer_receipt('apply-gtk-theme.sh',token)['ok'])
        return a.load_json(a.state_root()/'appearance-profile.json',{})

    def test_known_niri_receipt_restores_darkly_and_asset(self):
        _,dark=self.prepare_receipt(); profile=self.emit_overwrite()
        with patch.object(a,'primary_kde_session',return_value=True):
            self.assertTrue(a.resume_receipted_profile(profile))
        self.assertEqual(a.get('kdeglobals','Colors:Window','BackgroundNormal'),'21,22,23')
        self.assertEqual(dark.read_text(),'original Darkly asset')
        self.assertEqual(a.get('kdeglobals','KDE','widgetStyle'),'Breeze')

    def test_manual_edit_after_receipt_refused(self):
        _,dark=self.prepare_receipt();profile=self.emit_overwrite()
        with self.root.joinpath('config/kdeglobals').open('a') as f:f.write('ManualChoice=keep\n')
        with patch.object(a,'primary_kde_session',return_value=True):
            self.assertFalse(a.resume_receipted_profile(profile))
        self.assertEqual(dark.read_text(),'Niri output')
        self.assertTrue(a.drift())

    def test_malformed_receipt_refused(self):
        self.prepare_receipt();profile=self.emit_overwrite()
        (a.state_root()/'appearance-niri-receipt.json').write_text('{broken')
        with patch.object(a,'primary_kde_session',return_value=True):
            self.assertFalse(a.resume_receipted_profile(profile))

    def test_nested_or_non_kde_receipt_restore_refused(self):
        self.prepare_receipt();profile=self.emit_overwrite()
        with patch.object(a,'primary_kde_session',return_value=False):
            self.assertFalse(a.resume_receipted_profile(profile))
            with self.assertRaises(a.AppearanceError):a.capture_profile()

    def test_changed_writer_does_not_get_receipt(self):
        writer,_=self.prepare_receipt();writer.write_text('# changed writer')
        with patch.object(a,'niri_receipt_owner',return_value=True):
            self.assertFalse(a.writer_receipt('apply-gtk-theme.sh')['ok'])

    def test_inherited_key_keeps_raw_absence(self):
        default=self.root/'config/kdedefaults/kwinrc';default.parent.mkdir(parents=True)
        default.write_text('[org.kde.kdecoration2]\nButtonsOnLeft=XIA\n')
        self.prepare_receipt();profile=self.emit_overwrite()
        entry=next(e for e in profile['keys'] if e['key']=='ButtonsOnLeft')
        self.assertIsNone(entry['after'])
        self.assertEqual(entry['capturedEffective'],'XIA')
        with patch.object(a,'primary_kde_session',return_value=True):
            self.assertTrue(a.resume_receipted_profile(profile))
        self.assertNotIn(('org.kde.kdecoration2','ButtonsOnLeft'),a.read_config('kwinrc'))

    def test_manual_same_key_before_finish_not_claimed(self):
        self.prepare_receipt()
        with patch.object(a,'niri_receipt_owner',return_value=True):
            token=a.writer_receipt('apply-gtk-theme.sh')['token']
            generated=b'[Colors:Window]\nBackgroundNormal=55,66,77\n'
            a.writer_receipt('apply-gtk-theme.sh',token,'kdeglobals',a.hashlib.sha256(generated).hexdigest())
            self.root.joinpath('config/kdeglobals').write_bytes(generated.replace(b'55,66,77',b'99,88,77'))
            a.writer_receipt('apply-gtk-theme.sh',token)
        profile=a.load_json(a.state_root()/'appearance-profile.json',{})
        with patch.object(a,'primary_kde_session',return_value=True):
            self.assertFalse(a.resume_receipted_profile(profile))
        self.assertEqual(a.get('kdeglobals','Colors:Window','BackgroundNormal'),'99,88,77')

    def test_edit_after_preflight_revalidated(self):
        self.prepare_receipt();profile=self.emit_overwrite();original=a.receipt_matches;calls=[]
        def race(p):
            result=original(p)
            if not calls:
                calls.append(True)
                self.root.joinpath('config/kdeglobals').write_text('[Colors:Window]\nBackgroundNormal=99,88,77\n')
            return result
        with patch.object(a,'primary_kde_session',return_value=True),patch.object(a,'receipt_matches',side_effect=race):
            self.assertFalse(a.resume_receipted_profile(profile))
        self.assertEqual(a.get('kdeglobals','Colors:Window','BackgroundNormal'),'99,88,77')

    def test_manual_later_key_during_file_restore_preserved(self):
        self.prepare_receipt();profile=self.emit_overwrite()
        profile['keys'].append(dict(file='kdeglobals',group='KDE',key='widgetStyle',before='Old',after='Original'))
        original=a.write;injected=[]
        def race(file,group,key,value):
            original(file,group,key,value)
            if not injected:
                injected.append(True)
                original('kdeglobals','KDE','widgetStyle','ManualUserChoice')
        with patch.object(a,'primary_kde_session',return_value=True),patch.object(a,'write',side_effect=race):
            self.assertFalse(a.resume_receipted_profile(profile))
        self.assertEqual(a.get('kdeglobals','KDE','widgetStyle'),'ManualUserChoice')
        journal=a.load_json(a.session_journal(),{'keys':[]})
        self.assertFalse(any(e['key']=='widgetStyle' and e['after']=='ManualUserChoice' for e in journal['keys']))

    def test_no_staging_expectation_no_receipt_ownership(self):
        self.prepare_receipt()
        with patch.object(a,'niri_receipt_owner',return_value=True):
            token=a.writer_receipt('apply-gtk-theme.sh')['token']
            self.root.joinpath('config/kdeglobals').write_text('[KDE]\nwidgetStyle=ManualUserChoice\n')
            a.writer_receipt('apply-gtk-theme.sh',token)
        self.assertFalse(a.receipt_matches(a.load_json(a.state_root()/'appearance-profile.json',{})))

    def gtk_receipt_fixture(self, mixed=False):
        self.prepare_receipt()
        for file in ('gtk-3.0/settings.ini','gtk-4.0/settings.ini'):
            path=self.root/'config'/file;path.parent.mkdir(parents=True);path.write_text('[Settings]\ngtk-theme-name=BaselineGTK\n')
        self.root.joinpath('.gtkrc-2.0').write_text('gtk-theme-name="'+('CustomGTK2' if mixed else 'BaselineGTK')+'"\n')
        with patch.object(a,'primary_kde_session',return_value=True):a.capture_profile()
        with patch.object(a,'niri_receipt_owner',return_value=True):
            token=a.writer_receipt('apply-gtk-theme.sh')['token']
            data=b'[Settings]\ngtk-theme-name=WriterGTK\n'
            a.writer_receipt('apply-gtk-theme.sh',token,'gtk-3.0/settings.ini',a.hashlib.sha256(data).hexdigest())
            self.root.joinpath('config/gtk-3.0/settings.ini').write_bytes(data)
            a.writer_receipt('apply-gtk-theme.sh',token)
        return a.load_json(a.state_root()/'appearance-profile.json',{})

    def test_native_gtk_refresh_preserves_intentionally_mixed_toolkits(self):
        profile=self.gtk_receipt_fixture(mixed=True)
        with patch.object(a,'primary_kde_session',return_value=True),patch.object(a,'dbus',return_value='') as bus:
            self.assertTrue(a.resume_receipted_profile(profile))
        self.assertEqual(a.read_config('@gtk2')[('','gtk-theme-name')],'"CustomGTK2"')
        self.assertFalse(any(call.args[3]=='setGtkTheme' for call in bus.call_args_list))

    def test_native_gtk_refresh_refuses_late_nonpending_toolkit_edit(self):
        profile=self.gtk_receipt_fixture();original=a.write
        def race(file,group,key,value):
            original(file,group,key,value)
            self.root.joinpath('.gtkrc-2.0').write_text('gtk-theme-name="ManualGTK"\n')
        with patch.object(a,'primary_kde_session',return_value=True),patch.object(a,'write',side_effect=race),patch.object(a,'dbus',return_value='') as bus:
            self.assertFalse(a.resume_receipted_profile(profile))
        self.assertEqual(a.read_config('@gtk2')[('','gtk-theme-name')],'"ManualGTK"')
        self.assertFalse(any(call.args[3]=='setGtkTheme' for call in bus.call_args_list))

    def test_keep_relinquishes_added_palette_key(self):
        self.prepare_receipt()
        a.write('kdeglobals','Colors:Window','DecorationHover','99,88,77')
        self.assertTrue(a.drift())
        a.resolve_conflict('keep')
        self.assertFalse(a.drift())
        self.assertEqual(a.get('kdeglobals','Colors:Window','DecorationHover'),'99,88,77')

    def test_full_generator_new_palette_keys_removed_without_touching_fonts_icons(self):
        self.prepare_receipt()
        baseline=a.read_config('kdeglobals')
        generated=_synthetic_niri_kdeglobals_bytes()
        with patch.object(a,'niri_receipt_owner',return_value=True):
            token=a.writer_receipt('apply-gtk-theme.sh')['token']
            a.writer_receipt('apply-gtk-theme.sh',token,'kdeglobals',a.hashlib.sha256(generated).hexdigest())
            self.root.joinpath('config/kdeglobals').write_bytes(generated)
            a.writer_receipt('apply-gtk-theme.sh',token)
        profile=a.load_json(a.state_root()/'appearance-profile.json',{})
        with patch.object(a,'primary_kde_session',return_value=True):self.assertTrue(a.resume_receipted_profile(profile))
        restored=a.read_config('kdeglobals')
        scoped=lambda values:{k:v for k,v in values.items() if a.profile_key_owned('kdeglobals',*k)}
        self.assertEqual(scoped(restored),scoped(baseline))
        self.assertEqual(restored[('General','font')],'FixtureFont,11')
        self.assertEqual(restored[('Icons','Theme')],'FixtureIcons')

    def test_symlinked_or_changed_guard_refuses_receipt(self):
        self.prepare_receipt();guard=self.root/'config/quickshell/inir/scripts/lib/macshell-session-guard.sh'
        guard.write_text('# external change')
        with patch.object(a,'niri_receipt_owner',return_value=True):self.assertFalse(a.writer_receipt('apply-gtk-theme.sh')['ok'])
        target=guard.with_suffix('.target');guard.rename(target);guard.symlink_to(target)
        with patch.object(a,'niri_receipt_owner',return_value=True):self.assertFalse(a.writer_receipt('apply-gtk-theme.sh')['ok'])

    def test_switchwall_receipt_matches_exact_intended_dconf_pair(self):
        self.prepare_receipt()
        writer=self.root/'config/quickshell/inir/scripts/colors/switchwall.sh';writer.write_text('# audited switchwall')
        with patch.object(a,'primary_kde_session',return_value=True):a.capture_profile()
        values={('/org/gnome/desktop/interface/','gtk-theme'):"'adw-gtk3-dark'",('/org/gnome/desktop/interface/','color-scheme'):"'prefer-dark'"}
        original=a.read_config
        with patch.object(a,'niri_receipt_owner',return_value=True),patch.object(a,'read_config',side_effect=lambda f:dict(values) if f=='@dconf' else original(f)):
            token=a.writer_receipt('switchwall.sh')['token']
            self.assertTrue(a.writer_receipt('switchwall.sh',token,expected_mode='light')['ok'])
            values[('/org/gnome/desktop/interface/','gtk-theme')]= "'adw-gtk3'"
            values[('/org/gnome/desktop/interface/','color-scheme')]= "'prefer-light'"
            a.writer_receipt('switchwall.sh',token)
            self.assertEqual(a.receipt_matches(a.load_json(a.state_root()/'appearance-profile.json',{})),{'@dconf'})

    def test_receipt_scopes_do_not_include_browser_or_arbitrary_files(self):
        self.prepare_receipt()
        with patch.object(a,'niri_receipt_owner',return_value=True):
            self.assertFalse(a.writer_receipt('apply-chrome-theme.sh')['ok'])
            self.assertFalse(a.writer_receipt('../other')['ok'])

    def test_managed_csd_css_import_does_not_cause_profile_drift_and_watcher_syncs_csd(self):
        import appearance_watch, csd
        self.prepare_receipt()
        css3 = self.root / 'config/gtk-3.0/gtk.css'
        css3.parent.mkdir(parents=True, exist_ok=True)
        css3.write_text('@import url("macshell-traffic-lights.css"); /* macshell-plasma-csd */\n')
        self.assertEqual(a.drift(), [])
        a.atomic_json(a.state_root() / 'csd-state.json', {'enabled': True, 'previousTheme': 'adw-gtk3-dark'})
        engine = appearance_watch.Engine(a)
        with patch.object(a, 'primary_kde_session', return_value=True), \
             patch.object(csd, 'sync_session', return_value={'ok': True, 'changed': True}) as sync_mock:
            engine.process({'op': 'startup'})
            engine.process({'op': 'refresh'})
            self.assertEqual(sync_mock.call_count, 2)


if __name__ == '__main__':
    unittest.main()
