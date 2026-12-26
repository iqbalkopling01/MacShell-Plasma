import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import appearance
import dolphin_profile as profile
from test_appearance import emulate_kwriteconfig6

SYNTHETIC_DOLPHIN_KCFG = """<?xml version="1.0" encoding="UTF-8"?>
<kcfg xmlns="http://www.kde.org/standards/kcfg/1.0">
  <group name="General">
    <entry name="AlwaysShowTabBar" type="Bool"/>
    <entry name="ShowZoomSlider" type="Bool"/>
    <entry name="EditableUrl" type="Bool"/>
  </group>
</kcfg>
"""

class DolphinProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.env=patch.dict(os.environ,{'XDG_CONFIG_HOME':str(self.root),'MACSHELL_PLASMA_CONFIG_DIR':str(self.root/'macshell')})
        self.env.start()
        self.owner=patch.object(appearance,'session_owner',return_value=True)
        self.owner.start()
        self.schema_file=self.root/'dolphin_generalsettings.kcfg'
        self.schema_file.write_text(SYNTHETIC_DOLPHIN_KCFG)
        self.schema_patch=patch.object(profile,'SCHEMA',self.schema_file)
        self.schema_patch.start()
        self.runner=patch.object(appearance,'run',side_effect=self._run_command)
        self.runner.start()
        self.path=self.root/'dolphinrc'
        self.path.write_text('[General]\nAlwaysShowTabBar=false\nHomeUrl=/synthetic/preserve\n[Unrelated]\nValue=keep\n')
    def tearDown(self): self.runner.stop();self.schema_patch.stop();self.owner.stop();self.env.stop();self.tmp.cleanup()
    def _run_command(self, argv):
        if argv[0] == 'kwriteconfig6':
            if shutil.which('kwriteconfig6'):
                result = subprocess.run(argv, capture_output=True, text=True,
                    env=dict(os.environ, DBUS_SESSION_BUS_ADDRESS='unix:path=/nonexistent'))
                if result.returncode:
                    raise appearance.AppearanceError(result.stderr)
            else:
                emulate_kwriteconfig6(argv)
            return ''
        raise AssertionError(f'Unexpected external command in unit test: {argv}')
    def test_non_kde_session_can_plan_but_cannot_mutate(self):
        before=self.path.read_bytes()
        self.owner.stop()
        with patch.dict(os.environ,{'XDG_CURRENT_DESKTOP':'niri'}):
            self.assertTrue(profile.plan()['ok'])
            for operation in ('apply','restore'):
                with self.assertRaises(appearance.AppearanceError):profile.update(operation)
        self.assertEqual(before,self.path.read_bytes())
        self.assertFalse(profile.journal_path().exists())
    def test_plan_read_only_apply_restore_preserves_unrelated(self):
        before=self.path.read_bytes();self.assertTrue(profile.plan()['ok']);self.assertEqual(before,self.path.read_bytes())
        self.assertFalse(profile.journal_path().exists());self.assertTrue(profile.update('apply')['ok'])
        self.assertEqual(appearance.read_ini(self.path)[('General','AlwaysShowTabBar')],'true')
        self.assertTrue(profile.update('restore')['ok']);values=appearance.read_ini(self.path)
        self.assertEqual(values[('General','AlwaysShowTabBar')],'false');self.assertNotIn(('General','ShowZoomSlider'),values)
        self.assertEqual(values[('General','HomeUrl')],'/synthetic/preserve');self.assertEqual(values[('Unrelated','Value')],'keep')
    def test_external_edit_is_not_overwritten(self):
        profile.update('apply');appearance.write('dolphinrc','General','EditableUrl','true')
        result=profile.update('restore');self.assertFalse(result['ok']);self.assertEqual(result['preservedExternalEdits'],['EditableUrl'])
        self.assertEqual(appearance.read_ini(self.path)[('General','EditableUrl')],'true')
    def test_reapply_preserves_user_reverting_previous_value(self):
        profile.update('apply');appearance.write('dolphinrc','General','AlwaysShowTabBar','false')
        result=profile.update('apply');self.assertIn('AlwaysShowTabBar',result['preservedExternalEdits'])
        self.assertEqual(appearance.read_ini(self.path)[('General','AlwaysShowTabBar')],'false')

    def test_existing_matching_preference_not_owned(self):
        appearance.write('dolphinrc','General','ShowZoomSlider','true');profile.update('apply')
        self.assertNotIn('ShowZoomSlider',appearance.load_json(profile.journal_path(),{})['keys'])
        profile.update('restore');self.assertEqual(appearance.read_ini(self.path)[('General','ShowZoomSlider')],'true')
    def test_unknown_schema_refused(self):
        schema=self.root/'schema';schema.write_text('<kcfg xmlns="http://www.kde.org/standards/kcfg/1.0"/>')
        with patch.object(profile,'SCHEMA',schema),self.assertRaises(appearance.AppearanceError):profile.update('apply')
        self.assertFalse(profile.journal_path().exists())
    def test_missing_schema_file_refused(self):
        with patch.object(profile,'SCHEMA',self.root/'nonexistent.kcfg'),self.assertRaises(FileNotFoundError):
            profile.update('apply')
        self.assertFalse(profile.journal_path().exists())
if __name__=='__main__':unittest.main()
