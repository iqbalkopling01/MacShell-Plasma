"""Tests for P2.4 KDE-guarded GTK_USE_PORTAL=1 & Breeze/Darkly menu-chrome consistency helper."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "integrations"))


class PortalMenuConsistencyTests(unittest.TestCase):
    def _env(self, tmp: Path, desktop: str) -> dict[str, str]:
        return {
            "HOME": str(tmp),
            "XDG_CONFIG_HOME": str(tmp / "config"),
            "XDG_STATE_HOME": str(tmp / "state"),
            "XDG_DATA_HOME": str(tmp / "data"),
            "XDG_CURRENT_DESKTOP": desktop,
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        }

    def test_noop_outside_kde_niri_and_hyprland(self):
        import portal_menu_consistency as pmc

        for desktop in ("niri", "Hyprland", "GNOME", ""):
            with self.subTest(desktop=desktop), tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                with patch.dict(os.environ, self._env(tmp, desktop), clear=True):
                    r1 = pmc.enable_portal()
                    r2 = pmc.enable_menu_chrome()
                    self.assertTrue(r1["ok"] and r1["skipped"])
                    self.assertTrue(r2["ok"] and r2["skipped"])
                    self.assertFalse((tmp / "config/plasma-workspace/env/macshell-portal.sh").exists())
                    self.assertFalse((tmp / "config/breezerc").exists())
                    self.assertFalse((tmp / "config/darklyrc").exists())
                    self.assertFalse((tmp / "state/macshell-plasma/portal-menu-lease.json").exists())

    def test_portal_opt_in_apply_status_and_restore(self):
        import portal_menu_consistency as pmc

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with patch.dict(os.environ, self._env(tmp, "KDE"), clear=True):
                st0 = pmc.status()
                self.assertFalse(st0["portalEnabled"])
                self.assertFalse(st0["menuChromeEnabled"])

                en = pmc.enable_portal()
                self.assertTrue(en["ok"] and not en.get("skipped"))
                script = tmp / "config/plasma-workspace/env/macshell-portal.sh"
                self.assertTrue(script.is_file())
                body = script.read_text(encoding="utf-8")
                self.assertIn("GTK_USE_PORTAL=1", body)
                self.assertIn("XDG_CURRENT_DESKTOP", body)
                self.assertEqual(script.stat().st_mode & 0o777, 0o755)
                self.assertTrue(pmc.status()["portalEnabled"])

                # Shell script executes cleanly and sets GTK_USE_PORTAL=1 ONLY under KDE
                kde_out = subprocess.check_output(
                    ["sh", "-c", f'. "{script}"; printf "%s" "${{GTK_USE_PORTAL:-}}"'],
                    env={"XDG_CURRENT_DESKTOP": "KDE", "PATH": "/usr/bin:/bin"},
                    text=True,
                )
                self.assertEqual(kde_out, "1")
                niri_out = subprocess.check_output(
                    ["sh", "-c", f'. "{script}"; printf "%s" "${{GTK_USE_PORTAL:-}}"'],
                    env={"XDG_CURRENT_DESKTOP": "niri", "PATH": "/usr/bin:/bin"},
                    text=True,
                )
                self.assertEqual(niri_out, "")

                restored = pmc.restore(portal=True, menu_chrome=False)
                self.assertTrue(restored["ok"] and restored["portalRestored"])
                self.assertFalse(script.exists())
                self.assertFalse(pmc.status()["portalEnabled"])

    def test_portal_cas_preserves_user_edits(self):
        import portal_menu_consistency as pmc

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with patch.dict(os.environ, self._env(tmp, "KDE"), clear=True):
                pmc.enable_portal()
                script = tmp / "config/plasma-workspace/env/macshell-portal.sh"
                script.write_text("# user customized\nexport GTK_USE_PORTAL=0\n", encoding="utf-8")
                restored = pmc.restore(portal=True, menu_chrome=False)
                self.assertTrue(restored["ok"])
                self.assertFalse(restored["portalRestored"])
                self.assertTrue(script.is_file())
                self.assertIn("user customized", script.read_text(encoding="utf-8"))

    def test_menu_chrome_breeze_darkly_apply_cas_and_restore(self):
        import portal_menu_consistency as pmc

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = tmp / "config"
            cfg.mkdir(parents=True)
            darkly = cfg / "darklyrc"
            darkly.write_text("[Style]\nWidgetDrawShadow=false\nCornerRadius=5\n", encoding="utf-8")
            with patch.dict(os.environ, self._env(tmp, "KDE"), clear=True):
                with patch.object(pmc.shutil, "which", return_value=None):
                    en = pmc.enable_menu_chrome()
                    self.assertTrue(en["ok"] and not en.get("skipped"))
                    self.assertTrue(pmc.status()["menuChromeEnabled"])

                    self.assertEqual(pmc.read_ini_key(darkly, "Style", "CornerRadius"), "12")
                    self.assertEqual(pmc.read_ini_key(darkly, "Style", "MenuMargin"), "6")
                    self.assertEqual(pmc.read_ini_key(darkly, "Style", "MenuOpacity"), "86")
                    self.assertEqual(pmc.read_ini_key(darkly, "Style", "WidgetDrawShadow"), "false")
                    breeze = cfg / "breezerc"
                    self.assertEqual(pmc.read_ini_key(breeze, "Style", "MenuOpacity"), "86")

                    # User externally edits MenuOpacity in breezerc -> CAS must preserve it on restore!
                    pmc.write_ini_key(breeze, "Style", "MenuOpacity", "95", "int", notify=False)

                    res = pmc.restore(portal=False, menu_chrome=True)
                    self.assertTrue(res["ok"])
                    self.assertEqual(pmc.read_ini_key(darkly, "Style", "CornerRadius"), "5", "original value restored")
                    self.assertIsNone(pmc.read_ini_key(darkly, "Style", "MenuMargin"), "added key deleted on restore")
                    self.assertEqual(pmc.read_ini_key(darkly, "Style", "WidgetDrawShadow"), "false", "unrelated key untouched")
                    self.assertEqual(pmc.read_ini_key(breeze, "Style", "MenuOpacity"), "95", "CAS preserves external edit")

    def test_appearance_integration_and_install_uninstall_wiring(self):
        import appearance

        install_src = (REPO / "packaging/install.py").read_text(encoding="utf-8")
        self.assertIn("portal_menu_consistency.py", install_src)
        self.assertIn("portal-menu-lease.json", install_src)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with patch.dict(os.environ, self._env(tmp, "KDE"), clear=True):
                st = appearance.consistency_status()
                self.assertTrue(st["ok"])
                self.assertFalse(st["portalEnabled"])
                self.assertFalse(st["menuChromeEnabled"])

        # Verify importing integrations.appearance from repo root without integrations/ on sys.path works
        out = subprocess.check_output(
            [sys.executable, "-c", "import integrations.appearance as a, json; print(json.dumps(a.consistency_status()))"],
            cwd=str(REPO),
            text=True,
        )
        self.assertTrue(json.loads(out)["ok"])

    def test_rejects_symlinked_intermediate_dir_and_reenable_captures_user_edit(self):
        import portal_menu_consistency as pmc

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = tmp / "config"
            cfg.mkdir(parents=True)
            decoy = tmp / "decoy"
            decoy.mkdir()
            (cfg / "plasma-workspace").symlink_to(decoy)
            with patch.dict(os.environ, self._env(tmp, "KDE"), clear=True):
                with self.assertRaises(ValueError):
                    pmc.enable_portal()

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with patch.dict(os.environ, self._env(tmp, "KDE"), clear=True):
                pmc.enable_menu_chrome()
                darkly = tmp / "config/darklyrc"
                # External user sets CornerRadius=9, then re-enables MacShell menu chrome
                pmc.write_ini_key(darkly, "Style", "CornerRadius", "9", "int", notify=False)
                pmc.enable_menu_chrome()
                self.assertEqual(pmc.read_ini_key(darkly, "Style", "CornerRadius"), "12")
                # Restore must return the user's intervening customization (9), not delete it!
                pmc.restore(portal=False, menu_chrome=True)
                self.assertEqual(pmc.read_ini_key(darkly, "Style", "CornerRadius"), "9")


if __name__ == "__main__":
    unittest.main()
