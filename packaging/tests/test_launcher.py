#!/usr/bin/env python3
"""Test supervisor cleanup with harmless stand-ins, without a desktop session."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import macshell_plasma as launcher


FAKE_BRIDGE = r'''import json, os, pathlib, signal, sys, time
path = pathlib.Path(os.environ["XDG_RUNTIME_DIR"]) / "fake-bridge.json"
if sys.argv[1] == "status":
    print(json.dumps({"ready": path.exists()}))
    raise SystemExit(0 if path.exists() else 1)
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
path.write_text(json.dumps({"pid": os.getpid()}))
try:
    while True:
        time.sleep(0.05)
finally:
    path.unlink(missing_ok=True)
'''

FAKE_QS = r'''import json, os, pathlib, signal, subprocess, sys, time
path = pathlib.Path(os.environ["XDG_RUNTIME_DIR"]) / "fake-qs.json"
if (path.parent / "fail-qs").exists():
    raise SystemExit(42)
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
path.write_text(json.dumps({"pid": os.getpid(), "argv": sys.argv[1:]}))
try:
    if not (path.parent / "no-qml-ready").exists():
        delay_file = path.parent / "delay-qml-ready"
        if delay_file.exists():
            time.sleep(float(delay_file.read_text()))
        subprocess.run([os.environ["MACSHELL_PLASMA_PYTHON"],
                        os.environ["MACSHELL_PLASMA_LAUNCHER"], "qml-ready"], check=True)
    while True:
        time.sleep(0.05)
finally:
    path.unlink(missing_ok=True)
'''

HARNESS = """import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import macshell_plasma as launcher
launcher.doctor = lambda paths: []
launcher.QML_READY_TIMEOUT = 1.8
launcher.BRIDGE_READY_TIMEOUT = 2.0
raise SystemExit(launcher.main(['run']))
"""


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="macshell-launcher-test-")
        self.root = Path(self.temporary.name)
        self.runtime = self.root / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.data = self.root / "data"
        (self.data / "backend").mkdir(parents=True)
        (self.data / "kwin").mkdir()
        (self.data / "backend/macshell-plasma-bridge").write_text(FAKE_BRIDGE)
        (self.data / "kwin/main.js").write_text("// fixture")
        (self.data / "PORT-VERSION").write_text("0.1.test\n")
        self.qml = self.root / "qml with spaces"
        self.qml.mkdir()
        (self.qml / "shell.qml").write_text("// fixture")
        bindir = self.root / "bin"
        bindir.mkdir()
        qs = bindir / "qs"
        qs.write_text("#!" + sys.executable + "\n" + FAKE_QS)
        qs.chmod(0o755)
        self.environment = patch.dict(os.environ, {
            "HOME": str(self.root),
            "XDG_CONFIG_HOME": str(self.root / "config"),
            "XDG_DATA_HOME": str(self.root / "xdg-data"),
            "XDG_STATE_HOME": str(self.root / "state"),
            "MACSHELL_PLASMA_CONFIG_DIR": str(self.root / "config/macshell-plasma"),
            "PATH": str(bindir) + os.pathsep + os.environ.get("PATH", ""),
            "XDG_RUNTIME_DIR": str(self.runtime),
            "MACSHELL_PLASMA_DATA_DIR": str(self.data),
            "MACSHELL_PLASMA_QML_DIR": str(self.qml),
        })
        self.environment.start()
        self.paths = launcher.Paths.discover()
        self.manager = None

    def tearDown(self):
        if self.manager:
            if self.manager.poll() is None:
                self.manager.terminate()
            self.manager.communicate(timeout=6)
        self.environment.stop()
        self.temporary.cleanup()

    def spawn_manager(self):
        self.manager = subprocess.Popen([sys.executable, "-c", HARNESS, str(Path(launcher.__file__).resolve()), "run"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return self.manager

    def wait_ready(self):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            identity = launcher.running_identity(self.paths)
            if identity and identity.get("ready"):
                return identity
            if self.manager.poll() is not None:
                self.fail("Supervisor exited early: " + str(self.manager.communicate()))
            time.sleep(0.03)
        self.fail("Supervisor did not become ready")

    def wait_shell_process(self):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            path = self.runtime / "fake-qs.json"
            if path.exists():
                try:
                    return json.loads(path.read_text())
                except ValueError:
                    pass
            if self.manager.poll() is not None:
                self.fail("Supervisor exited early: " + str(self.manager.communicate()))
            time.sleep(0.02)
        self.fail("Quickshell stand-in did not start")

    def test_matched_runtime_survives_supervisor_restart_without_path_override(self):
        import quickshell_runtime
        matched = self.root / "matched-runtime"
        (matched / "bin").mkdir(parents=True)
        selected_qs = matched / "bin/qs"
        selected_qs.write_text("#!" + sys.executable + "\n" + FAKE_QS)
        selected_qs.chmod(0o755)
        (matched / "runtime.json").write_text(json.dumps({"schema": 1, "qtBuildVersion": "6.12.1", "binarySha256": quickshell_runtime.digest(selected_qs)}))
        qtpaths = self.root / "bin/qtpaths6"
        qtpaths.write_text("#!/bin/sh\nprintf '6.12.1\n'\n")
        qtpaths.chmod(0o755)
        self.paths.config.mkdir(parents=True, exist_ok=True)
        (self.paths.config / "quickshell-runtime.json").write_text(json.dumps({"schema": 1, "runtime": str(matched)}))
        # The PATH runtime must not be used once an explicit choice exists.
        (self.root / "bin/qs").write_text("#!/bin/sh\nexit 77\n")
        for _ in range(2):
            self.spawn_manager()
            self.wait_ready()
            self.manager.terminate()
            self.manager.communicate(timeout=6)

    def install_shortcut_fixture(self, fail=False):
        helper = self.data / "integrations/plasma_shortcuts.py"
        helper.parent.mkdir(exist_ok=True)
        helper.write_text("import sys\nfrom pathlib import Path\np=Path(__file__).with_name('calls.txt')\nwith p.open('a') as f:f.write(sys.argv[1]+'\\n')\n" +
                          ("sys.exit(1 if sys.argv[1]=='activate' else 0)\n" if fail else ""))
        return helper.with_name("calls.txt")

    def test_shortcuts_activate_when_ready_and_restore_before_shutdown(self):
        calls = self.install_shortcut_fixture()
        self.spawn_manager(); self.wait_ready()
        self.assertEqual(calls.read_text().splitlines(), ["activate"])
        with redirect_stdout(io.StringIO()): self.assertEqual(launcher.stop_shell(self.paths), 0)
        self.assertEqual(calls.read_text().splitlines(), ["activate", "restore"])

    def test_failed_shortcut_activation_restores_and_cleans_children(self):
        calls = self.install_shortcut_fixture(fail=True)
        self.spawn_manager(); self.manager.communicate(timeout=6)
        self.assertNotEqual(self.manager.returncode, 0)
        self.assertEqual(calls.read_text().splitlines(), ["activate", "restore"])
        self.assertIsNone(launcher.running_identity(self.paths))

    def test_stop_cleans_owned_children_and_leaves_unrelated_process(self):
        unrelated = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(15)"])
        try:
            self.spawn_manager()
            identity = self.wait_ready()
            qs_data = json.loads((self.runtime / "fake-qs.json").read_text())
            self.assertEqual(qs_data["argv"], ["--path", str(self.qml)])
            with redirect_stdout(io.StringIO()):
                self.assertEqual(launcher.stop_shell(self.paths), 0)
            self.manager.wait(timeout=3)
            self.assertEqual(self.manager.returncode, 0)
            self.assertFalse(self.paths.pid_file.exists())
            self.assertFalse((self.runtime / "fake-bridge.json").exists())
            self.assertFalse((self.runtime / "fake-qs.json").exists())
            self.assertEqual(list(self.paths.runtime.glob("qml-ready-*")), [])
            self.assertIsNone(launcher.process_start(identity["shell_pid"]))
            self.assertIsNone(launcher.process_start(identity["bridge_pid"]))
            self.assertIsNone(unrelated.poll())
        finally:
            unrelated.terminate()
            unrelated.wait(timeout=2)

    def test_failed_qml_start_cleans_bridge_and_returns_failure(self):
        (self.runtime / "fail-qs").touch()
        self.spawn_manager()
        stdout, stderr = self.manager.communicate(timeout=5)
        self.assertEqual(self.manager.returncode, 42, stdout + stderr)
        self.assertIn("MacShell Plasma 0.1.test | ", stdout)
        self.assertIn("QML: " + str(self.qml), stdout)
        self.assertFalse((self.runtime / "fake-bridge.json").exists())
        self.assertFalse(self.paths.pid_file.exists())
        self.assertEqual(list(self.paths.runtime.glob("qml-ready-*")), [])

    def test_alive_quickshell_without_qml_ready_times_out_and_cleans_children(self):
        (self.runtime / "no-qml-ready").touch()
        self.spawn_manager()
        shell = self.wait_shell_process()
        self.assertIsNotNone(launcher.process_start(shell["pid"]))
        identity = launcher.running_identity(self.paths)
        self.assertFalse(identity["ready"])
        stdout, stderr = self.manager.communicate(timeout=6)
        self.assertEqual(self.manager.returncode, 1, stdout + stderr)
        self.assertIn("QML tidak mengirim sinyal kesiapan", stderr)
        self.assertNotIn("mengirim sinyal siap.", stdout)
        self.assertFalse(self.paths.pid_file.exists())
        self.assertFalse((self.runtime / "fake-bridge.json").exists())
        self.assertFalse((self.runtime / "fake-qs.json").exists())
        self.assertEqual(list(self.paths.runtime.glob("qml-ready-*")), [])

    def test_delayed_qml_initialization_is_not_reported_ready_early(self):
        (self.runtime / "delay-qml-ready").write_text("0.8")
        self.spawn_manager()
        self.wait_shell_process()
        time.sleep(0.15)
        identity = launcher.running_identity(self.paths)
        self.assertFalse(identity["ready"])
        self.assertFalse(launcher.qml_is_ready(self.paths, identity))
        ready_identity = self.wait_ready()
        self.assertTrue(launcher.qml_is_ready(self.paths, ready_identity))
        self.assertEqual(ready_identity["qml_ready_token"], identity["qml_ready_token"])

    def test_wrong_token_marker_cannot_mark_current_launch_ready(self):
        (self.runtime / "no-qml-ready").touch()
        self.spawn_manager()
        self.wait_shell_process()
        identity = launcher.running_identity(self.paths)
        marker = launcher.qml_ready_file(self.paths, identity["qml_ready_token"])
        marker.write_text(json.dumps({"schema": 1, "qmlLoaded": True, "token": "0" * 32,
                                      "pid": identity["pid"], "starttime": identity["starttime"]}))
        self.assertFalse(launcher.qml_is_ready(self.paths, identity))
        stdout, stderr = self.manager.communicate(timeout=6)
        self.assertEqual(self.manager.returncode, 1, stdout + stderr)
        self.assertIn("QML tidak mengirim sinyal kesiapan", stderr)
        self.assertEqual(list(self.paths.runtime.glob("qml-ready-*")), [])

    def test_repeated_start_does_not_claim_pending_qml_is_ready(self):
        with patch.object(launcher, "running_identity", return_value={"ready": False}), redirect_stderr(io.StringIO()) as error:
            self.assertEqual(launcher.start_shell(self.paths), 1)
        self.assertIn("masih memuat QML", error.getvalue())

    def test_stale_identity_does_not_signal_reused_pid(self):
        launcher.ensure_private_runtime(self.paths)
        self.paths.pid_file.write_text(json.dumps({"pid": os.getpid(), "starttime": "invalid"}))
        with patch.object(os, "kill") as kill:
            with redirect_stdout(io.StringIO()):
                self.assertEqual(launcher.stop_shell(self.paths), 0)
            kill.assert_not_called()
        self.assertIsNone(launcher.running_identity(self.paths))

    def test_doctor_reports_component_versions_independently(self):
        warning = 'Detected locale "C" with encoding "ANSI_X3.4-1968".\n'
        outputs = {
            "plasmashell": warning + "plasmashell 6.8.3\n",
            "kwin_wayland": warning + "kwin 6.2.9\n",
            "qtpaths6": warning + "6.12.0\n",
            "qs": warning + "Quickshell 0.3.2 (distributed by Arch Linux)\n",
        }

        def executable(command):
            return command if command in outputs else None

        def probe(arguments, **_kwargs):
            return (0, outputs[arguments[0]]) if arguments[0] in outputs else (1, "not in fixture")

        with patch.object(launcher.shutil, "which", side_effect=executable), patch.object(launcher, "run_capture", side_effect=probe):
            checks = {check["name"]: check for check in launcher.doctor(self.paths)}
        self.assertEqual(checks["plasma-version"]["status"], "ok")
        self.assertEqual(checks["kwin-version"]["status"], "error")
        self.assertIn("6.2.9", checks["kwin-version"]["detail"])
        self.assertEqual(checks["qt-version"]["status"], "ok")
        self.assertIn("6.12.0", checks["qt-version"]["detail"])
        self.assertEqual(checks["quickshell"]["status"], "ok")


if __name__ == "__main__":
    unittest.main()
