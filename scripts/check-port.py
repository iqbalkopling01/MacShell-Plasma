#!/usr/bin/env python3
"""Run reproducible checks without installing into the user's desktop session."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import subprocess
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qmllint", help="Qt 6 qmllint executable for syntax and duplicate IDs")
    parser.add_argument("--qmlcachegen", help="Qt 6 qmlcachegen executable for bytecode and binding compilation")
    parser.add_argument("--qt-pythonpath", help="optional PySide6 installation for isolated window-model test")
    parser.add_argument("--report", type=Path, help="write the exact combined output to this file")
    options = parser.parse_args()
    source = Path(__file__).resolve().parent.parent
    env = os.environ.copy()
    checks = [
        ("Python bridge tests", [sys.executable, "-m", "unittest", "discover", "-s", "backend/tests", "-v"], env),
        ("Native service transport tests (mocked KDE)", [sys.executable, "-m", "unittest", "discover", "-s", "integrations", "-p", "test_*.py", "-v"], env),
        ("Installer and process supervisor tests", [sys.executable, "-m", "unittest", "discover", "-s", "packaging/tests", "-v"], env),
    ]
    if shutil.which("node"):
        checks += [
            ("Dock identity and duplicate window-cell regression", ["node", "backend/tests/dock_identity.test.cjs"], env),
            ("Dock visibility and busy-overlap regression", ["node", "backend/tests/dock_visibility.test.cjs"], env),
            ("KWin JavaScript contract (mocked KWin)", ["node", "kwin/tests/bridge.test.cjs"], env),
            ("QML adapter JavaScript contract (model stand-ins)", ["node", "backend/tests/qml_adapter.test.cjs"], env),
            ("Control Center JavaScript contract", ["node", "backend/tests/control_center.test.cjs"], env),
            ("Liquid Glass morphing and P0.3 surface contract", ["node", "backend/tests/glass_morph.test.cjs"], env),
            ("Window Tiling and Stage Manager contract", ["node", "backend/tests/window_tiling.test.cjs"], env),
            ("Desktop Widgets P2.3 contract", ["node", "backend/tests/widgets.test.cjs"], env),
        ]
    smoke = [sys.executable, "packaging/smoke.py"]
    if options.qmllint:
        smoke += ["--qmllint", options.qmllint]
    if options.qmlcachegen:
        smoke += ["--qmlcachegen", options.qmlcachegen]
    checks.append(("Actual source installation and optional QML syntax/bytecode compilation", smoke, env))
    if options.qt_pythonpath:
        qt_env = env.copy()
        qt_env["PYTHONPATH"] = options.qt_pythonpath + (os.pathsep + qt_env["PYTHONPATH"] if qt_env.get("PYTHONPATH") else "")
        checks.append(("Isolated real Qt6 window model", [sys.executable, "backend/tests/qt_window_smoke.py"], qt_env))
        checks.append(("Qt6 shader bundles and GLES targets", [sys.executable, "scripts/check-shaders.py"], qt_env))

    def execute(check):
        label, command, environment = check
        try:
            result = subprocess.run(command, cwd=source, env=environment, capture_output=True, text=True, timeout=60)
            return label, command, result.returncode, result.stdout + result.stderr
        except (OSError, subprocess.TimeoutExpired) as error:
            return label, command, 1, str(error)

    results = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        for result in executor.map(execute, checks):
            results.append(result)
            print(("PASS" if result[2] == 0 else "FAIL") + ": " + result[0], flush=True)
    port_version = (source / "PORT-VERSION").read_text().strip()
    lines = [f"MacShell Plasma {port_version} validation", datetime.now(timezone.utc).isoformat(), "",
             "Scope: source, protocol contracts, optional Qt6 syntax/bytecode/shader/model checks, installation and cleanup.",
             "This automated run does not launch live KWin, Plasma, Quickshell, Spectacle, or display hotplug tests.",
             "A passed suite may contain explicitly skipped tests. Read the per-test output below.", ""]
    for label, command, code, output in results:
        lines += [label, "Command: " + " ".join(command), "Exit: " + str(code), output.rstrip(), ""]
    if not shutil.which("node"):
        lines.append("SKIP: JavaScript contracts because Node.js is unavailable.")
    if not options.qt_pythonpath:
        lines.append("SKIP: optional isolated Qt6 model. Supply --qt-pythonpath with PySide6 installed.")
    report = "\n".join(lines) + "\n"
    if options.report:
        options.report.parent.mkdir(parents=True, exist_ok=True)
        options.report.write_text(report)
        print("Report: " + str(options.report), flush=True)
    return 1 if any(result[2] for result in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
