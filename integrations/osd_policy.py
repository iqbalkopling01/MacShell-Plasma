#!/usr/bin/env python3
"""Reversible KDE Plasma built-in OSD suppression and D-Bus OSD signal classifier.

Guards strictly on $XDG_CURRENT_DESKTOP containing KDE during enable so Niri and
Hyprland sessions remain untouched. Journals the prior ~/.config/plasmashellrc
[OSD] Enabled value in a compare-and-swap lease (osd-lease.json) so --uninstall
or explicit restore recovers the user's exact pre-MacShell configuration.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


SECTION_RE = re.compile(r"^\s*\[(.+)\]\s*$")
KEY_RE = re.compile(r"^\s*([^=#;]+?)\s*=\s*(.*?)\s*$")


def is_kde_session() -> bool:
    if os.environ.get("MACSHELL_NESTED_REFRACTION") == "1":
        return False
    if os.environ.get("WAYLAND_DISPLAY") == "macshell-refraction-nested":
        return False
    desktops = [part.strip().upper() for part in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if part.strip()]
    return "KDE" in desktops or "PLASMA" in desktops


def _paths() -> tuple[Path, Path, Path]:
    home = Path(os.environ.get("HOME") or str(Path.home())).expanduser()
    cfg_root = Path(os.environ.get("XDG_CONFIG_HOME") or (home / ".config"))
    state_root = Path(os.environ.get("XDG_STATE_HOME") or (home / ".local/state")) / "macshell-plasma"
    return cfg_root / "plasmashellrc", state_root / "osd-lease.json", state_root / "osd-lease.lock"


def read_osd_enabled(config_path: Path) -> str | None:
    if not config_path.is_file():
        return None
    in_osd = False
    found: str | None = None
    for raw in config_path.read_text(encoding="utf-8", errors="surrogateescape").splitlines():
        sec = SECTION_RE.match(raw)
        if sec:
            in_osd = sec.group(1).strip() == "OSD"
            continue
        if in_osd:
            kv = KEY_RE.match(raw)
            if kv and kv.group(1).strip() == "Enabled":
                found = kv.group(2).strip().lower()
    return found


def _atomic_write_text(target: Path, content: str, mode: int | None = None) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".osd-")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            tmp.chmod(mode)
        elif target.is_file():
            tmp.chmod(target.stat().st_mode & 0o777)
        tmp.replace(target)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def _rewrite_ini_osd_enabled(config_path: Path, value: str | None) -> None:
    if not config_path.is_file():
        if value is None:
            return
        _atomic_write_text(config_path, f"[OSD]\nEnabled={value}\n")
        return

    lines = config_path.read_text(encoding="utf-8", errors="surrogateescape").splitlines(keepends=True)
    out: list[str] = []
    i = 0
    handled_osd = False
    while i < len(lines):
        sec = SECTION_RE.match(lines[i])
        if sec and sec.group(1).strip() == "OSD":
            handled_osd = True
            header = lines[i]
            i += 1
            body: list[str] = []
            replaced = False
            while i < len(lines) and not SECTION_RE.match(lines[i]):
                kv = KEY_RE.match(lines[i])
                if kv and kv.group(1).strip() == "Enabled":
                    if value is not None and not replaced:
                        nl = "\r\n" if lines[i].endswith("\r\n") else "\n"
                        body.append(f"Enabled={value}{nl}")
                        replaced = True
                else:
                    body.append(lines[i])
                i += 1
            if value is not None and not replaced:
                body.insert(0, f"Enabled={value}\n")
            non_blank = [ln for ln in body if ln.strip()]
            if non_blank:
                out.append(header if header.endswith("\n") else header + "\n")
                out.extend(body)
            continue
        out.append(lines[i])
        i += 1

    if not handled_osd and value is not None:
        if out and not out[-1].endswith("\n"):
            out[-1] += "\n"
        if out and out[-1].strip():
            out.append("\n")
        out.append("[OSD]\n")
        out.append(f"Enabled={value}\n")

    _atomic_write_text(config_path, "".join(out))


def write_osd_enabled(config_path: Path, value: str | None, *, notify: bool = True) -> None:
    norm = None if value is None else ("true" if str(value).strip().lower() == "true" else "false")
    kwrite = shutil.which("kwriteconfig6") if notify else None
    if kwrite and is_kde_session():
        cmd = [kwrite, "--notify", "--file", str(config_path), "--group", "OSD", "--key", "Enabled"]
        if norm is None:
            cmd.append("--delete")
        else:
            cmd.extend(["--type", "bool", norm])
        subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4, check=False)
    if read_osd_enabled(config_path) != norm:
        _rewrite_ini_osd_enabled(config_path, norm)


def _hide_live_osd() -> None:
    qdbus = shutil.which("qdbus6") or shutil.which("qdbus")
    if not qdbus:
        return
    subprocess.run(
        [qdbus, "org.kde.plasmashell", "/org/kde/osdService", "org.kde.osdService.hide"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2, check=False,
    )


def classify_osd_signal(signal_name: str, icon: str, percent: int = 0, max_percent: int = 100, text: str = "") -> dict | None:
    ic = str(icon or "").strip().lower()
    tx = str(text or "").strip()
    tx_low = tx.lower()
    denom = max(1, int(max_percent) if int(max_percent or 0) > 0 else 100)
    pct = int(percent or 0)
    val = max(0.0, min(1.0, float(pct) / float(denom)))

    if "microphone" in ic or "audio-input-mic" in ic or ic.startswith("mic"):
        muted = ("muted" in ic) or ("off" in tx_low) or (signal_name == "osdProgress" and pct <= 0)
        return {
            "kind": "mic",
            "value": 0.0 if muted else (val if signal_name == "osdProgress" else 1.0),
            "muted": muted,
            "profile": "",
            "text": tx,
        }
    if "keyboard-brightness" in ic or "kbd-brightness" in ic:
        return {
            "kind": "kbd_brightness",
            "value": val,
            "muted": pct <= 0,
            "profile": "",
            "text": tx,
        }
    if "battery-profile" in ic or "power-profile" in ic or any(
        kw in tx_low for kw in ("power save", "power-saver", "powersave", "performance", "balanced")
    ):
        if "powersave" in ic or "power-save" in ic or "save" in tx_low or "low power" in tx_low:
            prof, pval = "power-saver", 0.33
        elif "performance" in ic or "performance" in tx_low:
            prof, pval = "performance", 1.0
        else:
            prof, pval = "balanced", 0.66
        return {
            "kind": "powerprofile",
            "value": pval,
            "muted": False,
            "profile": prof,
            "text": tx,
        }
    if "brightness" in ic:
        return {
            "kind": "brightness",
            "value": val,
            "muted": False,
            "profile": "",
            "text": tx,
        }
    if "audio-volume" in ic or "speaker" in ic:
        muted = ("muted" in ic) or (signal_name == "osdProgress" and pct <= 0 and "mute" in tx_low)
        return {
            "kind": "volume",
            "value": 0.0 if muted else val,
            "muted": muted,
            "profile": "",
            "text": tx,
        }
    return None


def apply(mode: str) -> dict:
    if mode not in {"enable", "restore", "status"}:
        raise ValueError(f"Unsupported OSD policy mode: {mode}")
    config_path, lease_path, lock_path = _paths()
    if mode == "enable" and not is_kde_session():
        return {"ok": True, "action": "osd-policy", "mode": "enable", "changed": False, "skipped": True, "reason": "Non-KDE session; Plasma OSD untouched"}
    if mode == "status" and not lease_path.parent.exists():
        current = read_osd_enabled(config_path)
        return {"ok": True, "action": "osd-policy", "mode": "status", "plasmaOsdEnabled": current != "false", "rawValue": current, "leaseActive": False}

    lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with lock_path.open("a", encoding="utf-8") as lock_handle:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
        current = read_osd_enabled(config_path)
        if mode == "status":
            return {
                "ok": True,
                "action": "osd-policy",
                "mode": "status",
                "plasmaOsdEnabled": current != "false",
                "rawValue": current,
                "leaseActive": lease_path.is_file(),
            }
        if mode == "enable":
            if not lease_path.is_file():
                payload = json.dumps({"schema": 1, "group": "OSD", "key": "Enabled", "original": current, "applied": "false"}, indent=2) + "\n"
                _atomic_write_text(lease_path, payload, mode=0o600)
            changed = current != "false"
            write_osd_enabled(config_path, "false", notify=True)
            _hide_live_osd()
            return {"ok": True, "action": "osd-policy", "mode": "enable", "changed": changed, "plasmaOsdEnabled": False}

        # restore
        if not lease_path.is_file():
            return {"ok": True, "action": "osd-policy", "mode": "restore", "restored": False, "reason": "No managed OSD lease"}
        try:
            saved = json.loads(lease_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"ok": False, "action": "osd-policy", "mode": "restore", "restored": False, "reason": "Corrupt OSD lease"}
        applied = saved.get("applied", "false")
        original = saved.get("original")
        if current != applied:
            lease_path.unlink(missing_ok=True)
            return {"ok": True, "action": "osd-policy", "mode": "restore", "restored": False, "reason": "External user change preserved"}
        write_osd_enabled(config_path, original, notify=True)
        lease_path.unlink(missing_ok=True)
        return {"ok": True, "action": "osd-policy", "mode": "restore", "restored": True, "original": original}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=("enable", "restore", "status"))
    args = ap.parse_args(argv)
    res = apply(args.mode)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
