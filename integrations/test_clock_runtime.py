"""Exercise shipped Clock shell commands with isolated files/processes, no audio."""
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / 'MacShell/ClockApp.qml').read_text()
def command_after(marker):
    tail = SOURCE.split(marker, 1)[1]
    match = re.search(r'\["sh", "-c", ("(?:\\.|[^"\\])*")', tail)
    return json.loads(match.group(1))

class ClockRuntimeTest(unittest.TestCase):
    def test_save_uses_supplied_config_root_and_no_shared_temp(self):
        cmd = command_after('function saveNow()')
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "private config '$()"
            data = json.dumps({'alarms': [], 'timer': {'state': 'paused', 'left': 1400}})
            env = dict(os.environ, HOME=tmp)
            subprocess.run(['/bin/sh', '-c', cmd, 'sh', data, str(target)], env=env, check=True)
            self.assertEqual(json.loads((target / 'clock.json').read_text()), json.loads(data))
            self.assertEqual([p.name for p in target.iterdir()], ['clock.json'])
            self.assertFalse((Path(tmp) / '.config').exists())

    def test_stopping_alarm_cleans_owned_player_only(self):
        cmd = command_after('function ring(r)')
        self.assertNotIn('kill 0', cmd)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            player = p / 'pw-play'
            player.write_text('#!/bin/sh\necho $$ > "$FIXTURE/player.pid"\nexec sleep 60\n')
            player.chmod(0o755)
            env = dict(os.environ, PATH=tmp + ':/usr/bin:/bin', FIXTURE=tmp)
            proc = subprocess.Popen(['/bin/sh', '-c', cmd, 'sh', 'synthetic.wav'], env=env, start_new_session=True)
            try:
                deadline = time.monotonic() + 2
                while not (p / 'player.pid').exists() and time.monotonic() < deadline: time.sleep(.02)
                child = int((p / 'player.pid').read_text())
                proc.terminate(); proc.wait(timeout=2)
                deadline = time.monotonic() + 2
                while Path(f'/proc/{child}/stat').exists() and time.monotonic() < deadline:
                    if Path(f'/proc/{child}/stat').read_text().split()[2] == 'Z': break
                    time.sleep(.02)
                if Path(f'/proc/{child}/stat').exists():
                    self.assertEqual(Path(f'/proc/{child}/stat').read_text().split()[2], 'Z')
            finally:
                if proc.poll() is None: os.killpg(proc.pid, signal.SIGKILL); proc.wait()

class ControlLifetimeTest(unittest.TestCase):
    def test_keepawake_child_exits_on_owner_pipe_eof(self):
        source = (Path(__file__).resolve().parents[1] / 'MacShell/MacBar.qml').read_text()
        block = source.split('id: awakeProc', 1)[1].split('// ═', 1)[0]
        match = re.search(r'"sh", "-c", ("(?:\\.|[^"\\])*")', block)
        cmd = json.loads(match.group(1))
        self.assertIn('stdinEnabled: true', block)
        proc = subprocess.Popen(['/bin/sh', '-c', cmd], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(), 'READY')
            self.assertIsNone(proc.poll())
            proc.stdin.close()
            self.assertEqual(proc.wait(timeout=2), 0)
        finally:
            if proc.poll() is None: proc.terminate(); proc.wait(timeout=2)
            proc.stdout.close()

if __name__ == '__main__': unittest.main()
