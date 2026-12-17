"""Exercise the real socket server and CLI without requiring a user session."""
import importlib.util
import importlib.machinery
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bridge_core import ProtocolError, offline_state

loader = importlib.machinery.SourceFileLoader("macshell_bridge", str(ROOT / "macshell-plasma-bridge"))
spec = importlib.util.spec_from_loader(loader.name, loader)
bridge = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = bridge
loader.exec_module(bridge)


class ImmediateGLib:
    @staticmethod
    def idle_add(callback, *args):
        return callback(*args)


class FakeApplication:
    GLib = ImmediateGLib

    def __init__(self):
        self.stopping = False
        self.condition = threading.Condition()
        self.state = offline_state()
        self.state.update(ready=True, connected=True, sequence=1, error="")
        self.received = []
        self.appmenu = type("Menu", (), {"request": lambda _, pending: pending.finish({"ok": True, "menu": {"id": 0, "children": []}})})()

    def status(self):
        return {"ok": True, "ready": self.state["ready"]}

    def queue_action(self, pending):
        self.received.append(pending.command)
        pending.finish({"ok": True, "status": "requested"})

    def shutdown(self):
        self.stopping = True
        with self.condition:
            self.condition.notify_all()


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="macshell-bridge-test-")
        self.path = Path(self.directory.name) / "bridge.sock"
        self.app = FakeApplication()
        try:
            self.server = bridge.BridgeServer(self.path, self.app)
        except PermissionError as error:
            self.directory.cleanup()
            self.skipTest(f"The execution sandbox does not allow Unix sockets: {error}")
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.env = {**os.environ, "MACSHELL_PLASMA_SOCKET": str(self.path)}

    def tearDown(self):
        self.app.shutdown()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)
        self.directory.cleanup()

    def cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "macshell-plasma-bridge"), *args],
                              env=self.env, capture_output=True, text=True, timeout=5)

    def test_appmenu_cli_crosses_same_uid_socket(self):
        result = self.cli("appmenu", '{"action":"bind","windowId":"fixture","service":"org.test.Menu","path":"/Menu"}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["menu"]["children"], [])

    def test_status_and_json_action_cross_real_socket(self):
        result = self.cli("status")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["ready"])
        action = {"action": "focus", "selector": {"title": "Title with ' quotes and $(shell)"}}
        result = self.cli("action", json.dumps(action))
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(json.loads(result.stdout)["requestId"])
        self.assertEqual(self.app.received, [action])

    def test_server_independently_rejects_unvalidated_action(self):
        with socket.socket(socket.AF_UNIX) as client:
            client.connect(str(self.path))
            client.sendall(b'{"op":"action","command":{"action":"exec","code":"x"}}\n')
            reply = json.loads(client.makefile("rb").readline())
        self.assertFalse(reply["ok"])
        self.assertEqual(self.app.received, [])

    def test_subscriber_gets_initial_state_and_changed_state(self):
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(2)
            client.connect(str(self.path))
            client.sendall(b'{"op":"subscribe"}\n')
            with client.makefile("rb") as reader:
                self.assertEqual(json.loads(reader.readline())["sequence"], 1)
                with self.app.condition:
                    self.app.state = {**self.app.state, "sequence": 2, "activeWindowId": "new-window"}
                    self.app.condition.notify_all()
                snapshot = json.loads(reader.readline())
                self.assertEqual(snapshot["activeWindowId"], "new-window")

    def test_status_reports_offline_through_exit_status(self):
        self.app.state["ready"] = False
        result = self.cli("status")
        self.assertEqual(result.returncode, 1)

    def test_private_directory_refuses_insecure_permissions(self):
        os.chmod(self.directory.name, 0o755)
        try:
            with self.assertRaises(ProtocolError):
                bridge.private_socket_directory(self.path)
        finally:
            os.chmod(self.directory.name, 0o700)


if __name__ == "__main__":
    unittest.main()
