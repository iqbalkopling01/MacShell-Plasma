import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import quickshell_runtime as runtime

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.config=self.root/'config';self.state=self.root/'state';self.r=self.root/'runtime'
        (self.r/'bin').mkdir(parents=True);self.binary=self.r/'bin/qs'
        self.binary.write_text('#!/bin/sh\nexit 0\n');self.binary.chmod(0o755)
        (self.r/'runtime.json').write_text(json.dumps({'schema':1,'qtBuildVersion':'6.12.1','binarySha256':runtime.digest(self.binary)}))
        self.qt=patch.object(runtime,'qt_version',return_value='6.12.1');self.qt.start()
    def tearDown(self):self.qt.stop();self.temp.cleanup()
    def test_selection_persists_and_restores_without_global_path(self):
        import os
        before=os.environ.get('PATH');backup=runtime.select(self.config,self.state,self.r)
        self.assertEqual(runtime.selected(self.config),str(self.binary))
        self.assertEqual((self.config/'quickshell-runtime.json').stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.config/'quickshell-runtime.json').stat().st_uid, os.getuid())
        self.assertEqual(os.environ.get('PATH'),before)
        runtime.restore(self.config,backup)
        self.assertFalse((self.config/'quickshell-runtime.json').exists())
    def test_qt_update_and_binary_tamper_fail_closed(self):
        runtime.select(self.config,self.state,self.r)
        with patch.object(runtime,'qt_version',return_value='6.12.2'):
            with self.assertRaisesRegex(RuntimeError,'different Qt'):
                runtime.selected(self.config)
        self.binary.write_text('changed')
        with self.assertRaisesRegex(RuntimeError,'changed after validation'):
            runtime.selected(self.config)
    def test_rollback_preserves_later_choice(self):
        backup=runtime.select(self.config,self.state,self.r)
        (self.config/'quickshell-runtime.json').write_text('{}')
        with self.assertRaisesRegex(RuntimeError,'preserving the later choice'):
            runtime.restore(self.config,backup)
    def test_unconfigured_uses_system_and_bad_config_is_rejected(self):
        with patch.object(runtime.shutil,'which',return_value='/system/qs'):
            self.assertEqual(runtime.selected(self.config),'/system/qs')
        self.config.mkdir();(self.config/'quickshell-runtime.json').write_text('invalid')
        with self.assertRaises(RuntimeError):runtime.selected(self.config)
    def test_stage_verified_binary_and_require_license(self):
        prefix=self.root/'prefix';(prefix/'bin').mkdir(parents=True)
        import shutil
        shutil.copy2(self.binary,prefix/'bin/qs')
        e=self.root/'evidence.json';e.write_text(json.dumps({'status':'verified-private-build','privateOffscreenProbe':{'importsPass':True,'exit':0,'qtMismatchWarning':False},'currentQt':'6.12.1','binarySha256':runtime.digest(self.binary),'version':'0.3.2','sourceCommit':'fixture','sourceURL':'https://example.test/source','sourceArchiveSha256':'fixture'}))
        with self.assertRaisesRegex(RuntimeError,'license'):
            runtime.stage(prefix,e,self.root/'data')
        license_dir=prefix/'share/licenses/quickshell';license_dir.mkdir(parents=True);(license_dir/'LICENSE').write_text('fixture license')
        staged=runtime.stage(prefix,e,self.root/'data')
        self.assertEqual(runtime.digest(staged/'bin/qs'),runtime.digest(self.binary))
        self.assertEqual(runtime.stage(prefix,e,self.root/'data'),staged)
        self.assertFalse(self.config.exists())

if __name__=='__main__':unittest.main()
