"""Isolated entry-guard contract; no real Niri or appearance writer invoked."""
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
GUARD=Path(__file__).with_name('niri-session-guard.sh')
class SessionGuard(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
  self.runtime=self.root/'runtime';self.runtime.mkdir();self.sock=socket.socket(socket.AF_UNIX);self.sock.bind(str(self.runtime/'niri.sock'))
  self.bin=self.root/'bin';self.bin.mkdir();self.niri=self.bin/'niri';self.niri.write_text('#!/bin/sh\n[ "$1 $2" = "msg version" ]\n');self.niri.chmod(0o755)
 def tearDown(self):self.sock.close();self.temp.cleanup()
 def invoke(self,desktop='niri',endpoint=None):
  env=dict(os.environ,XDG_CURRENT_DESKTOP=desktop,XDG_RUNTIME_DIR=str(self.runtime),NIRI_SOCKET=str(endpoint or self.runtime/'niri.sock'),PATH=str(self.bin)+':/usr/bin:/bin')
  result=subprocess.run(['bash','-c','source "$1"; macshell_require_niri_session || exit 0; printf applied > "$2"','guard',str(GUARD),str(self.root/'write')],env=env,capture_output=True,text=True)
  self.assertEqual(result.returncode,0);return (self.root/'write').exists(),result.stderr
 def test_kde_never_reaches_writer_even_with_niri_socket(self):self.assertFalse(self.invoke('KDE')[0])
 def test_colon_desktop_plasma_rejected(self):self.assertFalse(self.invoke('Plasma:niri')[0])
 def test_missing_socket_never_reaches_writer(self):self.assertFalse(self.invoke(endpoint=self.runtime/'absent')[0])
 def test_socket_outside_runtime_rejected(self):
  s=socket.socket(socket.AF_UNIX);p=self.root/'outside';s.bind(str(p))
  try:self.assertFalse(self.invoke(endpoint=p)[0])
  finally:s.close()
 def test_valid_niri_contract_reaches_original_writer(self):self.assertTrue(self.invoke()[0])
 def test_dead_niri_ipc_rejected(self):
  self.niri.write_text('#!/bin/sh\nexit 1\n');self.assertFalse(self.invoke()[0])
 def test_staged_hash_registered_before_replacement(self):
  target=self.root/'target';target.write_text('before');target.chmod(0o640)
  helper=self.root/'helper.py';helper.write_text('import os,sys,json;from pathlib import Path;Path(os.environ["LOG"]).write_text(json.dumps({"argv":sys.argv[1:],"current":Path(os.environ["TARGET"]).read_text()}))')
  env=dict(os.environ,MACSHELL_RECEIPT_TOKEN='abc',MACSHELL_RECEIPT_WRITER='apply-gtk-theme.sh',MACSHELL_RECEIPT_HELPER=str(helper),TARGET=str(target),LOG=str(self.root/'log'))
  result=subprocess.run(['bash','-c','source "$1"; printf generated | macshell_receipt_replace kdeglobals "$2"','guard',str(GUARD),str(target)],env=env,capture_output=True,text=True)
  self.assertEqual(result.returncode,0)
  import json,hashlib
  observed=json.loads((self.root/'log').read_text());self.assertEqual(observed['current'],'before')
  self.assertEqual(observed['argv'][-1],hashlib.sha256(b'generated').hexdigest())
  self.assertEqual(target.read_text(),'generated');self.assertEqual(target.stat().st_mode&0o777,0o640)
 def test_staging_without_profile_preserves_niri_write(self):
  target=self.root/'target'
  env=dict(os.environ);env.pop('MACSHELL_RECEIPT_TOKEN',None)
  result=subprocess.run(['bash','-c','source "$1"; printf generated | macshell_receipt_replace kdeglobals "$2"','guard',str(GUARD),str(target)],env=env,capture_output=True,text=True)
  self.assertEqual(result.returncode,0);self.assertEqual(target.read_text(),'generated')
if __name__=='__main__':unittest.main()
