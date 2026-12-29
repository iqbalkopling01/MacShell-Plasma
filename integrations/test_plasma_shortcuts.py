import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import os
import plasma_shortcuts
from plasma_shortcuts import Manager, ACTIONS, DEFAULTS, LEGACY, META, encode, decode

class FakeAPI:
    def __init__(self):
        self.keys = {tuple(LEGACY[:2]): [META, 150994992]}
        self.actions = {tuple(a[:2]): a for a in [LEGACY, *ACTIONS.values()]}
        for name, key in [('clipboard', 'Meta+V'), ('lock', 'Meta+L')]:
            action = ['external', name, 'KDE', name]
            self.actions[tuple(action[:2])] = action
            self.keys[tuple(action[:2])] = encode(key)
        self.live = True
        self.fail_once = None
    def get(self, action): return list(self.keys.get(tuple(action[:2]), []))
    def owner(self, key):
        return next((self.actions[a] for a, v in self.keys.items() if key in v), [])
    def put(self, action, keys):
        if self.fail_once == keys:
            self.fail_once = None
            raise RuntimeError('injected failure')
        self.keys[tuple(action[:2])] = list(keys)
    def registered(self): return self.live
    def unregister(self, action): self.keys.pop(tuple(action[:2]), None)

class ShortcutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.api = FakeAPI(); base = Path(self.tmp.name)
        self.m = Manager(self.api, base/'config.json', base/'lease.json')
    def test_qt_modifier_only_roundtrip(self):
        self.assertEqual(encode('Meta'), [META]); self.assertEqual(decode([META]), 'Meta')
        self.assertEqual(encode(''), [])
        for value in ['A', 'Ctrl+A, Ctrl+B', 'not a key']:
            with self.assertRaises(ValueError): encode(value)
    def test_default_claim_restart_and_exact_restore(self):
        old = self.api.get(LEGACY)
        self.m.apply(); self.m.apply()
        self.assertEqual(self.api.get(LEGACY), [150994992])
        self.assertEqual(self.m.status()['shortcuts'], DEFAULTS)
        self.m.restore(); self.assertEqual(self.api.get(LEGACY), old)
        self.assertFalse(self.m.state.exists())
    def test_conflicts_leave_native_bindings_untouched(self):
        for value in ['Meta+L','Meta+V']:
            old = dict(self.api.keys)
            with self.assertRaises(ValueError): self.m.apply({'primary':'Meta','alternate':value})
            self.assertEqual(old, self.api.keys); self.assertFalse(self.m.state.exists())
    def test_disable_change_and_reset(self):
        self.m.apply(); self.m.apply({'primary':'','alternate':'Meta+Space'})
        self.assertIn(META,self.api.get(LEGACY))
        self.assertEqual(self.api.get(ACTIONS['primary']), [])
        self.m.apply({'primary':'Meta','alternate':'Meta+Ctrl+Space'})
        self.assertEqual(self.m.status()['shortcuts']['alternate'],'Meta+Ctrl+Space')
        self.m.apply(DEFAULTS); self.assertEqual(self.m.preferences(), DEFAULTS)
    def test_transaction_failure_restores_all_bindings(self):
        old = dict(self.api.keys); self.api.fail_once = encode('Meta+Space')
        with self.assertRaises(RuntimeError): self.m.apply()
        self.assertEqual({k:v for k,v in self.api.keys.items() if v}, old)
        self.assertFalse(self.m.state.exists())
    def test_external_plasma_edits_not_overwritten_on_stop(self):
        self.m.apply(); self.api.put(LEGACY, encode('Alt+F2'))
        self.m.restore(); self.assertEqual(self.api.get(LEGACY), encode('Alt+F2'))
    def test_reapply_preserves_new_external_plasma_baseline(self):
        self.m.apply(); self.api.put(LEGACY, encode('Alt+F2'))
        self.m.apply(); self.m.restore()
        self.assertEqual(self.api.get(LEGACY), encode('Alt+F2'))
    def test_native_kde_edit_persisted_on_stop(self):
        self.m.apply(); self.api.put(ACTIONS['alternate'], encode('Meta+Ctrl+Space'))
        self.m.restore(); self.assertEqual(self.m.preferences()['alternate'], 'Meta+Ctrl+Space')
    def test_duplicate_shortcuts_rejected(self):
        with self.assertRaises(ValueError): self.m.apply({'primary':'Meta','alternate':'Meta'})
    def test_no_registration_rejected(self):
        self.api.live = False
        with self.assertRaises(RuntimeError): self.m.apply()
    def test_restore_outside_kde_or_without_dbus_is_clean_noop(self):
        base = Path(self.tmp.name)
        env = {'XDG_CONFIG_HOME': str(base/'cfg'), 'XDG_STATE_HOME': str(base/'st'), 'XDG_CURRENT_DESKTOP': 'niri'}
        with patch.dict(os.environ, env, clear=False), patch.object(plasma_shortcuts, 'NativeAPI', side_effect=AssertionError('must not touch D-Bus outside KDE')):
            self.assertEqual(plasma_shortcuts.main(['restore']), 0)
        self.assertFalse((base/'st').exists())
        env_kde_offline = {'XDG_CONFIG_HOME': str(base/'cfg'), 'XDG_STATE_HOME': str(base/'st'), 'XDG_CURRENT_DESKTOP': 'KDE', 'MACSHELL_NESTED_REFRACTION': ''}
        with patch.dict(os.environ, env_kde_offline, clear=False), patch.object(plasma_shortcuts, 'NativeAPI', side_effect=RuntimeError('no session bus')):
            self.assertEqual(plasma_shortcuts.main(['restore']), 0)
    def test_activate_outside_kde_is_refused(self):
        base = Path(self.tmp.name)
        env = {'XDG_CONFIG_HOME': str(base/'cfg'), 'XDG_STATE_HOME': str(base/'st'), 'XDG_CURRENT_DESKTOP': 'Hyprland'}
        with patch.dict(os.environ, env, clear=False), patch.object(plasma_shortcuts, 'NativeAPI', side_effect=AssertionError('must not touch D-Bus outside KDE')):
            with self.assertRaises(RuntimeError):
                plasma_shortcuts.main(['activate'])

    def test_capture_shortcut_registered_and_restored_with_meta_shift_5(self):
        self.assertEqual(DEFAULTS.get('capture'), 'Meta+Shift+5')
        self.assertIn('capture', ACTIONS)
        self.assertEqual(ACTIONS['capture'][1], 'macshell-capture-hud')
        self.m.apply()
        self.assertEqual(self.api.get(ACTIONS['capture']), encode('Meta+Shift+5'))
        self.assertEqual(self.m.status()['shortcuts']['capture'], 'Meta+Shift+5')
        with self.assertRaises(ValueError):
            self.m.apply({'primary': 'Meta', 'alternate': 'Meta+Space', 'capture': 'Meta+L'})
        self.m.restore()
        self.assertEqual(self.api.get(ACTIONS['capture']), [])

if __name__ == '__main__': unittest.main()
