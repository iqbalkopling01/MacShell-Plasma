import importlib.util,json,tempfile,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('policy',Path(__file__).resolve().parent.parent/'packaging/chrome_theme_policy.py');policy=importlib.util.module_from_spec(spec);spec.loader.exec_module(policy)
class PolicyTest(unittest.TestCase):
 def test_roundtrip_preserves_unrelated_policy(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'policy.json';b=Path(d)/'backup.json';original=b'{"BrowserThemeColor":"#0E0E10","BackgroundModeEnabled":false,"FutureKey":[1,2]}\n';p.write_bytes(original)
   policy.apply(p,b);self.assertEqual(json.loads(p.read_bytes()),{'BackgroundModeEnabled':False,'FutureKey':[1,2]});policy.restore(p,b);self.assertEqual(p.read_bytes(),original)
 def test_restore_preserves_later_admin_change(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'policy.json';b=Path(d)/'backup.json';p.write_text('{"BrowserThemeColor":"#000000"}');policy.apply(p,b);p.write_text('{"NewAdminKey":true}')
   with self.assertRaises(RuntimeError):policy.restore(p,b)
   self.assertEqual(json.loads(p.read_text()),{'NewAdminKey':True})
 def test_no_color_no_change(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'policy.json';b=Path(d)/'backup.json';p.write_text('{"BackgroundModeEnabled":false}')
   self.assertFalse(policy.apply(p,b)['changed']);self.assertFalse(b.exists())
if __name__=='__main__':unittest.main()
