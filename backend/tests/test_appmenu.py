"""Run with dbus-run-session -- python backend/tests/test_appmenu.py."""
import sys
import os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import threading
import unittest
from types import SimpleNamespace
import dbus, dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
from appmenu import AppMenu, decode_layout
from bridge_core import ProtocolError
DBusGMainLoop(set_as_default=True)

class Exporter(dbus.service.Object):
    def __init__(self,bus):
        self.name=dbus.service.BusName('org.macshell.MenuTest',bus)
        super().__init__(self.name,'/Menu')
        self.enabled=True; self.clicked=[]; self.prepared=[]
    @dbus.service.method('com.canonical.dbusmenu',in_signature='i',out_signature='b')
    def AboutToShow(self,ident): self.prepared.append(int(ident)); return False
    @dbus.service.method('com.canonical.dbusmenu',in_signature='iias',out_signature='u(ia{sv}av)')
    def GetLayout(self,parent,depth,props):
        def node(i,p,c=[]): return dbus.Struct((dbus.Int32(i),dbus.Dictionary(p,signature='sv'),dbus.Array(c,signature='v')),signature='ia{sv}av')
        child=node(2,{'label':'_Action','enabled':self.enabled})
        menu=node(1,{'label':'_File','children-display':'submenu'},[child] if parent==1 else [])
        return dbus.UInt32(1),menu if parent==1 else node(0,{},[menu])
    @dbus.service.method('com.canonical.dbusmenu',in_signature='aias',out_signature='a(ia{sv})')
    def GetGroupProperties(self,ids,props): return [(i,{'enabled':self.enabled,'visible':True}) for i in ids]
    @dbus.service.method('com.canonical.dbusmenu',in_signature='isvu',out_signature='')
    def Event(self,i,event,data,timestamp): self.clicked.append((int(i),str(event)))

@unittest.skipUnless(os.environ.get("MACSHELL_TEST_PRIVATE_DBUS") == "1", "Requires explicitly isolated D-Bus")
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bus=dbus.SessionBus(); cls.exporter=Exporter(cls.bus)
    def setUp(self):
        self.exporter.enabled=True; self.exporter.clicked=[]
        self.app=SimpleNamespace(bus=self.bus,dbus=dbus,screen_locked=False,condition=threading.Condition(),state={'ready':True,'activeWindowId':'test','sequence':0})
        self.menu=AppMenu(self.app)
    def request(self,cmd):
        loop=GLib.MainLoop(); result=[]
        def finish(r): result.append(r); loop.quit()
        pending=SimpleNamespace(command=cmd,finish=finish)
        GLib.idle_add(self.menu.request,pending)
        timer=GLib.timeout_add_seconds(5,lambda:(loop.quit(),False)[1]);loop.run();GLib.source_remove(timer)
        self.assertTrue(result,'bounded request did not complete');return result[0]
    def bind(self):
        r=self.request({'action':'bind','windowId':'test','service':'org.macshell.MenuTest','path':'/Menu'})
        self.assertTrue(r['ok'],r);return r['token']
    def test_lazy_menu_real_dbus_click(self):
        token=self.bind();r=self.request({'action':'open','token':token,'id':1});self.assertEqual(r['menu']['children'][0]['label'],'Action')
        self.assertTrue(self.request({'action':'click','token':token,'id':2})['ok']);self.assertEqual(self.exporter.clicked,[(2,'clicked')]);self.assertIn(1,self.exporter.prepared)
    def test_enabled_rechecked_before_dispatch(self):
        t=self.bind();self.request({'action':'open','token':t,'id':1});self.exporter.enabled=False
        self.assertFalse(self.request({'action':'click','token':t,'id':2})['ok']);self.assertEqual(self.exporter.clicked,[])
    def test_stale_window_and_lock(self):
        t=self.bind();self.app.state['activeWindowId']='other';self.assertFalse(self.request({'action':'open','token':t,'id':1})['ok'])
        self.app.state['activeWindowId']='test';self.app.screen_locked=True;self.assertFalse(self.request({'action':'open','token':t,'id':1})['ok'])
    def test_superseded_token(self):
        old=self.bind();self.bind();self.assertFalse(self.request({'action':'open','token':old,'id':1})['ok'])
    def test_owner_loss_rejects_existing_session(self):
        token=self.bind()
        self.bus.release_name('org.macshell.MenuTest')
        try:
            self.assertFalse(self.request({'action':'open','token':token,'id':1})['ok'])
        finally:
            self.bus.request_name('org.macshell.MenuTest')

    def test_decode_limits_and_mnemonics(self):
        self.assertEqual(decode_layout((0,{'label':'A__B _C'},[]))['label'],'A_B C')
        with self.assertRaises(ProtocolError):decode_layout((0,{},[(i,{},[]) for i in range(1,258)]))
        with self.assertRaises(ProtocolError):decode_layout((0,{},[(0,{},[])]))
    def tearDown(self):
        for match in self.menu.matches:match.remove()
if __name__=='__main__':unittest.main()
