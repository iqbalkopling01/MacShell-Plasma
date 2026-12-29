"""Test queue lifecycle and socket framing with no desktop, bus, or sockets."""
import io
import json
import os
from pathlib import Path
import signal
import struct
import sys
import tempfile
import types
import unittest
from unittest import mock

from test_transport import bridge, FakeApplication
from bridge_core import ProtocolError, encode_json, offline_state


class FakeGLib:
    class MainLoop:
        def quit(self):
            pass

    def __init__(self):
        self.callbacks = {}
        self.counter = 0

    def timeout_add_seconds(self, seconds, callback, *args):
        self.counter += 1
        self.callbacks[self.counter] = (callback, args)
        return self.counter

    timeout_add = timeout_add_seconds

    def source_remove(self, identifier):
        self.callbacks.pop(identifier, None)


class FakeDBusError(Exception):
    def __init__(self, message, name=None):
        super().__init__(message)
        self.name = name


class SignalHandlerTests(unittest.TestCase):
    def check_callbacks(self, registrations, shutdown):
        self.assertEqual([entry[:2] for entry in registrations],
                         [(0, signal.SIGINT), (0, signal.SIGTERM)])
        self.assertFalse(registrations[0][2]())
        self.assertFalse(registrations[1][2](None))
        self.assertEqual(shutdown.call_count, 2)

    def test_modern_namespace_handles_signals_without_deprecated_api(self):
        registrations = []
        modern = types.SimpleNamespace(signal_add=lambda *args: registrations.append(args))
        gi = types.ModuleType("gi")
        gi.require_version = mock.Mock()
        repository = types.ModuleType("gi.repository")
        repository.GLibUnix = modern
        legacy = mock.Mock(side_effect=AssertionError("Deprecated API called"))
        glib = types.SimpleNamespace(PRIORITY_DEFAULT=0, unix_signal_add=legacy)
        shutdown = mock.Mock(return_value=False)
        with mock.patch.dict(sys.modules, {"gi": gi, "gi.repository": repository}):
            bridge.install_shutdown_handlers(glib, shutdown)
        gi.require_version.assert_called_once_with("GLibUnix", "2.0")
        legacy.assert_not_called()
        self.check_callbacks(registrations, shutdown)

    def test_older_glib_without_unix_typelib_keeps_signal_handling(self):
        registrations = []
        gi = types.ModuleType("gi")
        gi.require_version = mock.Mock(side_effect=ValueError("Namespace GLibUnix not available"))
        glib = types.SimpleNamespace(PRIORITY_DEFAULT=0,
                                     unix_signal_add=lambda *args: registrations.append(args))
        shutdown = mock.Mock(return_value=False)
        with mock.patch.dict(sys.modules, {"gi": gi}):
            bridge.install_shutdown_handlers(glib, shutdown)
        self.check_callbacks(registrations, shutdown)


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.glib = FakeGLib()
        dbus = types.SimpleNamespace(exceptions=types.SimpleNamespace(DBusException=FakeDBusError))
        self.app = bridge.BridgeApplication(None, self.glib, dbus, Path("/test/kwin/main.js"))
        self.app.publish_state(encode_json(offline_state()))

    def test_queue_long_poll_and_completion(self):
        pending = bridge.PendingAction({"action": "focus", "windowId": "a"})
        self.app.queue_action(pending)
        replies = []
        self.app.next_action(replies.append)
        self.assertEqual(json.loads(replies[0])["command"], pending.command)
        self.assertFalse(pending.event.is_set())
        self.app.complete(pending.request_id, '{"ok":true,"status":"requested"}')
        self.assertTrue(pending.event.is_set())
        self.assertEqual(pending.result["status"], "requested")
        self.assertNotIn(pending.request_id, self.app.pending)

    def test_renderer_recovers_without_restarting_bridge(self):
        self.app.bus = mock.Mock()
        self.app.bus.call_blocking.side_effect = [True, False, True]
        for expected in [True, False, True]:
            self.app.refresh_renderer()
            self.assertEqual(self.app.state["capabilities"]["nativeBlurAvailable"], expected)
            self.app.publish_state(encode_json(offline_state()))
            self.assertEqual(self.app.state["capabilities"]["nativeBlurAvailable"], expected)

    def test_renderer_bus_failure_removes_stale_capability(self):
        self.app.bus = mock.Mock()
        self.app.bus.call_blocking.return_value = True
        self.app.refresh_renderer()
        self.app.bus.call_blocking.side_effect = RuntimeError("compositor disconnected")
        self.app.refresh_renderer()
        self.assertFalse(self.app.state["capabilities"]["nativeBlurAvailable"])

    def test_cancelled_queued_action_is_never_delivered(self):
        pending = bridge.PendingAction({"action": "close", "windowId": "gone"})
        self.app.queue_action(pending)
        self.app.cancel_action(pending.request_id)
        replies = []
        self.app.next_action(replies.append)
        self.assertEqual(replies, [])
        self.app.waiter_timeout()
        self.assertEqual(json.loads(replies[0]), {})

    def test_pending_long_poll_is_woken_by_action(self):
        replies = []
        self.app.next_action(replies.append)
        pending = bridge.PendingAction({"action": "showDesktop"})
        self.app.queue_action(pending)
        self.assertEqual(json.loads(replies[0])["requestId"], pending.request_id)
        self.assertEqual(self.glib.callbacks, {})

    def test_unchanged_snapshot_keeps_sequence(self):
        before = self.app.state["sequence"]
        self.app.publish_state(encode_json(offline_state()))
        self.assertEqual(self.app.state["sequence"], before)

    def test_offline_clears_windows_and_fails_queued_actions(self):
        pending = bridge.PendingAction({"action": "showDesktop"})
        self.app.queue_action(pending)
        self.app.set_offline("KWin restarted")
        self.assertFalse(self.app.state["ready"])
        self.assertEqual(self.app.state["windows"], [])
        self.assertFalse(pending.result["ok"])
        self.assertEqual(self.app.pending, {})

    def test_not_ready_rejects_action_instead_of_waiting(self):
        self.app.set_offline("No KWin")
        pending = bridge.PendingAction({"action": "showDesktop"})
        self.app.queue_action(pending)
        self.assertFalse(pending.result["ok"])
        self.assertEqual(pending.result["error"], "No KWin")

    def test_only_current_kwin_unique_bus_owner_can_publish(self):
        self.app.kwin_owner = ":1.42"
        self.app.require_kwin(":1.42")
        with self.assertRaises(FakeDBusError):
            self.app.require_kwin(":1.43")


class FakePeer:
    def __init__(self, uid=None):
        self.uid = os.getuid() if uid is None else uid

    def getsockopt(self, *_args):
        return struct.pack("3i", 123, self.uid, 123)

    def settimeout(self, _seconds):
        pass


class HandlerTests(unittest.TestCase):
    def run_handler(self, raw, uid=None):
        app = FakeApplication()
        handler = bridge.BridgeHandler.__new__(bridge.BridgeHandler)
        handler.request = FakePeer(uid)
        handler.server = types.SimpleNamespace(app=app)
        handler.rfile = io.BytesIO(raw)
        handler.wfile = io.BytesIO()
        handler.handle()
        return handler.wfile.getvalue(), app

    def test_typed_command_and_acknowledgement(self):
        reply, app = self.run_handler(b'{"op":"action","command":{"action":"minimize","windowId":"a"}}\n')
        self.assertTrue(json.loads(reply)["ok"])
        self.assertEqual(app.received[0], {"action": "minimize", "windowId": "a", "value": True})

    def test_foreign_uid_receives_no_response(self):
        reply, app = self.run_handler(b'{"op":"stop"}\n', uid=os.getuid() + 1)
        self.assertEqual(reply, b"")
        self.assertFalse(app.stopping)

    def test_invalid_frame_and_extra_fields_are_rejected(self):
        for raw in (b'{"op":"status"}', b'{"op":"stop","unexpected":true}\n',
                    b'{"op":"action","command":{"action":"eval","script":"x"}}\n'):
            reply, app = self.run_handler(raw)
            self.assertFalse(json.loads(reply)["ok"])
            self.assertFalse(app.stopping)

    def test_private_directory_permissions_checked_without_socket(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bridge.sock"
            bridge.private_socket_directory(path)
            os.chmod(directory, 0o755)
            try:
                with self.assertRaises(ProtocolError):
                    bridge.private_socket_directory(path)
            finally:
                os.chmod(directory, 0o700)


if __name__ == "__main__":
    unittest.main()

class SpotlightSafetyTests(unittest.TestCase):
    def test_verified_session_runtime_dispatch_bypasses_slow_launcher(self):
        app = bridge.BridgeApplication(mock.Mock(), FakeGLib(), mock.Mock(), Path('/test/main.js'))
        app.bus.call_blocking.return_value = False
        env = {'MACSHELL_PLASMA_QS_EXECUTABLE':'/verified runtime/bin/qs',
               'MACSHELL_PLASMA_QML_DIR':'/test configuration/MacShell'}
        with mock.patch.dict(bridge.os.environ, env), mock.patch.object(bridge.subprocess, 'Popen') as launch:
            app.spotlight_toggle()
            self.assertEqual(launch.call_args.args[0], ['/verified runtime/bin/qs', '--path',
                '/test configuration/MacShell', 'ipc', 'call', 'spotlight', 'toggle'])
            launch.reset_mock()
            app.bus.call_blocking.return_value = True
            app.spotlight_toggle()
            launch.assert_not_called()
    def test_unlocked_dispatch_uses_argument_list(self):
        app = bridge.BridgeApplication(mock.Mock(), FakeGLib(), mock.Mock(), Path('/test/main.js'))
        app.bus.call_blocking.return_value = False
        env = {'MACSHELL_PLASMA_QS_EXECUTABLE': '', 'MACSHELL_PLASMA_QML_DIR': ''}
        with mock.patch.dict(bridge.os.environ, env), mock.patch.object(bridge.subprocess, 'Popen') as launch:
            app.spotlight_toggle()
            self.assertEqual(launch.call_args.args[0][-3:], ['ipc','spotlight','toggle'])
    def test_lock_and_bus_errors_fail_closed(self):
        app = bridge.BridgeApplication(mock.Mock(), FakeGLib(), mock.Mock(), Path('/test/main.js'))
        with mock.patch.object(bridge.subprocess, 'Popen') as launch:
            app.bus.call_blocking.return_value = True; app.spotlight_toggle()
            app.bus.call_blocking.side_effect = RuntimeError('bus down'); app.spotlight_toggle()
            launch.assert_not_called()

    def test_glass_fallback_persists_native_balanced_and_dispatches_ipc(self):
        with tempfile.TemporaryDirectory() as tmp:
            glass_file = Path(tmp) / 'glass.json'
            glass_file.write_text(json.dumps({'renderer': 'true-liquid-glass', 'profile': 'ultra', 'options': {'blur': 8}}))
            app = bridge.BridgeApplication(mock.Mock(), FakeGLib(), mock.Mock(), Path('/test/main.js'))
            env = {'MACSHELL_PLASMA_CONFIG_DIR': tmp, 'MACSHELL_PLASMA_QS_EXECUTABLE': '/verified/bin/qs', 'MACSHELL_PLASMA_QML_DIR': '/test/MacShell'}
            with mock.patch.dict(bridge.os.environ, env), mock.patch.object(bridge.subprocess, 'Popen') as launch:
                app.glass_fallback()
                saved = json.loads(glass_file.read_text())
                self.assertEqual(saved['renderer'], 'native')
                self.assertEqual(saved['profile'], 'balanced')
                self.assertEqual(saved['options']['blur'], 8)
                self.assertEqual(launch.call_args.args[0], ['/verified/bin/qs', '--path', '/test/MacShell', 'ipc', 'call', 'visuals', 'fallback'])

    def test_capture_hud_toggle_dispatches_ipc_and_fails_closed_when_locked(self):
        app = bridge.BridgeApplication(mock.Mock(), FakeGLib(), mock.Mock(), Path('/test/main.js'))
        app.bus.call_blocking.return_value = False
        env = {'MACSHELL_PLASMA_QS_EXECUTABLE': '/verified/bin/qs', 'MACSHELL_PLASMA_QML_DIR': '/test/MacShell'}
        with mock.patch.dict(bridge.os.environ, env), mock.patch.object(bridge.subprocess, 'Popen') as launch:
            app.capture_hud_toggle()
            self.assertEqual(launch.call_args.args[0], ['/verified/bin/qs', '--path',
                '/test/MacShell', 'ipc', 'call', 'capture', 'toggle'])
            launch.reset_mock()
            app.bus.call_blocking.return_value = True
            app.capture_hud_toggle()
            app.bus.call_blocking.side_effect = RuntimeError('bus down')
            app.capture_hud_toggle()
            launch.assert_not_called()

    def test_kdeconnect_owner_changed_updates_snapshot_without_activation(self):
        bus = mock.Mock()
        bus.name_has_owner.return_value = False
        app = bridge.BridgeApplication(bus, FakeGLib(), mock.Mock(), Path('/test/main.js'))
        app.watch_kdeconnect()
        self.assertFalse(app.kdeconnect_available)
        bus.get_object.assert_not_called()
        app.kdeconnect_owner_changed('org.kde.kdeconnect', '', ':1.99')
        self.assertTrue(app.kdeconnect_available)
        self.assertTrue(app.state.get('kdeConnectAvailable'))
        app.kdeconnect_owner_changed('org.kde.kdeconnect', ':1.99', '')
        self.assertFalse(app.kdeconnect_available)
        self.assertFalse(app.state.get('kdeConnectAvailable'))
