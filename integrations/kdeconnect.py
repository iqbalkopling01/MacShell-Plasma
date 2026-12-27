#!/usr/bin/env python3
"""KDE Connect Continuity adapter over org.kde.kdeconnect D-Bus (zero auto-activation)."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

KDECONNECT_SERVICE = "org.kde.kdeconnect"
DAEMON_PATH = "/modules/kdeconnect"
DAEMON_IFACE = "org.kde.kdeconnect.daemon"
DEVICE_IFACE = "org.kde.kdeconnect.device"
BATTERY_IFACE = "org.kde.kdeconnect.device.battery"
CONNECTIVITY_IFACE = "org.kde.kdeconnect.device.connectivity_report"
SHARE_IFACE = "org.kde.kdeconnect.device.share"
CLIPBOARD_IFACE = "org.kde.kdeconnect.device.clipboard"
FINDMYPHONE_IFACE = "org.kde.kdeconnect.device.findmyphone"
PROPS_IFACE = "org.freedesktop.DBus.Properties"

DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_]{1,128}$")


class KdeConnectError(RuntimeError):
    """Explicit user-facing KDE Connect continuity failure."""


def _session_bus():
    try:
        import dbus  # type: ignore[import-not-found]
        return dbus.SessionBus(), dbus.Interface
    except Exception as error:
        raise KdeConnectError(f"Session D-Bus unavailable: {error}") from error


def _daemon_available(bus: Any) -> bool:
    try:
        return bool(bus.name_has_owner(KDECONNECT_SERVICE))
    except Exception:
        return False


def _validate_device_id(device_id: str) -> str:
    clean = str(device_id or "").strip()
    if not clean or not DEVICE_ID_RE.match(clean):
        raise KdeConnectError("Invalid KDE Connect device identifier")
    return clean


def _device_path(device_id: str, sub: str = "") -> str:
    base = f"{DAEMON_PATH}/devices/{device_id}"
    return f"{base}/{sub}" if sub else base


def _get_prop(bus: Any, iface_cls: Any, path: str, iface: str, prop: str, default: Any = None) -> Any:
    try:
        obj = bus.get_object(KDECONNECT_SERVICE, path)
        props = iface_cls(obj, PROPS_IFACE)
        return props.Get(iface, prop)
    except Exception:
        return default


def _has_plugin(bus: Any, iface_cls: Any, device_id: str, plugin: str) -> bool:
    try:
        obj = bus.get_object(KDECONNECT_SERVICE, _device_path(device_id))
        dev = iface_cls(obj, DEVICE_IFACE)
        return bool(dev.hasPlugin(plugin))
    except Exception:
        return False


def _inspect_device(bus: Any, iface_cls: Any, device_id: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    path = _device_path(device_id)
    is_paired = bool(_get_prop(bus, iface_cls, path, DEVICE_IFACE, "isPaired", False))
    is_reachable = bool(_get_prop(bus, iface_cls, path, DEVICE_IFACE, "isReachable", False))
    if not (is_paired and is_reachable):
        return None, []
    name = str(_get_prop(bus, iface_cls, path, DEVICE_IFACE, "name", "") or "").strip()
    if not name:
        return None, []
    dev_type = str(_get_prop(bus, iface_cls, path, DEVICE_IFACE, "type", "phone") or "phone").strip()

    charge_val: int | None = None
    charging = False
    if _has_plugin(bus, iface_cls, device_id, "kdeconnect_battery"):
        raw_charge = _get_prop(bus, iface_cls, _device_path(device_id, "battery"), BATTERY_IFACE, "charge", -1)
        try:
            parsed = int(raw_charge)
            if 0 <= parsed <= 100:
                charge_val = parsed
        except (TypeError, ValueError):
            charge_val = None
        charging = bool(_get_prop(bus, iface_cls, _device_path(device_id, "battery"), BATTERY_IFACE, "isCharging", False))

    net_type = ""
    net_strength = -1
    if _has_plugin(bus, iface_cls, device_id, "kdeconnect_connectivity_report"):
        net_type = str(_get_prop(bus, iface_cls, _device_path(device_id, "connectivity_report"),
                                 CONNECTIVITY_IFACE, "cellularNetworkType", "") or "").strip()
        raw_strength = _get_prop(bus, iface_cls, _device_path(device_id, "connectivity_report"),
                                 CONNECTIVITY_IFACE, "cellularNetworkStrength", -1)
        try:
            net_strength = int(raw_strength)
        except (TypeError, ValueError):
            net_strength = -1

    can_share = _has_plugin(bus, iface_cls, device_id, "kdeconnect_share")
    can_clipboard = _has_plugin(bus, iface_cls, device_id, "kdeconnect_clipboard")
    can_ring = _has_plugin(bus, iface_cls, device_id, "kdeconnect_findmyphone")

    transfers: list[dict[str, Any]] = []
    if can_share:
        raw_transfers = _get_prop(bus, iface_cls, _device_path(device_id, "share"), SHARE_IFACE, "activeTransfers", None)
        if isinstance(raw_transfers, (list, tuple)):
            for idx, item in enumerate(raw_transfers):
                if isinstance(item, dict):
                    try:
                        prog = int(item.get("progress", -1))
                    except (TypeError, ValueError):
                        prog = -1
                    transfers.append({
                        "id": str(item.get("id") or f"{device_id}-{idx}"),
                        "deviceId": device_id,
                        "deviceName": name,
                        "fileName": str(item.get("fileName") or ""),
                        "progress": prog,
                    })

    device = {
        "id": device_id,
        "name": name,
        "type": dev_type,
        "battery": charge_val,
        "charging": charging,
        "networkType": net_type,
        "networkStrength": net_strength,
        "canShare": can_share,
        "canClipboard": can_clipboard,
        "canRing": can_ring,
    }
    return device, transfers


def status(bus: Any = None, iface_cls: Any = None) -> dict[str, Any]:
    if bus is None or iface_cls is None:
        try:
            bus, iface_cls = _session_bus()
        except KdeConnectError:
            return {"ok": True, "available": False, "devices": [], "transfers": []}
    # Strict zero-activation guard: never touch org.kde.kdeconnect unless already owned.
    if not _daemon_available(bus):
        return {"ok": True, "available": False, "devices": [], "transfers": []}
    try:
        daemon_obj = bus.get_object(KDECONNECT_SERVICE, DAEMON_PATH)
        daemon = iface_cls(daemon_obj, DAEMON_IFACE)
        raw_ids = list(daemon.devices(True, True))
    except Exception as error:
        return {"ok": False, "available": True, "devices": [], "transfers": [], "error": str(error)}

    devices: list[dict[str, Any]] = []
    transfers: list[dict[str, Any]] = []
    for raw_id in raw_ids:
        dev_id = str(raw_id)
        if not DEVICE_ID_RE.match(dev_id):
            continue
        dev, dev_transfers = _inspect_device(bus, iface_cls, dev_id)
        if dev is not None:
            devices.append(dev)
            transfers.extend(dev_transfers)
    return {"ok": True, "available": True, "devices": devices, "transfers": transfers}


def _require_ready_device(bus: Any, iface_cls: Any, device_id: str, plugin: str) -> str:
    dev_id = _validate_device_id(device_id)
    if not _daemon_available(bus):
        raise KdeConnectError("KDE Connect daemon is not running")
    path = _device_path(dev_id)
    is_paired = bool(_get_prop(bus, iface_cls, path, DEVICE_IFACE, "isPaired", False))
    is_reachable = bool(_get_prop(bus, iface_cls, path, DEVICE_IFACE, "isReachable", False))
    if not (is_paired and is_reachable):
        raise KdeConnectError("Device is not paired or reachable")
    if not _has_plugin(bus, iface_cls, dev_id, plugin):
        raise KdeConnectError(f"Device does not support {plugin}")
    return dev_id


def pick_file_via_portal() -> str | None:
    """Open the native KDE XDG Desktop Portal file picker and return the chosen file:// URI."""
    import dbus  # type: ignore[import-not-found]
    import dbus.mainloop.glib  # type: ignore[import-not-found]
    from gi.repository import GLib  # type: ignore[import-not-found]

    ml = dbus.mainloop.glib.DBusGMainLoop()
    bus = dbus.SessionBus(mainloop=ml, private=True)
    sig = None
    timeout_id = 0
    try:
        if not bus.name_has_owner("org.freedesktop.portal.Desktop"):
            raise KdeConnectError("Desktop portal file picker is unavailable")
        portal_obj = bus.get_object("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop")
        chooser = dbus.Interface(portal_obj, "org.freedesktop.portal.FileChooser")
        token = f"macshell_kc_{uuid.uuid4().hex[:12]}"
        sender_name = bus.get_unique_name().lstrip(":").replace(".", "_")
        expected_path = f"/org/freedesktop/portal/desktop/request/{sender_name}/{token}"

        loop = GLib.MainLoop()
        selected: dict[str, Any] = {"done": False, "uri": None}

        def on_response(response_code, results):
            selected["done"] = True
            if int(response_code) == 0:
                uris = results.get("uris", []) if isinstance(results, dict) else []
                if uris:
                    selected["uri"] = str(uris[0])
            loop.quit()

        def on_timeout():
            nonlocal timeout_id
            timeout_id = 0
            loop.quit()
            return False

        sig = bus.add_signal_receiver(
            on_response,
            signal_name="Response",
            dbus_interface="org.freedesktop.portal.Request",
            path=expected_path,
        )
        timeout_id = GLib.timeout_add_seconds(180, on_timeout)
        req_path = str(chooser.OpenFile(
            "",
            "Send File via KDE Connect",
            dbus.Dictionary({"handle_token": token, "multiple": False}, signature="sv"),
        ))
        if req_path != expected_path:
            sig.remove()
            sig = bus.add_signal_receiver(
                on_response,
                signal_name="Response",
                dbus_interface="org.freedesktop.portal.Request",
                path=req_path,
            )
        if not selected["done"]:
            loop.run()
        return selected["uri"]
    finally:
        if timeout_id:
            GLib.source_remove(timeout_id)
        if sig is not None:
            try:
                sig.remove()
            except Exception:
                pass
        try:
            bus.close()
        except Exception:
            pass


def _normalize_file_uri(raw: str) -> tuple[str, str]:
    value = str(raw or "").strip()
    if not value:
        raise KdeConnectError("No file selected")
    if value.startswith("file://"):
        parsed = urlparse(value)
        fname = Path(unquote(parsed.path)).name
        return value, fname
    resolved = Path(value).expanduser().resolve()
    return resolved.as_uri(), resolved.name


def send_file(device_id: str, url: str = "", bus: Any = None, iface_cls: Any = None) -> dict[str, Any]:
    if bus is None or iface_cls is None:
        bus, iface_cls = _session_bus()
    dev_id = _require_ready_device(bus, iface_cls, device_id, "kdeconnect_share")
    chosen = url.strip() if url else pick_file_via_portal()
    if not chosen:
        return {"ok": True, "action": "send-file", "cancelled": True, "deviceId": dev_id}
    uri, file_name = _normalize_file_uri(chosen)
    share_obj = bus.get_object(KDECONNECT_SERVICE, _device_path(dev_id, "share"))
    share = iface_cls(share_obj, SHARE_IFACE)
    share.shareUrl(uri)
    return {
        "ok": True,
        "action": "send-file",
        "cancelled": False,
        "deviceId": dev_id,
        "url": uri,
        "fileName": file_name,
    }


def push_clipboard(device_id: str, bus: Any = None, iface_cls: Any = None) -> dict[str, Any]:
    if bus is None or iface_cls is None:
        bus, iface_cls = _session_bus()
    dev_id = _require_ready_device(bus, iface_cls, device_id, "kdeconnect_clipboard")
    clip_obj = bus.get_object(KDECONNECT_SERVICE, _device_path(dev_id, "clipboard"))
    clip = iface_cls(clip_obj, CLIPBOARD_IFACE)
    clip.sendClipboard()
    return {"ok": True, "action": "push-clipboard", "deviceId": dev_id}


def ring_device(device_id: str, bus: Any = None, iface_cls: Any = None) -> dict[str, Any]:
    if bus is None or iface_cls is None:
        bus, iface_cls = _session_bus()
    dev_id = _require_ready_device(bus, iface_cls, device_id, "kdeconnect_findmyphone")
    ring_obj = bus.get_object(KDECONNECT_SERVICE, _device_path(dev_id, "findmyphone"))
    findmyphone = iface_cls(ring_obj, FINDMYPHONE_IFACE)
    findmyphone.ring()
    return {"ok": True, "action": "ring", "deviceId": dev_id}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="List paired & reachable KDE Connect devices without activating daemon")
    sf = sub.add_parser("send-file", help="Send a file to a paired device via shareUrl (portal picker if --url omitted)")
    sf.add_argument("device_id")
    sf.add_argument("--url", default="")
    pc = sub.add_parser("push-clipboard", help="Push desktop clipboard to a paired device")
    pc.add_argument("device_id")
    rg = sub.add_parser("ring", help="Ring a paired device (Find My Phone)")
    rg.add_argument("device_id")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "status":
            result = status()
        elif args.command == "send-file":
            result = send_file(args.device_id, url=args.url)
        elif args.command == "push-clipboard":
            result = push_clipboard(args.device_id)
        elif args.command == "ring":
            result = ring_device(args.device_id)
        else:
            raise KdeConnectError(f"Unknown command: {args.command}")
    except Exception as error:
        result = {"ok": False, "action": args.command, "error": str(error)}
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
