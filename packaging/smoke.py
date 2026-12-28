#!/usr/bin/env python3
"""Smoke test the actual port source without installing into the real HOME."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def checked(command: list[str], environment: dict[str, str]) -> subprocess.CompletedProcess:
    result = subprocess.run(command, env=environment, capture_output=True, text=True, check=False, timeout=45)
    if result.returncode:
        raise RuntimeError("Command failed: " + " ".join(command) + "\n" + result.stdout + result.stderr)
    return result


def check_qml_bytecode(executable: Path, files: list[Path]) -> int:
    """Compile real QML bindings without pretending to load unavailable modules."""
    with tempfile.TemporaryDirectory(prefix="macshell-qml-bytecode-") as temp:
        output = Path(temp)
        # This is the failure that qmllint's syntax-only pass missed in 0.1.1.
        # Ask the actual Qt compiler to reject it before trusting the gate.
        regression = output / "DuplicateHandler.qml"
        regression.write_text(
            "import QtQuick\n"
            "QtObject {\n"
            "    property bool windowCapture: false\n"
            "    onWindowCaptureChanged: if (windowCapture) windowCapture = false\n"
            "    onWindowCaptureChanged: {}\n"
            "}\n"
        )
        environment = os.environ.copy()
        environment["LC_ALL"] = "C.UTF-8"
        rejected = subprocess.run(
            [str(executable), "--only-bytecode", "-o", str(output / "regression.qmlc"), str(regression)],
            env=environment, capture_output=True, text=True, timeout=20, check=False,
        )
        if rejected.returncode == 0 or "Property value set multiple times" not in rejected.stdout + rejected.stderr:
            print("FAIL: Qt bytecode compiler did not reject the duplicate-handler regression as expected.", file=sys.stderr)
            print(rejected.stdout + rejected.stderr, file=sys.stderr)
            return 1
        print("PASS: actual Qt bytecode compiler rejects the duplicate signal-handler regression.")

        failures = 0
        for index, path in enumerate(files):
            result = subprocess.run(
                [str(executable), "--only-bytecode", "-o", str(output / f"{index}-{path.name}c"), str(path)],
                env=environment, capture_output=True, text=True, timeout=20, check=False,
            )
            if result.returncode:
                failures += 1
                print(result.stdout + result.stderr, file=sys.stderr)
        if failures:
            print(f"FAIL: {failures} of {len(files)} QML files failed Qt bytecode compilation.", file=sys.stderr)
            return 1
        print(f"PASS: all {len(files)} actual QML files compile to Qt bytecode, including property and signal-handler bindings.")
        print("LIMIT: bytecode compilation does not load Quickshell modules or prove live rendering and interactions.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qmllint", type=Path, help="optional Qt 6 qmllint executable, syntax only")
    parser.add_argument("--qmlcachegen", type=Path, help="optional Qt 6 qmlcachegen executable for real bytecode/binding compilation")
    args = parser.parse_args()
    source = Path(__file__).resolve().parent.parent
    files = sorted((source / "MacShell").rglob("*.qml")) + sorted((source / "themes/sddm-macshell").rglob("*.qml"))
    if args.qmllint:
        result = subprocess.run([str(args.qmllint), "--ignore-settings", "--only-explicit-categories",
                                 "--syntax", "error", "--syntax.duplicate-ids", "error", *map(str, files)],
                                capture_output=True, text=True, timeout=60, check=False)
        if result.returncode:
            print(result.stdout + result.stderr, file=sys.stderr)
            return result.returncode
        print(f"PASS: {len(files)} QML files parse with duplicate-ID checking. Runtime types were not checked.")
    else:
        print("SKIP: QML syntax check, supply --qmllint to enable it.")

    if args.qmlcachegen:
        result = check_qml_bytecode(args.qmlcachegen, files)
        if result:
            return result
    else:
        print("SKIP: QML bytecode/binding compilation, supply --qmlcachegen to enable it.")

    with tempfile.TemporaryDirectory(prefix="macshell-plasma-smoke-") as temp:
        base = Path(temp)
        home = base / "home with spaces"
        home.mkdir()
        runtime = base / "runtime"
        runtime.mkdir(mode=0o700)
        isolated_session_vars = {
            "DBUS_SESSION_BUS_ADDRESS", "WAYLAND_DISPLAY", "DISPLAY",
            "XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "XDG_SESSION_TYPE", "KDE_FULL_SESSION",
        }
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith("MACSHELL_PLASMA_") and key not in isolated_session_vars}
        environment.update({"HOME": str(home), "XDG_CONFIG_HOME": str(home / "config"),
                            "XDG_DATA_HOME": str(home / "data"), "XDG_STATE_HOME": str(home / "state"),
                            "XDG_RUNTIME_DIR": str(runtime)})
        checked(["sh", str(source / "install-plasma.sh"), "--autostart"], environment)
        executable = home / ".local/bin/macshell-plasma"
        result = subprocess.run([str(executable), "doctor", "--json"], env=environment, capture_output=True,
                                text=True, timeout=45, check=False)
        report = json.loads(result.stdout)
        checks = {check["name"]: check for check in report["checks"]}
        if checks["qml-entry"]["status"] != "ok" or checks["bridge-files"]["status"] != "ok":
            raise RuntimeError("Installed doctor could not discover the installed source")
        if report["ready"]:
            raise RuntimeError("A fresh isolated runtime directory should not be a live Plasma session")
        checked([str(home / ".local/bin/macshell-plasma-service"), "--help"], environment)
        manifest = json.loads((home / "state/macshell-plasma/install.json").read_text())
        if len(manifest["managed"]) != 5:
            raise RuntimeError("Autostart installation did not record all expected paths")
        checked([str(executable), "uninstall"], environment)
        for entry in manifest["managed"].values():
            path = Path(entry["target"])
            if path.exists() or path.is_symlink():
                raise RuntimeError("Uninstall left a managed path behind: " + str(path))
        print("PASS: actual source install, installed doctor, native helper entry point, and installed uninstall.")
        print("PASS: all five managed paths removed. All writes were inside a temporary HOME.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
