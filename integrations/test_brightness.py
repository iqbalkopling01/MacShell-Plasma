"""Run the shipped brightness script against private native-command fixtures only."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'MacShell/assets/brightness.sh'

class BrightnessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.env = dict(os.environ, PATH=str(self.path) + ':/usr/bin:/bin', XDG_RUNTIME_DIR=str(self.path), FIXTURE=str(self.path), BL='no', FAIL_DISPLAY='')
        self.fake('brightnessctl', '''[ "$BL" = yes ] || exit 1
case "$*" in *set*) echo "$*" >> "$FIXTURE/writes"; exit "${BL_FAIL:-0}";; *) echo 'test,backlight,5,50%,10';; esac''')
        self.fake('ddcutil', '''echo "$*" >> "$FIXTURE/ddc-calls"
case "$*" in
  'detect --brief') printf 'Display 1\\nDisplay 2\\n';;
  *setvcp*) if [ "$2" = "$FAIL_DISPLAY" ]; then echo 'fixture monitor refused' >&2; exit 1; fi;;
  *getvcp*) echo 'VCP 10 C 50 100';;
esac''')
    def fake(self, name, script):
        p = self.path / name
        p.write_text('#!/bin/sh\n' + script + '\n'); p.chmod(0o755)
    def run_script(self, *args):
        return subprocess.run(['/bin/sh', str(SCRIPT), *args], env=self.env, capture_output=True, text=True, timeout=5)
    def test_partial_ddc_failure_is_failure_and_clears_cache(self):
        self.env['FAIL_DISPLAY'] = '1'
        result = self.run_script('set', '65')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('one or more displays', result.stderr)
        calls = (self.path / 'ddc-calls').read_text()
        self.assertIn('--display 1 setvcp 10 65', calls)
        self.assertIn('--display 2 setvcp 10 65', calls)
        self.assertNotIn('--noverify', calls)
        self.assertFalse((self.path / 'macshell-ddc-displays').exists())
    def test_success_waits_for_all_displays(self):
        self.assertEqual(self.run_script('set', '65').returncode, 0)
    def test_no_display_is_not_success(self):
        self.fake('ddcutil', 'exit 0')
        self.assertNotEqual(self.run_script('set', '50').returncode, 0)
    def test_invalid_value_does_not_touch_hardware(self):
        self.assertNotEqual(self.run_script('set', '5oops0').returncode, 0)
        self.assertFalse((self.path / 'ddc-calls').exists())
    def test_backlight_failure_propagates(self):
        self.env.update(BL='yes', BL_FAIL='1')
        self.assertNotEqual(self.run_script('set', '20').returncode, 0)
    def test_read_fixture(self):
        self.assertEqual(self.run_script('get').stdout.strip(), 'ddc 50')

if __name__ == '__main__': unittest.main()
