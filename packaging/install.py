#!/usr/bin/env python3
"""Transactional, offline, per-user installer for the Plasma port.

Only fixed MacShellPlasma destinations are managed. The original contents of
every overwritten destination are retained until uninstall restores them.
Updates take another backup while keeping the original restore point.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import stat
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid

sys.dont_write_bytecode = True
import macshell_plasma as launcher


SCHEMA = 1

# Public, portable runtime documentation only. Local device reports and recovery
# transcripts belong to private audit storage, not every installed copy.
PUBLIC_DOCS = (
    "LICENSE", "THIRD_PARTY_NOTICES.md", "PUBLIC_EXPORT.md", "README.md",
    "AUTHORS.md", "CONTRIBUTING.md", "SECURITY.md", "INSTALLATION.md", "UNINSTALL.md", "TROUBLESHOOTING.md", "ROADMAP.md",
    "PORT-VERSION", "CHANGELOG.md",
    "LOCKSCREEN.md", "LOGIN_MANAGER.md", "ARCHITECTURE.md", "COMPATIBILITY.md", "FEATURE_MATRIX.md",
    "ARCHITECTURE_DECISION.md", "VALIDATION.md", "BENCHMARK.md",
    "GLASS_RENDERING.md", "APPEARANCE_INTEGRATION.md", "SESSION_ISOLATION.md",
    "RELEASE_CHECKLIST.md", "APPMENU_INTEGRATION.md", "DOLPHIN_PROFILE.md", "CSD_INTEGRATION.md",
)


def fingerprint(path: Path) -> str | None:
    """Hash contents, modes and link identities without following symlinks."""
    if not exists(path):
        return None
    digest = hashlib.sha256()
    def visit(item: Path, relative: str):
        mode = item.lstat().st_mode
        digest.update(json.dumps([relative, stat.S_IFMT(mode), stat.S_IMODE(mode)]).encode())
        if stat.S_ISLNK(mode):
            digest.update(os.readlink(item).encode())
        elif stat.S_ISDIR(mode):
            for child in sorted(item.iterdir()):
                visit(child, relative + "/" + child.name)
        elif stat.S_ISREG(mode):
            with item.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
        else:
            raise RuntimeError(f"Unsupported installed file type: {item.name}")
    visit(path, "")
    return digest.hexdigest()


def require_unchanged(path: Path, expected: str | None) -> None:
    if fingerprint(path) != expected:
        raise RuntimeError(f"Destination changed during transaction: {path}. Retry after stopping its writer.")



def absolute_path(value: Path) -> Path:
    # Do not resolve the final component: an existing symlink is backed up and
    # replaced as a symlink, never followed to overwrite its referent.
    return Path(os.path.abspath(value.expanduser()))


def locations() -> dict[str, Path]:
    config = absolute_path(launcher.xdg_path("XDG_CONFIG_HOME", ".config"))
    data = absolute_path(launcher.xdg_path("XDG_DATA_HOME", ".local/share"))
    state = absolute_path(launcher.xdg_path("XDG_STATE_HOME", ".local/state"))
    bindir = absolute_path(Path.home() / ".local/bin")
    return {
        "qml": config / "quickshell/MacShellPlasma",
        "data": data / "macshell-plasma",
        "launcher": bindir / "macshell-plasma",
        "service-launcher": bindir / "macshell-plasma-service",
        "autostart": config / "autostart/macshell-plasma.desktop",
        "settings": config / "macshell-plasma",
        "state": state / "macshell-plasma",
    }


def exists(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif exists(path):
        path.unlink()


def copy_item(source: Path, target: Path) -> None:
    if source.is_symlink():
        target.symlink_to(os.readlink(source), target_is_directory=source.is_dir())
    elif source.is_dir():
        shutil.copytree(source, target, symlinks=True)
    else:
        shutil.copy2(source, target, follow_symlinks=False)


def write_json(path: Path, value: object) -> None:
    temporary = path.with_name(path.name + ".new-" + uuid.uuid4().hex)
    try:
        with temporary.open("x") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.chmod(0o600)
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def load_manifest(paths: dict[str, Path]) -> dict | None:
    file = paths["state"] / "install.json"
    if not file.exists():
        return None
    if file.is_symlink():
        raise RuntimeError("Manifest instalasi tidak boleh berupa symlink.")
    try:
        manifest = json.loads(file.read_text())
    except (OSError, ValueError) as error:
        raise RuntimeError(f"Manifest instalasi tidak terbaca: {error}") from error
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA or not isinstance(manifest.get("managed"), dict):
        raise RuntimeError("Format manifest instalasi tidak dikenali.")
    allowed = {"qml", "data", "launcher", "service-launcher", "autostart"}
    for key, entry in manifest["managed"].items():
        if key not in allowed or not isinstance(entry, dict) or entry.get("target") != str(paths[key]):
            raise RuntimeError("Manifest tidak cocok dengan lokasi XDG saat ini. Gunakan lingkungan instalasi yang sama.")
        original = entry.get("original")
        if original is not None:
            if not isinstance(original, str):
                raise RuntimeError("Lokasi backup dalam manifest tidak valid.")
            relative = Path(original)
            if relative.is_absolute() or ".." in relative.parts or len(relative.parts) != 3 or relative.parts[0] != "backups" or relative.parts[-1] != key:
                raise RuntimeError("Lokasi backup dalam manifest tidak valid.")
            backup = paths["state"] / relative
            # The backup itself may legitimately be an original symlink.
            if backup.parent.is_symlink() or not exists(backup):
                raise RuntimeError(f"Backup asli tidak tersedia: {backup}")
    return manifest


@contextmanager
def installation_lock(paths: dict[str, Path]):
    state = paths["state"]
    if state.is_symlink():
        raise RuntimeError("Direktori state MacShell Plasma tidak boleh berupa symlink.")
    if (state / "backups").is_symlink():
        raise RuntimeError("Direktori backup MacShell Plasma tidak boleh berupa symlink.")
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (state / "install.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("Instalasi MacShell Plasma lain sedang berjalan.") from error
        yield


def wrapper(paths: dict[str, Path], *, service: bool = False) -> str:
    exported = {
        "MACSHELL_PLASMA_DATA_DIR": str(paths["data"]),
        "MACSHELL_PLASMA_QML_DIR": str(paths["qml"]),
        "MACSHELL_PLASMA_CONFIG_DIR": str(paths["settings"]),
        "MACSHELL_PLASMA_BRIDGE": str(paths["data"] / "backend/macshell-plasma-bridge"),
        "MACSHELL_PLASMA_SERVICE": str(paths["data"] / "scripts/plasma-service"),
    }
    lines = ["#!/bin/sh", "set -eu"]
    lines.extend(f"export {key}={shlex.quote(value)}" for key, value in exported.items())
    if service:
        lines.append(f"exec sh {shlex.quote(str(paths['data'] / 'scripts/plasma-service'))} \"$@\"")
    else:
        lines.append(f"exec python3 {shlex.quote(str(paths['data'] / 'packaging/macshell_plasma.py'))} \"$@\"")
    return "\n".join(lines) + "\n"


def desktop_exec(path: Path) -> str:
    # The desktop entry parser consumes escapes before Exec is parsed. Its
    # field-code expansion also requires a doubled literal percent sign.
    value = str(path).replace("%", "%%")
    for character in ("\\", '"', "`", "$"):
        value = value.replace(character, "\\" + character)
    value = value.replace("\\", "\\\\")
    return '"' + value + '" start'


def source_info(source: Path) -> dict[str, object]:
    commit = None
    try:
        result = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=3, check=False)
        if result.returncode == 0:
            commit = result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    version_file = source / "MacShell/VERSION"
    return {
        "port": "MacShell Plasma",
        "port_version": launcher.port_version(source),
        "upstream": "https://github.com/0-ss/MacShell",
        "source_commit": commit,
        "upstream_version": version_file.read_text().strip() if version_file.is_file() else None,
        "installed_at": datetime.now(timezone.utc).isoformat(),
    }


def verify_source(source: Path) -> None:
    for file in (
        "MacShell/shell.qml", "backend/macshell-plasma-bridge", "kwin/main.js",
        "integrations/plasma_services.py", "scripts/plasma-service",
        "packaging/macshell_plasma.py", "packaging/install.py", "LICENSE",
    ):
        if not (source / file).is_file():
            raise RuntimeError(f"Source port belum lengkap: {source / file}")


def prepare_component(key: str, source: Path, staged: Path, paths: dict[str, Path], info: dict) -> None:
    ignored = shutil.ignore_patterns("__pycache__", "*.pyc", ".git", ".DS_Store")
    if key == "qml":
        shutil.copytree(source / "MacShell", staged, symlinks=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "macshell-update", "macshell.lua"))
    elif key == "data":
        staged.mkdir()
        for folder in ("backend", "kwin", "integrations", "packaging"):
            shutil.copytree(source / folder, staged / folder, symlinks=True, ignore=ignored)
        for folder in ("themes", "newthemes"):
            if (source / folder).is_dir():
                shutil.copytree(source / folder, staged / folder, ignore=ignored)
        for file in ("renderer-disable.sh", "renderer-rollback.sh"):
            if (source / file).is_file():
                shutil.copy2(source / file, staged / file)
        renderer_source = source / "effects/macshell-refraction"
        if renderer_source.is_dir():
            renderer_target = staged / "effects/macshell-refraction"
            renderer_target.mkdir(parents=True)
            for file in ("CMakeLists.txt", "refraction.cpp", "metadata.json", "LICENSE", "README.md"):
                if not (renderer_source / file).is_file():
                    raise RuntimeError(f"Selected effect source is incomplete: {file}")
                shutil.copy2(renderer_source / file, renderer_target / file)
        (staged / "scripts").mkdir()
        for script in sorted((source / "scripts").glob("plasma-*")):
            copy_item(script, staged / "scripts" / script.name)
        for file in PUBLIC_DOCS:
            if (source / file).is_file():
                shutil.copy2(source / file, staged / file)
        write_json(staged / "SOURCE.json", info)
        for executable in (staged / "backend/macshell-plasma-bridge", staged / "scripts/plasma-service"):
            executable.chmod(executable.stat().st_mode | 0o111)
    elif key in {"launcher", "service-launcher"}:
        staged.write_text(wrapper(paths, service=key == "service-launcher"))
        staged.chmod(0o755)
    elif key == "autostart":
        staged.write_text("[Desktop Entry]\nType=Application\nName=MacShell Plasma\n"
                          "Comment=MacShell menu bar and Dock for Plasma Wayland\n"
                          f"Exec={desktop_exec(paths['launcher'])}\n"
                          "Terminal=false\nOnlyShowIn=KDE;\nX-KDE-autostart-phase=2\n")
    else:
        raise RuntimeError(f"Komponen tidak dikenal: {key}")


def assert_not_running() -> None:
    if launcher.running_identity(launcher.Paths.discover()):
        raise RuntimeError("Hentikan sesi port dengan macshell-plasma stop sebelum memasang atau menghapus.")


def install(source: Path, paths: dict[str, Path], *, autostart: bool = False, dry_run: bool = False) -> None:
    verify_source(source)
    current = load_manifest(paths)
    keys = ["qml", "data", "launcher", "service-launcher"]
    if autostart or current and "autostart" in current["managed"]:
        keys.append("autostart")
    if dry_run:
        print("Rencana instalasi lokal. Belum ada berkas yang diubah.")
        for key in keys:
            print(f"{key}: {paths[key]}")
        print("Autostart: " + ("aktif" if "autostart" in keys else "tidak diubah"))
        return
    assert_not_running()
    with installation_lock(paths):
        # Reload after acquiring the lock, before creating the transaction.
        current = load_manifest(paths)
        transaction = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        backup = paths["state"] / "backups" / transaction
        stages: dict[str, tuple[Path, Path]] = {}
        replaced: list[tuple[Path, Path | None]] = []
        info = source_info(source)
        if current:
            # A volatile timestamp must not make identical installs differ.
            info["installed_at"] = current.get("installed_at", info["installed_at"])
        managed = dict(current["managed"]) if current else {}
        observed: dict[str, str | None] = {}
        try:
            assert_not_running()
            for key in keys:
                target = paths[key]
                target.parent.mkdir(parents=True, exist_ok=True)
                stage_root = Path(tempfile.mkdtemp(prefix=".macshell-plasma-stage-", dir=target.parent))
                staged = stage_root / "new"
                stages[key] = (stage_root, staged)
                prepare_component(key, source, staged, paths, info)
                observed[key] = fingerprint(target)
            if current and all(observed[key] == fingerprint(stages[key][1]) for key in keys):
                print("MacShell Plasma already matches this source; no update or backup needed.")
                return
            backup.mkdir(parents=True, mode=0o700)
            if current:
                write_json(backup / "install.json", current)
            for key in keys:
                target = paths[key]
                has_original = exists(target)
                if has_original:
                    copy_item(target, backup / key)
                    require_unchanged(backup / key, observed[key])
                require_unchanged(target, observed[key])
                if key not in managed:
                    managed[key] = {"target": str(target), "original": f"backups/{transaction}/{key}" if has_original else None}
            for key in keys:
                target = paths[key]
                stage_root, staged = stages[key]
                require_unchanged(target, observed[key])
                old = stage_root / "previous" if exists(target) else None
                if old:
                    target.replace(old)
                replaced.append((target, old))
                staged.replace(target)
            write_json(paths["state"] / "install.json", {"schema": SCHEMA, "transaction": transaction, "managed": managed, **info})
        except BaseException:
            for target, old in reversed(replaced):
                remove(target)
                if old and exists(old):
                    old.replace(target)
            raise
        finally:
            for stage_root, _ in stages.values():
                remove(stage_root)
    print("MacShell Plasma terpasang dari source lokal.")
    print("Periksa: " + str(paths["launcher"]) + " doctor")
    print("Jalankan: " + str(paths["launcher"]) + " start")
    print("Backup: " + str(backup))
    print("Autostart: " + ("aktif" if "autostart" in keys else "tidak diaktifkan"))


def uninstall(paths: dict[str, Path], *, dry_run: bool = False) -> None:
    current = load_manifest(paths)
    if not current:
        print("Tidak ada instalasi MacShell Plasma yang tercatat.")
        return
    if dry_run:
        print("Rencana uninstall. Belum ada berkas yang diubah.")
        for key, entry in current["managed"].items():
            print(("Pulihkan: " if entry["original"] else "Hapus instalasi: ") + str(paths[key]))
        print("Pengaturan dan backup tetap tersedia.")
        return
    assert_not_running()
    helper = paths["data"] / "integrations/plasma_shortcuts.py"
    lease = paths["state"].parent / "macshell-plasma-shortcuts/lease.json"
    if helper.is_file() and lease.is_file():
        recovery_env = dict(os.environ, XDG_CONFIG_HOME=str(paths["settings"].parent), XDG_STATE_HOME=str(paths["state"].parent))
        subprocess.run([sys.executable, str(helper), "restore"], env=recovery_env, check=True)
    csd_helper = paths["data"] / "integrations/csd.py"
    csd_state = paths["settings"] / "csd-state.json"
    csd_assets = paths["settings"] / "csd-assets.json"
    if csd_helper.is_file() and (csd_state.is_file() or csd_assets.is_file()):
        csd_env = dict(os.environ,
                       XDG_CONFIG_HOME=str(paths["settings"].parent),
                       XDG_DATA_HOME=str(paths["data"].parent),
                       MACSHELL_PLASMA_CONFIG_DIR=str(paths["settings"]))
        subprocess.run([sys.executable, str(csd_helper), "cleanup"], env=csd_env, check=False)
    osd_helper = paths["data"] / "integrations/osd_policy.py"
    osd_lease = paths["state"] / "osd-lease.json"
    if osd_helper.is_file() and osd_lease.is_file():
        osd_env = dict(os.environ,
                       XDG_CONFIG_HOME=str(paths["settings"].parent),
                       XDG_STATE_HOME=str(paths["state"].parent),
                       MACSHELL_PLASMA_CONFIG_DIR=str(paths["settings"]))
        subprocess.run([sys.executable, str(osd_helper), "restore"], env=osd_env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    wp_helper = paths["data"] / "integrations/plasma_services.py"
    wp_lease = paths["state"] / "wallpaper-lease.json"
    if wp_helper.is_file() and wp_lease.is_file():
        wp_env = dict(os.environ,
                      XDG_CONFIG_HOME=str(paths["settings"].parent),
                      XDG_STATE_HOME=str(paths["state"].parent),
                      MACSHELL_PLASMA_CONFIG_DIR=str(paths["settings"]))
        subprocess.run([sys.executable, str(wp_helper), "wallpaper", "--restore"], env=wp_env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    pmc_helper = paths["data"] / "integrations/portal_menu_consistency.py"
    pmc_lease = paths["state"] / "portal-menu-lease.json"
    if pmc_helper.is_file() and pmc_lease.is_file():
        pmc_env = dict(os.environ,
                       XDG_CONFIG_HOME=str(paths["settings"].parent),
                       XDG_STATE_HOME=str(paths["state"].parent))
        subprocess.run([sys.executable, str(pmc_helper), "restore"], env=pmc_env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    with installation_lock(paths):
        current = load_manifest(paths)
        if not current:
            return
        # Retain current trees before restoring originals. They may contain
        # user edits made after installation, and are never discarded by cleanup.
        recovery = paths["state"] / "backups" / ("uninstall-" + uuid.uuid4().hex)
        recovery.mkdir(parents=True, mode=0o700)
        write_json(recovery / "install.json", current)
        observed: dict[str, str | None] = {}
        stages: dict[str, tuple[Path, Path | None]] = {}
        replaced: list[tuple[Path, Path | None]] = []
        try:
            assert_not_running()
            for key, entry in current["managed"].items():
                target = paths[key]
                observed[key] = fingerprint(target)
                if exists(target):
                    copy_item(target, recovery / key)
                    require_unchanged(recovery / key, observed[key])
                require_unchanged(target, observed[key])
                target.parent.mkdir(parents=True, exist_ok=True)
                stage_root = Path(tempfile.mkdtemp(prefix=".macshell-plasma-uninstall-", dir=target.parent))
                restored = stage_root / "restored" if entry["original"] else None
                stages[key] = (stage_root, restored)
                if restored:
                    copy_item(paths["state"] / entry["original"], restored)
            for key, (stage_root, restored) in stages.items():
                target = paths[key]
                require_unchanged(target, observed[key])
                old = stage_root / "installed" if exists(target) else None
                if old:
                    target.replace(old)
                replaced.append((target, old))
                if restored:
                    restored.replace(target)
            history = paths["state"] / ("uninstalled-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8] + ".json")
            (paths["state"] / "install.json").replace(history)
        except BaseException:
            for target, old in reversed(replaced):
                remove(target)
                if old and exists(old):
                    old.replace(target)
            raise
        finally:
            for stage_root, _ in stages.values():
                remove(stage_root)
    print("MacShell Plasma dihapus. Berkas yang ada sebelum instalasi dipulihkan.")
    print("Pre-uninstall files retained: " + str(recovery))
    print("Pengaturan tetap tersedia: " + str(paths["settings"]))
    print("Backup tetap tersedia: " + str(paths["state"] / "backups"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Installer lokal MacShell Plasma. Tidak memasang paket atau mengubah konfigurasi KDE.")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--uninstall", action="store_true", help="hapus port dan pulihkan berkas sebelum instalasi")
    actions.add_argument("--doctor", action="store_true", help="periksa dependensi tanpa mengubah sistem")
    parser.add_argument("--dry-run", action="store_true", help="tampilkan rencana tanpa menulis berkas")
    parser.add_argument("--autostart", action="store_true", help="aktifkan autostart pada sesi KDE pengguna ini")
    parser.add_argument("--json", action="store_true", help="keluaran doctor dalam JSON")
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parent.parent, help="direktori source lokal")
    args = parser.parse_args(argv)
    if args.autostart and (args.uninstall or args.doctor):
        parser.error("--autostart hanya berlaku saat instalasi")
    if args.json and not args.doctor:
        parser.error("--json memerlukan --doctor")
    if args.doctor:
        return launcher.main(["doctor", *(["--json"] if args.json else [])])
    if os.geteuid() == 0 and not args.dry_run:
        raise RuntimeError("Jalankan sebagai pengguna biasa, tanpa sudo.")
    paths = locations()
    if args.uninstall:
        uninstall(paths, dry_run=args.dry_run)
    else:
        install(absolute_path(args.source), paths, autostart=args.autostart, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError) as error:
        print(f"MacShell Plasma: {error}", file=sys.stderr)
        raise SystemExit(1)
