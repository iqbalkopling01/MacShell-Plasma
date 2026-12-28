#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Opt-in, user-scoped readable wallpaper staging helper for MacShell's SDDM Qt 6 theme.

Hard boundaries:
- Strictly user-scoped under $XDG_DATA_HOME/macshell-plasma-sddm/ (sibling outside install.py's managed data tree).
- NEVER touches PAM, KScreenLocker, /etc/sddm*, /usr/share/sddm*, or systemd services.
- KDE-guarded: clean no-op outside KDE sessions (Niri/Hyprland untouched).
- Compare-and-swap (CAS) lease: restore removes only files inside the staging dir whose SHA-256 still matches the lease.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
MAX_WALLPAPER_BYTES = 32 * 1024 * 1024


def kde_session_active() -> bool:
    if os.environ.get("MACSHELL_NESTED_REFRACTION") == "1" or os.environ.get("WAYLAND_DISPLAY") == "macshell-refraction-nested":
        return False
    return "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper().split(":")


def _xdg_abs_dir(env_name: str, fallback_rel: str) -> Path:
    raw = os.environ.get(env_name, "").strip()
    if raw:
        candidate = Path(raw)
        if candidate.is_absolute():
            return candidate
    return Path.home() / fallback_rel


def _staging_dir() -> Path:
    return _xdg_abs_dir("XDG_DATA_HOME", ".local/share") / "macshell-plasma-sddm"


def _lease_path() -> Path:
    return _xdg_abs_dir("XDG_STATE_HOME", ".local/state") / "macshell-plasma" / "sddm-wallpaper-lease.json"


def _ensure_not_symlink(path: Path, label: str) -> None:
    if path.is_symlink():
        raise ValueError(f"Refusing to follow symlink at {label}: {path}")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write_bytes(dest: Path, data: bytes, mode: int) -> None:
    _ensure_not_symlink(dest.parent, "parent directory")
    _ensure_not_symlink(dest, "destination file")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.tmp.{os.getpid()}.{secrets.token_hex(6)}")
    try:
        with tmp.open("xb") as fh:
            fh.write(data)
        os.chmod(tmp, mode)
        tmp.replace(dest)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _atomic_write_json(dest: Path, payload: dict) -> None:
    _atomic_write_bytes(dest, (json.dumps(payload, indent=2) + "\n").encode("utf-8"), 0o600)


def _load_lease() -> dict | None:
    lp = _lease_path()
    if lp.is_symlink() or not lp.is_file():
        return None
    try:
        data = json.loads(lp.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _is_contained_regular_file(target: Path, staging: Path) -> bool:
    if not str(target) or target.is_symlink():
        return False
    return target.parent == staging and target.is_file()


def sync_wallpaper(source: str | Path, appearance: str = "dark") -> dict:
    """Stage a readable copy of `source` under the user's XDG data directory for manual SDDM theme use."""
    if not kde_session_active():
        return {"ok": True, "skipped": True, "reason": "Not a KDE session; no-op outside KDE."}

    app_mode = str(appearance or "dark").strip().lower()
    if app_mode not in ("dark", "light"):
        raise ValueError("appearance must be 'dark' or 'light'")

    src_path = Path(source).expanduser()
    if not src_path.exists():
        raise FileNotFoundError(f"Wallpaper file does not exist: {src_path}")
    resolved = src_path.resolve(strict=True)
    if not resolved.is_file():
        raise ValueError("Wallpaper source must be a regular file")
    ext = resolved.suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported wallpaper extension '{ext}'; allowed: {sorted(ALLOWED_EXTENSIONS)}")

    with resolved.open("rb") as fh:
        raw_bytes = fh.read(MAX_WALLPAPER_BYTES + 1)
    if len(raw_bytes) == 0 or len(raw_bytes) > MAX_WALLPAPER_BYTES:
        raise ValueError(f"Wallpaper size must be between 1 and {MAX_WALLPAPER_BYTES} bytes")

    staging = _staging_dir()
    _ensure_not_symlink(staging, "staging directory")
    staging.mkdir(parents=True, exist_ok=True)
    _ensure_not_symlink(staging, "staging directory")
    try:
        os.chmod(staging, 0o755)
    except OSError:
        pass

    lp = _lease_path()
    _ensure_not_symlink(lp.parent, "lease directory")
    _ensure_not_symlink(lp, "lease file")

    # Clean up any previous lease-owned wallpaper inside staging if the extension changed.
    prev = _load_lease()
    staged_wall = staging / f"wallpaper{ext}"
    if prev and prev.get("stagedWallpaper") and prev["stagedWallpaper"] != str(staged_wall):
        old_wall = Path(prev["stagedWallpaper"])
        if _is_contained_regular_file(old_wall, staging) and prev.get("wallpaperSha256") == _sha256_file(old_wall):
            old_wall.unlink(missing_ok=True)

    _atomic_write_bytes(staged_wall, raw_bytes, 0o644)
    wall_sha = hashlib.sha256(raw_bytes).hexdigest()

    staged_conf = staging / "theme.conf.user"
    conf_text = (
        "# User-scoped SDDM theme configuration staged by MacShell Plasma.\n"
        "# Nothing system-wide was modified; copy or reference manually if desired.\n"
        "[General]\n"
        f"background={staged_wall}\n"
        f"appearance={app_mode}\n"
    )
    conf_bytes = conf_text.encode("utf-8")
    _atomic_write_bytes(staged_conf, conf_bytes, 0o644)
    conf_sha = hashlib.sha256(conf_bytes).hexdigest()

    lease = {
        "schemaVersion": 1,
        "source": str(resolved),
        "appearance": app_mode,
        "stagedWallpaper": str(staged_wall),
        "wallpaperSha256": wall_sha,
        "stagedConfig": str(staged_conf),
        "configSha256": conf_sha,
    }
    _atomic_write_json(lp, lease)
    return {
        "ok": True,
        "skipped": False,
        "stagedWallpaper": str(staged_wall),
        "stagedConfig": str(staged_conf),
        "appearance": app_mode,
        "systemModified": False,
    }


def status() -> dict:
    lease = _load_lease()
    if not lease:
        return {"ok": True, "staged": False, "systemModified": False}
    raw_wall = str(lease.get("stagedWallpaper", "")).strip()
    raw_conf = str(lease.get("stagedConfig", "")).strip()
    staging = _staging_dir()
    wall = Path(raw_wall) if raw_wall else None
    conf = Path(raw_conf) if raw_conf else None
    staged = bool(
        wall and conf
        and _is_contained_regular_file(wall, staging)
        and _is_contained_regular_file(conf, staging)
    )
    return {
        "ok": True,
        "staged": staged,
        "stagedWallpaper": raw_wall,
        "stagedConfig": raw_conf,
        "appearance": lease.get("appearance", "dark"),
        "systemModified": False,
    }


def restore_staged() -> dict:
    """Compare-and-swap removal of user-scoped staged SDDM files still owned by MacShell."""
    if not kde_session_active():
        return {"ok": True, "restored": False, "skipped": True}
    lease = _load_lease()
    if not lease:
        return {"ok": True, "restored": False, "removed": []}
    staging = _staging_dir()
    removed = []
    for path_key, sha_key in (("stagedWallpaper", "wallpaperSha256"), ("stagedConfig", "configSha256")):
        raw_p = str(lease.get(path_key, "")).strip()
        expected_sha = str(lease.get(sha_key, "")).strip()
        if not raw_p or not expected_sha:
            continue
        target = Path(raw_p)
        if _is_contained_regular_file(target, staging) and _sha256_file(target) == expected_sha:
            target.unlink(missing_ok=True)
            removed.append(str(target))
    if staging.exists() and not staging.is_symlink():
        try:
            staging.rmdir()
        except OSError:
            pass
    lp = _lease_path()
    if not lp.is_symlink():
        lp.unlink(missing_ok=True)
    return {"ok": True, "restored": bool(removed), "removed": removed, "systemModified": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sync_p = sub.add_parser("sync", help="Stage a readable wallpaper under XDG_DATA_HOME for SDDM")
    sync_p.add_argument("source", help="Path to wallpaper image (.svg/.png/.jpg/.webp)")
    sync_p.add_argument("--appearance", choices=["dark", "light"], default="dark")
    sub.add_parser("status", help="Inspect current user-scoped SDDM staging state")
    sub.add_parser("restore", help="Remove MacShell-owned staged files (CAS)")
    args = parser.parse_args(argv)
    if args.cmd == "sync":
        out = sync_wallpaper(args.source, appearance=args.appearance)
    elif args.cmd == "status":
        out = status()
    else:
        out = restore_staged()
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        raise SystemExit(1)
