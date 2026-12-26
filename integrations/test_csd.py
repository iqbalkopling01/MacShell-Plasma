import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import csd


class CsdAssets(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {
            'HOME': str(self.root),
            'XDG_CONFIG_HOME': str(self.root/'config'),
            'XDG_DATA_HOME': str(self.root/'data'),
            'MACSHELL_PLASMA_CONFIG_DIR': str(self.root/'state'),
        })
        self.env.start()
        for base_theme in ('adw-gtk3', 'adw-gtk3-dark'):
            for version in ('3.0', '4.0'):
                css_file = self.root / '.themes' / base_theme / f'gtk-{version}/gtk.css'
                css_file.parent.mkdir(parents=True, exist_ok=True)
                css_file.write_text('/* synthetic adw-gtk3 fixture */\n')
        self.base_theme_dir = (self.root / '.themes/adw-gtk3').resolve()
        self.base = patch.object(csd,'base_path',return_value=self.base_theme_dir)
        self.base.start()
        self.owner = patch.object(csd.appearance, 'session_owner', return_value=True)
        self.owner.start()

    def tearDown(self):
        self.owner.stop();self.base.stop();self.env.stop();self.temp.cleanup()

    def test_policy_recreation_is_observed_without_mutation(self):
        directory = self.root/'policies';directory.mkdir()
        with patch.object(csd, 'POLICY_DIRS', (directory,)):
            self.assertFalse(csd.status()['chromeThemePolicyBlocked'])
            path=directory/'regenerated.json';path.write_text('{"BrowserThemeColor":"#ffffff"}')
            self.assertTrue(csd.status()['chromeThemePolicyBlocked'])
            path.unlink()
            self.assertFalse(csd.status()['chromeThemePolicyBlocked'])

    def test_non_kde_enable_rejected_before_install(self):
        with patch.object(csd.appearance, 'session_owner', return_value=False):
            with self.assertRaises(csd.appearance.AppearanceError): csd.enable()
        self.assertFalse(csd.destination().exists())

    def test_install_resolves_import_and_reinstall_preserves_ownership(self):
        csd.install();csd.install()
        css=(csd.destination()/'macshell-gtk/gtk-3.0/gtk.css').read_text()
        self.assertNotIn('@BASE@',css)
        self.assertIn(self.base_theme_dir.as_uri(),css)

    def test_preexisting_theme_is_not_overwritten(self):
        target=csd.destination()/'macshell-gtk/index.theme';target.parent.mkdir(parents=True);target.write_text('user asset')
        with self.assertRaises(csd.appearance.AppearanceError):csd.install()
        self.assertEqual(target.read_text(),'user asset')

    def test_modified_asset_survives_remove(self):
        csd.install();target=csd.destination()/'macshell-gtk/index.theme';target.write_text('edited')
        with patch.object(csd.appearance,'get',return_value='adw-gtk3'):
            result=csd.remove()
        self.assertIn(str(target),result['retainedModifiedFiles'])
        self.assertEqual(target.read_text(),'edited')
        self.assertFalse((csd.destination()/'macshell-gtk/gtk-3.0/gtk.css').exists())

    def test_cannot_remove_active_theme(self):
        csd.install()
        with patch.object(csd.appearance,'get',return_value='macshell-gtk-dark'):
            with self.assertRaises(csd.appearance.AppearanceError):csd.remove()


    def test_disable_preserves_later_user_theme(self):
        with patch.object(csd.appearance,'get',return_value='user-custom'), patch.object(csd.appearance,'dbus') as bus:
            csd.disable()
        bus.assert_not_called()

    def test_disable_restores_only_recorded_theme(self):
        csd.appearance.atomic_json(csd.appearance.state_root()/'csd-state.json',{'previousTheme':'adw-gtk3-dark'})
        with patch.object(csd.appearance,'get',return_value='macshell-gtk'), patch.object(csd.appearance,'snapshot',return_value={}), patch.object(csd.appearance,'record_delta'), patch.object(csd.appearance,'dbus') as bus:
            csd.disable()
        self.assertEqual(bus.call_args.args[-1],'adw-gtk3-dark')

    def test_absent_source_fails_before_selection(self):
        with patch.object(csd,'SOURCE',self.root/'missing'), patch.object(csd.appearance,'dbus') as bus:
            with self.assertRaises(csd.appearance.AppearanceError): csd.enable()
        bus.assert_not_called()
        self.assertFalse(csd.destination().exists())

    def test_incomplete_source_fails_before_any_install(self):
        import shutil
        source=self.root/'source';source.mkdir()
        for name in csd.PAIRS:shutil.copytree(csd.SOURCE/name,source/name)
        (source/'macshell-gtk-dark/gtk-4.0/assets/restore-hover.svg').write_bytes(b'')
        with patch.object(csd,'SOURCE',source), patch.object(csd.appearance,'dbus') as bus:
            with self.assertRaises(csd.appearance.AppearanceError):csd.enable()
        bus.assert_not_called()
        self.assertFalse(csd.destination().exists())

    def test_installed_css_has_standard_permissions(self):
        csd.install()
        self.assertEqual((csd.destination()/'macshell-gtk/gtk-3.0/gtk.css').stat().st_mode & 0o777, 0o644)

    def update_source(self):
        import shutil
        source=self.root/'updated-source';source.mkdir()
        for name in csd.PAIRS:shutil.copytree(csd.SOURCE/name,source/name)
        css=source/'macshell-gtk-dark/gtk-3.0/gtk.css'
        css.write_text(css.read_text()+'\n/* package update */\n')
        return source

    def test_owned_update_refreshes_after_install_and_journals_both_steps(self):
        csd.install();source=self.update_source()
        def selected(*args):
            self.assertIn('package update',(csd.destination()/'macshell-gtk-dark/gtk-3.0/gtk.css').read_text())
        with patch.object(csd,'SOURCE',source), patch.object(csd.appearance,'get',return_value='macshell-gtk-dark'), patch.object(csd.appearance,'snapshot',return_value={}), patch.object(csd.appearance,'record_delta') as journal, patch.object(csd.appearance,'dbus',side_effect=selected) as bus:
            self.assertTrue(csd.install()['cacheRefreshed'])
        self.assertEqual([c.args[-1] for c in bus.call_args_list],['macshell-gtk','macshell-gtk-dark'])
        self.assertEqual(journal.call_count,2)

    def test_install_noop_and_first_install_never_refresh(self):
        with patch.object(csd.appearance,'get',return_value='macshell-gtk-dark'), patch.object(csd.appearance,'dbus') as bus:
            self.assertFalse(csd.install()['cacheRefreshed'])
            self.assertFalse(csd.install()['cacheRefreshed'])
        bus.assert_not_called()

    def test_update_preserves_unrelated_selected_theme(self):
        csd.install();source=self.update_source()
        with patch.object(csd,'SOURCE',source), patch.object(csd.appearance,'get',return_value='user-theme'), patch.object(csd.appearance,'dbus') as bus:
            self.assertFalse(csd.install()['cacheRefreshed'])
        bus.assert_not_called()

    def test_failed_refresh_still_restores_original(self):
        with patch.object(csd.appearance,'snapshot',return_value={}), patch.object(csd.appearance,'record_delta') as journal, patch.object(csd.appearance,'dbus',side_effect=[csd.appearance.AppearanceError('IPC failed'),None]) as bus:
            with self.assertRaises(csd.appearance.AppearanceError):csd.refresh_selected_theme('macshell-gtk')
        self.assertEqual([c.args[-1] for c in bus.call_args_list],['macshell-gtk-dark','macshell-gtk'])
        self.assertEqual(journal.call_count,2)

    def test_restore_failure_is_reported(self):
        with patch.object(csd.appearance,'snapshot',return_value={}), patch.object(csd.appearance,'record_delta'), patch.object(csd.appearance,'dbus',side_effect=[None,csd.appearance.AppearanceError('offline')]):
            with self.assertRaisesRegex(csd.appearance.AppearanceError,'Restoring original GTK theme macshell-gtk-dark failed'):
                csd.refresh_selected_theme('macshell-gtk-dark')

    def test_restore_attempt_survives_snapshot_and_journal_failures(self):
        with patch.object(csd.appearance,'snapshot',side_effect=[{},OSError('snapshot unavailable')]), patch.object(csd.appearance,'record_delta',side_effect=OSError('journal unavailable')), patch.object(csd.appearance,'dbus') as bus:
            with self.assertRaises(csd.appearance.AppearanceError):csd.refresh_selected_theme('macshell-gtk-dark')
        self.assertEqual([c.args[-1] for c in bus.call_args_list],['macshell-gtk','macshell-gtk-dark'])

    def test_cli_install_creates_fresh_state_directory(self):
        import subprocess, sys
        result=subprocess.run([sys.executable,str(Path(csd.__file__)),'install'],env=os.environ.copy(),text=True,capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue((self.root/'state/appearance.lock').is_file())

    def test_missing_palette_fails_before_any_write(self):
        source=self.update_source()
        (source/'macshell-gtk/gtk-4.0/palette.css').unlink()
        with patch.object(csd,'SOURCE',source), patch.object(csd.appearance,'dbus') as bus:
            with self.assertRaises(csd.appearance.AppearanceError):csd.enable()
        bus.assert_not_called()
        self.assertFalse(csd.destination().exists())

    def test_enable_injects_reversible_user_gtk_css_and_button_layout(self):
        cfg = self.root / 'config'
        (cfg / 'gtk-3.0').mkdir(parents=True)
        (cfg / 'gtk-4.0').mkdir(parents=True)
        orig3 = "/* iNiR GTK3 */\nbutton:hover { background-color: #2E2E34; }\n@import 'colors.css';\n"
        orig4 = "/* iNiR GTK4 */\n:root { --window-bg-color: #101012; }\n@import 'colors.css';\n"
        (cfg / 'gtk-3.0/gtk.css').write_text(orig3)
        (cfg / 'gtk-4.0/gtk.css').write_text(orig4)
        (cfg / 'gtk-3.0/settings.ini').write_text('[Settings]\ngtk-theme-name=adw-gtk3-dark\ngtk-decoration-layout=:minimize,maximize,close\ngtk-font-name=Roboto 11\n')
        (cfg / 'gtk-4.0/settings.ini').write_text('[Settings]\ngtk-theme-name=adw-gtk3-dark\ngtk-decoration-layout=:minimize,maximize,close\n')
        dconf_store = {
            '/org/gnome/desktop/interface/gtk-theme': "'adw-gtk3-dark'",
            '/org/gnome/desktop/interface/color-scheme': "'prefer-dark'",
            '/org/gnome/desktop/wm/preferences/button-layout': "':minimize,maximize,close'",
        }
        def fake_run(argv):
            if argv[:2] == ['dconf', 'read']:
                return dconf_store.get(argv[2], '')
            if argv[:2] == ['dconf', 'write']:
                dconf_store[argv[2]] = argv[3]
                return ''
            if argv[:2] == ['dconf', 'reset']:
                dconf_store.pop(argv[2], None)
                return ''
            return ''
        with patch.dict(os.environ, {'XDG_CONFIG_HOME': str(cfg), 'XDG_CURRENT_DESKTOP': 'KDE'}), \
             patch.object(csd.appearance, 'run', side_effect=fake_run), \
             patch.object(csd.appearance, 'dbus', return_value=''), \
             patch.object(csd.appearance, 'system_mode', return_value='dark'):
            st = csd.enable()
            self.assertTrue(st['csdEnabled'])
            self.assertEqual(csd.appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name'), 'macshell-gtk-dark')
            self.assertEqual(csd.appearance.get('gtk-4.0/settings.ini', 'Settings', 'gtk-theme-name'), 'macshell-gtk-dark')
            self.assertEqual(csd.appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-decoration-layout'), 'close,minimize,maximize:')
            self.assertEqual(csd.appearance.get('gtk-4.0/settings.ini', 'Settings', 'gtk-decoration-layout'), 'close,minimize,maximize:')
            self.assertEqual(csd.appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-font-name'), 'Roboto 11')
            self.assertEqual(dconf_store['/org/gnome/desktop/interface/gtk-theme'], "'macshell-gtk-dark'")
            self.assertEqual(dconf_store['/org/gnome/desktop/wm/preferences/button-layout'], "'close,minimize,maximize:'")
            self.assertTrue((cfg / 'gtk-3.0/macshell-traffic-lights.css').is_file())
            self.assertTrue((cfg / 'gtk-4.0/macshell-traffic-lights.css').is_file())
            self.assertIn('windowcontrols button.close', (cfg / 'gtk-4.0/macshell-traffic-lights.css').read_text())
            self.assertTrue((cfg / 'gtk-3.0/gtk.css').read_text().startswith(orig3))
            self.assertIn('macshell-traffic-lights.css', (cfg / 'gtk-3.0/gtk.css').read_text())
            self.assertIn('macshell-traffic-lights.css', (cfg / 'gtk-4.0/gtk.css').read_text())

            st_off = csd.disable()
            self.assertFalse(st_off['csdEnabled'])
            self.assertEqual((cfg / 'gtk-3.0/gtk.css').read_text(), orig3)
            self.assertEqual((cfg / 'gtk-4.0/gtk.css').read_text(), orig4)
            self.assertFalse((cfg / 'gtk-3.0/macshell-traffic-lights.css').exists())
            self.assertFalse((cfg / 'gtk-4.0/macshell-traffic-lights.css').exists())
            self.assertEqual(csd.appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name'), 'adw-gtk3-dark')
            self.assertEqual(csd.appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-decoration-layout'), ':minimize,maximize,close')
            self.assertEqual(dconf_store['/org/gnome/desktop/interface/gtk-theme'], "'adw-gtk3-dark'")
            self.assertEqual(dconf_store['/org/gnome/desktop/wm/preferences/button-layout'], "':minimize,maximize,close'")

    def test_sync_session_recovers_overwrites_switches_light_dark_and_skips_non_kde(self):
        cfg = self.root / 'config'
        (cfg / 'gtk-3.0').mkdir(parents=True)
        (cfg / 'gtk-4.0').mkdir(parents=True)
        (cfg / 'gtk-3.0/settings.ini').write_text('[Settings]\ngtk-theme-name=adw-gtk3-dark\n')
        (cfg / 'gtk-4.0/settings.ini').write_text('[Settings]\ngtk-theme-name=adw-gtk3-dark\n')
        dconf_store = {'/org/gnome/desktop/interface/gtk-theme': "'adw-gtk3-dark'"}
        write_calls = []
        def fake_run(argv):
            if argv[:2] == ['dconf', 'read']:
                return dconf_store.get(argv[2], '')
            if argv[:2] == ['dconf', 'write']:
                write_calls.append(argv)
                dconf_store[argv[2]] = argv[3]
                return ''
            if argv[:2] == ['dconf', 'reset']:
                write_calls.append(argv)
                dconf_store.pop(argv[2], None)
                return ''
            return ''
        # 1. Non-KDE session (Niri / Hyprland) must be untouched even with auto_enable=True
        with patch.dict(os.environ, {'XDG_CONFIG_HOME': str(cfg), 'XDG_CURRENT_DESKTOP': 'niri'}), \
             patch.object(csd.appearance, 'session_owner', return_value=False), \
             patch.object(csd.appearance, 'run', side_effect=fake_run):
            res = csd.sync_session(auto_enable=True)
            self.assertFalse(res['changed'])
            self.assertEqual(csd.appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name'), 'adw-gtk3-dark')
            self.assertFalse((cfg / 'gtk-3.0/macshell-traffic-lights.css').exists())

        # 2. KDE session auto-enables and recovers after Niri/kde-gtk-config overwrite
        mode = ['dark']
        with patch.dict(os.environ, {'XDG_CONFIG_HOME': str(cfg), 'XDG_CURRENT_DESKTOP': 'KDE'}), \
             patch.object(csd.appearance, 'primary_kde_session', return_value=True), \
             patch.object(csd.appearance, 'run', side_effect=fake_run), \
             patch.object(csd.appearance, 'dbus', return_value='') as bus, \
             patch.object(csd.appearance, 'system_mode', side_effect=lambda: mode[0]):
            res1 = csd.sync_session(auto_enable=True)
            self.assertTrue(res1['changed'])
            self.assertEqual(csd.appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name'), 'macshell-gtk-dark')
            self.assertEqual(dconf_store['/org/gnome/desktop/interface/gtk-theme'], "'macshell-gtk-dark'")

            # Idempotence check: second sync when already converged performs zero writes
            bus.reset_mock(); write_calls.clear()
            res2 = csd.sync_session()
            self.assertFalse(res2['changed'])
            bus.assert_not_called()
            self.assertEqual(write_calls, [])

            # Simulate Niri + kde-gtk-config overwriting settings.ini, dconf, and gtk.css
            (cfg / 'gtk-3.0/settings.ini').write_text('[Settings]\ngtk-theme-name=adw-gtk3-dark\ngtk-decoration-layout=:close\n')
            (cfg / 'gtk-3.0/gtk.css').write_text("/* overwritten */\n@import 'colors.css';\n")
            dconf_store['/org/gnome/desktop/interface/gtk-theme'] = "'adw-gtk3-dark'"
            dconf_store['/org/gnome/desktop/wm/preferences/button-layout'] = "':close'"
            res3 = csd.sync_session()
            self.assertTrue(res3['changed'])
            self.assertEqual(csd.appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name'), 'macshell-gtk-dark')
            self.assertEqual(csd.appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-decoration-layout'), 'close,minimize,maximize:')
            self.assertEqual(dconf_store['/org/gnome/desktop/wm/preferences/button-layout'], "'close,minimize,maximize:'")
            self.assertTrue((cfg / 'gtk-3.0/gtk.css').read_text().strip().endswith('/* macshell-plasma-csd */'))

            # Simulate Dark -> Light toggle
            mode[0] = 'light'
            res4 = csd.sync_session()
            self.assertTrue(res4['changed'])
            self.assertEqual(csd.appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name'), 'macshell-gtk')
            self.assertEqual(csd.appearance.get('gtk-4.0/settings.ini', 'Settings', 'gtk-theme-name'), 'macshell-gtk')
            self.assertEqual(dconf_store['/org/gnome/desktop/interface/gtk-theme'], "'macshell-gtk'")

            # Full uninstall cleanup restores baseline and removes owned assets
            cleanup = csd.cleanup_for_uninstall()
            self.assertTrue(cleanup['ok'])
            self.assertEqual(csd.appearance.get('gtk-3.0/settings.ini', 'Settings', 'gtk-theme-name'), 'adw-gtk3-dark')
            self.assertFalse((cfg / 'gtk-3.0/macshell-traffic-lights.css').exists())
            self.assertNotIn('macshell-traffic-lights.css', (cfg / 'gtk-3.0/gtk.css').read_text())
            self.assertFalse((csd.destination() / 'macshell-gtk/gtk-3.0/gtk.css').exists())

if __name__=='__main__':unittest.main()
