#!/usr/bin/env python3
"""Native Plasma services for MacShell; optional native APIs load on demand.

The CLI is deliberately argument based. A filename, connector name or label is
never concatenated into a shell command. stdout is exactly one JSON result.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import select
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.parse import unquote, urlparse
import uuid


NIGHT_PATH = "/org/kde/KWin/NightLight"
NIGHT_INTERFACE = "org.kde.KWin.NightLight"
KEYBOARD_PATH = "/Layouts"
KEYBOARD_INTERFACE = "org.kde.KeyboardLayouts"
KLIPPER_SERVICE = "org.kde.klipper"
KLIPPER_PATH = "/klipper"
KLIPPER_INTERFACE = "org.kde.klipper.klipper"
CLIPBOARD_RETENTION_SECONDS = {
    "default": None,
    "30m": 30 * 60,
    "8h": 8 * 3600,
    "7d": 7 * 86400,
}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SCREENSHOT_DELAY_MS = 250


class ServiceError(RuntimeError):
    pass


def location_window(windows, identities, before_ids, label):
    """Resolve only the requested application's unambiguous destination window."""
    def normalized(value):
        return str(value).rsplit("/", 1)[-1].removesuffix(".desktop").lower()
    candidates = [w for w in windows if any(normalized(w.get(k, "")) in identities
                  for k in ("appId", "desktopFileName", "resourceClass", "resourceName"))]
    fresh = [w for w in candidates if w["id"] not in before_ids]
    if len(fresh) == 1:
        return fresh[0]
    matching = [w for w in candidates if str(w.get("title", "")).split(" — ")[0].split(" – ")[0] == label]
    if len(matching) == 1:
        return matching[0]
    if len(candidates) == 1:
        return candidates[0]
    return None


def open_location(args) -> dict:
    try:
        return _open_location(args)
    except (ServiceError, OSError, ValueError):
        raise
    except Exception as error:
        raise ServiceError("Native file-manager request failed: " + str(error)) from error


def open_path(args) -> dict:
    parsed = urlparse(args.path)
    if parsed.scheme not in {"", "file"} or parsed.netloc not in {"", "localhost"}:
        raise ServiceError("A local path is required")
    path = Path(unquote(parsed.path) if parsed.scheme else args.path).expanduser().resolve(strict=True)
    if path.is_dir():
        return open_location(args)
    detached([executable("xdg-open"), path.as_uri()])
    return {"ok": True, "action": "open-path", "status": "requested-native-file-handler"}


FOLDER_SEARCH_SKIP_DIRS = {
    "node_modules", "__pycache__", "target", "venv", ".venv",
    "cmakefiles", "gpucache", "shadercache", "code cache",
    "cacheddata", "steamapps",
}

LOCAL_FILE_SKIP_SUFFIXES = {
    ".o", ".obj", ".pyc", ".pyo", ".class", ".tmp", ".temp",
    ".swp", ".swo", ".part", ".crdownload", ".bak", ".lock",
}

LOCAL_FILE_CATEGORIES = {
    ".pdf": "PDF Document",
    ".png": "Image", ".jpg": "Image", ".jpeg": "Image", ".webp": "Image",
    ".gif": "Image", ".svg": "Image", ".bmp": "Image", ".heic": "Image",
    ".avif": "Image", ".tiff": "Image", ".tif": "Image", ".ico": "Image",
    ".zip": "Archive", ".tar": "Archive", ".gz": "Archive", ".tgz": "Archive",
    ".xz": "Archive", ".bz2": "Archive", ".7z": "Archive", ".rar": "Archive",
    ".zst": "Archive", ".lz4": "Archive",
    ".doc": "Document", ".docx": "Document", ".odt": "Document", ".rtf": "Document",
    ".txt": "Document", ".md": "Document", ".markdown": "Document", ".epub": "Document",
    ".pages": "Document",
    ".xls": "Spreadsheet", ".xlsx": "Spreadsheet", ".ods": "Spreadsheet",
    ".csv": "Spreadsheet", ".tsv": "Spreadsheet", ".numbers": "Spreadsheet",
    ".ppt": "Presentation", ".pptx": "Presentation", ".odp": "Presentation", ".key": "Presentation",
    ".mp3": "Audio", ".flac": "Audio", ".ogg": "Audio", ".wav": "Audio",
    ".m4a": "Audio", ".opus": "Audio", ".aac": "Audio",
    ".mp4": "Video", ".mkv": "Video", ".webm": "Video", ".mov": "Video",
    ".avi": "Video", ".m4v": "Video",
    ".py": "Code", ".js": "Code", ".ts": "Code", ".tsx": "Code", ".jsx": "Code",
    ".qml": "Code", ".c": "Code", ".cpp": "Code", ".h": "Code", ".hpp": "Code",
    ".rs": "Code", ".go": "Code", ".java": "Code", ".sh": "Code", ".json": "Code",
    ".yaml": "Code", ".yml": "Code", ".toml": "Code", ".xml": "Code",
    ".html": "Code", ".css": "Code",
}


def _classify_local_file(name: str) -> str:
    lower = name.lower()
    if lower.endswith((".tar.gz", ".tar.xz", ".tar.bz2", ".tar.zst")):
        return "Archive"
    return LOCAL_FILE_CATEGORIES.get(Path(lower).suffix, "File")


def _should_skip_local_file(name: str) -> bool:
    if not name or name.startswith(".") or name.endswith("~"):
        return True
    return Path(name.lower()).suffix in LOCAL_FILE_SKIP_SUFFIXES


def _xdg_user_directories(home: Path) -> list[Path]:
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or (home / ".config"))
    dirs_file = config_home / "user-dirs.dirs"
    found: list[Path] = []
    if dirs_file.is_file():
        try:
            for raw in dirs_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                _, rhs = line.split("=", 1)
                val = rhs.strip().strip('"')
                if val.startswith("$HOME/"):
                    candidate = (home / val[6:]).resolve()
                elif val == "$HOME":
                    continue
                elif val.startswith("/"):
                    candidate = Path(val).resolve()
                else:
                    continue
                if candidate != home and candidate.is_dir() and candidate not in found:
                    found.append(candidate)
        except OSError:
            pass
    for name in (
        "Downloads", "Documents", "Desktop", "Pictures", "Music", "Videos",
        "Projects", "Development", "Workspace", "Work", "Code", "Repos",
        "src", "Applications",
    ):
        candidate = home / name
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved != home and resolved.is_dir() and resolved not in found:
            found.append(resolved)
    return found


def search_local(args) -> dict:
    """Fast, bounded (<100ms), Baloo-independent local folder & file search for Spotlight."""
    from collections import deque

    raw = str(getattr(args, "query", "") or "").strip()
    cleaned = re.sub(r"^(?:file|find)\s+", "", raw, flags=re.IGNORECASE).strip()
    limit = max(1, min(int(getattr(args, "limit", 10) or 10), 40))
    kind = str(getattr(args, "kind", "all") or "all").lower()
    if kind not in {"all", "folders", "files"}:
        raise ServiceError(f"Unsupported search kind: {kind}")
    want_folders = kind in {"all", "folders"}
    want_files = kind in {"all", "files"}

    if not cleaned:
        return {"ok": True, "action": "search-local", "query": "", "kind": kind, "items": [], "folders": []}

    home_env = os.environ.get("HOME")
    home = (Path(home_env) if home_env else Path.home()).expanduser().resolve()
    if not home.is_dir():
        return {"ok": True, "action": "search-local", "query": cleaned, "kind": kind, "items": [], "folders": []}

    def display_path(p: Path) -> str:
        s = str(p)
        hs = str(home)
        if s == hs:
            return "~"
        if s.startswith(hs + os.sep):
            return "~/" + s[len(hs) + 1:]
        return s

    q_lower = cleaned.lower()
    tokens = [tok for tok in q_lower.split() if tok]
    # Tuple: (-score, depth, -mtime_sec, name_lower, name, path_str, is_dir, category)
    matches: list[tuple[int, int, int, str, str, str, bool, str]] = []
    seen_paths: set[str] = set()
    matched_ancestors: set[str] = set()

    def _matches_tokens(entry_path: Path) -> bool:
        name_lower = (entry_path.name or str(entry_path)).lower()
        rel_lower = display_path(entry_path).lower()
        return all((tok in name_lower or tok in rel_lower) for tok in tokens)

    def consider(entry_path: Path, depth: int, is_dir: bool, mtime_ns: int = 0) -> bool:
        if is_dir and not want_folders:
            return False
        if not is_dir and not want_files:
            return False
        key = str(entry_path)
        if key in seen_paths:
            return False
        name = entry_path.name or key
        name_lower = name.lower()
        disp = display_path(entry_path)
        rel_lower = disp.lower()
        if not all((tok in name_lower or tok in rel_lower) for tok in tokens):
            return False
        words = [w for w in re.split(r"[-_.\s]+", name_lower) if w]
        depth_adj = 45 if depth <= 1 else (20 if depth == 2 else -45 * (depth - 2))
        if name_lower == q_lower:
            score = 1000 + depth_adj
        elif name_lower.startswith(q_lower):
            score = 910 + depth_adj - min(len(name), 28)
        elif any(w == q_lower or w.startswith(q_lower) for w in words):
            score = 780 + depth_adj - min(len(name), 28)
        elif q_lower in name_lower:
            score = 650 + depth_adj - min(len(name), 28)
        else:
            score = 500 + depth_adj - min(len(disp), 50)
        parent_str = str(entry_path.parent)
        if parent_str in matched_ancestors and all(tok in parent_str.lower() for tok in tokens):
            score -= 220
        seen_paths.add(key)
        if is_dir:
            matched_ancestors.add(key)
        category = "Folder" if is_dir else _classify_local_file(name)
        matches.append((-score, depth, -(mtime_ns // 1_000_000_000), name_lower, name, key, is_dir, category))
        return True

    # Direct path prefix mode (~/... or /...)
    if cleaned.startswith("~/") or cleaned.startswith("/") or cleaned == "~":
        expanded = home if cleaned == "~" else (home / cleaned[2:] if cleaned.startswith("~/") else Path(cleaned))
        if cleaned.endswith("/") and expanded.is_dir():
            parent, prefix = expanded, ""
        else:
            parent, prefix = expanded.parent, expanded.name.lower()
        try:
            if parent.is_dir():
                if expanded.exists() and expanded != home:
                    try:
                        est = expanded.stat()
                        consider(expanded.resolve(), 0, expanded.is_dir(), est.st_mtime_ns)
                    except OSError:
                        pass
                with os.scandir(parent) as it:
                    for entry in it:
                        if entry.name.startswith(".") and not prefix.startswith("."):
                            continue
                        try:
                            is_dir = entry.is_dir(follow_symlinks=True)
                            if is_dir and not want_folders:
                                continue
                            if not is_dir:
                                if not want_files or not entry.is_file(follow_symlinks=True):
                                    continue
                                if _should_skip_local_file(entry.name) and not prefix.startswith("."):
                                    continue
                            est = entry.stat(follow_symlinks=True)
                            resolved = Path(entry.path).resolve()
                        except OSError:
                            continue
                        if not prefix or entry.name.lower().startswith(prefix) or prefix in entry.name.lower():
                            key = str(resolved)
                            if key not in seen_paths:
                                seen_paths.add(key)
                                score = 950 if entry.name.lower() == prefix else (850 if entry.name.lower().startswith(prefix) else 700)
                                category = "Folder" if is_dir else _classify_local_file(entry.name)
                                matches.append((-score, 1, -(est.st_mtime_ns // 1_000_000_000), entry.name.lower(), entry.name, key, is_dir, category))
        except OSError:
            pass
    else:
        priority_roots = set(_xdg_user_directories(home))
        queue: deque[tuple[Path, int, int]] = deque()
        visited_real: set[tuple[int, int]] = set()
        deadline = time.monotonic() + 0.095
        visited_count = 0

        try:
            st = home.stat()
            visited_real.add((st.st_dev, st.st_ino))
            with os.scandir(home) as it:
                top_entries = sorted(list(it), key=lambda e: e.name.lower())
            for entry in top_entries:
                if entry.name.startswith("."):
                    continue
                try:
                    is_dir = entry.is_dir(follow_symlinks=True)
                    if is_dir:
                        if entry.name.lower() in FOLDER_SEARCH_SKIP_DIRS:
                            continue
                        est = entry.stat(follow_symlinks=True)
                        ident = (est.st_dev, est.st_ino)
                        if ident in visited_real:
                            continue
                        visited_real.add(ident)
                        resolved = Path(entry.path)
                        consider(resolved, 1, True, est.st_mtime_ns)
                        max_depth = 3 if resolved.resolve() in priority_roots else 2
                        queue.append((resolved, 1, max_depth))
                    elif want_files and not _should_skip_local_file(entry.name) and entry.is_file(follow_symlinks=True):
                        candidate = Path(entry.path)
                        if _matches_tokens(candidate):
                            est = entry.stat(follow_symlinks=True)
                            consider(candidate, 1, False, est.st_mtime_ns)
                except OSError:
                    continue
        except OSError:
            pass

        while queue and visited_count < 2000 and time.monotonic() < deadline:
            current, depth, max_depth = queue.popleft()
            if depth >= max_depth:
                continue
            visited_count += 1
            scanned = 0
            try:
                with os.scandir(current) as it:
                    for entry in it:
                        scanned += 1
                        if scanned > 400 or (scanned & 63) == 0 and time.monotonic() >= deadline:
                            break
                        if entry.name.startswith("."):
                            continue
                        try:
                            if entry.is_dir(follow_symlinks=False):
                                if entry.name.lower() in FOLDER_SEARCH_SKIP_DIRS:
                                    continue
                                child = Path(entry.path)
                                next_depth = depth + 1
                                if want_folders and _matches_tokens(child):
                                    est = entry.stat(follow_symlinks=False)
                                    consider(child, next_depth, True, est.st_mtime_ns)
                                if next_depth < max_depth:
                                    queue.append((child, next_depth, max_depth))
                            elif want_files and not _should_skip_local_file(entry.name) and entry.is_file(follow_symlinks=False):
                                candidate = Path(entry.path)
                                if _matches_tokens(candidate):
                                    est = entry.stat(follow_symlinks=False)
                                    consider(candidate, depth + 1, False, est.st_mtime_ns)
                        except OSError:
                            continue
            except OSError:
                continue

    matches.sort()
    items = [
        {
            "name": name,
            "path": path_str,
            "displayPath": display_path(Path(path_str)),
            "isDir": is_dir,
            "kind": "folder" if is_dir else "file",
            "category": category,
        }
        for _, _, _, _, name, path_str, is_dir, category in matches[:limit]
    ]
    folders = [
        {"name": it["name"], "path": it["path"], "displayPath": it["displayPath"]}
        for it in items if it["isDir"]
    ]
    return {"ok": True, "action": "search-local", "query": cleaned, "kind": kind, "items": items, "folders": folders}


def search_folders(args) -> dict:
    """Backward-compatible wrapper around search_local(--kind folders)."""
    ns = argparse.Namespace(
        query=getattr(args, "query", ""),
        limit=getattr(args, "limit", 8),
        kind="folders",
    )
    res = search_local(ns)
    return {"ok": True, "action": "search-folders", "query": res["query"], "folders": res["folders"]}


def _open_location(args) -> dict:
    """Launch once through the selected native app, then verify KWin visibility/focus.

    FileManager1 belongs to whichever manager acquired its bus name, which need
    not be the user's default. Never redirect to that unrelated owner. The
    existing KWin bridge provides a bounded event stream and UUID focus action;
    no new resident process, global focus policy or MIME association is created.
    """
    from gi.repository import Gio
    import dbus
    path = str(args.path)
    parsed = urlparse(path)
    if parsed.scheme == "trash":
        uri, label = "trash:/", "Trash"
        if args.select:
            raise ServiceError("Select a local file, not the Trash root")
    else:
        if parsed.scheme not in {"", "file"} or parsed.netloc not in {"", "localhost"}:
            raise ServiceError("Only local folders/files and Trash are supported")
        local = Path(unquote(parsed.path) if parsed.scheme else path).expanduser().resolve(strict=True)
        if not args.select and not local.is_dir():
            raise ServiceError("The requested location is not a folder")
        uri = local.as_uri()
        label = (local.parent if args.select else local).name
    app = (Gio.DesktopAppInfo.new(args.application) if args.application else
           Gio.AppInfo.get_default_for_type("inode/directory", False))
    if app is None:
        raise ServiceError("No graphical default file manager is configured")
    if hasattr(app, "get_boolean") and app.get_boolean("Terminal"):
        raise ServiceError("The default folder handler is a terminal application; choose a graphical file manager in KDE")
    identities = {str(app.get_id() or "").removesuffix(".desktop").lower(),
                  Path(app.get_executable() or "").name.lower()}
    if hasattr(app, "get_startup_wm_class"):
        identities.add(str(app.get_startup_wm_class() or "").lower())
    identities.discard("")
    bridge_path = str(Path(os.environ.get("XDG_RUNTIME_DIR", ""))/"macshell-plasma/bridge.sock")
    with socket.socket(socket.AF_UNIX) as stream:
        stream.settimeout(3)
        stream.connect(bridge_path)
        stream.sendall(b'{"op":"subscribe"}\n')
        pending = b""
        def next_state(timeout):
            nonlocal pending
            end = time.monotonic() + timeout
            while b"\n" not in pending:
                wait = end - time.monotonic()
                if wait <= 0 or not select.select([stream], [], [], wait)[0]:
                    return None
                data = stream.recv(65536)
                if not data:
                    raise ServiceError("KWin bridge disconnected during folder activation")
                pending += data
                if len(pending) > 4 * 1024 * 1024:
                    raise ServiceError("KWin state exceeds the size limit")
            line, pending = pending.split(b"\n", 1)
            return json.loads(line)
        initial = next_state(3)
        if not initial or not initial.get("connected") or initial.get("screenLocked") is not False:
            raise ServiceError("Folder activation requires an unlocked connected KDE session")
        before_ids = {w["id"] for w in initial["windows"]}
        candidates = [w for w in initial["windows"] if location_window([w], identities, before_ids, label)]
        bus = dbus.SessionBus()
        owner = None
        if bus.name_has_owner("org.freedesktop.FileManager1"):
            unique = str(bus.get_name_owner("org.freedesktop.FileManager1"))
            pid = int(bus.call_blocking("org.freedesktop.DBus", "/org/freedesktop/DBus",
                      "org.freedesktop.DBus", "GetConnectionUnixProcessID", "s", (unique,)))
            if any(w.get("pid") == pid for w in candidates):
                owner = unique
        selection = "not-requested"
        if owner:
            api = dbus.Interface(bus.get_object(owner, "/org/freedesktop/FileManager1"), "org.freedesktop.FileManager1")
            method = api.ShowItems if args.select else api.ShowFolders
            method([uri], os.environ.get("DESKTOP_STARTUP_ID", ""), timeout=5)
            if args.select:
                selection = "requested-native"
        elif args.select and "org.kde.dolphin" in identities:
            detached([executable("dolphin"), "--select", uri])
            selection = "requested-native"
        else:
            target = local.parent.as_uri() if args.select else uri
            # Keep native desktop-entry argument expansion and inherited startup
            # tokens. Child output must not keep the service JSON pipe open.
            launch = subprocess.run([executable("gio"), "launch", app.get_filename(), target],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=5, check=False)
            if launch.returncode:
                raise ServiceError("The configured file manager rejected the request")
            if args.select:
                selection = "unsupported-opened-parent"
        # Give native activation first opportunity. The command's successful
        # exit is not evidence of a visible window (notably HyprFM single-instance).
        end = time.monotonic() + 8
        latest = initial
        focus_id = ""
        native_grace = time.monotonic() + 0.35
        while time.monotonic() < end:
            update = next_state(min(0.35, end - time.monotonic()))
            if update:
                latest = update
            if latest.get("screenLocked") is not False:
                raise ServiceError("Session locked before folder activation completed")
            target = location_window(latest["windows"], identities, before_ids, label)
            if target and time.monotonic() >= native_grace:
                if target.get("active") and not target.get("minimized") and target.get("visible"):
                    return {"ok": True, "action": "open-location", "status": "visible-and-focused",
                            "application": app.get_id(), "windowId": target["id"], "selection": selection}
                if not focus_id:
                    focus_id = target["id"]
                    with socket.socket(socket.AF_UNIX) as control:
                        control.settimeout(5); control.connect(bridge_path)
                        control.sendall((json.dumps({"op": "action", "command": {"action": "focus", "windowId": focus_id}}) + "\n").encode())
                        result = json.loads(control.makefile().readline())
                        if not result.get("ok"):
                            raise ServiceError(result.get("error", "Window activation failed"))
        raise ServiceError("Folder request was sent, but a unique visible, focused file-manager window could not be verified")


def executable(*names: str) -> str:
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    raise ServiceError("Required command is unavailable: " + " or ".join(names))


def run(argv: list[str], *, timeout: float | None = 20, check: bool = True,
        stdin=None, input_text: str | None = None) -> subprocess.CompletedProcess:
    try:
        result = subprocess.run(argv, stdin=stdin, input=input_text,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ServiceError(f"{Path(argv[0]).name}: {error}") from error
    if check and result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise ServiceError(detail or f"{Path(argv[0]).name} exited with {result.returncode}")
    return result


def qdbus(service: str, path: str, method: str, *args: str) -> str:
    command = executable("qdbus6", "/usr/lib/qt6/bin/qdbus", "/usr/lib64/qt6/bin/qdbus", "qdbus")
    return run([command, service, path, method, *map(str, args)]).stdout.strip()


def unbox(value):
    """Unwrap busctl's typed D-Bus variants, without flattening arrays/structs."""
    if isinstance(value, dict):
        if set(value) == {"type", "data"}:
            return unbox(value["data"])
        return {key: unbox(item) for key, item in value.items()}
    if isinstance(value, list):
        return [unbox(item) for item in value]
    return value


def bus_call(service: str, path: str, interface: str, method: str,
             signature: str = "", *args: str, timeout: int = 20):
    command = [executable("busctl"), "--user", "--json=short", "--no-pager",
               f"--timeout={timeout}s", "call", service, path, interface, method]
    if signature:
        command.extend([signature, *map(str, args)])
    result = run(command, timeout=timeout + 2)
    if not result.stdout.strip():
        return None
    try:
        payload = json.loads(result.stdout)
        values = unbox(payload["data"])
        if not isinstance(values, list) or len(values) != 1:
            raise ValueError("Expected a single return value")
        return values[0]
    except (KeyError, ValueError, TypeError) as error:
        raise ServiceError("Unexpected response from " + interface + "." + method) from error


def notify(title: str, body: str) -> None:
    command = shutil.which("notify-send")
    if command:
        try:
            run([command, "--app-name=MacShell Plasma", title, body], check=False)
        except ServiceError:
            pass  # A notification failure must not undo a successful capture.


def user_directory(kind: str) -> Path:
    command = shutil.which("xdg-user-dir")
    if command:
        result = run([command, kind], check=False)
        value = result.stdout.strip()
        if result.returncode == 0 and value and Path(value).is_absolute():
            return Path(value)
    return Path.home() / {"DESKTOP": "Desktop", "PICTURES": "Pictures"}[kind]


def screenshot_directory(args) -> Path:
    if args.desktop:
        return user_directory("DESKTOP")
    if args.directory:
        return Path(args.directory).expanduser().resolve()
    return user_directory("PICTURES") / "Screenshots"


def save_screenshot(source: Path, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    name = datetime.now().strftime("Screenshot-%Y-%m-%d_%H-%M-%S-") + uuid.uuid4().hex[:8] + ".png"
    target = directory / name
    # Exclusive creation also prevents a preexisting symlink from being followed.
    with source.open("rb") as src, target.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    return target


def screenshot(args) -> dict:
    spectacle = executable("spectacle")
    clipboard = executable("wl-copy") if args.clipboard else None
    save = not args.no_save or not args.clipboard
    directory = screenshot_directory(args)
    mode = {"screen": "--fullscreen", "current": "--current",
            "window": "--activewindow", "region": "--region"}[args.mode]
    timer_sec = max(0, min(60, int(getattr(args, "timer", 0) or 0)))
    delay_ms = max(SCREENSHOT_DELAY_MS, timer_sec * 1000)
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    temp_parent = runtime if runtime and Path(runtime).is_dir() else None
    warnings = []
    with tempfile.TemporaryDirectory(prefix="macshell-shot-", dir=temp_parent) as temporary:
        picture = Path(temporary) / "capture.png"
        # New instance is essential: a forwarded request can exit before capture.
        # Spectacle defines --delay in milliseconds. Let shell menus fade before
        # capturing, including the frozen background used by region selection.
        argv = [spectacle, "--new-instance", "--background", "--nonotify",
                mode, "--delay", str(delay_ms)]
        if getattr(args, "pointer", False):
            argv.append("--pointer")
        argv.extend(["--output", str(picture)])
        result = run(argv, timeout=None, check=False)
        if result.returncode:
            raise ServiceError(result.stderr.strip() or "Spectacle could not capture the screen")
        if not picture.exists():
            return {"ok": True, "cancelled": True, "action": "screenshot"}
        with picture.open("rb") as stream:
            if stream.read(8) != PNG_SIGNATURE:
                raise ServiceError("Spectacle did not produce a valid PNG screenshot")
        copied = False
        if clipboard:
            try:
                with picture.open("rb") as stream:
                    run([clipboard, "--type", "image/png"], stdin=stream)
                copied = True
            except ServiceError as error:
                warnings.append(str(error))
                # Preserve the captured image even if a copy-only request fails.
                save = True
        target = save_screenshot(picture, directory) if save else None
        if not args.no_notify:
            title = "Screenshot saved" if target else "Screenshot copied"
            notify(title, str(target) if target else "Copied to the clipboard")
        return {"ok": True, "action": "screenshot", "cancelled": False,
                "path": str(target) if target else "", "clipboard": copied,
                "warnings": warnings}


def detached(argv: list[str]) -> None:
    try:
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as error:
        raise ServiceError(str(error)) from error


def stop_spectacle_recording() -> bool:
    """Finish an active Spectacle Wayland recording via its StatusNotifierItem without auto-activation."""
    try:
        import dbus  # type: ignore[import-not-found]
        bus = dbus.SessionBus()
        if not bus.name_has_owner("org.kde.StatusNotifierWatcher"):
            return False
        watcher = bus.get_object("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher")
        props = dbus.Interface(watcher, "org.freedesktop.DBus.Properties")
        items = props.Get("org.kde.StatusNotifierWatcher", "RegisteredStatusNotifierItems")
        for entry in list(items):
            raw = str(entry)
            if "/" in raw:
                service, obj_path = raw.split("/", 1)
                obj_path = "/" + obj_path
            else:
                service, obj_path = raw, "/StatusNotifierItem"
            if not service or not bus.name_has_owner(service):
                continue
            try:
                item_obj = bus.get_object(service, obj_path)
                item_props = dbus.Interface(item_obj, "org.freedesktop.DBus.Properties")
                item_id = str(item_props.Get("org.kde.StatusNotifierItem", "Id")).lower()
                if item_id in {"spectacle", "org.kde.spectacle"}:
                    sni = dbus.Interface(item_obj, "org.kde.StatusNotifierItem")
                    sni.Activate(0, 0)
                    return True
            except Exception:
                continue
    except Exception:
        return False
    return False


def recording(args) -> dict:
    # Spectacle owns recording state, stopping and the saved file. We do not
    # pretend a detached launcher PID is an active recorder, or kill recorders.
    if args.mode == "stop":
        if not stop_spectacle_recording():
            raise ServiceError("Spectacle is not recording")
        return {"ok": True, "action": "recording", "mode": "stop", "stopped": True}
    argv = [executable("spectacle"), "--gui", "--record", args.mode]
    if getattr(args, "pointer", False):
        argv.append("--pointer")
    detached(argv)
    return {"ok": True, "action": "recording", "opened": "spectacle", "mode": args.mode}


def airplane_state() -> dict:
    raw = json.loads(run([executable("rfkill"), "--json", "--output", "TYPE,SOFT,HARD"]).stdout)
    devices = raw.get("rfkilldevices", []) if isinstance(raw, dict) else None
    if not isinstance(devices, list) or not all(isinstance(d, dict) for d in devices):
        raise ServiceError("Invalid rfkill state")
    # Airplane means all radios reported by rfkill are blocked, not merely disconnected.
    enabled = bool(devices) and all(d.get("soft") == "blocked" or d.get("hard") == "blocked" for d in devices)
    return {"ok": True, "action": "airplane", "available": bool(devices), "enabled": enabled}


def airplane(args) -> dict:
    state = airplane_state()
    if args.mode == "state":
        return state
    if not state["available"]:
        raise ServiceError("No rfkill radios are available")
    run([executable("rfkill"), "block" if args.mode == "on" else "unblock", "all"])
    state = airplane_state()
    if state["enabled"] != (args.mode == "on"):
        raise ServiceError("Radio blocking did not reach the requested state; check hardware switches")
    return state


def radio(args) -> dict:
    """Native radio actions; report observed state, never optimistic UI state."""
    if args.kind == "wifi":
        command = executable("nmcli")
        run([command, "radio", "wifi", args.mode])
        enabled = run([command, "radio", "wifi"]).stdout.strip() == "enabled"
    elif args.kind == "bluetooth":
        command = executable("bluetoothctl")
        if args.mode == "on":
            run([executable("rfkill"), "unblock", "bluetooth"])
        run([command, "--timeout", "8", "power", args.mode], timeout=10)
        observed = run([command, "--timeout", "4", "show"], timeout=6).stdout
        match = re.search(r"Powered:\s*(yes|no)", observed)
        if not match:
            raise ServiceError("No Bluetooth adapter state is available")
        enabled = match.group(1) == "yes"
    else:
        raise ServiceError("Unsupported radio")
    if enabled != (args.mode == "on"):
        raise ServiceError("Radio did not reach the requested state; check hardware blocking or authorization")
    return {"ok": True, "action": "radio", "kind": args.kind, "enabled": enabled}


def plasma_script(script: str) -> str:
    return qdbus("org.kde.plasmashell", "/PlasmaShell",
                 "org.kde.PlasmaShell.evaluateScript", script)


def _wallpaper_lease_path() -> Path:
    state_root = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state")))
    return state_root / "macshell-plasma" / "wallpaper-lease.json"


def _write_private_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, indent=2) + "\n")
        tmp.replace(path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _wallpaper_entry_key(entry: dict) -> str:
    mon = str(entry.get("monitor") or "").strip()
    if mon:
        return mon
    return f"screen:{int(entry.get('screen', 0))}"


def wallpaper_script(monitors: list[str], image: str | None = None,
                     fill_mode: str | None = None) -> str:
    # JSON is also a JavaScript string literal. as_uri() escapes quotes, '#',
    # newlines and other filename characters before the value reaches Plasma.
    targets = json.dumps(monitors, ensure_ascii=True)
    if image is None:
        return """(function () {
        var names = %s;
        var result = [];
        var count = names.length || screenCount;
        for (var i = 0; i < count; ++i) {
            var name = names.length ? names[i] : "";
            var screen = names.length ? screenForConnector(name) : i;
            if (screen < 0) continue;
            var d = desktopForScreen(screen);
            if (!d) continue;
            d.currentConfigGroup = ["Wallpaper", d.wallpaperPlugin, "General"];
            var g = screenGeometry(screen);
            var fm = parseInt(d.readConfig("FillMode", "2"), 10);
            result.push({monitor: name, screen: screen, plugin: d.wallpaperPlugin,
                         url: String(d.readConfig("Image", "")),
                         fillMode: isNaN(fm) ? 2 : fm,
                         geometry: {x: g.x, y: g.y, width: g.width, height: g.height}});
        }
        print(JSON.stringify(result));
    })();""" % (targets,)
    fill_stmt = ""
    if fill_mode is not None:
        modes = {"stretch": 0, "fit": 1, "crop": 2, "pad": 6}
        fill_stmt = f'item.d.writeConfig("FillMode", {modes[fill_mode]}); '
    return """(function () {
        var names = %s;
        var targets = [];
        var count = names.length || screenCount;
        for (var i = 0; i < count; ++i) {
            var name = names.length ? names[i] : "";
            var screen = names.length ? screenForConnector(name) : i;
            if (screen < 0) {
                if (names.length) { print(JSON.stringify({error: "Missing monitor " + name})); return; }
                continue;
            }
            var d = desktopForScreen(screen);
            if (!d) {
                if (names.length) { print(JSON.stringify({error: "Missing desktop for " + name})); return; }
                continue;
            }
            targets.push({monitor: name, screen: screen, d: d});
        }
        var before = [];
        for (var j = 0; j < targets.length; ++j) {
            var t = targets[j];
            t.d.currentConfigGroup = ["Wallpaper", t.d.wallpaperPlugin, "General"];
            var gb = screenGeometry(t.screen);
            var fmb = parseInt(t.d.readConfig("FillMode", "2"), 10);
            before.push({monitor: t.monitor, screen: t.screen, plugin: t.d.wallpaperPlugin,
                         url: String(t.d.readConfig("Image", "")),
                         fillMode: isNaN(fmb) ? 2 : fmb,
                         geometry: {x: gb.x, y: gb.y, width: gb.width, height: gb.height}});
        }
        var entries = [];
        for (var k = 0; k < targets.length; ++k) {
            var item = targets[k];
            item.d.wallpaperPlugin = "org.kde.image";
            item.d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
            item.d.writeConfig("Image", %s);
            %s
            var g = screenGeometry(item.screen);
            var fma = parseInt(item.d.readConfig("FillMode", "2"), 10);
            entries.push({monitor: item.monitor, screen: item.screen, plugin: item.d.wallpaperPlugin,
                          url: String(item.d.readConfig("Image", "")),
                          fillMode: isNaN(fma) ? 2 : fma,
                          geometry: {x: g.x, y: g.y, width: g.width, height: g.height}});
        }
        print(JSON.stringify({before: before, entries: entries}));
    })();""" % (targets, json.dumps(image), fill_stmt)


def wallpaper_restore_script(restores: list[dict]) -> str:
    payload = json.dumps(restores, ensure_ascii=True)
    return """(function () {
        var plan = %s;
        var targets = [];
        for (var i = 0; i < plan.length; ++i) {
            var item = plan[i];
            var screen = item.monitor ? screenForConnector(item.monitor) : item.screen;
            if (screen < 0) continue;
            var d = desktopForScreen(screen);
            if (!d) continue;
            targets.push({item: item, d: d});
        }
        var restored = [];
        for (var j = 0; j < targets.length; ++j) {
            var t = targets[j];
            var plugin = String(t.item.plugin || "org.kde.image");
            t.d.wallpaperPlugin = plugin;
            if (plugin === "org.kde.image") {
                t.d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
                t.d.writeConfig("Image", String(t.item.url || ""));
                if (t.item.fillMode !== undefined && t.item.fillMode !== null) {
                    t.d.writeConfig("FillMode", parseInt(t.item.fillMode, 10));
                }
            }
            restored.push(t.item.key);
        }
        print(JSON.stringify({restored: restored}));
    })();""" % (payload,)


def _is_kde_desktop() -> bool:
    desktops = [part.strip().upper() for part in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if part.strip()]
    return "KDE" in desktops


def _restore_wallpaper_lease() -> dict:
    if not _is_kde_desktop():
        return {"ok": True, "action": "wallpaper", "restored": False}
    lease_path = _wallpaper_lease_path()
    if not lease_path.is_file():
        return {"ok": True, "action": "wallpaper", "restored": False, "restoredMonitors": []}
    try:
        lease = json.loads(lease_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lease_path.unlink(missing_ok=True)
        return {"ok": True, "action": "wallpaper", "restored": False, "restoredMonitors": []}
    original = lease.get("original") if isinstance(lease, dict) else None
    applied = lease.get("applied") if isinstance(lease, dict) else None
    if not isinstance(original, dict) or not isinstance(applied, dict):
        lease_path.unlink(missing_ok=True)
        return {"ok": True, "action": "wallpaper", "restored": False, "restoredMonitors": []}

    named_monitors = [k for k in original.keys() if not k.startswith("screen:")]
    has_indexed = any(k.startswith("screen:") for k in original.keys())
    live_by_key: dict[str, dict] = {}
    query_batches: list[list[str]] = []
    if has_indexed or not named_monitors:
        query_batches.append([])
    if named_monitors:
        query_batches.append(named_monitors)
    for batch in query_batches:
        live_raw = plasma_script(wallpaper_script(batch))
        try:
            batch_entries = json.loads(live_raw)
            if not isinstance(batch_entries, list):
                raise ValueError()
        except (ValueError, TypeError) as error:
            raise ServiceError("Plasma did not return live wallpaper state for restore") from error
        for entry in batch_entries:
            live_by_key[_wallpaper_entry_key(entry)] = entry
    live_entries = list(live_by_key.values())

    plan = []
    for entry in live_entries:
        key = _wallpaper_entry_key(entry)
        if key not in original or key not in applied:
            continue
        cur_plugin = str(entry.get("plugin") or "")
        cur_url = str(entry.get("url") or "")
        app = applied[key]
        # Compare-and-swap: only restore monitors still owned by MacShell.
        if cur_plugin == str(app.get("plugin") or "") and cur_url == str(app.get("url") or ""):
            orig = original[key]
            plan.append({
                "key": key,
                "monitor": str(orig.get("monitor") or ""),
                "screen": int(orig.get("screen", 0)),
                "plugin": str(orig.get("plugin") or "org.kde.image"),
                "url": str(orig.get("url") or ""),
                "fillMode": orig.get("fillMode"),
            })
    restored_keys: list[str] = []
    if plan:
        resp_raw = plasma_script(wallpaper_restore_script(plan))
        try:
            parsed = json.loads(resp_raw)
            restored_keys = list(parsed.get("restored", [])) if isinstance(parsed, dict) else []
        except (ValueError, TypeError):
            restored_keys = [item["key"] for item in plan]
    lease_path.unlink(missing_ok=True)
    return {"ok": True, "action": "wallpaper", "restored": bool(restored_keys), "restoredMonitors": restored_keys}


def _update_wallpaper_lease(before_entries: list[dict], after_entries: list[dict]) -> None:
    lease_path = _wallpaper_lease_path()
    existing = {}
    if lease_path.is_file():
        try:
            loaded = json.loads(lease_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = loaded
        except (OSError, ValueError):
            existing = {}
    orig_map = dict(existing.get("original", {})) if isinstance(existing.get("original"), dict) else {}
    prev_applied = dict(existing.get("applied", {})) if isinstance(existing.get("applied"), dict) else {}
    next_applied = dict(prev_applied)

    for entry in before_entries:
        key = _wallpaper_entry_key(entry)
        prev = prev_applied.get(key)
        # Preserve original pre-MacShell baseline unless the user externally changed it.
        if key not in orig_map or (
            isinstance(prev, dict)
            and (str(entry.get("plugin") or "") != str(prev.get("plugin") or "")
                 or str(entry.get("url") or "") != str(prev.get("url") or ""))
        ):
            orig_map[key] = {
                "monitor": str(entry.get("monitor") or ""),
                "screen": int(entry.get("screen", 0)),
                "plugin": str(entry.get("plugin") or "org.kde.image"),
                "url": str(entry.get("url") or ""),
                "fillMode": entry.get("fillMode"),
            }
    for entry in after_entries:
        key = _wallpaper_entry_key(entry)
        next_applied[key] = {
            "monitor": str(entry.get("monitor") or ""),
            "screen": int(entry.get("screen", 0)),
            "plugin": str(entry.get("plugin") or "org.kde.image"),
            "url": str(entry.get("url") or ""),
            "fillMode": entry.get("fillMode"),
        }
    _write_private_json(lease_path, {"version": 1, "original": orig_map, "applied": next_applied})


def wallpaper(args) -> dict:
    if getattr(args, "restore", False):
        if args.query or args.path:
            raise ServiceError("wallpaper --restore cannot be combined with --query or an image path")
        return _restore_wallpaper_lease()
    if args.query and args.path:
        raise ServiceError("wallpaper --query does not accept an image path")
    if not args.query and not args.path:
        raise ServiceError("Provide an image path or use wallpaper --query")
    image = None
    if not args.query:
        _require_kde_session("modify Plasma wallpaper")
        path = Path(args.path).expanduser().resolve(strict=True)
        if not path.is_file():
            raise ServiceError("Wallpaper must be an image file")
        if path.suffix.lower() in {".mp4", ".webm", ".mkv", ".mov", ".m4v", ".avi"}:
            raise ServiceError("Use Plasma wallpaper settings to choose an animated wallpaper plugin")
        image = path.as_uri()
    output = plasma_script(wallpaper_script(args.monitor, image, args.fill_mode))
    try:
        raw_parsed = json.loads(output)
        if isinstance(raw_parsed, dict):
            if raw_parsed.get("error"):
                raise ServiceError(str(raw_parsed["error"]))
            entries = raw_parsed.get("entries")
            before_entries = raw_parsed.get("before", [])
        else:
            entries = raw_parsed
            before_entries = []
        if not isinstance(entries, list):
            raise ValueError()
    except ServiceError:
        raise
    except (ValueError, TypeError) as error:
        raise ServiceError("Plasma did not return a wallpaper list") from error
    if not args.query and entries and isinstance(before_entries, list):
        _update_wallpaper_lease(before_entries, entries)
    mapping = {}
    for entry in entries:
        parsed = urlparse(entry.get("url", ""))
        path = unquote(parsed.path) if parsed.scheme == "file" and parsed.netloc in {"", "localhost"} else ""
        entry["path"] = wallpaper_image(path, entry.get("geometry", {}))
        path = entry["path"]
        if entry.get("monitor") and path:
            mapping[entry["monitor"]] = path
    if not entries and not args.query:
        raise ServiceError("No matching Plasma desktop was found")
    return {"ok": True, "action": "wallpaper", "wallpapers": entries,
            "map": mapping, "path": next((e["path"] for e in entries if e["path"]), "")}


def wallpaper_image(value: str, geometry: dict) -> str:
    """Resolve a standard KDE wallpaper package to a static backdrop image."""
    if not value:
        return ""
    package = Path(value)
    if not package.is_dir():
        return value
    candidates = []
    for folder in (package / "contents" / "images", package / "contents" / "images_dark"):
        if folder.is_dir():
            candidates.extend(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".avif"})
        if candidates:
            break
    if not candidates:
        return ""
    ratio = float(geometry.get("width", 1920)) / max(1, float(geometry.get("height", 1080)))
    def score(path):
        dimensions = re.fullmatch(r"(\d+)x(\d+)", path.stem)
        if not dimensions:
            return (10.0, 0, str(path))
        width, height = map(int, dimensions.groups())
        return (abs(width / max(1, height) - ratio), -(width * height), str(path))
    return str(min(candidates, key=score))


def _read_night_temperature() -> int | None:
    reader = shutil.which("kreadconfig6")
    if not reader:
        return None
    try:
        raw = run([reader, "--file", "kwinrc", "--group", "NightColor", "--key", "NightTemperature"]).stdout.strip()
        if raw:
            val = int(raw)
            if 1000 <= val <= 6500:
                return val
    except (ServiceError, ValueError):
        pass
    return None


def night_state() -> dict:
    values = bus_call("org.kde.KWin", NIGHT_PATH, "org.freedesktop.DBus.Properties",
                      "GetAll", "s", NIGHT_INTERFACE)
    if not isinstance(values, dict):
        raise ServiceError("KWin returned invalid Night Light properties")
    result = {"ok": True, "action": "nightlight"}
    for key in ("available", "enabled", "running", "inhibited", "daylight"):
        result[key] = bool(values.get(key, False))
    for key in ("currentTemperature", "targetTemperature", "mode"):
        result[key] = int(values.get(key, 0))
    configured = _read_night_temperature()
    if configured is not None:
        result["nightTemperature"] = configured
    elif result["running"] and not result["daylight"] and not result["inhibited"] and 1000 <= result["targetTemperature"] <= 6500:
        result["nightTemperature"] = result["targetTemperature"]
    return result


def _require_kde_session(operation: str) -> None:
    desktops = [part.strip().upper() for part in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if part.strip()]
    if "KDE" not in desktops:
        raise ServiceError(f"Refusing to {operation} outside a KDE Plasma session")


def nightlight(args) -> dict:
    state = night_state()
    if args.mode == "state":
        return state
    if not state["available"]:
        raise ServiceError("KWin Night Light is unavailable on this display")
    if args.mode == "preview":
        if args.temperature is None:
            raise ServiceError("Night Light preview requires --temperature")
        qdbus("org.kde.KWin", NIGHT_PATH, NIGHT_INTERFACE + ".preview", args.temperature)
        return {**state, "preview": True, "previewSeconds": 15, "temperature": args.temperature}
    _require_kde_session("modify kwinrc Night Light settings")
    command = executable("kwriteconfig6")
    if args.mode == "temperature":
        if args.temperature is None:
            raise ServiceError("Night Light temperature requires --temperature")
        run([command, "--file", "kwinrc", "--group", "NightColor", "--key",
             "NightTemperature", str(args.temperature)])
        qdbus("org.kde.KWin", "/KWin", "org.kde.KWin.reconfigure")
        observed = night_state()
        active_night = bool(
            observed.get("enabled")
            and observed.get("running")
            and not observed.get("daylight")
            and not observed.get("inhibited")
        )
        if active_night:
            for _ in range(10):
                if observed.get("targetTemperature") == args.temperature:
                    break
                time.sleep(0.1)
                observed = night_state()
                active_night = bool(
                    observed.get("enabled")
                    and observed.get("running")
                    and not observed.get("daylight")
                    and not observed.get("inhibited")
                )
                if not active_night:
                    break
        return {**observed, "requestedTemperature": args.temperature,
                "pending": active_night and observed.get("targetTemperature") != args.temperature}
    enabled = not state["enabled"] if args.mode == "toggle" else args.mode == "on"
    # Mode and the user's schedule/location stay untouched across all Plasma 6
    # versions. enabled and running intentionally remain different properties.
    if args.temperature is not None:
        run([command, "--file", "kwinrc", "--group", "NightColor", "--key",
             "NightTemperature", str(args.temperature)])
    run([command, "--file", "kwinrc", "--group", "NightColor", "--key",
         "Active", "--type", "bool", "true" if enabled else "false"])
    qdbus("org.kde.KWin", "/KWin", "org.kde.KWin.reconfigure")
    # reconfigure is a NoReply D-Bus method. It acknowledges neither the new
    # state nor the color transition. Wait briefly for the enabled property;
    # never replace an observed value with the requested one.
    observed = night_state()
    for _ in range(10):
        if observed["enabled"] == enabled:
            break
        time.sleep(0.1)
        observed = night_state()
    return {**observed, "requestedEnabled": enabled,
            "pending": observed["enabled"] != enabled}


def keyboard_state() -> dict:
    layouts = bus_call("org.kde.keyboard", KEYBOARD_PATH, KEYBOARD_INTERFACE, "getLayoutsList")
    current = bus_call("org.kde.keyboard", KEYBOARD_PATH, KEYBOARD_INTERFACE, "getLayout")
    if not isinstance(layouts, list) or not isinstance(current, int):
        raise ServiceError("KWin returned invalid keyboard layouts")
    result = []
    for index, values in enumerate(layouts):
        if not isinstance(values, list) or len(values) != 3 or not all(isinstance(v, str) for v in values):
            raise ServiceError("KWin returned an invalid keyboard layout")
        result.append(dict(index=index, shortName=values[0], displayName=values[1],
                           longName=values[2], active=index == current))
    selected = result[current] if 0 <= current < len(result) else {}
    label = selected.get("displayName") or selected.get("shortName") or ""
    return {"ok": True, "action": "keyboard", "current": current, "label": label,
            "layouts": result}


def keyboard(args) -> dict:
    if args.mode == "set":
        if args.index is None:
            raise ServiceError("keyboard set requires a layout index")
        state = keyboard_state()
        if args.index < 0 or args.index >= len(state["layouts"]):
            raise ServiceError("Keyboard layout index is out of range")
        accepted = bus_call("org.kde.keyboard", KEYBOARD_PATH, KEYBOARD_INTERFACE,
                            "setLayout", "u", args.index)
        if accepted is not True:
            raise ServiceError("KWin did not accept this keyboard layout")
    elif args.mode != "state":
        method = "switchToNextLayout" if args.mode == "next" else "switchToPreviousLayout"
        bus_call("org.kde.keyboard", KEYBOARD_PATH, KEYBOARD_INTERFACE, method)
    return keyboard_state()


def colorpick(args) -> dict:
    copy = executable("wl-copy")
    try:
        color = bus_call("org.kde.KWin", "/ColorPicker", "org.kde.kwin.ColorPicker",
                         "pick", timeout=300)
    except ServiceError as error:
        if "cancel" in str(error).lower():
            return {"ok": True, "action": "colorpick", "cancelled": True}
        raise
    if not isinstance(color, list) or len(color) != 1 or not isinstance(color[0], int):
        raise ServiceError("KWin did not return a valid color")
    value = f"#{color[0] & 0xFFFFFF:06X}"
    run([copy, "--type", "text/plain;charset=utf-8"], input_text=value)
    notify("Color copied", value)
    return {"ok": True, "action": "colorpick", "color": value, "clipboard": True}


def _dbus_powerprofile(mode: str) -> tuple[str, list[str]]:
    errors: list[str] = []
    busctl = executable("busctl")
    service = "org.freedesktop.UPower.PowerProfiles"
    path = "/org/freedesktop/UPower/PowerProfiles"
    if mode != "state":
        try:
            run([busctl, "--system", "--timeout=5s", "set-property", service, path, service, "ActiveProfile", "s", mode], timeout=6)
        except ServiceError as error:
            errors.append(str(error))
    result = run([busctl, "--system", "--json=short", "--no-pager", "--timeout=5s", "get-property", service, path, service, "ActiveProfile"], timeout=6)
    payload = json.loads(result.stdout)
    current = str(unbox(payload)).strip()
    return current, errors


def powerprofile(args) -> dict:
    """Report only the native reread, including after a rejected/no-op set."""
    response = {"ok": False, "action": "powerprofile", "profile": "", "available": False}
    errors = []
    tool = shutil.which("powerprofilesctl")
    if tool:
        if args.mode != "state":
            try:
                run([tool, "set", args.mode], timeout=5)
            except ServiceError as error:
                errors.append(str(error))
        try:
            current = run([tool, "get"], timeout=5).stdout.strip()
            if current not in ("power-saver", "balanced", "performance"):
                raise ServiceError("Power service returned an unknown profile")
            response.update(profile=current, available=True)
            if args.mode != "state" and current != args.mode and not errors:
                errors.append("Power service did not activate the requested profile")
        except ServiceError as error:
            errors.append(str(error))
    else:
        try:
            current, dbus_errors = _dbus_powerprofile(args.mode)
            errors.extend(dbus_errors)
            if current not in ("power-saver", "balanced", "performance"):
                raise ServiceError("Power service returned an unknown profile")
            response.update(profile=current, available=True)
            if args.mode != "state" and current != args.mode and not errors:
                errors.append("Power service did not activate the requested profile")
        except (ServiceError, ValueError, KeyError) as error:
            return dict(response, error=str(error))
    response["ok"] = not errors
    if errors:
        response["error"] = "; ".join(errors)
    return response


def lock_password_required() -> bool:
    value = run([executable("kreadconfig6"), "--file", "kscreenlockerrc",
                 "--group", "Daemon", "--key", "RequirePassword", "--default", "true"]).stdout.strip().lower()
    if value not in {"true", "false"}:
        raise ServiceError("Cannot verify KDE screen-lock authentication policy")
    return value == "true"


def lock() -> dict:
    # GetActive alone is insufficient: KDE's --nolock screensaver also reports
    # active while RequirePassword=false. Never call that an authenticated lock.
    if not lock_password_required():
        raise ServiceError("Screen lock failed: KDE password protection is disabled. Enable Require Password in KDE Screen Locking; suspend was not requested.")
    qdbus("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.kde.screensaver.configure")
    qdbus("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver.Lock")
    consecutive = 0
    for _ in range(50):
        active = qdbus("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver.GetActive").strip().lower()
        if active not in {"true", "false"}:
            raise ServiceError("KDE returned an invalid screen-lock state")
        consecutive = consecutive + 1 if active == "true" else 0
        if consecutive >= 2:
            if not lock_password_required():
                raise ServiceError("KDE password protection changed during locking")
            return {"ok": True, "action": "lock", "requested": True, "active": True, "passwordRequired": True}
        time.sleep(0.1)
    raise ServiceError("Screen lock failed: KDE did not confirm an active lock. The session is not confirmed locked; suspend was not requested.")


def _klipper_interface():
    try:
        import dbus
        bus = dbus.SessionBus()
        obj = bus.get_object(KLIPPER_SERVICE, KLIPPER_PATH)
        return dbus.Interface(obj, KLIPPER_INTERFACE)
    except Exception as error:
        raise ServiceError(f"Klipper clipboard service is unavailable: {error}") from error


def _clipboard_seen_path() -> Path:
    home = Path(os.environ.get("HOME") or str(Path.home())).expanduser()
    state_root = Path(os.environ.get("XDG_STATE_HOME") or (home / ".local/state"))
    return state_root / "macshell-plasma" / "clipboard-seen.json"


def _load_clipboard_seen(path: Path) -> dict[str, float]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): float(v) for k, v in data.items() if isinstance(v, (int, float)) and v > 0}
    except (OSError, ValueError):
        pass
    return {}


def _save_clipboard_seen(path: Path, mapping: dict[str, float]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Keep the 500 most recent hashes so state stays bounded.
        bounded = dict(sorted(mapping.items(), key=lambda kv: kv[1], reverse=True)[:500])
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".clip-seen-")
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(bounded, handle, separators=(",", ":"))
            tmp.replace(path)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
    except OSError:
        pass


def _klipper_sqlite_timestamps() -> dict[str, float]:
    home = Path(os.environ.get("HOME") or str(Path.home())).expanduser()
    data_root = Path(os.environ.get("XDG_DATA_HOME") or (home / ".local/share"))
    db_path = data_root / "klipper" / "history3.sqlite"
    if not db_path.is_file():
        return {}
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=0.05)
        try:
            rows = conn.execute(
                "SELECT text, MAX(COALESCE(last_used_time, added_time)) FROM main "
                "WHERE text IS NOT NULL GROUP BY text"
            ).fetchall()
            return {str(text): float(ts) for text, ts in rows if text is not None and ts is not None and float(ts) > 0}
        finally:
            conn.close()
    except (sqlite3.Error, OSError, ValueError):
        return {}


def _klipper_read_all(iface, limit: int | None = None) -> tuple[list[tuple[int, str]], bool]:
    """Read text entries from Klipper D-Bus.

    Returns (entries, has_non_text) where entries is [(klipper_index, text), ...].
    Never substitutes truncated/localized menu labels for empty (image/rich-MIME)
    entries from getClipboardHistoryItem().
    """
    try:
        menu = list(iface.getClipboardHistoryMenu())
    except Exception as error:
        raise ServiceError(f"Could not read Klipper history: {error}") from error
    total = len(menu)
    count = total if limit is None else min(total, max(1, min(int(limit), 150)))
    entries: list[tuple[int, str]] = []
    has_non_text = False
    for idx in range(count):
        try:
            text = str(iface.getClipboardHistoryItem(idx))
        except Exception:
            text = ""
        if text:
            entries.append((idx, text))
        elif menu[idx]:
            has_non_text = True
    return entries, has_non_text


def _klipper_rewrite(iface, remaining: list[str]) -> None:
    try:
        iface.clearClipboardHistory()
        if remaining:
            for entry in reversed(remaining):
                iface.setClipboardContents(entry)
        else:
            iface.clearClipboardContents()
    except Exception as error:
        raise ServiceError(f"Could not update Klipper history: {error}") from error


def _clip_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="surrogateescape")).hexdigest()


def _resolve_klipper_target(entries: list[tuple[int, str]], index: int, item_hash: str) -> int:
    if item_hash:
        for pos, (k_idx, text) in enumerate(entries):
            if k_idx == index and _clip_hash(text) == item_hash:
                return pos
        for pos, (_, text) in enumerate(entries):
            if _clip_hash(text) == item_hash:
                return pos
        raise ServiceError("Clipboard entry is no longer available")
    for pos, (k_idx, _) in enumerate(entries):
        if k_idx == index:
            return pos
    if 0 <= index < len(entries):
        return index
    raise ServiceError("Clipboard entry index is out of range")


def clipboard(args) -> dict:
    mode = getattr(args, "mode", None) or "popup"
    if mode == "popup":
        # qdbus resolves the exported method by name, which also handles Klipper's
        # generated interface name across Plasma 6 versions.
        qdbus(KLIPPER_SERVICE, KLIPPER_PATH, "showKlipperPopupMenu")
        return {"ok": True, "action": "clipboard", "opened": "klipper"}

    iface = _klipper_interface()
    seen_path = _clipboard_seen_path()

    if mode == "list":
        retention = getattr(args, "retention", "default") or "default"
        if retention not in CLIPBOARD_RETENTION_SECONDS:
            raise ServiceError(f"Unsupported clipboard retention: {retention}")
        limit = max(1, min(int(getattr(args, "limit", 50) or 50), 150))
        prune = bool(getattr(args, "prune", False))
        # When pruning, inspect all Klipper items so entries past --limit are never dropped.
        raw_entries, has_non_text = _klipper_read_all(iface, limit=None if prune else limit)
        now = time.time()
        sqlite_ts = _klipper_sqlite_timestamps()
        seen = _load_clipboard_seen(seen_path)
        seen_changed = False
        max_age = CLIPBOARD_RETENTION_SECONDS[retention]
        kept: list[dict] = []
        expired_count = 0

        for k_idx, text in raw_entries:
            digest = _clip_hash(text)
            prev_seen = seen.get(digest)
            db_ts = sqlite_ts.get(text)
            if prev_seen is not None and db_ts is not None:
                # Never let a rewrite-generated SQLite timestamp reset an older observed age.
                ts = min(prev_seen, db_ts)
            elif db_ts is not None:
                ts = db_ts
            elif prev_seen is not None:
                ts = prev_seen
            else:
                ts = now
            if prev_seen is None or ts < prev_seen:
                seen[digest] = ts
                seen_changed = True
            if max_age is not None and (now - ts) > max_age:
                expired_count += 1
                continue
            kept.append({
                "index": k_idx,
                "hash": digest,
                "text": text,
                "timestamp": int(ts),
            })

        pruned = 0
        # Only rewrite Klipper history destructively when no image/rich-MIME items would be lost.
        if prune and max_age is not None and expired_count > 0 and not has_non_text:
            _klipper_rewrite(iface, [it["text"] for it in kept])
            for new_idx, it in enumerate(kept):
                it["index"] = new_idx
            pruned = expired_count

        if seen_changed:
            _save_clipboard_seen(seen_path, seen)

        return {
            "ok": True,
            "action": "clipboard",
            "mode": "list",
            "retention": retention,
            "pruned": pruned,
            "items": kept[:limit],
        }

    if mode == "copy":
        entries, _ = _klipper_read_all(iface, limit=None)
        pos = _resolve_klipper_target(entries, int(getattr(args, "index", -1)), str(getattr(args, "item_hash", "") or ""))
        k_idx, text = entries[pos]
        try:
            iface.setClipboardContents(text)
        except Exception as error:
            raise ServiceError(f"Could not copy clipboard entry via Klipper: {error}") from error
        return {"ok": True, "action": "clipboard", "mode": "copy", "copied": True, "index": k_idx, "hash": _clip_hash(text)}

    if mode == "delete":
        entries, has_non_text = _klipper_read_all(iface, limit=None)
        if has_non_text:
            raise ServiceError("Cannot delete a single entry via Klipper D-Bus while non-text image entries are present; use Clear All or Klipper directly")
        pos = _resolve_klipper_target(entries, int(getattr(args, "index", -1)), str(getattr(args, "item_hash", "") or ""))
        remaining = [text for i, (_, text) in enumerate(entries) if i != pos]
        _klipper_rewrite(iface, remaining)
        return {"ok": True, "action": "clipboard", "mode": "delete", "deleted": True, "remaining": len(remaining)}

    if mode == "clear":
        try:
            iface.clearClipboardHistory()
            iface.clearClipboardContents()
        except Exception as error:
            raise ServiceError(f"Could not clear Klipper history: {error}") from error
        try:
            seen_path.unlink(missing_ok=True)
        except OSError:
            pass
        return {"ok": True, "action": "clipboard", "mode": "clear", "cleared": True}

    raise ServiceError(f"Unsupported clipboard mode: {mode}")


def notifications(args) -> dict:
    script = "var ids=[]; panels().forEach(p=>p.widgets().forEach(w=>{if(w.type==='org.kde.plasma.notifications') ids.push(w.id);})); print(JSON.stringify(ids));"
    ids = json.loads(qdbus("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", script))
    if ids:
        qdbus("org.kde.kglobalaccel", "/component/plasmashell", "org.kde.kglobalaccel.Component.invokeShortcut", "activate widget " + str(int(ids[0])))
        return {"ok": True, "action": "notifications", "opened": "native-history"}
    return settings(args)  # explicit fallback when the support layout is absent


def session(args) -> dict:
    if args.mode == "suspend":
        lock()
        for attempt in range(50):
            if qdbus("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver.GetActive").strip().lower() == "true":
                break
            time.sleep(0.1)
        else:
            raise ServiceError("KDE did not confirm the session lock; suspend was not requested")
        run([executable("systemctl"), "suspend"])
    else:
        method = {"logout": "promptLogout", "reboot": "promptReboot",
                  "shutdown": "promptShutDown"}[args.mode]
        qdbus("org.kde.LogoutPrompt", "/LogoutPrompt", "org.kde.LogoutPrompt." + method)
    return {"ok": True, "action": "session", "requested": args.mode}


def csd_sync(args) -> dict:
    integrations_dir = str(Path(__file__).resolve().parent)
    if integrations_dir not in sys.path:
        sys.path.insert(0, integrations_dir)
    import csd
    result = csd.sync_session(auto_enable=bool(getattr(args, "auto_enable", False)))
    return {"ok": bool(result.get("ok", True)), "action": "csd-sync", **result}


def settings(args) -> dict:
    section = getattr(args, "section", "notifications")
    if section == "wallpaper":
        plasma_script("var d = desktopForScreen(0); if (d) d.showConfigurationInterface();")
    else:
        modules = {"system": "", "display": "kcm_kscreen", "nightlight": "kcm_nightlight",
                   "keyboard": "kcm_keyboard", "bluetooth": "kcm_bluetooth",
                   "network": "kcm_networkmanagement", "notifications": "kcm_notifications",
                   "lock": "kcm_screenlocker", "shortcuts": "kcm_keys", "sound": "kcm_pulseaudio",
                   "mouse": "kcm_mouse", "touchpad": "kcm_touchpad", "users": "kcm_users",
                   "battery": "kcm_powerdevilprofilesconfig"}
        module = modules[section]
        if not module:
            detached([executable("systemsettings", "systemsettings6")])
        else:
            command = executable("kcmshell6", "systemsettings", "systemsettings6")
            # Plasma 6.0 used the Night Color module name. Select the installed
            # module where kcmshell can enumerate it, without guessing a version.
            if section == "nightlight" and Path(command).name == "kcmshell6":
                try:
                    listed = run([command, "--list"], check=False).stdout
                    names = {line.split()[0] for line in listed.splitlines() if line.split()}
                    if "kcm_nightlight" not in names and "kcm_nightcolor" in names:
                        module = "kcm_nightcolor"
                except ServiceError:
                    pass
            detached([command, module])
    return {"ok": True, "action": "settings", "opened": section}


def temperature(value: str) -> int:
    number = int(value)
    if not 1000 <= number <= 6500:
        raise argparse.ArgumentTypeError("Temperature must be between 1000 and 6500 K")
    return number


def _lsblk_truthy(value) -> bool:
    return value in (True, 1, "1", "true", "True")


def _node_mountpoints(node: dict) -> list[str]:
    mps: list[str] = []
    if isinstance(node.get("mountpoints"), list):
        mps.extend(str(m) for m in node["mountpoints"] if m)
    elif node.get("mountpoint"):
        mps.append(str(node["mountpoint"]))
    return mps


def _is_user_media_mount(mountpoint: str) -> bool:
    return mountpoint.startswith("/run/media/") or mountpoint.startswith("/media/")


def eject_removable(args) -> dict:
    """Unmount mounted removable user-media volumes safely via udisksctl."""
    lsblk_bin = executable("lsblk")
    udisks_bin = executable("udisksctl")
    raw = run([lsblk_bin, "-J", "-o", "NAME,PATH,RM,HOTPLUG,MOUNTPOINT,MOUNTPOINTS,TYPE,LABEL"]).stdout
    try:
        parsed = json.loads(raw)
    except ValueError as error:
        raise ServiceError(f"Could not parse block device list: {error}") from error

    mounted_parts: list[str] = []
    parent_disks: list[str] = []

    def inspect_subtree(node: dict) -> tuple[bool, list[str]]:
        """Return (disk_safe_to_eject, ejectable_partition_paths) for one top-level disk."""
        safe = True
        parts: list[str] = []
        stack = [(node, _lsblk_truthy(node.get("rm")) or _lsblk_truthy(node.get("hotplug")))]
        while stack:
            cur, cur_rm = stack.pop()
            if not isinstance(cur, dict):
                continue
            dev_type = str(cur.get("type") or "").lower()
            if dev_type in {"crypt", "lvm", "raid", "md", "linear"}:
                safe = False
            is_rm = cur_rm or _lsblk_truthy(cur.get("rm")) or _lsblk_truthy(cur.get("hotplug"))
            mps = _node_mountpoints(cur)
            if any(not _is_user_media_mount(mp) for mp in mps):
                safe = False
            elif is_rm and mps and cur.get("path"):
                parts.append(str(cur["path"]))
            for child in cur.get("children") or []:
                if isinstance(child, dict):
                    stack.append((child, is_rm))
        return safe, parts

    for top in parsed.get("blockdevices") or []:
        if not isinstance(top, dict):
            continue
        safe, parts = inspect_subtree(top)
        if not safe or not parts:
            continue
        for dev_path in parts:
            if dev_path not in mounted_parts:
                mounted_parts.append(dev_path)
        top_path = str(top.get("path") or "")
        if top_path and str(top.get("type") or "").lower() == "disk" and top_path not in parent_disks:
            parent_disks.append(top_path)

    if not mounted_parts:
        raise ServiceError("No removable drives are currently mounted")

    ejected: list[str] = []
    for dev_path in mounted_parts:
        run([udisks_bin, "unmount", "-b", dev_path], timeout=15)
        ejected.append(dev_path)
    for disk_path in parent_disks:
        run([udisks_bin, "power-off", "-b", disk_path], timeout=10, check=False)
    return {"ok": True, "action": "eject", "ejected": ejected}


def empty_trash(args) -> dict:
    """Empty the user's Trash via KDE's ktrash6/ktrash5 or XDG Trash directory."""
    try:
        ktrash = executable("ktrash6", "ktrash5")
    except ServiceError:
        ktrash = ""
    if ktrash:
        run([ktrash, "--empty"])
        return {"ok": True, "action": "empty-trash", "backend": Path(ktrash).name}
    home = Path(os.environ.get("HOME") or str(Path.home())).expanduser()
    data_root = Path(os.environ.get("XDG_DATA_HOME") or (home / ".local/share"))
    trash_root = data_root / "Trash"
    if trash_root.is_symlink():
        raise ServiceError("Refusing to empty Trash through a symbolic link")
    try:
        for sub_name in ("files", "info"):
            sub_dir = trash_root / sub_name
            if sub_dir.is_symlink():
                raise ServiceError(f"Refusing to empty Trash/{sub_name} through a symbolic link")
            if sub_dir.is_dir():
                for child in list(sub_dir.iterdir()):
                    if child.is_dir() and not child.is_symlink():
                        shutil.rmtree(child)
                    else:
                        child.unlink(missing_ok=True)
        dir_sizes = trash_root / "directorysizes"
        if not dir_sizes.is_symlink():
            dir_sizes.unlink(missing_ok=True)
    except OSError as error:
        raise ServiceError(f"Could not empty Trash: {error}") from error
    return {"ok": True, "action": "empty-trash", "backend": "xdg"}


def osd_policy(args) -> dict:
    integ_dir = str(Path(__file__).resolve().parent)
    if integ_dir not in sys.path:
        sys.path.insert(0, integ_dir)
    import osd_policy as osd_mod
    return osd_mod.apply(args.mode)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    sub = result.add_subparsers(dest="action", required=True)
    location_open = sub.add_parser("open-location", help="Open/reveal through the configured file manager and verify native window activation")
    location_open.add_argument("path")
    location_open.add_argument("--select", action="store_true")
    location_open.add_argument("--application", help="Explicit desktop entry for an intentional per-request choice; does not change the default")
    location_open.set_defaults(handler=open_location)
    path_open = sub.add_parser("open-path", help="Open a native search file or activate its folder")
    path_open.add_argument("path")
    path_open.set_defaults(handler=open_path, select=False, application=None)
    folder_find = sub.add_parser("search-folders", help="Search local user folders without requiring Baloo")
    folder_find.add_argument("query")
    folder_find.add_argument("--limit", type=int, default=8)
    folder_find.set_defaults(handler=search_folders)
    local_find = sub.add_parser("search-local", help="Search local user folders and files without requiring Baloo")
    local_find.add_argument("query")
    local_find.add_argument("--kind", choices=("all", "folders", "files"), default="all")
    local_find.add_argument("--limit", type=int, default=10)
    local_find.set_defaults(handler=search_local)
    shot = sub.add_parser("screenshot", help="Capture using the native Spectacle picker")
    shot.add_argument("mode", choices=("region", "screen", "window", "current"), default="region", nargs="?")
    location = shot.add_mutually_exclusive_group()
    location.add_argument("--directory")
    location.add_argument("--desktop", action="store_true")
    shot.add_argument("--no-save", action="store_true")
    shot.add_argument("--clipboard", action="store_true")
    shot.add_argument("--no-notify", action="store_true")
    shot.add_argument("--timer", type=int, default=0)
    shot.add_argument("--pointer", action="store_true")
    shot.set_defaults(handler=screenshot)
    rec = sub.add_parser("recording", help="Open Spectacle recording controls or finish an active recording")
    rec.add_argument("mode", choices=("region", "screen", "window", "stop"), default="screen", nargs="?")
    rec.add_argument("--pointer", action="store_true")
    rec.set_defaults(handler=recording)
    airplane_parser = sub.add_parser("airplane", help="Read/set native rfkill blocking")
    airplane_parser.add_argument("mode", choices=("state", "on", "off"))
    airplane_parser.set_defaults(handler=airplane)
    radio_parser = sub.add_parser("radio", help="Set a native radio and verify its state")
    radio_parser.add_argument("kind", choices=("wifi", "bluetooth"))
    radio_parser.add_argument("mode", choices=("on", "off"))
    radio_parser.set_defaults(handler=radio)
    wall = sub.add_parser("wallpaper", help="Set/query/restore Plasma image wallpaper atomically across monitors")
    wall.add_argument("path", nargs="?")
    wall.add_argument("--query", action="store_true")
    wall.add_argument("--restore", action="store_true")
    wall.add_argument("--monitor", action="append", default=[])
    wall.add_argument("--fill-mode", choices=("stretch", "fit", "crop", "pad"))
    wall.set_defaults(handler=wallpaper)
    night = sub.add_parser("nightlight")
    night.add_argument("mode", choices=("state", "on", "off", "toggle", "preview", "temperature"))
    night.add_argument("--temperature", type=temperature)
    night.set_defaults(handler=nightlight)
    keys = sub.add_parser("keyboard")
    keys.add_argument("mode", choices=("state", "next", "previous", "set"))
    keys.add_argument("index", type=int, nargs="?")
    keys.set_defaults(handler=keyboard)
    pick = sub.add_parser("colorpick")
    pick.set_defaults(handler=colorpick)
    clip_parser = sub.add_parser("clipboard", help="Read or manage native Klipper clipboard history")
    clip_parser.add_argument("mode", choices=("popup", "list", "copy", "delete", "clear"), default="popup", nargs="?")
    clip_parser.add_argument("--limit", type=int, default=50)
    clip_parser.add_argument("--retention", choices=("default", "30m", "8h", "7d"), default="default")
    clip_parser.add_argument("--prune", action="store_true")
    clip_parser.add_argument("--index", type=int, default=-1)
    clip_parser.add_argument("--hash", dest="item_hash", default="")
    clip_parser.set_defaults(handler=clipboard)
    sub.add_parser("lock").set_defaults(handler=lambda args: lock())
    hotkeys = sub.add_parser("shortcuts")
    hotkeys.add_argument("shortcut_args", nargs=argparse.REMAINDER)
    hotkeys.set_defaults(handler=lambda args: json.loads(run([sys.executable, str(Path(__file__).with_name("plasma_shortcuts.py")), *args.shortcut_args]).stdout))
    kc = sub.add_parser("kdeconnect", help="Query or control paired KDE Connect devices (zero auto-activation)")
    kc.add_argument("kdeconnect_args", nargs=argparse.REMAINDER)
    def _run_kdeconnect(args):
        proc = run([sys.executable, str(Path(__file__).with_name("kdeconnect.py")), *args.kdeconnect_args], timeout=None, check=False)
        raw = (proc.stdout or "").strip()
        if raw:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    return parsed
            except ValueError:
                pass
        raise ServiceError((proc.stderr or raw or "KDE Connect helper failed").strip())
    kc.set_defaults(handler=_run_kdeconnect)
    profile = sub.add_parser("powerprofile")
    profile.add_argument("mode", choices=("state", "power-saver", "balanced", "performance"))
    profile.set_defaults(handler=powerprofile)
    power = sub.add_parser("session")
    power.add_argument("mode", choices=("logout", "reboot", "shutdown", "suspend"))
    power.set_defaults(handler=session)
    prefs = sub.add_parser("settings")
    prefs.add_argument("section", choices=("system", "display", "nightlight", "keyboard", "bluetooth", "network",
                                           "notifications", "wallpaper", "lock", "shortcuts", "sound",
                                           "mouse", "touchpad", "users", "battery"),
                       default="system", nargs="?")
    prefs.set_defaults(handler=settings)
    csd_parser = sub.add_parser("csd-sync", help="Re-apply GTK3/GTK4 traffic-light theme and CSS in KDE sessions")
    csd_parser.add_argument("--auto-enable", action="store_true")
    csd_parser.set_defaults(handler=csd_sync)
    osd_parser = sub.add_parser("osd-policy", help="Manage reversible KDE Plasma built-in OSD suppression")
    osd_parser.add_argument("mode", choices=("enable", "restore", "status"))
    osd_parser.set_defaults(handler=osd_policy)
    sub.add_parser("eject", help="Unmount and eject mounted removable drives via udisksctl").set_defaults(handler=eject_removable)
    sub.add_parser("empty-trash", help="Empty the user's Trash via KDE ktrash or XDG Trash").set_defaults(handler=empty_trash)
    sub.add_parser("notifications").set_defaults(handler=notifications, section="notifications")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        response = args.handler(args)
    except (ServiceError, OSError, ValueError) as error:
        response = {"ok": False, "action": args.action, "error": str(error)}
        if args.action in {"screenshot", "recording", "colorpick", "lock", "session", "radio", "open-location", "open-path", "eject", "empty-trash"} or (
                args.action == "wallpaper" and not args.query) or (
                args.action in {"nightlight", "airplane"} and args.mode != "state"):
            try:
                notify("MacShell Plasma", str(error))
            except ServiceError:
                pass
    print(json.dumps(response, ensure_ascii=False, separators=(",", ":")))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
