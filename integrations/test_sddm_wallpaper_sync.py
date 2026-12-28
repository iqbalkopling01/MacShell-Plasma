"""Tests for P2.2 pure Qt 6 SDDM theme & user-scoped opt-in SDDM wallpaper staging helper."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]


class SddmThemePureQt6Tests(unittest.TestCase):
    def test_zero_qt5compat_imports_in_sddm_theme(self):
        theme_dir = REPO / "themes/sddm-macshell"
        qml_files = sorted(theme_dir.rglob("*.qml"))
        self.assertGreaterEqual(len(qml_files), 2)
        for path in qml_files:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("Qt5Compat", text, f"Qt5Compat must be removed from {path}")
            self.assertNotIn("FastBlur", text, f"FastBlur must be replaced by MultiEffect in {path}")
            self.assertNotIn("OpacityMask", text, f"OpacityMask must be replaced by MultiEffect in {path}")

    def test_scene_uses_qt6_multieffect_and_tahoe_light_dark(self):
        scene = (REPO / "themes/sddm-macshell/Scene.qml").read_text(encoding="utf-8")
        self.assertIn("import QtQuick.Effects", scene)
        self.assertIn("MultiEffect", scene)
        self.assertIn("lightMode", scene)
        self.assertNotRegex(scene, r"\bsudo\b|/etc/sddm|/etc/pam")

    def test_metadata_targets_qt6(self):
        meta = (REPO / "themes/sddm-macshell/metadata.desktop").read_text(encoding="utf-8")
        self.assertIn("QtVersion=6", meta)


class SddmWallpaperSyncHelperTests(unittest.TestCase):
    def _import_helper(self):
        import sys
        sys.path.insert(0, str(REPO / "integrations"))
        import sddm_wallpaper_sync
        return sddm_wallpaper_sync

    def test_noop_outside_kde_session(self):
        mod = self._import_helper()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "wall.svg"
            src.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
            env = {
                "XDG_CURRENT_DESKTOP": "Hyprland",
                "XDG_DATA_HOME": str(Path(tmp) / "data"),
                "XDG_STATE_HOME": str(Path(tmp) / "state"),
            }
            with patch.dict(os.environ, env, clear=False):
                res = mod.sync_wallpaper(src, appearance="dark")
                self.assertTrue(res["ok"])
                self.assertTrue(res["skipped"])
                self.assertFalse((Path(tmp) / "data/macshell-plasma-sddm").exists())

    def test_kde_user_scoped_stage_and_cas_restore(self):
        mod = self._import_helper()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "tahoe-day.svg"
            src.write_text("<svg xmlns='http://www.w3.org/2000/svg'><rect width='10' height='10'/></svg>", encoding="utf-8")
            data_home = Path(tmp) / "data"
            state_home = Path(tmp) / "state"
            env = {
                "XDG_CURRENT_DESKTOP": "KDE",
                "XDG_DATA_HOME": str(data_home),
                "XDG_STATE_HOME": str(state_home),
            }
            with patch.dict(os.environ, env, clear=False):
                res = mod.sync_wallpaper(src, appearance="light")
                self.assertTrue(res["ok"])
                self.assertFalse(res.get("skipped"))
                staged = Path(res["stagedWallpaper"])
                conf = Path(res["stagedConfig"])
                self.assertTrue(staged.exists())
                self.assertTrue(conf.exists())
                # Strictly user-scoped under sibling macshell-plasma-sddm (outside install.py's managed data tree), readable (0o644)
                self.assertTrue(str(staged).startswith(str(data_home / "macshell-plasma-sddm")))
                self.assertEqual(staged.stat().st_mode & 0o777, 0o644)
                self.assertIn("appearance=light", conf.read_text(encoding="utf-8"))

                # Status reflects active lease
                st = mod.status()
                self.assertTrue(st["staged"])
                self.assertEqual(st["appearance"], "light")

                # CAS restore removes owned files cleanly
                restored = mod.restore_staged()
                self.assertTrue(restored["ok"])
                self.assertTrue(restored["restored"])
                self.assertFalse(staged.exists())
                self.assertFalse(conf.exists())

    def test_cas_preserves_user_modified_staged_config(self):
        mod = self._import_helper()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "night.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
            env = {
                "XDG_CURRENT_DESKTOP": "KDE",
                "XDG_DATA_HOME": str(Path(tmp) / "data"),
                "XDG_STATE_HOME": str(Path(tmp) / "state"),
            }
            with patch.dict(os.environ, env, clear=False):
                res = mod.sync_wallpaper(src, appearance="dark")
                conf = Path(res["stagedConfig"])
                conf.write_text("[General]\nbackground=/custom/user.png\n", encoding="utf-8")
                restored = mod.restore_staged()
                self.assertTrue(restored["ok"])
                self.assertTrue(conf.exists(), "CAS must preserve user-modified staged config")
                self.assertIn("/custom/user.png", conf.read_text(encoding="utf-8"))

    def test_rejects_unsupported_extension_and_missing_file(self):
        mod = self._import_helper()
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "evil.sh"
            bad.write_text("#!/bin/sh\n", encoding="utf-8")
            env = {
                "XDG_CURRENT_DESKTOP": "KDE",
                "XDG_DATA_HOME": str(Path(tmp) / "data"),
                "XDG_STATE_HOME": str(Path(tmp) / "state"),
            }
            with patch.dict(os.environ, env, clear=False):
                with self.assertRaises(ValueError):
                    mod.sync_wallpaper(bad)
                with self.assertRaises(FileNotFoundError):
                    mod.sync_wallpaper(Path(tmp) / "missing.png")

    def test_tampered_lease_cannot_delete_outside_staging(self):
        mod = self._import_helper()
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp) / "precious.txt"
            outside.write_text("keep me", encoding="utf-8")
            import hashlib
            sha = hashlib.sha256(b"keep me").hexdigest()
            state_dir = Path(tmp) / "state/macshell-plasma"
            state_dir.mkdir(parents=True)
            (state_dir / "sddm-wallpaper-lease.json").write_text(json.dumps({
                "stagedWallpaper": str(outside), "wallpaperSha256": sha,
                "stagedConfig": "", "configSha256": "",
            }), encoding="utf-8")
            env = {
                "XDG_CURRENT_DESKTOP": "KDE",
                "XDG_DATA_HOME": str(Path(tmp) / "data"),
                "XDG_STATE_HOME": str(Path(tmp) / "state"),
            }
            with patch.dict(os.environ, env, clear=False):
                self.assertFalse(mod.status()["staged"])
                res = mod.restore_staged()
                self.assertTrue(res["ok"])
                self.assertTrue(outside.exists(), "restore must never delete outside staging dir")


if __name__ == "__main__":
    unittest.main()
