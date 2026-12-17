#!/usr/bin/env python3
"""Exercise real copy/backup/restore operations only in temporary directories."""

from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="macshell-plasma-test-")
        self.root = Path(self.temporary.name)
        # Include shell metacharacters and spaces to exercise generated wrappers.
        self.home = self.root / "home with spaces '$dollar"
        self.home.mkdir()
        self.runtime = self.root / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.environment = patch.dict(os.environ, {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / "config"),
            "XDG_DATA_HOME": str(self.home / "data"),
            "XDG_STATE_HOME": str(self.home / "state"),
            "XDG_RUNTIME_DIR": str(self.runtime),
        })
        self.environment.start()
        self.paths = install.locations()
        self.source = self.root / "source"
        fixture = {
            "MacShell/shell.qml": "import QtQuick\nItem {}\n",
            "MacShell/VERSION": "1.0-test\n",
            "MacShell/macshell-update": "obsolete updater\n",
            "MacShell/macshell.lua": "obsolete compositor config\n",
            "backend/macshell-plasma-bridge": "#!/usr/bin/env python3\n",
            "kwin/main.js": "// fixture\n",
            "integrations/plasma_services.py": "# fixture\n",
            "scripts/plasma-service": "#!/bin/sh\nprintf '%s\\n' \"$MACSHELL_PLASMA_DATA_DIR\"\n",
            "LICENSE": "fixture license\n",
            "README-PLASMA.md": "fixture documentation\n",
            "PORT-VERSION": "0.1.test\n",
            "DEVICE-PROFILE.md": "fixture reported device, not runtime verified\n",
        }
        for relative, contents in fixture.items():
            destination = self.source / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(contents)
        (self.source / "packaging").mkdir()
        for name in ("install.py", "macshell_plasma.py", "quickshell_runtime.py"):
            install.shutil.copy2(Path(install.__file__).parent / name, self.source / "packaging" / name)

    def tearDown(self):
        self.environment.stop()
        self.temporary.cleanup()

    def quiet(self, function, *args, **kwargs):
        with redirect_stdout(io.StringIO()):
            return function(*args, **kwargs)

    def test_roundtrip_preserves_user_settings_and_originals(self):
        self.paths["qml"].mkdir(parents=True)
        (self.paths["qml"] / "personal.qml").write_text("original QML")
        self.paths["launcher"].parent.mkdir(parents=True)
        self.paths["launcher"].write_text("original launcher")
        self.paths["settings"].mkdir(parents=True)
        settings = self.paths["settings"] / "settings.json"
        settings.write_text('{"keep":true}')
        self.quiet(install.install, self.source, self.paths)
        self.assertTrue((self.paths["qml"] / "shell.qml").is_file())
        self.assertFalse((self.paths["qml"] / "macshell-update").exists())
        self.assertFalse((self.paths["qml"] / "macshell.lua").exists())
        self.assertFalse(self.paths["autostart"].exists())
        self.assertTrue((self.paths["state"] / "install.json").is_file())
        self.assertTrue((self.paths["data"] / "LICENSE").is_file())
        self.assertEqual((self.paths["data"] / "PORT-VERSION").read_text(), "0.1.test\n")
        self.assertFalse((self.paths["data"] / "DEVICE-PROFILE.md").exists())
        self.assertEqual(install.load_manifest(self.paths)["port_version"], "0.1.test")
        self.quiet(install.uninstall, self.paths)
        self.assertEqual((self.paths["qml"] / "personal.qml").read_text(), "original QML")
        self.assertFalse((self.paths["qml"] / "shell.qml").exists())
        self.assertEqual(self.paths["launcher"].read_text(), "original launcher")
        self.assertEqual(settings.read_text(), '{"keep":true}')
        self.assertFalse(self.paths["data"].exists())
        self.assertFalse(self.paths["service-launcher"].exists())
        self.assertFalse((self.paths["state"] / "install.json").exists())
        self.quiet(install.uninstall, self.paths)  # Idempotent second uninstall.

    def test_renderer_sources_are_staged_without_installing_unapproved_plugins(self):
        theme = self.source / "themes/sddm-macshell"
        theme.mkdir(parents=True)
        (theme / "Main.qml").write_text("Item {}")
        experiment = self.source / "effects/macshell-refraction"
        experiment.mkdir(parents=True)
        (experiment / "unsafe.so").write_bytes(b"synthetic plugin")
        (experiment / "refraction.cpp").write_text("// renderer source")
        for name in ("CMakeLists.txt", "metadata.json", "LICENSE", "README.md"):
            (experiment / name).write_text("fixture")
        (self.source / "LOCKSCREEN.md").write_text("native authentication")
        self.quiet(install.install, self.source, self.paths)
        self.assertEqual((self.paths["data"] / "themes/sddm-macshell/Main.qml").read_text(), "Item {}")
        self.assertTrue((self.paths["data"] / "LOCKSCREEN.md").is_file())
        self.assertEqual((self.paths["data"] / "effects/macshell-refraction/refraction.cpp").read_text(), "// renderer source")
        self.assertFalse((self.paths["data"] / "effects/macshell-refraction/unsafe.so").exists())
        self.assertFalse((self.paths["settings"] / "renderer-install.json").exists())
        self.assertFalse((self.home / "config/macshell/advanced-renderer-enabled").exists())

    def test_update_keeps_first_restore_point_and_opted_in_autostart(self):
        self.paths["autostart"].parent.mkdir(parents=True)
        self.paths["autostart"].write_text("user desktop file")
        self.quiet(install.install, self.source, self.paths, autostart=True)
        original_manifest = install.load_manifest(self.paths)
        self.assertIn("OnlyShowIn=KDE;", self.paths["autostart"].read_text())
        (self.source / "MacShell/shell.qml").write_text("// second version\n")
        self.quiet(install.install, self.source, self.paths)
        updated_manifest = install.load_manifest(self.paths)
        self.assertEqual(original_manifest["managed"], updated_manifest["managed"])
        self.assertNotEqual(original_manifest["transaction"], updated_manifest["transaction"])
        self.assertEqual((self.paths["qml"] / "shell.qml").read_text(), "// second version\n")
        self.quiet(install.uninstall, self.paths)
        self.assertEqual(self.paths["autostart"].read_text(), "user desktop file")
        self.assertFalse(self.paths["qml"].exists())

    def test_original_symlink_is_restored_without_touching_referent(self):
        referent = self.root / "external-original"
        referent.mkdir()
        (referent / "valuable").write_text("keep this")
        self.paths["qml"].parent.mkdir(parents=True)
        self.paths["qml"].symlink_to(referent, target_is_directory=True)
        self.quiet(install.install, self.source, self.paths)
        self.assertFalse(self.paths["qml"].is_symlink())
        self.assertEqual((referent / "valuable").read_text(), "keep this")
        self.quiet(install.uninstall, self.paths)
        self.assertTrue(self.paths["qml"].is_symlink())
        self.assertEqual(self.paths["qml"].resolve(), referent)
        self.assertEqual((referent / "valuable").read_text(), "keep this")

    def test_dry_run_creates_no_destination(self):
        self.quiet(install.install, self.source, self.paths, dry_run=True, autostart=True)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_failed_install_rolls_back_every_replaced_destination(self):
        self.paths["qml"].mkdir(parents=True)
        (self.paths["qml"] / "original").write_text("before")
        self.paths["launcher"].parent.mkdir(parents=True)
        self.paths["launcher"].write_text("before launcher")
        original_writer = install.write_json

        def fail_manifest(path, value):
            if path == self.paths["state"] / "install.json":
                raise OSError("simulated full filesystem")
            return original_writer(path, value)

        with patch.object(install, "write_json", side_effect=fail_manifest):
            with self.assertRaises(OSError):
                self.quiet(install.install, self.source, self.paths)
        self.assertEqual((self.paths["qml"] / "original").read_text(), "before")
        self.assertEqual(self.paths["launcher"].read_text(), "before launcher")
        self.assertFalse(self.paths["data"].exists())
        self.assertFalse(self.paths["service-launcher"].exists())

    def test_corrupt_manifest_cannot_delete_an_unmanaged_path(self):
        self.quiet(install.install, self.source, self.paths)
        victim = self.root / "unrelated"
        victim.write_text("keep")
        manifest_file = self.paths["state"] / "install.json"
        manifest = json.loads(manifest_file.read_text())
        manifest["managed"]["launcher"]["target"] = str(victim)
        manifest_file.write_text(json.dumps(manifest))
        with self.assertRaises(RuntimeError):
            self.quiet(install.uninstall, self.paths)
        self.assertEqual(victim.read_text(), "keep")
        self.assertTrue(self.paths["launcher"].exists())

    def test_identical_install_is_noop(self):
        self.quiet(install.install, self.source, self.paths)
        before = (self.paths["state"] / "install.json").read_bytes()
        backups = list((self.paths["state"] / "backups").iterdir())
        self.quiet(install.install, self.source, self.paths)
        self.assertEqual((self.paths["state"] / "install.json").read_bytes(), before)
        self.assertEqual(list((self.paths["state"] / "backups").iterdir()), backups)

    def test_uninstall_retains_post_install_edits(self):
        self.quiet(install.install, self.source, self.paths)
        (self.paths["qml"] / "personal.qml").write_text("new personal edit")
        self.quiet(install.uninstall, self.paths)
        recovery = list((self.paths["state"] / "backups").glob("uninstall-*"))
        self.assertEqual(len(recovery), 1)
        self.assertEqual((recovery[0] / "qml/personal.qml").read_text(), "new personal edit")
        self.assertTrue((recovery[0] / "install.json").is_file())

    def test_update_retains_post_install_edits(self):
        self.quiet(install.install, self.source, self.paths)
        (self.paths["qml"] / "personal.qml").write_text("edited")
        self.quiet(install.install, self.source, self.paths)
        tx = install.load_manifest(self.paths)["transaction"]
        self.assertEqual((self.paths["state"] / "backups" / tx / "qml/personal.qml").read_text(), "edited")

    def test_uninstall_refuses_concurrent_writer(self):
        self.quiet(install.install, self.source, self.paths)
        original_copy = install.copy_item
        def racing_copy(source, target):
            original_copy(source, target)
            if source == self.paths["qml"]:
                (source / "race.qml").write_text("new write")
        with patch.object(install, "copy_item", side_effect=racing_copy):
            with self.assertRaisesRegex(RuntimeError, "changed during transaction"):
                self.quiet(install.uninstall, self.paths)
        self.assertEqual((self.paths["qml"] / "race.qml").read_text(), "new write")
        self.assertTrue((self.paths["state"] / "install.json").exists())

    def test_failed_uninstall_rolls_back_replacements(self):
        self.quiet(install.install, self.source, self.paths)
        before = install.fingerprint(self.paths["qml"])
        original_replace = Path.replace
        def fail_history(path, target):
            if path == self.paths["state"] / "install.json":
                raise OSError("simulated history rename failure")
            return original_replace(path, target)
        with patch.object(Path, "replace", fail_history):
            with self.assertRaises(OSError):
                self.quiet(install.uninstall, self.paths)
        self.assertEqual(install.fingerprint(self.paths["qml"]), before)
        self.assertTrue(self.paths["launcher"].exists())

    def test_uninstall_dry_run_creates_no_snapshot(self):
        self.quiet(install.install, self.source, self.paths)
        before = install.fingerprint(self.paths["state"])
        self.quiet(install.uninstall, self.paths, dry_run=True)
        self.assertEqual(install.fingerprint(self.paths["state"]), before)

    def test_generated_service_wrapper_handles_spaces_and_shell_characters(self):
        self.quiet(install.install, self.source, self.paths)
        result = install.subprocess.run([str(self.paths["service-launcher"])], capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), str(self.paths["data"]))


if __name__ == "__main__":
    unittest.main()
