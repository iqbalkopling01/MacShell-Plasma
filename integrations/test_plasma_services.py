"""Transport tests. These do not claim a real Plasma/Spectacle runtime test."""

import contextlib
import importlib.util
import io
import json
import os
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

    def test_wallpaper_refuses_mutation_outside_kde_and_restore_is_noop(self):
        with tempfile.TemporaryDirectory() as tmp:
            pic = Path(tmp) / "day.svg"
            pic.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
            env = {"XDG_CURRENT_DESKTOP": "niri", "XDG_STATE_HOME": tmp}
            with patch.dict(os.environ, env, clear=False), patch.object(svc, "plasma_script") as send:
                with self.assertRaisesRegex(svc.ServiceError, "KDE"):
                    svc.wallpaper(self.args("wallpaper", str(pic)))
                send.assert_not_called()
                restored = svc.wallpaper(self.args("wallpaper", "--restore"))
                self.assertEqual(restored, {"ok": True, "action": "wallpaper", "restored": False})
                send.assert_not_called()

    def test_wallpaper_multimonitor_atomic_switch_and_cas_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            day = base / "tahoe-day.svg"
            night = base / "tahoe-night.svg"
            day.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
            night.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
            env = {"XDG_CURRENT_DESKTOP": "KDE", "XDG_STATE_HOME": str(base / "state")}

            # Initial multi-monitor state before MacShell mutates (matches real wallpaper_script([]) screen:0/screen:1 output)
            orig_entries = [
                {"monitor": "", "screen": 0, "plugin": "org.kde.image", "url": "file:///usr/share/wallpapers/orig0.png", "fillMode": 2, "geometry": {"x": 0, "width": 1920, "height": 1080}},
                {"monitor": "", "screen": 1, "plugin": "org.kde.color", "url": "", "fillMode": 2, "geometry": {"x": 1920, "width": 2560, "height": 1440}},
            ]
            day_entries = [{**e, "plugin": "org.kde.image", "url": day.as_uri()} for e in orig_entries]
            night_entries = [{**e, "plugin": "org.kde.image", "url": night.as_uri()} for e in orig_entries]

            with patch.dict(os.environ, env, clear=False):
                # 1. First switch to Day across both monitors in ONE atomic evaluateScript call
                with patch.object(svc, "plasma_script", side_effect=[json.dumps({"before": orig_entries, "entries": day_entries})]) as send:
                    res_day = svc.wallpaper(self.args("wallpaper", str(day)))
                self.assertEqual(send.call_count, 1)
                self.assertIn("var targets = [];", send.call_args.args[0])
                self.assertEqual(len(res_day["wallpapers"]), 2)
                lease_path = base / "state" / "macshell-plasma" / "wallpaper-lease.json"
                self.assertTrue(lease_path.is_file())
                lease1 = json.loads(lease_path.read_text())
                self.assertEqual(lease1["original"]["screen:0"]["url"], "file:///usr/share/wallpapers/orig0.png")
                self.assertEqual(lease1["original"]["screen:1"]["plugin"], "org.kde.color")
                self.assertEqual(lease1["applied"]["screen:0"]["url"], day.as_uri())

                # 2. Switch Day -> Night: original baseline preserved, applied updated
                with patch.object(svc, "plasma_script", side_effect=[json.dumps({"before": day_entries, "entries": night_entries})]):
                    res_night = svc.wallpaper(self.args("wallpaper", str(night)))
                self.assertEqual(len(res_night["wallpapers"]), 2)
                lease2 = json.loads(lease_path.read_text())
                self.assertEqual(lease2["original"]["screen:0"]["url"], "file:///usr/share/wallpapers/orig0.png")
                self.assertEqual(lease2["applied"]["screen:0"]["url"], night.as_uri())

                # 3. CAS restore: user changed screen:1 manually, screen:0 still owned by MacShell
                live_before_restore = [
                    {**night_entries[0]},
                    {**night_entries[1], "url": "file:///home/user/custom.jpg"},
                ]
                with patch.object(svc, "plasma_script", side_effect=[json.dumps(live_before_restore), json.dumps({"restored": ["screen:0"]})]) as restore_call:
                    restored = svc.wallpaper(self.args("wallpaper", "--restore"))
                self.assertTrue(restored["restored"])
                self.assertEqual(restored["restoredMonitors"], ["screen:0"])
                self.assertIn('if (plugin === "org.kde.image")', restore_call.call_args_list[1].args[0])
                self.assertNotIn("file:///home/user/custom.jpg", restore_call.call_args_list[1].args[0])
                self.assertFalse(lease_path.exists())

    def test_tahoe_day_night_svg_assets_exist_and_are_clean_room(self):
        import xml.etree.ElementTree as ET
        wp_dir = Path(__file__).resolve().parent.parent / "MacShell" / "assets" / "wallpapers"
        for name in ("tahoe-day.svg", "tahoe-night.svg"):
            svg_path = wp_dir / name
            self.assertTrue(svg_path.is_file(), f"Missing {svg_path}")
            raw = svg_path.read_text(encoding="utf-8")
            root = ET.fromstring(raw)
            self.assertTrue(root.tag.endswith("svg"))
            self.assertNotIn("data:image", raw.lower())
            self.assertNotIn("apple", raw.lower())
            stripped = raw.lower().replace("http://www.w3.org/2000/svg", "")
            self.assertNotIn("http://", stripped)
            self.assertNotIn("https://", stripped)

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
        with patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "KDE"}), patch.object(svc, "night_state", return_value=state), patch.object(svc, "executable", return_value="kwriteconfig6"), patch.object(svc, "run") as command, patch.object(svc, "qdbus"), patch.object(svc.time, "sleep"):
            result = svc.nightlight(self.args("nightlight", "toggle"))
        self.assertFalse(result["requestedEnabled"])
        self.assertTrue(result["enabled"])
        self.assertTrue(result["pending"])
        self.assertEqual(len(command.call_args_list), 1)
        self.assertEqual(command.call_args.args[0][-4:], ["Active", "--type", "bool", "false"])

    def test_nightlight_waits_for_actual_reconfigured_state(self):
        before = {"ok": True, "available": True, "enabled": True, "running": True}
        after = {"ok": True, "available": True, "enabled": False, "running": False}
        with patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "KDE"}), patch.object(svc, "night_state", side_effect=[before, before, after]) as state, patch.object(svc, "executable", return_value="kwriteconfig6"), patch.object(svc, "run"), patch.object(svc, "qdbus"), patch.object(svc.time, "sleep") as pause:
            result = svc.nightlight(self.args("nightlight", "off"))
        self.assertEqual(state.call_count, 3)
        pause.assert_called_once_with(0.1)
        self.assertFalse(result["enabled"])
        self.assertFalse(result["pending"])

    def test_nightlight_temperature_updates_only_night_temperature_in_kde(self):
        before = {"ok": True, "available": True, "enabled": False, "running": False, "daylight": True, "inhibited": False, "targetTemperature": 6500, "nightTemperature": 4500}
        after = {"ok": True, "available": True, "enabled": False, "running": False, "daylight": True, "inhibited": False, "targetTemperature": 6500, "nightTemperature": 3200}
        with patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "KDE"}), patch.object(svc, "night_state", side_effect=[before, after]), patch.object(svc, "executable", return_value="kwriteconfig6"), patch.object(svc, "run") as command, patch.object(svc, "qdbus") as bus, patch.object(svc.time, "sleep"):
            result = svc.nightlight(self.args("nightlight", "temperature", "--temperature", "3200"))
        self.assertEqual(result["requestedTemperature"], 3200)
        self.assertEqual(result["nightTemperature"], 3200)
        self.assertFalse(result["pending"], "Disabled Night Light should not hang waiting for daytime targetTemperature=6500 to change")
        self.assertEqual(len(command.call_args_list), 1)
        self.assertEqual(command.call_args.args[0][-2:], ["NightTemperature", "3200"])
        bus.assert_called_once_with("org.kde.KWin", "/KWin", "org.kde.KWin.reconfigure")

    def test_nightlight_temperature_daytime_does_not_poll_or_claim_pending(self):
        daytime = {"ok": True, "available": True, "enabled": True, "running": True, "daylight": True, "inhibited": False, "targetTemperature": 6500, "nightTemperature": 3400}
        with patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "KDE"}), patch.object(svc, "night_state", side_effect=[daytime, daytime]) as state_fn, patch.object(svc, "executable", return_value="kwriteconfig6"), patch.object(svc, "run"), patch.object(svc, "qdbus"), patch.object(svc.time, "sleep") as pause:
            result = svc.nightlight(self.args("nightlight", "temperature", "--temperature", "3400"))
        self.assertEqual(state_fn.call_count, 2, "Daytime temperature update must not loop-poll 10x")
        pause.assert_not_called()
        self.assertFalse(result["pending"])
        # Also verify night_state does not fall back to daytime 6500K when kreadconfig6 has no entry
        raw_props = {"available": True, "enabled": True, "running": True, "daylight": True, "inhibited": False, "targetTemperature": 6500, "currentTemperature": 6500, "mode": 0}
        with patch.object(svc, "bus_call", return_value=raw_props), patch.object(svc, "_read_night_temperature", return_value=None):
            st = svc.night_state()
        self.assertNotIn("nightTemperature", st, "Daytime targetTemperature=6500 must not be reported as nightTemperature")

    def test_nightlight_refuses_kwinrc_mutation_outside_kde(self):
        state = {"ok": True, "available": True, "enabled": True, "running": True, "targetTemperature": 4500}
        for desktop in ("niri", "Hyprland", ""):
            with patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": desktop}, clear=False), patch.object(svc, "night_state", return_value=state), patch.object(svc, "run") as command:
                with self.assertRaisesRegex(svc.ServiceError, "KDE"):
                    svc.nightlight(self.args("nightlight", "temperature", "--temperature", "3400"))
            command.assert_not_called()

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

    def capture_runner(self, copied=True, expected_delay="250"):
        def perform(argv, **kwargs):
            if argv[0] == "spectacle":
                self.assertIn("--new-instance", argv)
                self.assertIn("--background", argv)
                if expected_delay is not None:
                    self.assertEqual(argv[argv.index("--delay") + 1], expected_delay)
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

    def test_screenshot_timer_and_pointer_flags_passed_to_spectacle(self):
        cases = [
            (("screenshot", "screen", "--timer", "3", "--pointer"), "--fullscreen", "3000", True),
            (("screenshot", "window", "--timer", "10"), "--activewindow", "10000", False),
            (("screenshot", "region", "--pointer"), "--region", "250", True),
        ]
        for cli, mode_flag, expected_delay, want_pointer in cases:
            with self.subTest(cli=cli), tempfile.TemporaryDirectory() as directory, \
                    patch.object(svc, "executable", side_effect=lambda value: value), \
                    patch.object(svc, "run", side_effect=self.capture_runner(expected_delay=expected_delay)) as command, \
                    patch.object(svc, "notify"):
                svc.screenshot(self.args(*cli, "--directory", directory))
                argv = command.call_args_list[0].args[0]
                self.assertIn("--background", argv)
                self.assertNotIn("--gui", argv)
                self.assertIn(mode_flag, argv)
                self.assertEqual(argv[argv.index("--delay") + 1], expected_delay)
                self.assertEqual("--pointer" in argv, want_pointer)

    def test_recording_pointer_and_stop_without_auto_activation(self):
        with patch.object(svc, "executable", return_value="spectacle"), patch.object(svc, "detached") as launch:
            result = svc.recording(self.args("recording", "region", "--pointer"))
        launch.assert_called_once_with(["spectacle", "--gui", "--record", "region", "--pointer"])
        self.assertEqual(result["mode"], "region")

        # Stopping when Spectacle has no bus owner / no SNI must fail cleanly without auto-activation.
        with patch.object(svc, "stop_spectacle_recording", return_value=False):
            with self.assertRaisesRegex(svc.ServiceError, "not recording"):
                svc.recording(self.args("recording", "stop"))

        with patch.object(svc, "stop_spectacle_recording", return_value=True):
            stopped = svc.recording(self.args("recording", "stop"))
        self.assertEqual(stopped, {"ok": True, "action": "recording", "mode": "stop", "stopped": True})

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

    def test_search_local_finds_documents_pdfs_images_archives_with_kind_filter_and_budget(self):
        with tempfile.TemporaryDirectory() as fake_home:
            home = Path(fake_home)
            docs = home / "Documents"
            pics = home / "Pictures"
            dl = home / "Downloads"
            (docs / "Tahoe-Spec").mkdir(parents=True)
            pics.mkdir(parents=True)
            dl.mkdir(parents=True)
            pdf = docs / "Tahoe-Design.pdf"
            img = pics / "tahoe-wallpaper.png"
            arc = dl / "tahoe-backup.tar.gz"
            junk = dl / "tahoe-temp.tmp"
            hidden = home / ".secret" / "tahoe-hidden.pdf"
            hidden.parent.mkdir(parents=True)
            for f in (pdf, img, arc, junk, hidden):
                f.write_bytes(b"test")

            env = {"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config")}
            with patch.dict("os.environ", env, clear=False):
                t0 = svc.time.monotonic()
                all_res = svc.search_local(self.args("search-local", "tahoe", "--kind", "all", "--limit", "10"))
                elapsed_ms = (svc.time.monotonic() - t0) * 1000.0
                self.assertTrue(all_res["ok"])
                self.assertEqual(all_res["action"], "search-local")
                self.assertLess(elapsed_ms, 100.0, "search-local must stay within <100ms budget")
                by_name = {it["name"]: it for it in all_res["items"]}
                self.assertIn("Tahoe-Spec", by_name)
                self.assertTrue(by_name["Tahoe-Spec"]["isDir"])
                self.assertIn("Tahoe-Design.pdf", by_name)
                self.assertEqual(by_name["Tahoe-Design.pdf"]["category"], "PDF Document")
                self.assertFalse(by_name["Tahoe-Design.pdf"]["isDir"])
                self.assertIn("tahoe-wallpaper.png", by_name)
                self.assertEqual(by_name["tahoe-wallpaper.png"]["category"], "Image")
                self.assertIn("tahoe-backup.tar.gz", by_name)
                self.assertEqual(by_name["tahoe-backup.tar.gz"]["category"], "Archive")
                self.assertNotIn("tahoe-temp.tmp", by_name)
                self.assertNotIn("tahoe-hidden.pdf", by_name)

                files_only = svc.search_local(self.args("search-local", "tahoe", "--kind", "files"))
                self.assertTrue(all(not it["isDir"] for it in files_only["items"]))
                self.assertEqual(len(files_only["items"]), 3)

                folders_only = svc.search_local(self.args("search-local", "tahoe", "--kind", "folders"))
                self.assertEqual([it["name"] for it in folders_only["items"]], ["Tahoe-Spec"])

    def test_eject_unmounts_removable_drives_and_reports_when_none(self):
        lsblk_payload = json.dumps({
            "blockdevices": [
                {"name": "nvme0n1", "path": "/dev/nvme0n1", "rm": False, "hotplug": False, "type": "disk",
                 "children": [{"name": "nvme0n1p1", "path": "/dev/nvme0n1p1", "rm": False, "hotplug": False,
                               "type": "part", "mountpoints": ["/"]}]},
                {"name": "sdb", "path": "/dev/sdb", "rm": True, "hotplug": True, "type": "disk",
                 "children": [{"name": "sdb1", "path": "/dev/sdb1", "rm": True, "hotplug": True,
                               "type": "part", "mountpoints": ["/run/media/user/USB"], "label": "USB"}]},
            ]
        })
        cmds = []
        def fake_run(argv, **kwargs):
            cmds.append(list(argv))
            if Path(argv[0]).name == "lsblk":
                return subprocess.CompletedProcess(argv, 0, lsblk_payload, "")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with patch.object(svc, "executable", side_effect=lambda *names: names[0]), \
             patch.object(svc, "run", side_effect=fake_run):
            res = svc.eject_removable(self.args("eject"))
        self.assertTrue(res["ok"])
        self.assertEqual(res["ejected"], ["/dev/sdb1"])
        self.assertIn(["udisksctl", "unmount", "-b", "/dev/sdb1"], cmds)

        empty_payload = json.dumps({"blockdevices": []})
        with patch.object(svc, "executable", side_effect=lambda *names: names[0]), \
             patch.object(svc, "run", return_value=subprocess.CompletedProcess(["lsblk"], 0, empty_payload, "")):
            with self.assertRaises(svc.ServiceError):
                svc.eject_removable(self.args("eject"))

    def test_eject_never_unmounts_or_powers_off_system_or_mixed_disks(self):
        # Even if rm="0" string or hotplug=True with /efi or crypt sibling, must refuse.
        mixed_payload = json.dumps({
            "blockdevices": [
                {"name": "nvme0n1", "path": "/dev/nvme0n1", "rm": "0", "hotplug": "0", "type": "disk",
                 "children": [{"name": "nvme0n1p1", "path": "/dev/nvme0n1p1", "rm": "0", "type": "part", "mountpoints": ["/efi"]}]},
                {"name": "sda", "path": "/dev/sda", "rm": True, "hotplug": True, "type": "disk",
                 "children": [
                     {"name": "sda1", "path": "/dev/sda1", "rm": True, "type": "part", "mountpoints": ["/run/media/user/USB"]},
                     {"name": "sda2", "path": "/dev/sda2", "rm": True, "type": "crypt", "mountpoints": ["/var/log"]},
                 ]},
            ]
        })
        with patch.object(svc, "executable", side_effect=lambda *names: names[0]), \
             patch.object(svc, "run", return_value=subprocess.CompletedProcess(["lsblk"], 0, mixed_payload, "")):
            with self.assertRaises(svc.ServiceError):
                svc.eject_removable(self.args("eject"))

    def test_clipboard_prune_preserves_non_text_and_entries_beyond_limit(self):
        import hashlib
        klipper = self._fake_klipper(["fresh1", "fresh2", "fresh3", "expired_old"])
        now = 1_800_000_000.0
        old_hash = hashlib.sha256(b"expired_old").hexdigest()
        with tempfile.TemporaryDirectory() as fake_home:
            home = Path(fake_home)
            state_dir = home / ".local" / "state" / "macshell-plasma"
            state_dir.mkdir(parents=True)
            (state_dir / "clipboard-seen.json").write_text(json.dumps({
                hashlib.sha256(b"fresh1").hexdigest(): now - 60,
                hashlib.sha256(b"fresh2").hexdigest(): now - 120,
                hashlib.sha256(b"fresh3").hexdigest(): now - 180,
                old_hash: now - 7200,
            }))
            env = {"HOME": str(home), "XDG_STATE_HOME": str(home / ".local/state"), "XDG_DATA_HOME": str(home / ".local/share")}
            with patch.dict("os.environ", env, clear=False), \
                 patch.object(svc, "_klipper_interface", return_value=klipper), \
                 patch.object(svc.time, "time", return_value=now):
                # Limit=2 with --prune must NOT wipe fresh3 (beyond limit=2)!
                res = svc.clipboard(self.args("clipboard", "list", "--limit", "2", "--retention", "30m", "--prune"))
                self.assertEqual(len(res["items"]), 2)
                self.assertEqual(klipper.items, ["fresh1", "fresh2", "fresh3"])

        # When Klipper contains a non-text (empty getClipboardHistoryItem) entry, prune must NOT clear Klipper
        class NonTextKlipper:
            def __init__(self):
                self.cleared = 0
            def getClipboardHistoryMenu(self):
                return ["[Image 100x100]", "old text"]
            def getClipboardHistoryItem(self, idx):
                return "" if idx == 0 else "old text"
            def clearClipboardHistory(self):
                self.cleared += 1
        nt = NonTextKlipper()
        with tempfile.TemporaryDirectory() as fake_home:
            home = Path(fake_home)
            state_dir = home / ".local" / "state" / "macshell-plasma"
            state_dir.mkdir(parents=True)
            (state_dir / "clipboard-seen.json").write_text(json.dumps({
                hashlib.sha256(b"old text").hexdigest(): now - 7200,
            }))
            env = {"HOME": str(home), "XDG_STATE_HOME": str(home / ".local/state"), "XDG_DATA_HOME": str(home / ".local/share")}
            with patch.dict("os.environ", env, clear=False), \
                 patch.object(svc, "_klipper_interface", return_value=nt), \
                 patch.object(svc.time, "time", return_value=now):
                res = svc.clipboard(self.args("clipboard", "list", "--retention", "30m", "--prune"))
                self.assertEqual(res["items"], [])
                self.assertEqual(nt.cleared, 0, "Must never clear Klipper history when non-text image entries exist")

    def test_empty_trash_uses_ktrash_when_available(self):
        with patch.object(svc, "executable", return_value="ktrash6"), \
             patch.object(svc, "run", return_value=subprocess.CompletedProcess(["ktrash6"], 0, "", "")) as run_mock:
            res = svc.empty_trash(self.args("empty-trash"))
        self.assertTrue(res["ok"])
        run_mock.assert_called_once_with(["ktrash6", "--empty"])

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

    def _fake_klipper(self, initial_items: list[str]):
        class FakeKlipper:
            def __init__(self, items):
                self.items = list(items)
                self.cleared_contents = 0
                self.cleared_history = 0
                self.set_calls = []

            def getClipboardHistoryMenu(self):
                return [item[:80] for item in self.items]

            def getClipboardHistoryItem(self, idx):
                i = int(idx)
                return self.items[i] if 0 <= i < len(self.items) else ""

            def setClipboardContents(self, text):
                val = str(text)
                self.set_calls.append(val)
                self.items = [x for x in self.items if x != val]
                self.items.insert(0, val)

            def clearClipboardHistory(self):
                self.cleared_history += 1
                self.items = []

            def clearClipboardContents(self):
                self.cleared_contents += 1

        return FakeKlipper(initial_items)

    def test_clipboard_popup_remains_backward_compatible(self):
        with patch.object(svc, "qdbus", return_value="") as qdbus_mock:
            res = svc.clipboard(self.args("clipboard"))
        self.assertTrue(res["ok"])
        self.assertEqual(res["opened"], "klipper")
        qdbus_mock.assert_called_once_with("org.kde.klipper", "/klipper", "showKlipperPopupMenu")

    def test_clipboard_list_copy_delete_clear_and_retention_via_klipper_dbus(self):
        import hashlib
        klipper = self._fake_klipper([
            "https://kde.org/plasma",
            "#0a84ff",
            "Old note from last week",
        ])
        now = 1_800_000_000.0
        old_hash = hashlib.sha256(b"Old note from last week").hexdigest()
        recent_hash = hashlib.sha256(b"https://kde.org/plasma").hexdigest()
        color_hash = hashlib.sha256(b"#0a84ff").hexdigest()

        with tempfile.TemporaryDirectory() as fake_home:
            home = Path(fake_home)
            state_dir = home / ".local" / "state" / "macshell-plasma"
            state_dir.mkdir(parents=True)
            (state_dir / "clipboard-seen.json").write_text(json.dumps({
                recent_hash: now - 120,
                color_hash: now - 600,
                old_hash: now - 3600 * 48,
            }))
            env = {
                "HOME": str(home),
                "XDG_STATE_HOME": str(home / ".local" / "state"),
                "XDG_DATA_HOME": str(home / ".local" / "share"),
            }
            with patch.dict("os.environ", env, clear=False), \
                 patch.object(svc, "_klipper_interface", return_value=klipper), \
                 patch.object(svc.time, "time", return_value=now):
                # 1. Default retention returns all 3 items
                listed = svc.clipboard(self.args("clipboard", "list", "--retention", "default"))
                self.assertTrue(listed["ok"])
                self.assertEqual(len(listed["items"]), 3)
                self.assertEqual(listed["items"][0]["text"], "https://kde.org/plasma")
                self.assertEqual(listed["items"][1]["text"], "#0a84ff")
                self.assertEqual(listed["items"][1]["hash"], color_hash)

                # 2. 30m retention filters expired item without touching Klipper unless --prune
                short = svc.clipboard(self.args("clipboard", "list", "--retention", "30m"))
                self.assertEqual([it["text"] for it in short["items"]], ["https://kde.org/plasma", "#0a84ff"])
                self.assertEqual(len(klipper.items), 3)

                # 3. 30m retention with --prune removes expired item from Klipper
                pruned = svc.clipboard(self.args("clipboard", "list", "--retention", "30m", "--prune"))
                self.assertEqual([it["text"] for it in pruned["items"]], ["https://kde.org/plasma", "#0a84ff"])
                self.assertEqual(klipper.items, ["https://kde.org/plasma", "#0a84ff"])

                # 4. Copy rejects stale hash, succeeds with matching hash
                with self.assertRaises(svc.ServiceError):
                    svc.clipboard(self.args("clipboard", "copy", "--index", "1", "--hash", "0000dead"))
                copied = svc.clipboard(self.args("clipboard", "copy", "--index", "1", "--hash", color_hash))
                self.assertTrue(copied["ok"])
                self.assertEqual(klipper.items[0], "#0a84ff")

                # 5. Delete removes only target item and preserves remaining order
                deleted = svc.clipboard(self.args("clipboard", "delete", "--index", "0", "--hash", color_hash))
                self.assertTrue(deleted["ok"])
                self.assertEqual(klipper.items, ["https://kde.org/plasma"])

                # 6. Clear wipes Klipper history and contents
                cleared = svc.clipboard(self.args("clipboard", "clear"))
                self.assertTrue(cleared["ok"])
                self.assertEqual(klipper.items, [])
                self.assertGreaterEqual(klipper.cleared_history, 1)
                self.assertGreaterEqual(klipper.cleared_contents, 1)


if __name__ == "__main__":
    unittest.main()
