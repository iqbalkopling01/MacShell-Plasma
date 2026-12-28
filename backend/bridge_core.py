"""Small, dependency-free protocol helpers for the MacShell Plasma bridge."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
BUS_NAME = "io.github.macshell.Plasma"
OBJECT_PATH = "/io/github/macshell/Plasma"
DBUS_INTERFACE = BUS_NAME
KWIN_SERVICE = "org.kde.KWin"
PLUGIN_ID = "macshell-plasma-bridge"
MAX_COMMAND_BYTES = 16 * 1024
MAX_STATE_BYTES = 4 * 1024 * 1024
ACTION_TIMEOUT = 8.0
WINDOW_ACTIONS = {"focus", "close", "minimize", "maximize", "fullscreen", "moveToDesktop", "tile", "setGeometry"}
TOGGLE_ACTIONS = {"minimize", "maximize", "fullscreen"}
TILE_PRESETS = {
    "left", "right", "top", "bottom",
    "topLeft", "topRight", "bottomLeft", "bottomRight",
    "center", "fill", "restore",
}
ALL_ACTIONS = WINDOW_ACTIONS | {"switchDesktop", "showDesktop", "refresh", "dockClick"}


class ProtocolError(ValueError):
    """A rejected request, rather than a daemon implementation failure."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError(f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def parse_json(text: str | bytes, limit: int = MAX_COMMAND_BYTES) -> dict[str, Any]:
    if len(text.encode("utf-8") if isinstance(text, str) else text) > limit:
        raise ProtocolError("Message exceeds the size limit")
    try:
        value = json.loads(text, object_pairs_hook=_unique_object,
                           parse_constant=lambda _: (_ for _ in ()).throw(ProtocolError("Non-finite JSON value")))
    except (ValueError, UnicodeError, RecursionError) as error:
        raise ProtocolError(f"Invalid JSON: {error}") from error
    if not isinstance(value, dict):
        raise ProtocolError("Message must be a JSON object")
    return value


def encode_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _text(value: Any, field: str, limit: int = 1024) -> str:
    if not isinstance(value, str) or not value or len(value) > limit or "\x00" in value:
        raise ProtocolError(f"{field} must be a non-empty string of at most {limit} characters")
    return value


def _number(value: Any, field: str, minimum: float, maximum: float) -> float:
    import math
    if type(value) not in (int, float) or not math.isfinite(value) or value < minimum or value > maximum:
        raise ProtocolError(f"{field} must be a finite number between {minimum} and {maximum}")
    return value


def validate_action(raw: Any) -> dict[str, Any]:
    """Return only allowlisted fields. No value is ever evaluated as code."""
    if not isinstance(raw, dict):
        raise ProtocolError("Action must be an object")
    action = raw.get("action")
    if not isinstance(action, str) or action not in ALL_ACTIONS:
        raise ProtocolError("Unknown action")
    allowed = {"action"}
    normalized: dict[str, Any] = {"action": action}
    if action == "dockClick":
        allowed |= {"windowIds", "appId", "minimizeActive"}
        ids = raw.get("windowIds")
        if not isinstance(ids, list) or len(ids) > 128:
            raise ProtocolError("windowIds must be a bounded list")
        normalized["windowIds"] = list(dict.fromkeys(_text(v, "windowId", 128) for v in ids))
        normalized["appId"] = _text(raw.get("appId"), "appId", 1024)
        if type(raw.get("minimizeActive")) is not bool:
            raise ProtocolError("minimizeActive must be boolean")
        normalized["minimizeActive"] = raw["minimizeActive"]
    if action in WINDOW_ACTIONS:
        allowed |= {"windowId", "selector"}
        if ("windowId" in raw) == ("selector" in raw):
            raise ProtocolError("Supply exactly one of windowId or selector")
        if "windowId" in raw:
            normalized["windowId"] = _text(raw["windowId"], "windowId", 128)
        else:
            selector = raw["selector"]
            if not isinstance(selector, dict) or not selector or set(selector) - {"appId", "title"}:
                raise ProtocolError("selector accepts appId and/or title only")
            normalized["selector"] = {key: _text(value, key, 4096 if key == "title" else 1024)
                                      for key, value in selector.items()}
    if action in TOGGLE_ACTIONS:
        allowed.add("value")
        value = raw.get("value", True if action == "minimize" else "toggle")
        if type(value) is not bool and value != "toggle":
            raise ProtocolError("value must be true, false, or \"toggle\"")
        normalized["value"] = value
    if action in {"switchDesktop", "moveToDesktop"}:
        allowed.add("desktopId")
        normalized["desktopId"] = _text(raw.get("desktopId"), "desktopId", 128)
    if action == "tile":
        allowed |= {"preset", "margin", "topInset", "bottomInset"}
        preset = raw.get("preset")
        if not isinstance(preset, str) or preset not in TILE_PRESETS:
            raise ProtocolError("preset must be a valid tiling preset")
        normalized["preset"] = preset
        if "margin" in raw:
            normalized["margin"] = _number(raw["margin"], "margin", 0, 64)
        if "topInset" in raw:
            normalized["topInset"] = _number(raw["topInset"], "topInset", 0, 256)
        if "bottomInset" in raw:
            normalized["bottomInset"] = _number(raw["bottomInset"], "bottomInset", 0, 256)
    if action == "setGeometry":
        allowed |= {"geometry", "recordPrior"}
        geom = raw.get("geometry")
        if not isinstance(geom, dict) or set(geom) != {"x", "y", "width", "height"}:
            raise ProtocolError("geometry must be an object with x, y, width, height")
        normalized["geometry"] = {
            "x": _number(geom["x"], "geometry.x", -32768, 32768),
            "y": _number(geom["y"], "geometry.y", -32768, 32768),
            "width": _number(geom["width"], "geometry.width", 100, 32768),
            "height": _number(geom["height"], "geometry.height", 80, 32768),
        }
        if "recordPrior" in raw:
            if type(raw["recordPrior"]) is not bool:
                raise ProtocolError("recordPrior must be boolean")
            normalized["recordPrior"] = raw["recordPrior"]
    if action == "switchDesktop":
        allowed.add("outputName")
        if "outputName" in raw:
            normalized["outputName"] = _text(raw["outputName"], "outputName", 1024)
    extra = set(raw) - allowed
    if extra:
        raise ProtocolError("Unknown action field(s): " + ", ".join(sorted(extra)))
    return normalized


def offline_state(reason: str = "Waiting for KWin") -> dict[str, Any]:
    return {
        "schemaVersion": SCHEMA_VERSION,
        "ready": False,
        "connected": False,
        "error": reason,
        "sequence": 0,
        "windows": [],
        "outputs": [],
        "desktops": [],
        "activeWindowId": "",
        "activeOutputName": "",
        "currentDesktopId": "",
        "currentActivity": "",
        "capabilities": {"windowControl": False, "liveWindowCapture": False},
    }


def validate_snapshot(raw: str) -> dict[str, Any]:
    snapshot = parse_json(raw, MAX_STATE_BYTES)
    if snapshot.get("schemaVersion") != SCHEMA_VERSION:
        raise ProtocolError("Unsupported KWin snapshot schema")
    for key in ("windows", "outputs", "desktops"):
        if not isinstance(snapshot.get(key), list) or len(snapshot[key]) > 8192:
            raise ProtocolError(f"Invalid {key} list")
    for item in snapshot["windows"]:
        if not isinstance(item, dict):
            raise ProtocolError("Invalid window object")
        _text(item.get("id"), "window.id", 128)
    snapshot["ready"] = True
    snapshot["connected"] = True
    snapshot["error"] = ""
    return snapshot


def socket_path() -> Path:
    override = os.environ.get("MACSHELL_PLASMA_SOCKET")
    if override:
        path = Path(override)
    else:
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if not runtime:
            raise ProtocolError("XDG_RUNTIME_DIR is required inside the Plasma Wayland session")
        path = Path(runtime) / "macshell-plasma" / "bridge.sock"
    if not path.is_absolute():
        raise ProtocolError("The bridge socket path must be absolute")
    if len(os.fsencode(path)) >= 104:
        raise ProtocolError("The bridge socket path is too long")
    return path
