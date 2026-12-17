import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('renderer',Path(__file__).parents[1]/'renderer.py'); r=importlib.util.module_from_spec(spec); spec.loader.exec_module(r)

class RendererTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.env=patch.dict(os.environ,{'XDG_CONFIG_HOME':str(self.root/'config'),'XDG_DATA_HOME':str(self.root/'data'),'XDG_STATE_HOME':str(self.root/'state'),'MACSHELL_PLASMA_CONFIG_DIR':str(self.root/'config/macshell-plasma')}); self.env.start()
        self.version=patch.object(r,'kwin_version',return_value=r.EXPECTED_VERSION); self.version.start()
        self.source=self.root/'effect.so'; self.source.write_bytes(b'\x7fELFtest-fixture')
    def tearDown(self): self.version.stop(); self.env.stop(); self.tmp.cleanup()
    def test_approval_compatibility_and_tamper(self):
        with self.assertRaises(RuntimeError): r.install(self.source)
        backup=r.install(self.source,True); self.assertTrue(r.approved())
        self.assertTrue((backup/'emergency-disable.sh').stat().st_mode & 0o100)
        with patch.object(r,'kwin_version',return_value='6.8.4'): self.assertFalse(r.approved())
        r.paths()['plugin'].write_bytes(b'changed'); self.assertFalse(r.approved())
        with self.assertRaises(RuntimeError): r.rollback(backup)
        self.assertEqual(r.paths()['plugin'].read_bytes(),b'changed')
    def test_scoped_restore(self):
        p=r.paths(); r.atomic(p['preferences'],b'{"renderer":"native"}')
        backup=r.install(self.source,True); r.rollback(backup)
        self.assertFalse(p['plugin'].exists()); self.assertEqual(p['preferences'].read_bytes(),b'{"renderer":"native"}')
    def test_disable_no_compositor(self):
        r.install(self.source,True)
        with patch.object(r.subprocess,'run',side_effect=AssertionError('must not invoke a process')): r.disable()
        self.assertFalse(r.paths()['gate'].exists()); self.assertFalse(r.paths()['marker'].exists())
        self.assertEqual(json.loads(r.paths()['preferences'].read_text())['renderer'],'native')

    def test_system_install_and_cas_recovery_isolated(self):
        # All privileged destinations and identity checks mocked; no system writes.
        uid=os.getuid()
        if uid==0: self.skipTest('Fixture needs unprivileged source ownership')
        target=self.root/'system/plugin.so'; state=self.root/'system/backups'
        with patch.object(r,'SYSTEM_PLUGIN',target), patch.object(r,'SYSTEM_STATE',state), patch.object(r.os,'geteuid',return_value=0), patch.dict(os.environ,{'PKEXEC_UID':str(uid)}):
            r.install_system(self.source,r.digest(self.source))
            self.assertEqual(target.read_bytes(),self.source.read_bytes())
            backup=next(state.iterdir())
            original_stat=Path.stat
            def fake_stat(path,*args,**kwargs):
                st=original_stat(path,*args,**kwargs)
                if path==backup/'manifest.json':
                    parts=list(st); parts[4]=0; return os.stat_result(parts)
                return st
            with patch.object(Path,'stat',fake_stat): r.rollback_system(backup)
            self.assertFalse(target.exists())
            with self.assertRaises(RuntimeError): r.install_system(self.source,'0'*64)
    def test_system_user_install_does_not_claim_resident_readiness(self):
        import contextlib
        import io
        output=io.StringIO()
        target=self.root/'system-plugin.so'; target.write_bytes(self.source.read_bytes())
        with patch.object(r,'SYSTEM_PLUGIN',target), contextlib.redirect_stdout(output):
            r.install(self.source,True,system=True)
        report=json.loads(output.getvalue())
        self.assertTrue(report['pluginPathDiscoverable'])
        self.assertFalse(report['residentCodeVerified'])
        self.assertFalse(report['loaded'])
        self.assertTrue(report['freshCompositorRequired'])
        self.assertTrue(report['requiresLogin'])

    def test_disable_then_restore(self):
        backup=r.install(self.source,True); r.disable(); r.rollback(backup)
        self.assertFalse(r.paths()['plugin'].exists()); self.assertFalse(r.paths()['preferences'].exists())

    def test_environment_script_guards_non_kde_sessions(self):
        import subprocess
        r.install(self.source, True)
        env_script = r.paths()['environment']
        content = env_script.read_text()
        self.assertIn('XDG_CURRENT_DESKTOP', content)
        kde_out = subprocess.check_output(
            ['sh', '-c', f'. "{env_script}" && printf %s "${{QT_PLUGIN_PATH:-}}"'],
            env={'PATH': '/usr/bin:/bin', 'XDG_CURRENT_DESKTOP': 'KDE'}, text=True
        )
        self.assertIn('macshell-plasma-renderer', kde_out)
        niri_out = subprocess.check_output(
            ['sh', '-c', f'. "{env_script}" && printf %s "${{QT_PLUGIN_PATH:-}}"'],
            env={'PATH': '/usr/bin:/bin', 'XDG_CURRENT_DESKTOP': 'niri'}, text=True
        )
        self.assertEqual(niri_out, '')

if __name__=='__main__': unittest.main()
