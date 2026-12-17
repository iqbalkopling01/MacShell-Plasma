from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge_core import ProtocolError, encode_json, offline_state, parse_json, socket_path, validate_action, validate_snapshot


class ActionValidationTests(unittest.TestCase):
    def test_accepts_window_actions_and_preserves_ids_as_data(self):
        identifier = "{26e597e4-1077-4090-a239-346098b7f300}"
        for action in ("focus", "close", "minimize", "maximize", "fullscreen"):
            command = validate_action({"action": action, "windowId": identifier})
            self.assertEqual(command["windowId"], identifier)
        self.assertEqual(validate_action({"action": "minimize", "windowId": identifier})["value"], True)
        self.assertEqual(validate_action({"action": "maximize", "windowId": identifier})["value"], "toggle")

    def test_exact_selector_is_data_without_shell_interpolation(self):
        selector = {"appId": "org.quickshell", "title": "MacShell ' `$(touch /tmp/no)` Settings"}
        self.assertEqual(validate_action({"action": "focus", "selector": selector})["selector"], selector)

    def test_rejects_ambiguous_targets_and_unsupported_actions(self):
        invalid = [
            {"action": "exec", "command": "touch /tmp/no"},
            {"action": "focus"},
            {"action": "focus", "windowId": "1", "selector": {"title": "A"}},
            {"action": "focus", "selector": {}},
            {"action": "focus", "selector": {"regex": ".*"}},
            {"action": "focus", "windowId": "1", "script": "workspace.activeWindow.closeWindow()"},
            {"action": "fullscreen", "windowId": "1", "value": 1},
            {"action": "minimize", "windowId": "1", "value": "true"},
            {"action": "switchDesktop", "desktopId": ""},
            {"action": "showDesktop", "windowId": "1"},
        ]
        for command in invalid:
            with self.subTest(command=command), self.assertRaises(ProtocolError):
                validate_action(command)

    def test_dock_click_contract(self):
        command = {"action":"dockClick","windowIds":["a","b"],"appId":"org.test.App","minimizeActive":True}
        self.assertEqual(validate_action(command), command)
        self.assertEqual(validate_action({**command,"windowIds":["a","a"]})["windowIds"],["a"])
        for change in [{"windowIds":"a"},{"minimizeActive":1},{"appId":""},{"extra":True}]:
            with self.subTest(change=change), self.assertRaises(ProtocolError): validate_action({**command, **change})

    def test_desktop_output_selection(self):
        command = {"action": "switchDesktop", "desktopId": "desktop-a", "outputName": "DP-1"}
        self.assertEqual(validate_action(command), command)
        command = {"action": "moveToDesktop", "desktopId": "desktop-b", "windowId": "window"}
        self.assertEqual(validate_action(command), command)


class JsonTests(unittest.TestCase):
    def test_rejects_duplicate_keys_non_finite_values_and_large_messages(self):
        for raw in ('{"action":"focus","action":"close"}', '{"a":NaN}', '[]', '{bad}'):
            with self.subTest(raw=raw), self.assertRaises(ProtocolError):
                parse_json(raw)
        with self.assertRaises(ProtocolError):
            parse_json('{"a":"long"}', limit=3)

    def test_unicode_title_round_trip(self):
        original = {"title": "Halo — 日本語 🐧"}
        self.assertEqual(parse_json(encode_json(original)), original)

    def test_snapshot_requires_schema_and_real_window_ids(self):
        state = offline_state()
        state["windows"] = [{"id": "window-id"}]
        result = validate_snapshot(encode_json(state))
        self.assertTrue(result["ready"])
        self.assertTrue(result["connected"])
        state["windows"] = [{"id": ""}]
        with self.assertRaises(ProtocolError):
            validate_snapshot(encode_json(state))

    def test_runtime_directory_and_override(self):
        with patch.dict(os.environ, {"XDG_RUNTIME_DIR": "/run/user/1234"}, clear=True):
            self.assertEqual(socket_path(), Path("/run/user/1234/macshell-plasma/bridge.sock"))
        with patch.dict(os.environ, {"MACSHELL_PLASMA_SOCKET": "relative/path"}, clear=True):
            with self.assertRaises(ProtocolError):
                socket_path()


if __name__ == "__main__":
    unittest.main()
