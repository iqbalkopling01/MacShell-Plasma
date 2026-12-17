"""Read-only native DND observation; never touches the user's notification server."""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import sys
import threading
import unittest
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
loader = importlib.machinery.SourceFileLoader('notification_bridge', str(Path(__file__).resolve().parents[1] / 'macshell-plasma-bridge'))
spec = importlib.util.spec_from_loader(loader.name, loader)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
loader.exec_module(module)

class NotificationTests(unittest.TestCase):
    def test_stale_replies_errors_and_spoofed_changes(self):
        calls = []
        app = module.BridgeApplication.__new__(module.BridgeApplication)
        app.bus = SimpleNamespace(call_async=lambda *a, **kw: calls.append((a, kw)))
        app.dbus = SimpleNamespace(Boolean=bool)
        app.condition = threading.Condition()
        app.state = {'sequence': 0}
        app.notification_generation = 0
        app.notification_owner_changed('', '', ':1.2')
        self.assertFalse(app.state['notificationAvailable'])
        self.assertEqual(calls[0][0][0], ':1.2')
        app.notification_properties_changed('org.freedesktop.Notifications', {'Inhibited': True}, [], ':1.fake')
        self.assertFalse(app.state['notificationAvailable'])
        app.notification_properties_changed('org.freedesktop.Notifications', {'Inhibited': True}, [], ':1.2')
        calls[0][1]['reply_handler'](False)
        self.assertTrue(app.state['notificationsInhibited'])
        app.notification_owner_changed('', ':1.2', ':1.3')
        calls[0][1]['reply_handler'](False)
        self.assertFalse(app.state['notificationAvailable'])
        calls[1][1]['reply_handler']('false')
        self.assertFalse(app.state['notificationAvailable'])
        app.notification_properties_changed('org.freedesktop.Notifications', {}, ['Inhibited'], ':1.3')
        calls[2][1]['error_handler'](RuntimeError('private external message'))
        self.assertFalse(app.state['notificationAvailable'])
        self.assertNotIn('private', app.state['notificationError'])
        app.notification_owner_changed('', ':1.3', '')
        calls[2][1]['reply_handler'](True)
        self.assertFalse(app.state['notificationAvailable'])

@unittest.skipUnless(os.environ.get('MACSHELL_TEST_PRIVATE_DBUS') == '1', 'Requires explicitly isolated D-Bus')
class PrivateBusTests(unittest.TestCase):
    def test_owner_loss_property_events_and_delayed_get(self):
        import dbus
        import dbus.service
        from dbus.mainloop.glib import DBusGMainLoop
        from gi.repository import GLib
        DBusGMainLoop(set_as_default=True)
        client = dbus.SessionBus(private=True)
        server = dbus.SessionBus(private=True)
        spoof = dbus.SessionBus(private=True)
        # Closed private connections must not kill a later test's GLib loop:
        # dbus-python otherwise exit(1)s when dispatching a disconnected bus.
        for connection in (client, server, spoof):
            connection.set_exit_on_disconnect(False)
        name = dbus.service.BusName('org.freedesktop.Notifications', server, do_not_queue=True)
        replies = []
        class Service(dbus.service.Object):
            @dbus.service.method('org.freedesktop.DBus.Properties', in_signature='ss', out_signature='v', async_callbacks=('reply', 'error'))
            def Get(self, interface, prop, reply, error):
                self.asserted = (interface, prop)
                replies.append(reply)
            @dbus.service.signal('org.freedesktop.DBus.Properties', signature='sa{sv}as')
            def PropertiesChanged(self, interface, values, invalidated):
                pass
        obj = Service(server, '/org/freedesktop/Notifications')
        evil = Service(spoof, '/org/freedesktop/Notifications')
        app = module.BridgeApplication(client, GLib, dbus, Path('/unused'))
        def drain():
            loop = GLib.MainLoop()
            GLib.timeout_add(100, lambda: (loop.quit(), False)[1])
            loop.run()
        try:
            app.watch_notifications();drain()
            self.assertEqual(obj.asserted, ('org.freedesktop.Notifications', 'Inhibited'))
            self.assertFalse(app.state['notificationAvailable'])
            evil.PropertiesChanged('org.freedesktop.Notifications', {'Inhibited': dbus.Boolean(True)}, []);drain()
            self.assertFalse(app.state['notificationAvailable'])
            obj.PropertiesChanged('org.freedesktop.Notifications', {'Inhibited': dbus.Boolean(True)}, []);drain()
            replies.pop(0)(dbus.Boolean(False));drain()
            self.assertTrue(app.state['notificationAvailable'])
            self.assertTrue(app.state['notificationsInhibited'])
            obj.PropertiesChanged('org.freedesktop.Notifications', {}, ['Inhibited']);drain()
            self.assertFalse(app.state['notificationAvailable'])
            server.release_name('org.freedesktop.Notifications');drain()
            replies.pop(0)(dbus.Boolean(True));drain()
            self.assertFalse(app.state['notificationAvailable'])
            self.assertFalse(app.state['notificationsInhibited'])
        finally:
            obj.remove_from_connection();evil.remove_from_connection()
            del name
            client.close();server.close();spoof.close()

if __name__ == '__main__':
    unittest.main()
