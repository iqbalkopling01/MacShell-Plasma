"""Real CLI process tests using a private fake powerprofilesctl, never host power."""
import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
SERVICE=Path(__file__).with_name('plasma_services.py')
class PowerProfileTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.profile=self.root/'profile';self.profile.write_text('balanced')
  self.tool=self.root/'powerprofilesctl';self.tool.write_text('''#!/usr/bin/python
import os,sys
from pathlib import Path
p=Path(os.environ['TEST_PROFILE'])
if sys.argv[1]=='get':
 print('unknown' if os.environ.get('TEST_MODE')=='unknown' else p.read_text());sys.exit(0)
if os.environ.get('TEST_MODE')=='deny':
 print('Permission denied',file=sys.stderr);sys.exit(1)
if os.environ.get('TEST_MODE')!='noop':p.write_text(sys.argv[2])
''');self.tool.chmod(0o755)
  self.env=dict(os.environ,PATH=str(self.root),TEST_PROFILE=str(self.profile))
 def tearDown(self):self.tmp.cleanup()
 def invoke(self,mode,behavior=''):
  p=subprocess.run([sys.executable,str(SERVICE),'powerprofile',mode],env=dict(self.env,TEST_MODE=behavior),capture_output=True,text=True,timeout=8)
  return p.returncode,json.loads(p.stdout)
 def test_native_get_and_confirmed_set(self):
  self.assertEqual(self.invoke('state')[1]['profile'],'balanced')
  code,result=self.invoke('power-saver');self.assertEqual(code,0);self.assertEqual(result['profile'],'power-saver')
 def test_denied_set_rereads_actual(self):
  code,result=self.invoke('performance','deny');self.assertEqual(code,1);self.assertEqual(result['profile'],'balanced');self.assertIn('Permission denied',result['error'])
 def test_successful_noop_is_not_claimed_as_change(self):
  code,result=self.invoke('performance','noop');self.assertEqual(code,1);self.assertEqual(result['profile'],'balanced');self.assertFalse(result['ok'])
 def test_missing_or_unknown_clears_available_selection(self):
  code,result=self.invoke('state','unknown');self.assertEqual(code,1);self.assertFalse(result['available']);self.assertEqual(result['profile'],'')
  self.tool.unlink();code,result=self.invoke('state');self.assertEqual(code,1);self.assertFalse(result['available']);self.assertEqual(result['profile'],'')
 def test_dbus_upower_powerprofiles_fallback_when_cli_absent(self):
  self.tool.unlink()
  busctl=self.root/'busctl';busctl.write_text('''#!/usr/bin/python
import json,os,sys
from pathlib import Path
p=Path(os.environ['TEST_PROFILE'])
if 'get-property' in sys.argv:
 print(json.dumps({'type':'s','data':p.read_text().strip()}));sys.exit(0)
if 'set-property' in sys.argv:
 p.write_text(sys.argv[-1]);sys.exit(0)
sys.exit(1)
''');busctl.chmod(0o755)
  code,result=self.invoke('state');self.assertEqual(code,0);self.assertTrue(result['available']);self.assertEqual(result['profile'],'balanced')
  code,result=self.invoke('performance');self.assertEqual(code,0);self.assertEqual(result['profile'],'performance')
if __name__=='__main__':unittest.main()
