import importlib.machinery, importlib.util
from pathlib import Path
import sys,threading,unittest,os
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
loader=importlib.machinery.SourceFileLoader('menu_bridge',str(Path(__file__).resolve().parents[1]/'macshell-plasma-bridge'))
spec=importlib.util.spec_from_loader(loader.name,loader);module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;loader.exec_module(module)
class LockTests(unittest.TestCase):
 def test_stale_startup_reply_cannot_unlock(self):
  calls=[]
  app=module.BridgeApplication.__new__(module.BridgeApplication)
  app.bus=SimpleNamespace(get_name_owner=lambda name:':1.2',call_async=lambda *a,**kw:calls.append(kw))
  app.condition=threading.Condition();app.state={'sequence':0};app.lock_generation=0
  app.lock_owner_changed('', '', ':1.2');self.assertTrue(app.screen_locked)
  app.lock_changed(True,sender=':1.2');calls[0]['reply_handler'](False);self.assertTrue(app.screen_locked)
  app.lock_changed(False,sender=':1.fake');self.assertTrue(app.screen_locked)
  app.lock_changed(False,sender=':1.2');self.assertFalse(app.screen_locked)
  app.lock_owner_changed('',':1.2','');self.assertTrue(app.screen_locked)
@unittest.skipUnless(os.environ.get("MACSHELL_TEST_PRIVATE_DBUS") == "1", "Requires explicitly isolated D-Bus")
class MenuLeaseTests(unittest.TestCase):
 def test_consumer_disconnect_releases_queued_marker(self):
  import socket
  from gi.repository import GLib
  from dbus.mainloop.glib import DBusGMainLoop
  import dbus,dbus.service
  DBusGMainLoop(set_as_default=True)
  bus=dbus.SessionBus()
  app=module.BridgeApplication(bus,GLib,dbus,Path('/unused'))
  self.assertFalse(bus.name_has_owner('org.kde.kappmenuview'))
  peer,connection=socket.socketpair();closed=threading.Event()
  try:
   app.add_menu_consumer('one',connection,closed)
   self.assertTrue(bus.name_has_owner('org.kde.kappmenuview'))
   peer.close()
   loop=GLib.MainLoop();GLib.timeout_add(100,lambda:(loop.quit(),False)[1]);loop.run()
   self.assertTrue(closed.is_set());self.assertFalse(bus.name_has_owner('org.kde.kappmenuview'))
   app.remove_menu_consumer('one') # idempotent handler-finally cleanup
  finally:
   peer.close();connection.close()

if __name__=='__main__':unittest.main()
