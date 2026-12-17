#!/usr/bin/env python3
"""Per-user MacShell Plasma launcher and read-only diagnostics.

The launcher owns exactly two direct children: the transient KWin bridge and
Quickshell. It never stops Plasma, other Quickshell configs, or notification
services. No command here installs packages or changes KDE preferences.
"""

from __future__ import annotations

import argparse
import collections
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass


MIN_PLASMA = (6, 3, 0)
MIN_QUICKSHELL = (0, 3, 2)
BRIDGE_READY_TIMEOUT = 8.0
QML_READY_TIMEOUT = 15.0
STARTUP_WAIT_TIMEOUT = 28.0


def xdg_path(name: str, fallback: str) -> Path:
    value = os.environ.get(name, "")
    return Path(value if value and Path(value).is_absolute() else Path.home() / fallback)


@dataclass(frozen=True)
class Paths:
    data: Path
    qml: Path
    config: Path
    state: Path
    runtime: Path | None

    @classmethod
    def discover(cls) -> "Paths":
        root = Path(__file__).resolve().parent.parent
        source_checkout = (root / "MacShell/shell.qml").is_file()
        data = Path(os.environ.get("MACSHELL_PLASMA_DATA_DIR", str(root)))
        qml = Path(os.environ.get("MACSHELL_PLASMA_QML_DIR", str(
            root / "MacShell" if source_checkout else xdg_path("XDG_CONFIG_HOME", ".config") / "quickshell/MacShellPlasma"
        )))
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        return cls(
            data=data,
            qml=qml,
            config=Path(os.environ.get("MACSHELL_PLASMA_CONFIG_DIR", str(xdg_path("XDG_CONFIG_HOME", ".config") / "macshell-plasma"))),
            state=xdg_path("XDG_STATE_HOME", ".local/state") / "macshell-plasma",
            runtime=Path(runtime) / "macshell-plasma" if runtime and Path(runtime).is_absolute() else None,
        )

    @property
    def bridge(self) -> Path:
        return self.data / "backend/macshell-plasma-bridge"

    @property
    def log(self) -> Path:
        return self.state / "session.log"

    @property
    def pid_file(self) -> Path:
        if not self.runtime:
            raise RuntimeError("XDG_RUNTIME_DIR belum tersedia. Jalankan dari sesi Plasma Wayland.")
        return self.runtime / "launcher.json"

    def environment(self) -> dict[str, str]:
        result = os.environ.copy()
        result.update({
            "MACSHELL_PLASMA_DATA_DIR": str(self.data),
            "MACSHELL_PLASMA_QML_DIR": str(self.qml),
            "MACSHELL_PLASMA_CONFIG_DIR": str(self.config),
            "MACSHELL_PLASMA_BRIDGE": str(self.bridge),
            "MACSHELL_PLASMA_SERVICE": str(self.data / "scripts/plasma-service"),
            "MACSHELL_PLASMA_PYTHON": sys.executable,
            "MACSHELL_PLASMA_LAUNCHER": str(Path(__file__).resolve()),
            "QT_QPA_PLATFORM": "wayland",
        })
        qdbus = find_qdbus()
        available = False
        if qdbus:
            code, output = run_capture([qdbus, "org.kde.KWin", "/Effects", "org.kde.kwin.Effects.isEffectLoaded", "blur"])
            available = code == 0 and output.strip() == "true"
        result["MACSHELL_PLASMA_NATIVE_BLUR"] = "1" if available else "0"
        # Qt Quick's SVG path misses clipPath features in these WhiteSur icons.
        # Rasterize the original artwork once, locally, without editing the theme.
        icon_sources = {}
        config_tool = shutil.which("kreadconfig6")
        if config_tool:
            _, theme = run_capture([config_tool, "--file", "kdeglobals", "--group", "Icons", "--key", "Theme"])
            if theme.startswith("WhiteSur") and "/" not in theme:
                for name, category in (("obsidian", "apps"), ("user-trash", "places"), ("user-trash-full", "places")):
                    for base in (xdg_path("XDG_DATA_HOME", ".local/share") / "icons", Path("/usr/share/icons")):
                        icon = base / theme / category / "scalable" / (name + ".svg")
                        if icon.is_file():
                            renderer = shutil.which("rsvg-convert")
                            if renderer:
                                cache = xdg_path("XDG_CACHE_HOME", ".cache") / "macshell-plasma/icons"
                                cache.mkdir(parents=True, exist_ok=True, mode=0o700)
                                digest = hashlib.sha256(icon.read_bytes()).hexdigest()[:20]
                                rendered = cache / (name + "-" + digest + "-256.png")
                                if not rendered.is_file():
                                    code, _ = run_capture([renderer, "--width", "256", "--height", "256", "--output", str(rendered), str(icon)])
                                    if code != 0:
                                        rendered.unlink(missing_ok=True)
                                if rendered.is_file(): icon_sources[name] = rendered.as_uri()
                            break
        result["MACSHELL_PLASMA_ICON_SOURCES"] = json.dumps(icon_sources)
        avatar = Path.home() / ".face"
        if avatar.is_file():
            result["MACSHELL_PLASMA_AVATAR"] = avatar.as_uri()
        return result


def run_capture(args: list[str], *, timeout: float = 4) -> tuple[int, str]:
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
        return result.returncode, (result.stdout + result.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as error:
        return 1, str(error)


def version(text: str, component: str | None = None) -> tuple[int, int, int] | None:
    # Qt warnings can contain unrelated numbers such as ANSI_X3.4-1968.
    # Component probes must parse their actual version line instead.
    prefix = rf"^\s*{re.escape(component)}\s+" if component else r"(?<!\d)"
    match = re.search(prefix + r"(\d+)\.(\d+)(?:\.(\d+))?", text, re.MULTILINE | re.IGNORECASE)
    return (int(match[1]), int(match[2]), int(match[3] or 0)) if match else None


def port_version(data: Path) -> str:
    try:
        return (data / "PORT-VERSION").read_text().strip() or "unknown"
    except OSError:
        return "unknown"


def find_qdbus() -> str | None:
    for candidate in ("qdbus6", "/usr/lib/qt6/bin/qdbus", "/usr/lib64/qt6/bin/qdbus"):
        found = shutil.which(candidate)
        if found:
            return found
    candidate = shutil.which("qdbus")
    if candidate:
        code, output = run_capture([candidate, "--version"])
        detected = version(output)
        if code == 0 and detected and detected[0] == 6:
            return candidate
    return None


def doctor(paths: Paths) -> list[dict[str, object]]:
    """Return diagnostics without writing files, starting services or changing state."""
    checks: list[dict[str, object]] = []

    def add(name: str, ok: bool, detail: str, *, required: bool = True) -> None:
        checks.append({"name": name, "status": "ok" if ok else "error" if required else "optional", "required": required, "detail": detail})

    add("python-version", sys.version_info >= (3, 10), sys.version.split()[0] + " | perlu Python >= 3.10")
    add("session", os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland",
        "XDG_SESSION_TYPE=" + os.environ.get("XDG_SESSION_TYPE", "(kosong)"))
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
    desktop_is_kde = any(part.lower() in {"kde", "plasma"} for part in desktop.split(":"))
    add("desktop", desktop_is_kde, "XDG_CURRENT_DESKTOP=" + (desktop or "(kosong)"))

    for command, component, check_name in (
        ("plasmashell", "plasmashell", "plasma-version"),
        ("kwin_wayland", "kwin", "kwin-version"),
    ):
        detected = None
        output = command + " tidak ditemukan"
        binary = shutil.which(command)
        if binary:
            code, output = run_capture([binary, "--version"])
            detected = version(output, component) if code == 0 else None
            if detected:
                output = component + " " + ".".join(map(str, detected)) + " | " + binary
        add(check_name, detected is not None and MIN_PLASMA <= detected < (7, 0, 0),
            output + " | perlu versi >= 6.3 dalam seri 6")

    qtpaths = next((path for name in ("qtpaths6", "/usr/lib/qt6/bin/qtpaths", "/usr/lib64/qt6/bin/qtpaths")
                    if (path := shutil.which(name))), None)
    qt_version = None
    qt_output = "qtpaths Qt 6 tidak ditemukan; versi runtime belum dilaporkan"
    if qtpaths:
        code, qt_output = run_capture([qtpaths, "--qt-version"])
        match = re.search(r"^\s*(\d+\.\d+(?:\.\d+)?)\s*$", qt_output, re.MULTILINE)
        qt_version = version(match[1]) if code == 0 and match else None
        if qt_version:
            qt_output = ".".join(map(str, qt_version)) + " | " + qtpaths
    add("qt-version", qt_version is not None and qt_version[0] == 6, qt_output, required=False)

    runtime_root = paths.runtime.parent if paths.runtime else None
    runtime_ok = False
    if runtime_root:
        try:
            info = runtime_root.stat()
            runtime_ok = runtime_root.is_dir() and info.st_uid == os.getuid() and (stat.S_IMODE(info.st_mode) & 0o077) == 0
        except OSError:
            pass
    add("runtime-dir", runtime_ok, str(runtime_root) if runtime_root else "XDG_RUNTIME_DIR belum tersedia")
    wayland = os.environ.get("WAYLAND_DISPLAY", "")
    display_path = Path(wayland) if wayland.startswith("/") else runtime_root / wayland if runtime_root and wayland else None
    display_ok = False
    if display_path:
        try:
            display_ok = stat.S_ISSOCK(display_path.stat().st_mode)
        except OSError:
            pass
    add("wayland-socket", display_ok, str(display_path) if display_path else "WAYLAND_DISPLAY belum tersedia")
    add("session-bus", bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS")), "DBUS_SESSION_BUS_ADDRESS tersedia" if os.environ.get("DBUS_SESSION_BUS_ADDRESS") else "Session D-Bus belum tersedia")

    selection_error = None
    try:
        from quickshell_runtime import selected
        qs = selected(paths.config)
    except RuntimeError as error:
        qs = None
        selection_error = str(error)
    qs_version = None
    qs_output = selection_error or "qs/quickshell tidak ditemukan"
    if qs:
        code, qs_output = run_capture([qs, "--version"])
        qs_version = version(qs_output, "Quickshell") if code == 0 else None
        if qs_version:
            qs_output = "Quickshell " + ".".join(map(str, qs_version)) + " | " + qs
    add("quickshell", qs_version is not None and qs_version >= MIN_QUICKSHELL,
        qs_output + " | perlu Quickshell >= 0.3.2 (native background effect)")

    code, output = run_capture([sys.executable, "-c", "import dbus; import gi; from gi.repository import GLib; print('dbus-python + GLib tersedia')"])
    add("python-dbus-glib", code == 0, output if code == 0 else "Perlu modul Python dbus dan gi. Paket Arch: python-dbus python-gobject.")
    if (paths.data / "integrations/plasma_shortcuts.py").is_file():
        qt_code, qt_detail = run_capture([sys.executable, "-c", "from PyQt6.QtGui import QKeySequence; print('Native Qt6 key sequence parser tersedia')"])
        add("python-qt6-shortcuts", qt_code == 0, qt_detail if qt_code == 0 else "Perlu python-pyqt6 untuk shortcut native KDE.")
    if code == 0 and os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        bus_code, bus_output = run_capture([sys.executable, "-c", "import dbus,json; print(json.dumps(list(dbus.SessionBus().list_names())))"])
        try:
            names = json.loads(bus_output) if bus_code == 0 else []
        except ValueError:
            names = []
        add("kwin-bus", "org.kde.KWin" in names, "org.kde.KWin " + ("aktif" if "org.kde.KWin" in names else "belum tersedia"))
        add("plasma-bus", "org.kde.plasmashell" in names, "org.kde.plasmashell " + ("aktif" if "org.kde.plasmashell" in names else "belum tersedia"))
        add("notifications", "org.freedesktop.Notifications" in names, "Notifikasi tetap ditangani Plasma", required=False)

    add("qml-entry", (paths.qml / "shell.qml").is_file(), str(paths.qml / "shell.qml"))
    add("bridge-files", paths.bridge.is_file() and (paths.data / "kwin/main.js").is_file(), str(paths.bridge))
    qdbus = find_qdbus()
    add("qdbus6", bool(qdbus), qdbus or "Perlu qdbus Qt 6, paket Arch: qt6-tools")
    add("busctl", bool(shutil.which("busctl")), "D-Bus native KDE, paket systemd")
    add("xdg-open", bool(shutil.which("xdg-open")), "Peluncur aplikasi, paket xdg-utils")

    optional = (
        ("spectacle", "Screenshot dan perekaman lewat Spectacle"),
        ("wl-copy", "Menyalin clipboard, paket wl-clipboard"),
        ("kwriteconfig6", "Pengaturan Night Light KDE, paket kconfig"),
        ("wpctl", "Kontrol audio PipeWire, paket wireplumber"),
        ("pw-play", "Bunyi UI yang disertakan dalam paket, paket pipewire"),
        ("jq", "Pemrosesan data widget"),
        ("inotifywait", "Pemantauan Trash, paket inotify-tools. Tanpa ini memakai polling."),
        ("nmcli", "Kontrol jaringan, paket networkmanager"),
        ("bluetoothctl", "Kontrol Bluetooth, paket bluez-utils"),
        ("brightnessctl", "Kontrol kecerahan layar"),
        ("curl", "Data cuaca dan metadata daring"),
        ("systemd-inhibit", "Keep Awake tanpa mengubah power profile"),
        ("kdialog", "Pemilih berkas KDE"),
        ("notify-send", "Pesan hasil aksi ke notifikasi Plasma, paket libnotify"),
        ("xdg-user-dir", "Lokasi Pictures/Desktop sesuai bahasa pengguna, paket xdg-user-dirs"),
        ("ffmpeg", "Thumbnail media dalam pemilih wallpaper"),
    )
    for command, reason in optional:
        add(command, bool(shutil.which(command)), reason, required=False)
    add("kde-settings", any(shutil.which(command) for command in ("systemsettings", "systemsettings6", "kcmshell6")),
        "System Settings/KCM untuk panel pengaturan native", required=False)
    add("imagemagick", bool(shutil.which("magick") or shutil.which("convert")),
        "ImageMagick untuk warna aksen dari wallpaper", required=False)
    qsb = next((shutil.which(command) for command in ("qsb", "qsb6", "qsb-qt6", "/usr/lib/qt6/bin/qsb", "/usr/lib64/qt6/bin/qsb") if shutil.which(command)), None)
    add("qsb", bool(qsb), qsb or "Shader prebuilt tersedia. Kompilasi lokal memerlukan qt6-shadertools.", required=False)
    return checks


def doctor_ok(checks: list[dict[str, object]]) -> bool:
    return not any(check["status"] == "error" for check in checks)


def print_doctor(checks: list[dict[str, object]], as_json: bool = False) -> None:
    if as_json:
        print(json.dumps({"ready": doctor_ok(checks), "checks": checks}, ensure_ascii=False, indent=2))
        return
    for check in checks:
        label = {"ok": "OK", "error": "PERLU", "optional": "OPSIONAL"}[str(check["status"])]
        print(f"{label:8} {check['name']}: {check['detail']}")
    print("Prasyarat tersedia. Jalankan MacShell Plasma untuk menguji sesi." if doctor_ok(checks) else "Lengkapi pemeriksaan PERLU, lalu jalankan doctor lagi.")


def print_startup_context(paths: Paths, checks: list[dict[str, object]]) -> None:
    print(f"\nMacShell Plasma {port_version(paths.data)} | {datetime.now().astimezone().isoformat()}", flush=True)
    selected = {"python-version", "session", "desktop", "plasma-version", "kwin-version", "qt-version", "quickshell"}
    for check in checks:
        if check["name"] in selected:
            print(f"{check['name']}: {check['detail']}", flush=True)
    print("QML: " + str(paths.qml), flush=True)


def process_start(pid: int) -> str | None:
    """Linux starttime prevents a stale PID file from stopping an unrelated PID."""
    try:
        process = Path(f"/proc/{pid}")
        if process.stat().st_uid != os.getuid():
            return None
        fields = (process / "stat").read_text().rsplit(")", 1)[1].split()
        if fields[0] == "Z":
            return None
        return fields[19]  # Field 22, after the parenthesized process name.
    except (OSError, IndexError, ValueError):
        return None


def running_identity(paths: Paths) -> dict[str, object] | None:
    if not paths.runtime:
        return None
    try:
        identity = json.loads(paths.pid_file.read_text())
        pid = int(identity["pid"])
        if pid <= 1 or str(identity["starttime"]) != process_start(pid):
            return None
        command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        if not any(Path(os.fsdecode(item)).name == "macshell_plasma.py" for item in command if item) or b"run" not in command:
            return None
        return identity
    except (OSError, ValueError, TypeError, KeyError):
        return None


def bridge_status(paths: Paths) -> tuple[bool, object]:
    try:
        result = subprocess.run([sys.executable, str(paths.bridge), "status"], env=paths.environment(), capture_output=True, text=True, timeout=2, check=False)
        try:
            payload: object = json.loads(result.stdout)
        except ValueError:
            payload = (result.stderr or result.stdout).strip()
        return result.returncode == 0, payload
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)


def ensure_private_runtime(paths: Paths) -> None:
    if not paths.runtime:
        raise RuntimeError("XDG_RUNTIME_DIR belum tersedia.")
    if paths.runtime.is_symlink():
        raise RuntimeError("Direktori runtime MacShell Plasma tidak boleh berupa symlink.")
    paths.runtime.mkdir(mode=0o700, exist_ok=True)
    info = paths.runtime.stat()
    if info.st_uid != os.getuid() or (stat.S_IMODE(info.st_mode) & 0o077):
        raise RuntimeError("Direktori runtime MacShell Plasma harus milik pengguna dengan izin 0700.")


def write_identity(paths: Paths, identity: dict[str, object]) -> None:
    temporary = paths.pid_file.with_suffix(".new")
    with temporary.open("w") as stream:
        json.dump(identity, stream)
    temporary.chmod(0o600)
    temporary.replace(paths.pid_file)


def qml_ready_file(paths: Paths, token: str) -> Path:
    if paths.runtime is None or re.fullmatch(r"[0-9a-f]{32}", token) is None:
        raise RuntimeError("Token kesiapan QML tidak tersedia atau tidak valid.")
    return paths.runtime / ("qml-ready-" + token) / "ready.json"


def acknowledge_qml_ready(paths: Paths) -> int:
    """Accept only the root QML handshake for the currently owned launch.

    The per-run directory already exists before Quickshell starts. This helper
    never recreates it, so a late child cannot revive a cleaned-up marker.
    """
    token = os.environ.get("MACSHELL_PLASMA_READY_TOKEN", "")
    destination = qml_ready_file(paths, token)
    identity = running_identity(paths)
    if not identity or identity.get("qml_ready_token") != token:
        raise RuntimeError("Sinyal kesiapan QML tidak cocok dengan launcher aktif.")
    payload = {"schema": 1, "token": token, "pid": identity["pid"],
               "starttime": identity["starttime"], "qmlLoaded": True}
    temporary: Path | None = None
    try:
        descriptor, filename = tempfile.mkstemp(prefix=".ready-", dir=destination.parent)
        temporary = Path(filename)
        with os.fdopen(descriptor, "w") as stream:
            json.dump(payload, stream)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(destination)
    except OSError as error:
        # The directory contains the private token. Keep late-shutdown errors
        # useful without printing that path into the user's session log.
        raise RuntimeError("Sinyal kesiapan QML gagal disimpan; launcher mungkin sudah berhenti.") from error
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
    return 0


def qml_is_ready(paths: Paths, identity: dict[str, object]) -> bool:
    try:
        token = str(identity["qml_ready_token"])
        payload = json.loads(qml_ready_file(paths, token).read_text())
        return (payload.get("schema") == 1 and payload.get("qmlLoaded") is True
                and payload.get("token") == token and payload.get("pid") == identity["pid"]
                and payload.get("starttime") == identity["starttime"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError):
        return False


def terminate_child(child: subprocess.Popen | None, *, timeout: float = 4) -> None:
    if not child or child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=2)


def run_shell(paths: Paths) -> int:
    checks = doctor(paths)
    print_startup_context(paths, checks)
    if not doctor_ok(checks):
        print_doctor(checks)
        return 1
    ensure_private_runtime(paths)
    assert paths.runtime is not None
    with (paths.runtime / "launcher.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("MacShell Plasma sudah berjalan.")
            return 0
        environment = paths.environment()
        from quickshell_runtime import selected
        qs = selected(paths.config)
        assert qs is not None
        # Shortcuts address this already-validated running shell directly.
        # Repeating runtime hashing for every key press delays keyboard focus.
        environment["MACSHELL_PLASMA_QS_EXECUTABLE"] = qs
        token = secrets.token_hex(16)
        ready_file = qml_ready_file(paths, token)
        ready_file.parent.mkdir(mode=0o700)
        environment["MACSHELL_PLASMA_READY_TOKEN"] = token
        backend: subprocess.Popen | None = None
        shell: subprocess.Popen | None = None
        stopping = False

        def handle_signal(_signum: int, _frame: object) -> None:
            nonlocal stopping
            stopping = True

        previous_handlers = {sig: signal.signal(sig, handle_signal) for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
        identity = {"pid": os.getpid(), "starttime": process_start(os.getpid()), "qml": str(paths.qml),
                    "started_at": time.time(), "ready": False, "qml_ready_token": token}
        try:
            write_identity(paths, identity)
            backend = subprocess.Popen([sys.executable, str(paths.bridge), "daemon", "--script", str(paths.data / "kwin/main.js")], env=environment)
            ready = False
            last_status: object = None
            bridge_deadline = time.monotonic() + BRIDGE_READY_TIMEOUT
            while time.monotonic() < bridge_deadline:
                if stopping or backend.poll() is not None:
                    break
                ready, last_status = bridge_status(paths)
                if ready:
                    break
                time.sleep(0.1)
            if not ready or backend.poll() is not None:
                print("Bridge KWin belum siap. Baca macshell-plasma logs.", file=sys.stderr)
                print("Status terakhir: " + json.dumps(last_status, ensure_ascii=False), file=sys.stderr)
                if backend.poll() is not None:
                    print("Bridge exit code: " + str(backend.returncode), file=sys.stderr)
                return 1
            if stopping:
                return 0
            shell = subprocess.Popen([qs, "--path", str(paths.qml)], env=environment)
            identity.update({"shell_pid": shell.pid, "bridge_pid": backend.pid})
            write_identity(paths, identity)
            # Quickshell may remain alive after a QML load failure. Only the
            # completed root tree can acknowledge this launch's unique token.
            qml_deadline = time.monotonic() + QML_READY_TIMEOUT
            qml_ready = False
            while time.monotonic() < qml_deadline:
                if stopping or shell.poll() is not None or backend.poll() is not None:
                    break
                if qml_is_ready(paths, identity):
                    qml_ready = True
                    break
                time.sleep(0.05)
            if stopping:
                return 0
            if shell.poll() is not None:
                print("Quickshell keluar saat memuat konfigurasi. Baca macshell-plasma logs.", file=sys.stderr)
                return shell.returncode or 1
            if backend.poll() is not None:
                print("Bridge KWin berhenti saat memuat QML. Baca macshell-plasma logs.", file=sys.stderr)
                return backend.returncode or 1
            if not qml_ready:
                print("QML tidak mengirim sinyal kesiapan sebelum batas waktu. Proses Quickshell yang hidup belum berarti konfigurasi berhasil dimuat. Baca macshell-plasma logs.", file=sys.stderr)
                return 1
            shortcut_lifecycle(paths, "activate")
            identity.update({"ready": True})
            write_identity(paths, identity)
            print("Komponen QML, pengaturan, layar, dan koneksi bridge mengirim sinyal siap.", flush=True)
            while not stopping and shell.poll() is None and backend.poll() is None:
                time.sleep(0.2)
            if stopping:
                return 0
            if backend.poll() is not None:
                print("Bridge KWin berhenti. MacShell Plasma dihentikan.", file=sys.stderr)
                return backend.returncode or 1
            return shell.returncode or 0
        finally:
            try:
                shortcut_lifecycle(paths, "restore")
            except Exception as error:
                print("Shortcut recovery failed: " + str(error), file=sys.stderr)
            terminate_child(shell)
            terminate_child(backend)
            shutil.rmtree(ready_file.parent, ignore_errors=True)
            try:
                if paths.pid_file.exists() and json.loads(paths.pid_file.read_text()).get("pid") == os.getpid():
                    paths.pid_file.unlink()
            except (OSError, ValueError):
                pass
            for sig, handler in previous_handlers.items():
                signal.signal(sig, handler)


def shortcut_lifecycle(paths: Paths, mode: str) -> None:
    helper = paths.data / "integrations/plasma_shortcuts.py"
    if helper.is_file():
        subprocess.run([sys.executable, str(helper), mode], check=True)


def start_shell(paths: Paths) -> int:
    existing = running_identity(paths)
    if existing:
        if existing.get("ready") and qml_is_ready(paths, existing):
            print("MacShell Plasma sudah berjalan dan QML telah mengirim sinyal siap.")
            return 0
        print("MacShell Plasma masih memuat QML. Periksa macshell-plasma status dan logs.", file=sys.stderr)
        return 1
    checks = doctor(paths)
    if not doctor_ok(checks):
        print_doctor(checks)
        return 1
    ensure_private_runtime(paths)
    paths.state.mkdir(parents=True, exist_ok=True, mode=0o700)
    if paths.log.exists() and paths.log.stat().st_size > 2 * 1024 * 1024:
        paths.log.replace(paths.log.with_suffix(".previous.log"))
    with paths.log.open("a") as log:
        child = subprocess.Popen([sys.executable, "-u", str(Path(__file__).resolve()), "run"], env=paths.environment(), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    startup_deadline = time.monotonic() + STARTUP_WAIT_TIMEOUT
    while time.monotonic() < startup_deadline:
        current = running_identity(paths)
        if current and current.get("ready") and qml_is_ready(paths, current):
            print(f"MacShell Plasma berjalan. Log: {paths.log}")
            return 0
        if child.poll() is not None:
            print(f"MacShell Plasma gagal dimulai. Baca: {paths.log}", file=sys.stderr)
            return child.returncode or 1
        time.sleep(0.1)
    terminate_child(child, timeout=10)
    print(f"Startup melewati batas waktu dan dihentikan. Periksa {paths.log}", file=sys.stderr)
    return 1


def stop_shell(paths: Paths) -> int:
    identity = running_identity(paths)
    if not identity:
        shortcut_lifecycle(paths, "restore")
        print("MacShell Plasma sedang tidak berjalan.")
        return 0
    pid = int(identity["pid"])
    # The identity is checked immediately before signalling. Other configs are
    # never located with pgrep/pkill or terminated via a shared qs command.
    if str(identity["starttime"]) != process_start(pid):
        return 0
    try:
        if hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal"):
            descriptor = os.pidfd_open(pid)
            try:
                if str(identity["starttime"]) != process_start(pid):
                    return 0
                signal.pidfd_send_signal(descriptor, signal.SIGTERM)
            finally:
                os.close(descriptor)
        else:
            os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return 0
    for _ in range(100):
        if str(identity["starttime"]) != process_start(pid):
            print("MacShell Plasma berhenti. Plasma tetap berjalan.")
            return 0
        time.sleep(0.1)
    print("Launcher belum berhenti. Periksa log sesi.", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MacShell untuk Plasma 6.3+ Wayland")
    subcommands = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "start", "stop", "restart", "uninstall"):
        subcommands.add_parser(name)
    for name in ("doctor", "status"):
        subcommands.add_parser(name).add_argument("--json", action="store_true")
    subcommands.add_parser("qml-ready", help=argparse.SUPPRESS)
    subcommands.add_parser("logs").add_argument("--lines", type=int, default=80)
    subcommands.add_parser("ipc").add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    paths = Paths.discover()
    if args.command == "qml-ready":
        return acknowledge_qml_ready(paths)
    if args.command == "doctor":
        checks = doctor(paths)
        print_doctor(checks, args.json)
        return 0 if doctor_ok(checks) else 1
    if args.command == "run":
        return run_shell(paths)
    if args.command == "start":
        return start_shell(paths)
    if args.command == "stop":
        return stop_shell(paths)
    if args.command == "restart":
        result = stop_shell(paths)
        return result if result else start_shell(paths)
    if args.command == "status":
        identity = running_identity(paths)
        bridge_ready, bridge = bridge_status(paths) if identity else (False, None)
        public_identity = {key: value for key, value in identity.items() if key != "qml_ready_token"} if identity else None
        status = {"running": bool(identity), "ready": bool(identity and identity.get("ready") and qml_is_ready(paths, identity) and bridge_ready), "launcher": public_identity, "bridge": bridge, "log": str(paths.log)}
        if args.json:
            print(json.dumps(status, ensure_ascii=False, indent=2))
        else:
            print("MacShell Plasma siap." if status["ready"] else "MacShell Plasma berjalan, masih menunggu kesiapan QML atau bridge." if identity else "MacShell Plasma sedang tidak berjalan.")
            print("Log: " + str(paths.log))
        return 0 if status["ready"] else 1
    if args.command == "logs":
        if not paths.log.is_file():
            print("Belum ada log sesi.")
            return 0
        with paths.log.open(errors="replace") as log:
            print("".join(collections.deque(log, maxlen=max(1, min(args.lines, 2000)))), end="")
        return 0
    if args.command == "ipc":
        if not args.arguments:
            parser.error("ipc perlu target dan aksi, contoh: ipc spotlight toggle")
        if not running_identity(paths):
            print("Jalankan macshell-plasma start terlebih dahulu.", file=sys.stderr)
            return 1
        from quickshell_runtime import selected
        qs = selected(paths.config)
        if not qs:
            raise RuntimeError("Quickshell belum tersedia.")
        return subprocess.call([qs, "--path", str(paths.qml), "ipc", "call", *args.arguments], env=paths.environment())
    if args.command == "uninstall":
        if stop_shell(paths) != 0:
            return 1
        return subprocess.call([sys.executable, str(paths.data / "packaging/install.py"), "--uninstall"])
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError) as error:
        print(f"MacShell Plasma: {error}", file=sys.stderr)
        raise SystemExit(1)
