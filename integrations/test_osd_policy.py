"""Unit tests for reversible KDE Plasma OSD suppression and event classification."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SPEC_PATH = Path(__file__).with_name("osd_policy.py")


def load_module():
    spec = importlib.util.spec_from_file_location("osd_policy", SPEC_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {SPEC_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class OsdPolicyTests(unittest.TestCase):
    def test_non_kde_session_is_strict_noop(self):
        osd = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {
                "HOME": str(root),
                "XDG_CONFIG_HOME": str(root / ".config"),
                "XDG_STATE_HOME": str(root / ".local/state"),
                "XDG_CURRENT_DESKTOP": "niri",
            }
            with patch.dict(os.environ, env, clear=False):
                res = osd.apply("enable")
                self.assertTrue(res["ok"])
                self.assertFalse(res["changed"])
                self.assertTrue(res.get("skipped"))
                self.assertFalse((root / ".config/plasmashellrc").exists())
                self.assertFalse((root / ".local/state/macshell-plasma/osd-lease.json").exists())

    def test_enable_journals_absent_key_and_restore_deletes_even_outside_kde(self):
        osd = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / ".config/plasmashellrc"
            cfg.parent.mkdir(parents=True)
            cfg.write_text("[PlasmaViews][Panel 480]\nfloating=0\n", encoding="utf-8")
            kde_env = {
                "HOME": str(root),
                "XDG_CONFIG_HOME": str(root / ".config"),
                "XDG_STATE_HOME": str(root / ".local/state"),
                "XDG_CURRENT_DESKTOP": "KDE",
            }
            with patch.dict(os.environ, kde_env, clear=False), patch.object(osd, "_hide_live_osd"):
                r1 = osd.apply("enable")
                self.assertTrue(r1["ok"])
                self.assertTrue(r1["changed"])
                lease_path = root / ".local/state/macshell-plasma/osd-lease.json"
                self.assertTrue(lease_path.is_file())
                lease = json.loads(lease_path.read_text(encoding="utf-8"))
                self.assertIsNone(lease["original"])
                self.assertEqual(lease["applied"], "false")
                self.assertEqual(osd.read_osd_enabled(cfg), "false")

                # Idempotent second enable must NOT overwrite original=None with "false"
                r2 = osd.apply("enable")
                self.assertTrue(r2["ok"])
                lease_after = json.loads(lease_path.read_text(encoding="utf-8"))
                self.assertIsNone(lease_after["original"])

                st = osd.apply("status")
                self.assertFalse(st["plasmaOsdEnabled"])
                self.assertTrue(st["leaseActive"])

            # Uninstall / restore from TTY or non-KDE session must still restore cleanly
            tty_env = dict(kde_env, XDG_CURRENT_DESKTOP="Hyprland")
            with patch.dict(os.environ, tty_env, clear=False):
                rest = osd.apply("restore")
                self.assertTrue(rest["ok"])
                self.assertTrue(rest["restored"])
                self.assertIsNone(osd.read_osd_enabled(cfg))
                self.assertFalse(lease_path.exists())
                self.assertIn("[PlasmaViews][Panel 480]", cfg.read_text(encoding="utf-8"))

    def test_cas_preserves_external_user_modification_on_restore(self):
        osd = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / ".config/plasmashellrc"
            cfg.parent.mkdir(parents=True)
            cfg.write_text("[OSD]\nEnabled=false\n", encoding="utf-8")
            env = {
                "HOME": str(root),
                "XDG_CONFIG_HOME": str(root / ".config"),
                "XDG_STATE_HOME": str(root / ".local/state"),
                "XDG_CURRENT_DESKTOP": "KDE",
            }
            with patch.dict(os.environ, env, clear=False), patch.object(osd, "_hide_live_osd"):
                osd.apply("enable")
                # Simulate user externally enabling Plasma OSD while lease recorded original="false", applied="false"
                osd.write_osd_enabled(cfg, "true", notify=False)
                rest = osd.apply("restore")
                self.assertTrue(rest["ok"])
                self.assertFalse(rest["restored"])
                self.assertEqual(osd.read_osd_enabled(cfg), "true")

    def test_classify_osd_service_events(self):
        osd = load_module()
        mic = osd.classify_osd_signal("osdProgress", "microphone-sensitivity-muted", 0, 100, "")
        self.assertEqual(mic["kind"], "mic")
        self.assertTrue(mic["muted"])

        kbd = osd.classify_osd_signal("osdProgress", "input-keyboard-brightness", 50, 100, "")
        self.assertEqual(kbd["kind"], "kbd_brightness")
        self.assertAlmostEqual(kbd["value"], 0.5)

        pwr = osd.classify_osd_signal("osdText", "battery-profile-performance", 0, 100, "Performance")
        self.assertEqual(pwr["kind"], "powerprofile")
        self.assertEqual(pwr["profile"], "performance")

        br = osd.classify_osd_signal("osdProgress", "video-display-brightness", 80, 100, "")
        self.assertEqual(br["kind"], "brightness")
        self.assertAlmostEqual(br["value"], 0.8)


if __name__ == "__main__":
    unittest.main()
