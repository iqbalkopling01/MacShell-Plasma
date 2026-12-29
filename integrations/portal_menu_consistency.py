#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Opt-in KDE-guarded portal (GTK_USE_PORTAL=1) and Breeze/Darkly menu-chrome consistency helper.

Safety & isolation guarantees:
- Strictly opt-in (never enabled automatically on install).
- KDE-guarded on enable: clean no-op outside KDE/Plasma sessions (Niri/Hyprland untouched).
- Compare-and-swap (CAS) lease under $XDG_STATE_HOME/macshell-plasma/portal-menu-lease.json (0o600, flock-locked).
- Restore / disable / uninstall reverts ONLY files and INI keys still matching MacShell's lease.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import shutil
import subprocess
import sys

SECTION_RE = re.compile(r"^\s*\[(.+)\]\s*$")
KEY_RE = re.compile(r"^\s*([^=#;]+?)\s*=\s*(.*?)\s*$")

PORTAL_SCRIPT_CONTENT = """#!/bin/sh
# Managed by MacShell Plasma (opt-in P2.4 portal helper).
# Forces GTK/Chrome/Helium/Electron file pickers onto xdg-desktop-portal-kde inside KDE Plasma only.
case ":$(printf '%s' "${XDG_CURRENT_DESKTOP:-}" | tr '[:lower:]' '[:upper:]'):" in
    *:KDE:*|*:PLASMA:*)
        export GTK_USE_PORTAL=1
        ;;
esac
"""

# Reversible Breeze / Darkly popup corner-radius, margin, and menu-chrome keys aligned with MacShell.
MENU_CHROME_KEYS: tuple[tuple[str, str, str, str, str], ...] = (
    ("breezerc", "Style", "MenuOpacity", "86", "int"),
    ("breezerc", "Style", "MenuItemDrawStrongFocus", "true", "bool"),
    ("darklyrc", "Style", "CornerRadius", "12", "int"),
    ("darklyrc", "Style", "MenuMargin", "6", "int"),
    ("darklyrc", "Style", "MenuOpacity", "86", "int"),
    ("darklyrc", "Style", "MenuItemDrawStrongFocus", "true", "bool"),
)


def is_kde_session() -> bool:
    if os.environ.get("MACSHELL_NESTED_REFRACTION") == "1":
        return False
    if os.environ.get("WAYLAND_DISPLAY") == "macshell-refraction-nested":
        return False
    desktops = [part.strip().upper() for part in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if part.strip()]
    return "KDE" in desktops or "PLASMA" in desktops


def _xdg_abs_dir(env_name: str, fallback_rel: str) -> Path:
    raw = os.environ.get(env_name, "").strip()
    if raw:
        candidate = Path(raw)
        if candidate.is_absolute():
            return candidate
    home_raw = os.environ.get("HOME", "").strip()
    home = Path(home_raw) if (home_raw and Path(home_raw).is_absolute()) else Path.home()
    return home / fallback_rel


def _paths() -> tuple[Path, Path, Path, Path]:
    cfg_root = _xdg_abs_dir("XDG_CONFIG_HOME", ".config")
    state_root = _xdg_abs_dir("XDG_STATE_HOME", ".local/state") / "macshell-plasma"
    portal_script = cfg_root / "plasma-workspace" / "env" / "macshell-portal.sh"
    lease_path = state_root / "portal-menu-lease.json"
    lock_path = state_root / "portal-menu-lease.lock"
    return cfg_root, portal_script, lease_path, lock_path


def _ensure_not_symlink(path: Path, label: str) -> None:
    if path.is_symlink():
        raise ValueError(f"Refusing to follow symlink at {label}: {path}")


def _ensure_chain_no_symlinks(root: Path, target: Path, label: str) -> None:
    """Verify neither `root` nor any intermediate component up to `target` is a symlink."""
    _ensure_not_symlink(root, f"{label} root")
    try:
        rel = target.relative_to(root)
    except ValueError as err:
        raise ValueError(f"{label} escapes root {root}: {target}") from err
    cur = root
    for part in rel.parts:
        cur = cur / part
        _ensure_not_symlink(cur, label)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _atomic_write_bytes(root: Path, target: Path, data: bytes, mode: int | None = None) -> None:
    _ensure_chain_no_symlinks(root, target, "target path")
    target.parent.mkdir(parents=True, exist_ok=True)
    _ensure_chain_no_symlinks(root, target, "target path")
    tmp = target.with_name(f".{target.name}.tmp.{os.getpid()}.{secrets.token_hex(6)}")
    try:
        with tmp.open("xb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        if mode is not None:
            os.chmod(tmp, mode)
        elif target.is_file():
            os.chmod(tmp, target.stat().st_mode & 0o777)
        tmp.replace(target)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _atomic_write_text(root: Path, target: Path, content: str, mode: int | None = None) -> None:
    _atomic_write_bytes(root, target, content.encode("utf-8", errors="surrogateescape"), mode=mode)


def _load_lease(lease_path: Path) -> dict:
    _ensure_not_symlink(lease_path, "lease file")
    if not lease_path.is_file():
        return {"schema": 1, "portal": None, "menuChrome": {}}
    try:
        data = json.loads(lease_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {
                "schema": 1,
                "portal": data.get("portal") if isinstance(data.get("portal"), dict) else None,
                "menuChrome": data.get("menuChrome") if isinstance(data.get("menuChrome"), dict) else {},
            }
    except (OSError, ValueError):
        pass
    return {"schema": 1, "portal": None, "menuChrome": {}}


def _save_or_remove_lease(lease_path: Path, lease: dict) -> None:
    _ensure_chain_no_symlinks(lease_path.parent, lease_path, "lease file")
    has_portal = isinstance(lease.get("portal"), dict)
    has_chrome = bool(lease.get("menuChrome"))
    if not has_portal and not has_chrome:
        lease_path.unlink(missing_ok=True)
        return
    _atomic_write_text(lease_path.parent, lease_path, json.dumps(lease, indent=2) + "\n", mode=0o600)


def read_ini_key(config_path: Path, group: str, key: str) -> str | None:
    if config_path.is_symlink() or not config_path.is_file():
        return None
    in_group = False
    found: str | None = None
    for raw in config_path.read_text(encoding="utf-8", errors="surrogateescape").splitlines():
        sec = SECTION_RE.match(raw)
        if sec:
            in_group = sec.group(1).strip() == group
            continue
        if in_group:
            kv = KEY_RE.match(raw)
            if kv and kv.group(1).strip() == key:
                found = kv.group(2).strip()
    return found


def _rewrite_ini_key(config_path: Path, group: str, key: str, value: str | None) -> None:
    _ensure_chain_no_symlinks(config_path.parent, config_path, "INI config file")
    if not config_path.is_file():
        if value is None:
            return
        _atomic_write_text(config_path.parent, config_path, f"[{group}]\n{key}={value}\n")
        return

    lines = config_path.read_text(encoding="utf-8", errors="surrogateescape").splitlines(keepends=True)
    out: list[str] = []
    i = 0
    handled = False
    while i < len(lines):
        sec = SECTION_RE.match(lines[i])
        if sec and sec.group(1).strip() == group:
            handled = True
            header = lines[i]
            i += 1
            body: list[str] = []
            replaced = False
            while i < len(lines) and not SECTION_RE.match(lines[i]):
                kv = KEY_RE.match(lines[i])
                if kv and kv.group(1).strip() == key:
                    if value is not None and not replaced:
                        nl = "\r\n" if lines[i].endswith("\r\n") else "\n"
                        body.append(f"{key}={value}{nl}")
                        replaced = True
                else:
                    body.append(lines[i])
                i += 1
            if value is not None and not replaced:
                body.insert(0, f"{key}={value}\n")
            if any(ln.strip() for ln in body):
                out.append(header if header.endswith("\n") else header + "\n")
                out.extend(body)
            continue
        out.append(lines[i])
        i += 1

    if not handled and value is not None:
        if out and not out[-1].endswith("\n"):
            out[-1] += "\n"
        if out and out[-1].strip():
            out.append("\n")
        out.append(f"[{group}]\n")
        out.append(f"{key}={value}\n")

    _atomic_write_text(config_path.parent, config_path, "".join(out))


def _is_live_session_config(config_path: Path) -> bool:
    """Return True only when writing to the active session's real config root (never leak D-Bus notify from temp-HOME)."""
    if not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return False
    try:
        real_home = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
    except Exception:
        return False
    try:
        target_parent = config_path.parent.resolve()
    except OSError:
        return False
    return target_parent == real_home / ".config" or str(target_parent).startswith(str(real_home) + os.sep)


def write_ini_key(config_path: Path, group: str, key: str, value: str | None, key_type: str = "string", *, notify: bool = True) -> None:
    _ensure_chain_no_symlinks(config_path.parent, config_path, "INI config file")
    kwrite = shutil.which("kwriteconfig6") if notify else None
    if kwrite and is_kde_session() and _is_live_session_config(config_path):
        cmd = [kwrite, "--notify", "--file", str(config_path), "--group", group, "--key", key]
        if value is None:
            cmd.append("--delete")
        else:
            if key_type in ("bool", "int"):
                cmd.extend(["--type", key_type])
            cmd.append(str(value))
        try:
            subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if read_ini_key(config_path, group, key) != value:
        _rewrite_ini_key(config_path, group, key, value)


def _with_lock(fn):
    cfg_root, portal_script, lease_path, lock_path = _paths()
    _ensure_not_symlink(lock_path.parent.parent, "XDG_STATE_HOME")
    _ensure_not_symlink(lock_path.parent, "state directory")
    lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _ensure_not_symlink(lock_path, "lock file")
    fd = os.open(lock_path, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        return fn(cfg_root, portal_script, lease_path)


def enable_portal() -> dict:
    if not is_kde_session():
        return {"ok": True, "action": "portal", "skipped": True, "reason": "Non-KDE session; untouched"}

    def _run(cfg_root: Path, portal_script: Path, lease_path: Path) -> dict:
        _ensure_chain_no_symlinks(cfg_root, portal_script, "portal env script")
        _ensure_chain_no_symlinks(lease_path.parent, lease_path, "lease file")
        lease = _load_lease(lease_path)
        existing_p = lease.get("portal")
        live_bytes = portal_script.read_bytes() if portal_script.is_file() else None
        # Preserve prior original ONLY if live script still matches our previously applied SHA-256.
        if (isinstance(existing_p, dict) and live_bytes is not None
                and _sha256_bytes(live_bytes) == existing_p.get("appliedSha256")):
            prior_record = existing_p.get("original", {"existed": False, "content": "", "sha256": ""})
        elif live_bytes is not None:
            prior_record = {
                "existed": True,
                "content": live_bytes.decode("utf-8", errors="surrogateescape"),
                "sha256": _sha256_bytes(live_bytes),
            }
        else:
            prior_record = {"existed": False, "content": "", "sha256": ""}

        new_bytes = PORTAL_SCRIPT_CONTENT.encode("utf-8")
        _atomic_write_bytes(cfg_root, portal_script, new_bytes, mode=0o755)
        lease["portal"] = {
            "path": str(portal_script),
            "appliedSha256": _sha256_bytes(new_bytes),
            "original": prior_record,
        }
        _save_or_remove_lease(lease_path, lease)
        return {"ok": True, "action": "portal", "skipped": False, "portalEnabled": True, "path": str(portal_script)}

    return _with_lock(_run)


def enable_menu_chrome() -> dict:
    if not is_kde_session():
        return {"ok": True, "action": "menu-chrome", "skipped": True, "reason": "Non-KDE session; untouched"}

    def _run(cfg_root: Path, _portal_script: Path, lease_path: Path) -> dict:
        _ensure_not_symlink(cfg_root, "XDG_CONFIG_HOME")
        _ensure_chain_no_symlinks(lease_path.parent, lease_path, "lease file")
        for filename, *_ in MENU_CHROME_KEYS:
            _ensure_chain_no_symlinks(cfg_root, cfg_root / filename, f"INI file {filename}")

        lease = _load_lease(lease_path)
        chrome_lease = dict(lease.get("menuChrome") or {})
        applied_keys = []
        try:
            for filename, group, key, target_val, key_type in MENU_CHROME_KEYS:
                entry_id = f"{filename}:{group}:{key}"
                cfg_file = cfg_root / filename
                live_val = read_ini_key(cfg_file, group, key)
                prev = chrome_lease.get(entry_id)
                # Keep prior original ONLY when live value still matches our previously applied value;
                # otherwise record the user's intervening value as the new original.
                if isinstance(prev, dict) and live_val == prev.get("applied"):
                    original_val = prev.get("original")
                else:
                    original_val = live_val
                write_ini_key(cfg_file, group, key, target_val, key_type, notify=True)
                chrome_lease[entry_id] = {
                    "file": filename,
                    "group": group,
                    "key": key,
                    "type": key_type,
                    "original": original_val,
                    "applied": target_val,
                }
                applied_keys.append(entry_id)
        finally:
            lease["menuChrome"] = chrome_lease
            _save_or_remove_lease(lease_path, lease)
        return {"ok": True, "action": "menu-chrome", "skipped": False, "menuChromeEnabled": True, "keys": applied_keys}

    return _with_lock(_run)


def restore(*, portal: bool = True, menu_chrome: bool = True) -> dict:
    cfg_root, portal_script, lease_path, _lock_path = _paths()
    if lease_path.is_symlink() or not lease_path.is_file():
        return {
            "ok": True,
            "action": "restore",
            "portalRestored": False,
            "menuChromeRestored": [],
            "menuChromePreserved": [],
        }

    def _run(cfg: Path, p_script: Path, lp: Path) -> dict:
        lease = _load_lease(lp)
        portal_restored = False
        portal_preserved = False
        if portal and isinstance(lease.get("portal"), dict):
            _ensure_chain_no_symlinks(cfg, p_script, "portal env script")
            pinfo = lease["portal"]
            expected_sha = str(pinfo.get("appliedSha256", ""))
            if p_script.is_file():
                live_sha = _sha256_bytes(p_script.read_bytes())
                if live_sha == expected_sha:
                    orig = pinfo.get("original") or {}
                    if orig.get("existed"):
                        _atomic_write_text(cfg, p_script, str(orig.get("content", "")), mode=0o755)
                    else:
                        p_script.unlink(missing_ok=True)
                    portal_restored = True
                else:
                    portal_preserved = True
            lease["portal"] = None

        chrome_restored = []
        chrome_preserved = []
        if menu_chrome and isinstance(lease.get("menuChrome"), dict):
            _ensure_not_symlink(cfg, "XDG_CONFIG_HOME")
            for entry_id, info in list(lease["menuChrome"].items()):
                filename = str(info.get("file", ""))
                group = str(info.get("group", ""))
                key = str(info.get("key", ""))
                if not filename or "/" in filename or ".." in filename or not group or not key:
                    continue
                cfg_file = cfg / filename
                _ensure_chain_no_symlinks(cfg, cfg_file, f"INI file {filename}")
                live_val = read_ini_key(cfg_file, group, key)
                if live_val == info.get("applied"):
                    write_ini_key(cfg_file, group, key, info.get("original"), str(info.get("type", "string")), notify=True)
                    chrome_restored.append(entry_id)
                else:
                    chrome_preserved.append(entry_id)
            lease["menuChrome"] = {}

        _save_or_remove_lease(lp, lease)
        return {
            "ok": True,
            "action": "restore",
            "portalRestored": portal_restored,
            "portalPreserved": portal_preserved,
            "menuChromeRestored": chrome_restored,
            "menuChromePreserved": chrome_preserved,
        }

    return _with_lock(_run)


def status() -> dict:
    cfg_root, portal_script, lease_path, _lock_path = _paths()
    if lease_path.is_symlink():
        return {"ok": False, "error": f"Lease path is a symlink: {lease_path}"}
    lease = _load_lease(lease_path)
    pinfo = lease.get("portal")
    portal_active = False
    if isinstance(pinfo, dict) and portal_script.is_file() and not portal_script.is_symlink():
        portal_active = _sha256_bytes(portal_script.read_bytes()) == pinfo.get("appliedSha256")
    chrome_lease = lease.get("menuChrome") or {}
    chrome_active = bool(chrome_lease) and all(
        read_ini_key(cfg_root / str(v["file"]), str(v["group"]), str(v["key"])) == v.get("applied")
        for v in chrome_lease.values()
        if isinstance(v, dict) and v.get("file") and v.get("group") and v.get("key")
    )
    return {
        "ok": True,
        "kdeSession": is_kde_session(),
        "leaseActive": lease_path.is_file(),
        "portalEnabled": portal_active,
        "portalScript": str(portal_script),
        "menuChromeEnabled": chrome_active,
        "menuChromeKeys": sorted(chrome_lease.keys()),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "status",
            "enable-portal",
            "disable-portal",
            "enable-menu-chrome",
            "disable-menu-chrome",
            "enable-all",
            "restore",
        ),
    )
    args = parser.parse_args(argv)
    if args.action == "status":
        res = status()
    elif args.action == "enable-portal":
        res = enable_portal()
    elif args.action == "disable-portal":
        res = restore(portal=True, menu_chrome=False)
    elif args.action == "enable-menu-chrome":
        res = enable_menu_chrome()
    elif args.action == "disable-menu-chrome":
        res = restore(portal=False, menu_chrome=True)
    elif args.action == "enable-all":
        res = {"ok": True, "portal": enable_portal(), "menuChrome": enable_menu_chrome()}
    else:
        res = restore(portal=True, menu_chrome=True)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        raise SystemExit(1)
