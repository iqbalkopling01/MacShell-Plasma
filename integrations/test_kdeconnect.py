"""Unit & mocked-D-Bus tests for integrations/kdeconnect.py (P1.4 Continuity)."""
from __future__ import annotations
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import kdeconnect as kc
import plasma_services as svc


class FakeDBusProxy:
    def __init__(self, handler):
        self._handler = handler


class FakeBus:
    def __init__(self, has_owner: bool = False, devices: dict | None = None):
        self._has_owner = has_owner
        self.devices = devices or {}
        self.get_object_calls: list[tuple[str, str]] = []
        self.method_calls: list[tuple[str, str, str, tuple]] = []

    def name_has_owner(self, name: str) -> bool:
        return self._has_owner and name == kc.KDECONNECT_SERVICE

    def get_object(self, service: str, path: str):
        self.get_object_calls.append((service, path))
        if not self._has_owner:
            raise AssertionError(f"Must never call get_object({service}, {path}) when daemon has no owner")
        return FakeDBusProxy((service, path))


def fake_interface_factory(bus: FakeBus):
    class FakeIface:
        def __init__(self, proxy, iface_name: str):
            self.service, self.path = proxy._handler
            self.iface = iface_name

        def devices(self, only_reachable=False, only_paired=False):
            bus.method_calls.append((self.path, self.iface, "devices", (bool(only_reachable), bool(only_paired))))
            out = []
            for dev_id, dev in bus.devices.items():
                if only_reachable and not dev.get("isReachable"):
                    continue
                if only_paired and not dev.get("isPaired"):
                    continue
                out.append(dev_id)
            return out

        def hasPlugin(self, plugin: str) -> bool:
            dev_id = self.path.split("/")[-1]
            return plugin in bus.devices[dev_id].get("plugins", set())

        def Get(self, iface: str, prop: str):
            parts = self.path.strip("/").split("/")
            # /modules/kdeconnect/devices/<id>[/<subplugin>]
            dev_id = parts[3]
            dev = bus.devices[dev_id]
            if len(parts) == 4:
                return dev[prop]
            sub = parts[4]
            if sub == "battery":
                return dev["battery"][prop]
            if sub == "connectivity_report":
                return dev["connectivity"][prop]
            if sub == "share":
                if prop in dev.get("share_props", {}):
                    return dev["share_props"][prop]
                raise KeyError(prop)
            raise KeyError(prop)

        def shareUrl(self, url: str):
            bus.method_calls.append((self.path, self.iface, "shareUrl", (str(url),)))

        def sendClipboard(self):
            bus.method_calls.append((self.path, self.iface, "sendClipboard", ()))

        def ring(self):
            bus.method_calls.append((self.path, self.iface, "ring", ()))

    return FakeIface


class KdeConnectTests(unittest.TestCase):
    def _sample_devices(self):
        return {
            "dev_paired": {
                "name": "Pixel 9",
                "type": "phone",
                "isPaired": True,
                "isReachable": True,
                "plugins": {
                    "kdeconnect_battery",
                    "kdeconnect_connectivity_report",
                    "kdeconnect_share",
                    "kdeconnect_clipboard",
                    "kdeconnect_findmyphone",
                },
                "battery": {"charge": 84, "isCharging": True},
                "connectivity": {"cellularNetworkType": "5G", "cellularNetworkStrength": 4},
                "share_props": {},
            },
            "dev_unpaired": {
                "name": "Stranger Phone",
                "type": "phone",
                "isPaired": False,
                "isReachable": True,
                "plugins": {"kdeconnect_battery"},
                "battery": {"charge": 50, "isCharging": False},
                "connectivity": {},
            },
            "dev_offline": {
                "name": "Old Tablet",
                "type": "tablet",
                "isPaired": True,
                "isReachable": False,
                "plugins": {"kdeconnect_battery"},
                "battery": {"charge": 20, "isCharging": False},
                "connectivity": {},
            },
        }

    def test_status_no_daemon_never_activates_and_returns_empty(self):
        bus = FakeBus(has_owner=False)
        res = kc.status(bus=bus, iface_cls=fake_interface_factory(bus))
        self.assertEqual(res, {"ok": True, "available": False, "devices": [], "transfers": []})
        self.assertEqual(bus.get_object_calls, [])

    def test_status_filters_unpaired_and_unreachable_devices(self):
        bus = FakeBus(has_owner=True, devices=self._sample_devices())
        res = kc.status(bus=bus, iface_cls=fake_interface_factory(bus))
        self.assertTrue(res["ok"])
        self.assertTrue(res["available"])
        self.assertEqual(len(res["devices"]), 1)
        dev = res["devices"][0]
        self.assertEqual(dev["id"], "dev_paired")
        self.assertEqual(dev["name"], "Pixel 9")
        self.assertEqual(dev["battery"], 84)
        self.assertTrue(dev["charging"])
        self.assertEqual(dev["networkType"], "5G")
        self.assertEqual(dev["networkStrength"], 4)
        self.assertTrue(dev["canShare"])
        self.assertTrue(dev["canClipboard"])
        self.assertTrue(dev["canRing"])

    def test_actions_when_daemon_absent_fail_cleanly_without_activation(self):
        bus = FakeBus(has_owner=False)
        iface = fake_interface_factory(bus)
        for fn in (
            lambda: kc.send_file("dev_paired", url="file:///tmp/a.txt", bus=bus, iface_cls=iface),
            lambda: kc.push_clipboard("dev_paired", bus=bus, iface_cls=iface),
            lambda: kc.ring_device("dev_paired", bus=bus, iface_cls=iface),
        ):
            with self.assertRaisesRegex(kc.KdeConnectError, "not running"):
                fn()
        self.assertEqual(bus.get_object_calls, [])

    def test_send_file_via_explicit_url_and_portal_picker(self):
        bus = FakeBus(has_owner=True, devices=self._sample_devices())
        iface = fake_interface_factory(bus)
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "notes.pdf"
            sample.write_bytes(b"%PDF-1.4\n")
            res = kc.send_file("dev_paired", url=str(sample), bus=bus, iface_cls=iface)
        self.assertTrue(res["ok"])
        self.assertFalse(res["cancelled"])
        self.assertEqual(res["fileName"], "notes.pdf")
        self.assertTrue(res["url"].startswith("file://"))
        self.assertIn(
            ("/modules/kdeconnect/devices/dev_paired/share", "org.kde.kdeconnect.device.share", "shareUrl", (res["url"],)),
            bus.method_calls,
        )

        # Portal picker flow: user selects a file
        bus.method_calls.clear()
        with mock.patch.object(kc, "pick_file_via_portal", return_value="file:///home/user/photo.jpg") as picker:
            res2 = kc.send_file("dev_paired", url="", bus=bus, iface_cls=iface)
        picker.assert_called_once()
        self.assertFalse(res2["cancelled"])
        self.assertEqual(res2["fileName"], "photo.jpg")
        self.assertIn(
            ("/modules/kdeconnect/devices/dev_paired/share", "org.kde.kdeconnect.device.share", "shareUrl", ("file:///home/user/photo.jpg",)),
            bus.method_calls,
        )

        # Portal picker flow: user cancels
        bus.method_calls.clear()
        with mock.patch.object(kc, "pick_file_via_portal", return_value=None):
            res3 = kc.send_file("dev_paired", url="", bus=bus, iface_cls=iface)
        self.assertTrue(res3["ok"])
        self.assertTrue(res3["cancelled"])
        self.assertEqual([c for c in bus.method_calls if c[2] == "shareUrl"], [])

    def test_push_clipboard_and_ring_invoke_dbus_methods(self):
        bus = FakeBus(has_owner=True, devices=self._sample_devices())
        iface = fake_interface_factory(bus)
        r1 = kc.push_clipboard("dev_paired", bus=bus, iface_cls=iface)
        r2 = kc.ring_device("dev_paired", bus=bus, iface_cls=iface)
        self.assertTrue(r1["ok"])
        self.assertTrue(r2["ok"])
        self.assertIn(
            ("/modules/kdeconnect/devices/dev_paired/clipboard", "org.kde.kdeconnect.device.clipboard", "sendClipboard", ()),
            bus.method_calls,
        )
        self.assertIn(
            ("/modules/kdeconnect/devices/dev_paired/findmyphone", "org.kde.kdeconnect.device.findmyphone", "ring", ()),
            bus.method_calls,
        )
        with self.assertRaisesRegex(kc.KdeConnectError, "not paired or reachable"):
            kc.ring_device("dev_unpaired", bus=bus, iface_cls=iface)
        for bad_id in ("../escape", "-flag", "a.b", "a:b"):
            with self.assertRaisesRegex(kc.KdeConnectError, "Invalid"):
                kc.ring_device(bad_id, bus=bus, iface_cls=iface)

    def test_plasma_services_routes_kdeconnect_subcommand(self):
        payload = {"ok": True, "available": False, "devices": [], "transfers": []}
        fake_proc = mock.Mock(stdout=json.dumps(payload), returncode=0)
        buf = io.StringIO()
        with mock.patch.object(svc, "run", return_value=fake_proc) as run_mock, redirect_stdout(buf):
            code = svc.main(["kdeconnect", "status"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue()), payload)
        self.assertTrue(run_mock.call_args.args[0][1].endswith("kdeconnect.py"))


if __name__ == "__main__":
    unittest.main()
