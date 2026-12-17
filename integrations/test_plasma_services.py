"""Transport tests. These do not claim a real Plasma/Spectacle runtime test."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("plasma_services", Path(__file__).with_name("plasma_services.py"))
svc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(svc)


class ServicesTest(unittest.TestCase):
    def args(self, *values):
        return svc.parser().parse_args(values)

    def test_location_never_focuses_unrelated_filemanager_owner(self):
        wrong = {"id": "nautilus", "appId": "org.gnome.Nautilus", "title": "fixture"}
        right = {"id": "hyprfm", "appId": "hyprfm", "title": "fixture", "minimized": True}
        self.assertEqual(svc.location_window([wrong, right], {"hyprfm"}, {"nautilus", "hyprfm"}, "fixture"), right)
        self.assertIsNone(svc.location_window([wrong], {"hyprfm"}, set(), "fixture"))

    def test_location_refuses_ambiguous_existing_windows(self):
        a = {"id": "a", "appId": "org.kde.dolphin", "title": "one — Dolphin"}
        b = {"id": "b", "appId": "org.kde.dolphin", "title": "two — Dolphin"}
        self.assertIsNone(svc.location_window([a, b], {"org.kde.dolphin"}, {"a", "b"}, "unknown"))
        self.assertEqual(svc.location_window([a, b], {"org.kde.dolphin"}, {"a", "b"}, "two"), b)

    def test_location_preserves_filename_as_argument(self):
        args = self.args("open-location", "quote'$(touch PWNED)", "--select")
        self.assertEqual(args.path, "quote'$(touch PWNED)")
        self.assertTrue(args.select)

    def test_filenames_and_connectors_are_data(self):
        with tempfile.TemporaryDirectory() as directory:
            picture = Path(directory) / "quote'\n$(touch PWNED) #.png"
            picture.write_bytes(svc.PNG_SIGNATURE)
            monitor = 'DP-1\"); throw new Error("bad") //'
            with patch.object(svc, "plasma_script", return_value="[]") as send:
                response = svc.wallpaper(self.args("wallpaper", "--query", "--monitor", monitor))
            self.assertTrue(response["ok"])
            script = send.call_args.args[0]
            self.assertIn(json.dumps([monitor]), script)
            self.assertNotIn("var names = [\"DP-1\");", script)
            script = svc.wallpaper_script([], picture.as_uri())
            self.assertIn("%27%0A%24%28", script)
            self.assertNotIn("$(touch", script)

    def test_wallpaper_query_decodes_uri_per_monitor(self):
        output = [{"monitor": "DP-1", "screen": 1, "plugin": "org.kde.image",
                   "url": "file:///tmp/a%20b%23c.png", "geometry": {"x": 0}}]
        with patch.object(svc, "plasma_script", return_value=json.dumps(output)):
            response = svc.wallpaper(self.args("wallpaper", "--query", "--monitor", "DP-1"))
        self.assertEqual(response["map"], {"DP-1": "/tmp/a b#c.png"})

    def test_native_notification_history_uses_support_applet(self):
        with patch.object(svc, "qdbus", side_effect=['[508]', '']) as call:
            result = svc.notifications(self.args("notifications"))
        self.assertEqual(result["opened"], "native-history")
        self.assertEqual(call.call_args.args[-1], "activate widget 508")

    def test_notifications_without_support_applet_opens_settings(self):
        with patch.object(svc, "qdbus", return_value='[]'), patch.object(svc, "executable", return_value="kcmshell6"), patch.object(svc, "detached") as launch:
            svc.notifications(self.args("notifications"))
        launch.assert_called_once_with(["kcmshell6", "kcm_notifications"])

    def test_dbus_nested_layouts_preserve_structure(self):
        payload = {"type": "a(sss)", "data": [[["us", "", "English (US)"], ["id", "ID", "Indonesian"]]]}
        with patch.object(svc, "executable", return_value="busctl"), patch.object(svc, "run", return_value=subprocess.CompletedProcess([], 0, json.dumps(payload), "")):
            result = svc.bus_call("org.kde.keyboard", "/Layouts", svc.KEYBOARD_INTERFACE, "getLayoutsList")
        self.assertEqual(result, payload["data"][0])

    def test_keyboard_rejected_index_does_not_mutate(self):
        state = {"layouts": [{"index": 0}]}
        with patch.object(svc, "keyboard_state", return_value=state), patch.object(svc, "bus_call") as call:
            with self.assertRaises(svc.ServiceError):
                svc.keyboard(self.args("keyboard", "set", "9"))
        call.assert_not_called()

    def test_keyboard_label_uses_display_override(self):
        with patch.object(svc, "bus_call", side_effect=[[["us", "Work", "English (US)"]], 0]):
            result = svc.keyboard_state()
        self.assertEqual(result["label"], "Work")
        self.assertTrue(result["layouts"][0]["active"])

    def test_nightlight_variants_and_schedule_state(self):
        properties = {"enabled": {"type": "b", "data": True}, "running": {"type": "b", "data": False},
                      "available": {"type": "b", "data": True}, "targetTemperature": {"type": "u", "data": 4500}}
        self.assertEqual(svc.unbox(properties)["targetTemperature"], 4500)
        with patch.object(svc, "bus_call", return_value=svc.unbox(properties)):
            result = svc.night_state()
        self.assertTrue(result["enabled"])
        self.assertFalse(result["running"])

    def test_nightlight_toggle_never_overwrites_schedule(self):
        state = {"ok": True, "available": True, "enabled": True, "running": False}
        with patch.object(svc, "night_state", return_value=state), patch.object(svc, "executable", return_value="kwriteconfig6"), patch.object(svc, "run") as command, patch.object(svc, "qdbus"), patch.object(svc.time, "sleep"):
            result = svc.nightlight(self.args("nightlight", "toggle"))
        self.assertFalse(result["requestedEnabled"])
        self.assertTrue(result["enabled"])
        self.assertTrue(result["pending"])
        self.assertEqual(len(command.call_args_list), 1)
        self.assertEqual(command.call_args.args[0][-4:], ["Active", "--type", "bool", "false"])

    def test_nightlight_waits_for_actual_reconfigured_state(self):
        before = {"ok": True, "available": True, "enabled": True, "running": True}
        after = {"ok": True, "available": True, "enabled": False, "running": False}
        with patch.object(svc, "night_state", side_effect=[before, before, after]) as state, patch.object(svc, "executable", return_value="kwriteconfig6"), patch.object(svc, "run"), patch.object(svc, "qdbus"), patch.object(svc.time, "sleep") as pause:
            result = svc.nightlight(self.args("nightlight", "off"))
        self.assertEqual(state.call_count, 3)
        pause.assert_called_once_with(0.1)
        self.assertFalse(result["enabled"])
        self.assertFalse(result["pending"])

    def test_lock_rejects_passwordless_screensaver_before_dispatch(self):
        with patch.object(svc, "lock_password_required", return_value=False), patch.object(svc, "qdbus") as bus:
            with self.assertRaisesRegex(svc.ServiceError, "password protection is disabled"):
                svc.lock()
        bus.assert_not_called()

    def test_lock_waits_for_stable_active_state_after_request(self):
        with patch.object(svc, "lock_password_required", return_value=True), patch.object(svc, "qdbus", side_effect=["", "", "false", "true", "false", "true", "true"]) as bus, patch.object(svc.time, "sleep"):
            result = svc.lock()
        self.assertTrue(result["active"])
        self.assertTrue(result["passwordRequired"])
        self.assertEqual(bus.call_count, 7)

    def test_lock_dbus_ack_without_active_state_is_failure(self):
        with patch.object(svc, "lock_password_required", return_value=True), patch.object(svc, "qdbus", return_value="false"), patch.object(svc.time, "sleep"):
            with self.assertRaisesRegex(svc.ServiceError, "did not confirm"):
                svc.lock()

    def test_lock_bus_failure_is_not_success(self):
        with patch.object(svc, "lock_password_required", return_value=True), patch.object(svc, "qdbus", side_effect=svc.ServiceError("bus unavailable")):
            with self.assertRaisesRegex(svc.ServiceError, "bus unavailable"):
                svc.lock()

    def test_lock_detects_policy_change_during_confirmation(self):
        with patch.object(svc, "lock_password_required", side_effect=[True, False]), patch.object(svc, "qdbus", return_value="true"), patch.object(svc.time, "sleep"):
            with self.assertRaisesRegex(svc.ServiceError, "changed during locking"):
                svc.lock()

    def test_suspend_is_not_sent_if_native_lock_fails(self):
        with patch.object(svc, "lock", side_effect=svc.ServiceError("lock failed")), patch.object(svc, "run") as command:
            with self.assertRaises(svc.ServiceError):
                svc.session(self.args("session", "suspend"))
        command.assert_not_called()

    def test_suspend_waits_for_confirmed_native_lock(self):
        with patch.object(svc, "lock"), patch.object(svc, "qdbus", side_effect=["false", "true"]), patch.object(svc.time, "sleep") as pause, patch.object(svc, "executable", return_value="systemctl"), patch.object(svc, "run") as command:
            svc.session(self.args("session", "suspend"))
        pause.assert_called_once_with(0.1)
        command.assert_called_once_with(["systemctl", "suspend"])

    def test_suspend_aborts_when_lock_never_becomes_active(self):
        with patch.object(svc, "lock"), patch.object(svc, "qdbus", return_value="false"), patch.object(svc.time, "sleep"), patch.object(svc, "run") as command:
            with self.assertRaises(svc.ServiceError):
                svc.session(self.args("session", "suspend"))
        command.assert_not_called()

    def test_color_picker_cancel_does_not_copy(self):
        with patch.object(svc, "executable", return_value="wl-copy"), patch.object(svc, "bus_call", side_effect=svc.ServiceError("Color picking got cancelled")), patch.object(svc, "run") as command:
            result = svc.colorpick(self.args("colorpick"))
        self.assertTrue(result["cancelled"])
        command.assert_not_called()

    def test_color_picker_unpacks_argb(self):
        # KWin registers QColor as a struct containing QRgb, signature (u).
        payload = {"type": "(u)", "data": [[0xFF123456]]}
        answers = [subprocess.CompletedProcess([], 0, json.dumps(payload), ""),
                   subprocess.CompletedProcess([], 0, "", "")]
        with patch.object(svc, "executable", side_effect=lambda name: name), patch.object(svc, "run", side_effect=answers) as command, patch.object(svc, "notify"):
            result = svc.colorpick(self.args("colorpick"))
        self.assertEqual(result["color"], "#123456")
        self.assertEqual(command.call_args.kwargs["input_text"], "#123456")
        self.assertEqual(command.call_args_list[0].args[0][-4:],
                         ["org.kde.KWin", "/ColorPicker", "org.kde.kwin.ColorPicker", "pick"])

    def capture_runner(self, copied=True):
        def perform(argv, **kwargs):
            if argv[0] == "spectacle":
                self.assertIn("--new-instance", argv)
                self.assertIn("--background", argv)
                self.assertEqual(argv[argv.index("--delay") + 1], "250")
                Path(argv[argv.index("--output") + 1]).write_bytes(svc.PNG_SIGNATURE + b"test-png")
            if argv[0] == "wl-copy" and not copied:
                raise svc.ServiceError("clipboard unavailable")
            return subprocess.CompletedProcess(argv, 0, "", "")
        return perform

    def test_screen_and_window_capture_wait_for_menu_fade(self):
        for mode, flag in (("screen", "--fullscreen"), ("window", "--activewindow"), ("current", "--current")):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory, patch.object(svc, "executable", side_effect=lambda value: value), patch.object(svc, "run", side_effect=self.capture_runner()) as command, patch.object(svc, "notify"):
                svc.screenshot(self.args("screenshot", mode, "--directory", directory))
                argv = command.call_args_list[0].args[0]
                self.assertIn(flag, argv)
                self.assertEqual(argv[argv.index("--delay") + 1], "250")

    def test_failed_copy_preserves_capture(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(svc, "executable", side_effect=lambda value: value), patch.object(svc, "run", side_effect=self.capture_runner(copied=False)), patch.object(svc, "notify"):
            result = svc.screenshot(self.args("screenshot", "--directory", directory, "--no-save", "--clipboard"))
            self.assertFalse(result["clipboard"])
            self.assertTrue(Path(result["path"]).is_file())
            self.assertTrue(result["warnings"])

    def test_copy_only_does_not_leave_a_file(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(svc, "executable", side_effect=lambda value: value), patch.object(svc, "run", side_effect=self.capture_runner()), patch.object(svc, "notify"):
            result = svc.screenshot(self.args("screenshot", "--directory", directory, "--no-save", "--clipboard"))
            self.assertTrue(result["clipboard"])
            self.assertEqual(result["path"], "")
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_capture_cancel_does_not_notify_or_write(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(svc, "executable", return_value="spectacle"), patch.object(svc, "run", return_value=subprocess.CompletedProcess([], 0, "", "")), patch.object(svc, "notify") as notify:
            result = svc.screenshot(self.args("screenshot", "--directory", directory))
            self.assertTrue(result["cancelled"])
            self.assertEqual(list(Path(directory).iterdir()), [])
        notify.assert_not_called()

    def test_service_failure_is_machine_readable(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch.object(svc, "night_state", side_effect=svc.ServiceError("no KWin session")):
            code = svc.main(["nightlight", "state"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output.getvalue()), {"ok": False, "action": "nightlight", "error": "no KWin session"})

    def test_wifi_verifies_observed_state(self):
        result = subprocess.CompletedProcess([], 0, "disabled\n", "")
        with patch.object(svc, "executable", return_value="nmcli"), patch.object(svc, "run", return_value=result) as invoke:
            with self.assertRaisesRegex(svc.ServiceError, "requested state"):
                svc.radio(self.args("radio", "wifi", "on"))
        self.assertEqual(invoke.call_args_list[0].args[0], ["nmcli", "radio", "wifi", "on"])

    def test_bluetooth_zero_exit_is_not_success_without_power(self):
        # bluetoothctl can exit zero after printing an adapter failure.
        result = subprocess.CompletedProcess([], 0, "Powered: no\n", "")
        with patch.object(svc, "executable", side_effect=lambda name: name), patch.object(svc, "run", return_value=result):
            with self.assertRaisesRegex(svc.ServiceError, "requested state"):
                svc.radio(self.args("radio", "bluetooth", "on"))

    def test_bluetooth_off_does_not_unblock(self):
        result = subprocess.CompletedProcess([], 0, "Powered: no\n", "")
        with patch.object(svc, "executable", side_effect=lambda name: name), patch.object(svc, "run", return_value=result) as invoke:
            self.assertFalse(svc.radio(self.args("radio", "bluetooth", "off"))["enabled"])
        self.assertTrue(all(call.args[0][0] == "bluetoothctl" for call in invoke.call_args_list))

    def test_airplane_distinguishes_no_devices_partial_and_full_block(self):
        for devices, expected, available in [([], False, False),
                ([{"soft": "blocked", "hard": "unblocked"}, {"soft": "unblocked", "hard": "unblocked"}], False, True),
                ([{"soft": "blocked", "hard": "unblocked"}, {"soft": "unblocked", "hard": "blocked"}], True, True)]:
            result = subprocess.CompletedProcess([], 0, json.dumps({"rfkilldevices": devices}), "")
            with patch.object(svc, "executable", return_value="rfkill"), patch.object(svc, "run", return_value=result):
                state = svc.airplane(self.args("airplane", "state"))
            self.assertEqual((state["enabled"], state["available"]), (expected, available))

    def test_airplane_hard_block_surfaces_failure(self):
        state = {"ok": True, "available": True, "enabled": True}
        with patch.object(svc, "airplane_state", return_value=state), patch.object(svc, "executable", return_value="rfkill"), patch.object(svc, "run"):
            with self.assertRaisesRegex(svc.ServiceError, "hardware"):
                svc.airplane(self.args("airplane", "off"))

    def test_radio_failure_notifies_and_returns_error(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch.object(svc, "radio", side_effect=svc.ServiceError("permission denied")), patch.object(svc, "notify") as notify:
            code = svc.main(["radio", "wifi", "on"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output.getvalue())["error"], "permission denied")
        notify.assert_called_once()

    def test_spectacle_launch_does_not_claim_recording_started(self):
        with patch.object(svc, "executable", return_value="spectacle"), patch.object(svc, "detached") as launch:
            result = svc.recording(self.args("recording", "screen"))
        launch.assert_called_once_with(["spectacle", "--gui", "--record", "screen"])
        self.assertEqual(result["opened"], "spectacle")
        self.assertNotIn("recording", result)

    def test_csd_sync_invokes_csd_sync_session_with_auto_enable_flag(self):
        import sys
        fake_csd = type(sys)("csd")
        calls = []
        fake_csd.sync_session = lambda auto_enable=False: (calls.append(auto_enable) or {"ok": True, "changed": True})
        with patch.dict(sys.modules, {"csd": fake_csd}):
            res = svc.csd_sync(self.args("csd-sync", "--auto-enable"))
        self.assertTrue(res["ok"])
        self.assertEqual(calls, [True])

    def test_battery_settings_opens_powerdevil_kcm(self):
        with patch.object(svc, "executable", return_value="kcmshell6"), patch.object(svc, "detached") as launch:
            res = svc.settings(self.args("settings", "battery"))
        self.assertTrue(res["ok"])
        self.assertEqual(res["opened"], "battery")
        launch.assert_called_once_with(["kcmshell6", "kcm_powerdevilprofilesconfig"])

    def test_search_folders_finds_local_folders_without_baloo(self):
        with tempfile.TemporaryDirectory() as fake_home:
            home = Path(fake_home)
            (home / "Downloads" / "MacShell-Plasma-0.2.0").mkdir(parents=True)
            (home / "Downloads" / "Sub" / "Downloads-Archive").mkdir(parents=True)
            (home / "Documents" / "Kuliah" / "Semester-5").mkdir(parents=True)
            (home / ".hidden" / "MacShell-Secret").mkdir(parents=True)
            (home / "Projects" / "web" / "node_modules" / "macshell-pkg").mkdir(parents=True)
            tricky = home / "Documents" / "quote'$(touch PWNED)"
            tricky.mkdir(parents=True)

            with patch.dict("os.environ", {"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config")}, clear=False):
                res = svc.search_folders(self.args("search-folders", "macshell"))
                self.assertTrue(res["ok"])
                paths = [item["path"] for item in res["folders"]]
                self.assertEqual(paths, [str(home / "Downloads" / "MacShell-Plasma-0.2.0")])
                self.assertEqual(res["folders"][0]["displayPath"], "~/Downloads/MacShell-Plasma-0.2.0")

                dl = svc.search_folders(self.args("search-folders", "downloads"))
                self.assertGreaterEqual(len(dl["folders"]), 2)
                self.assertEqual(dl["folders"][0]["path"], str(home / "Downloads"))

                prefixed = svc.search_folders(self.args("search-folders", "file semester"))
                self.assertEqual([item["name"] for item in prefixed["folders"]], ["Semester-5"])

                safe = svc.search_folders(self.args("search-folders", "PWNED"))
                self.assertEqual([item["path"] for item in safe["folders"]], [str(tricky)])
                self.assertFalse((home / "PWNED").exists())

    def test_osd_policy_subcommand_routes_modes(self):
        import sys
        fake_osd = type(sys)("osd_policy")
        calls = []
        fake_osd.apply = lambda mode: (calls.append(mode) or {"ok": True, "mode": mode, "changed": mode != "status"})
        with patch.dict(sys.modules, {"osd_policy": fake_osd}):
            res = svc.osd_policy(self.args("osd-policy", "enable"))
            self.assertTrue(res["ok"])
            res2 = svc.osd_policy(self.args("osd-policy", "restore"))
            self.assertTrue(res2["ok"])
        self.assertEqual(calls, ["enable", "restore"])


if __name__ == "__main__":
    unittest.main()
