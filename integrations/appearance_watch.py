#!/usr/bin/env python3
"""Event-driven NDJSON Appearance bridge. One worker serializes native operations.

Input: {"op":"apply","mode":"dark","sync":true,"macosButtons":true},
{"op":"restore"}, or {"op":"status"}. Output: full appearance.status plus
busy/error. Startup is read-only, including when preferences do not yet exist.
"""
from __future__ import annotations

import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys

import appearance
import csd


class Engine:
    """Serialized state machine; no GI dependency, suitable for isolated tests."""
    def __init__(self, backend=appearance):
        self.backend = backend
        self.palette = None
        self.last = {}

    def fingerprint(self):
        values = self.backend.read_ini(self.backend.config_root() / 'kdeglobals')
        return tuple(sorted((g, k, v) for (g, k), v in values.items()
                            if g.startswith('Colors:') or (g, k) == ('General', 'ColorScheme')))

    def process(self, request):
        try:
            op = request.get('op', 'status')
            result = {}
            if op == 'apply':
                unknown = set(request) - {'op', 'mode', 'sync', 'macosButtons', 'conflictChoice'}
                if unknown:
                    raise ValueError('Unknown Appearance request fields: ' + ', '.join(sorted(unknown)))
                result = self.backend.apply(request.get('mode'), request.get('sync'), request.get('macosButtons'), **({'conflict_choice': request['conflictChoice']} if 'conflictChoice' in request else {}))
            elif op == 'profile':
                if set(request) != {'op', 'enabled'} or not isinstance(request.get('enabled'), bool):
                    raise ValueError('Profile request requires only boolean enabled')
                result = self.backend.set_profile(request['enabled'])
            elif op == 'startup':
                result = self.backend.resume_profile()
                if self.backend.primary_kde_session() and csd.wanted():
                    try:
                        csd.sync_session()
                    except Exception as error:
                        result.setdefault('warnings', []).append('CSD startup sync warning: ' + str(error))
            elif op == 'csd':
                if set(request) != {'op', 'enabled'} or not isinstance(request.get('enabled'), bool):
                    raise ValueError('CSD request requires only a boolean enabled field')
                result = self.backend.set_csd(request['enabled'])
            elif op in ('restore', 'restore-session'):
                result = self.backend.restore(**({'session_only': True} if op == 'restore-session' else {}))
            elif op == 'refresh':
                current = self.fingerprint()
                # Never create preferences merely because another app changed KDE.
                # Only palette changes reconcile; decoration/journal writes cannot loop.
                if self.palette is not None and current != self.palette and (self.backend.state_root() / 'appearance.json').exists():
                    result = self.backend.reconcile()
                if self.backend.primary_kde_session() and csd.wanted():
                    try:
                        csd.sync_session()
                    except Exception as error:
                        result.setdefault('warnings', []).append('CSD refresh sync warning: ' + str(error))
            elif op != 'status':
                raise ValueError('Unknown Appearance operation')
            value = self.backend.status()
            value.update({k: v for k, v in result.items() if k in ('restored', 'skipped', 'warnings')})
            value.update(busy=False, error='')
            self.palette = self.fingerprint()
            self.last = value
            return value
        except Exception as error:
            try:
                value = self.backend.status()
            except Exception:
                value = dict(self.last)
            value.update(ok=False, busy=False, error=str(error))
            # Adopt partially-applied writes to avoid recursive retries on failure.
            try:
                self.palette = self.fingerprint()
            except Exception:
                pass
            self.last = value
            return value


class Bridge:
    def __init__(self, Gio, GLib):
        self.Gio, self.GLib = Gio, GLib
        self.loop = GLib.MainLoop()
        self.engine = Engine()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='appearance')
        self.queue = deque()
        self.running = False
        self.closed = False
        self.input = bytearray()
        self.output = bytearray()
        self.output_watch = 0
        self.debounce = 0
        self.monitors = {}
        self.bus = None
        self.signal_id = 0
        os.set_blocking(0, False)
        os.set_blocking(1, False)

    def emit(self, value):
        if self.closed:
            return
        payload = (json.dumps(value, ensure_ascii=True) + '\n').encode()
        # Keep bounded output without dropping a partially-written NDJSON line.
        if len(self.output) > 1024 * 1024:
            self.stop()
            return
        self.output.extend(payload)
        if not self.output_watch:
            self.output_watch = self.GLib.io_add_watch(1, self.GLib.IO_OUT | self.GLib.IO_ERR | self.GLib.IO_HUP, self.flush)

    def flush(self, fd, condition):
        if condition & (self.GLib.IO_ERR | self.GLib.IO_HUP):
            self.stop()
            return False
        try:
            count = os.write(fd, self.output)
            del self.output[:count]
        except BlockingIOError:
            return True
        except OSError:
            self.stop()
            return False
        if self.output:
            return True
        self.output_watch = 0
        return False

    def enqueue(self, request):
        if request.get('op') == 'refresh' and any(r.get('op') == 'refresh' for r in self.queue):
            return
        if len(self.queue) >= 32:
            self.emit(dict(self.engine.last, ok=False, busy=self.running, error='Appearance request queue is full'))
            return
        self.queue.append(request)
        self.dispatch()

    def dispatch(self):
        if self.closed or self.running or not self.queue:
            return
        request = self.queue.popleft()
        self.running = True
        if self.engine.last and request.get('op') in ('apply', 'restore', 'restore-session', 'csd'):
            self.emit(dict(self.engine.last, busy=True, error=''))
        future = self.pool.submit(self.engine.process, request)
        future.add_done_callback(lambda done: self.GLib.idle_add(self.complete, done))

    def complete(self, future):
        self.running = False
        self.emit(future.result())
        self.dispatch()
        return False

    def read_input(self, fd, condition):
        try:
            chunk = os.read(fd, 65536)
        except BlockingIOError:
            return True
        except OSError:
            self.stop()
            return False
        if not chunk:
            self.stop()
            return False
        self.input.extend(chunk)
        if len(self.input) > 65536:
            self.emit(dict(self.engine.last, ok=False, busy=self.running, error='Appearance request exceeds 64 KiB'))
            self.input.clear()
            return True
        while b'\n' in self.input:
            line, _, tail = self.input.partition(b'\n')
            self.input = bytearray(tail)
            try:
                request = json.loads(line)
                if not isinstance(request, dict):
                    raise ValueError('Appearance request must be an object')
                if request.get('op') not in ('apply', 'restore', 'restore-session', 'status', 'csd', 'profile'):
                    raise ValueError('Expected apply, restore, csd or status operation')
                self.enqueue(request)
            except (ValueError, UnicodeDecodeError) as error:
                self.emit(dict(self.engine.last, ok=False, busy=self.running, error=str(error)))
        return True

    def changed(self, monitor, file, other, event):
        paths = {f.get_path() for f in (file, other) if f is not None}
        config, state = appearance.config_root(), appearance.state_root()
        relevant = {str(config / 'kdeglobals'), str(config / 'kwinrc'), str(config / 'kdedefaults'), str(config / 'kdedefaults/kdeglobals'), str(state / 'appearance.json'), str(state),
                    str(state / 'csd-state.json'), str(state / 'csd-assets.json'),
                    str(config / 'gtk-3.0'), str(config / 'gtk-4.0'),
                    str(config / 'gtk-3.0/settings.ini'), str(config / 'gtk-4.0/settings.ini'),
                    str(config / 'gtk-3.0/gtk.css'), str(config / 'gtk-4.0/gtk.css'),
                    str(config / 'gtk-3.0/macshell-traffic-lights.css'), str(config / 'gtk-4.0/macshell-traffic-lights.css'),
                    str(config / 'gtk-3.0/window_decorations.css'), str(config / 'gtk-4.0/window_decorations.css'),
                    str(config / 'xsettingsd'), str(config / 'xsettingsd/xsettingsd.conf'),
                    str(appearance.receipt_path('@darkly')), str(appearance.receipt_path('@darkly').parent),
                    '/etc/opt/chrome/policies/managed/ii-theme.json'}
        policy_event = any(Path(p) == directory or Path(p) in directory.parents or Path(p).parent == directory for p in paths for directory in csd.POLICY_DIRS)
        if paths & relevant or policy_event:
            self.schedule()

    def schedule(self):
        if self.debounce:
            self.GLib.source_remove(self.debounce)
        self.debounce = self.GLib.timeout_add(150, self.refresh)

    def refresh(self):
        self.debounce = 0
        # Reattach after directory replacement (e.g. regenerated managed policies).
        for monitor in self.monitors.values():
            monitor.cancel()
        self.monitors.clear()
        self.watch_directories()
        self.enqueue({'op': 'refresh'})
        return False

    def watch_directories(self):
        for path in (appearance.config_root(), appearance.config_root() / 'kdedefaults', appearance.state_root().parent, appearance.state_root(),
                     appearance.config_root() / 'gtk-3.0', appearance.config_root() / 'gtk-4.0',
                     appearance.config_root() / 'xsettingsd',
                     appearance.receipt_path('@darkly').parent, appearance.data_roots()[0],
                     *(p for directory in csd.POLICY_DIRS for p in (directory, *directory.parents))):
            if str(path) in self.monitors or not path.is_dir():
                continue
            monitor = self.Gio.File.new_for_path(str(path)).monitor_directory(self.Gio.FileMonitorFlags.WATCH_MOVES, None)
            monitor.connect('changed', self.changed)
            self.monitors[str(path)] = monitor

    def portal_changed(self, connection, sender, path, interface, signal, parameters, data=None):
        namespace, key, value = parameters.unpack()
        if namespace == 'org.freedesktop.appearance' and key == 'color-scheme':
            self.schedule()

    def dconf_changed(self, connection, sender, path, interface, signal, parameters, data=None):
        try:
            prefix = parameters.unpack()[0]
        except Exception:
            prefix = ''
        if any(str(prefix).startswith(p) for p in ('/org/gnome/desktop/interface', '/org/gnome/desktop/wm/preferences')):
            self.schedule()

    def stop(self):
        self.closed = True
        self.queue.clear()
        self.loop.quit()

    def run(self):
        self.watch_directories()
        self.dconf_signal_id = 0
        try:
            self.bus = self.Gio.bus_get_sync(self.Gio.BusType.SESSION, None)
            self.signal_id = self.bus.signal_subscribe('org.freedesktop.portal.Desktop', 'org.freedesktop.portal.Settings',
                'SettingChanged', '/org/freedesktop/portal/desktop', None, self.Gio.DBusSignalFlags.NONE, self.portal_changed)
            self.dconf_signal_id = self.bus.signal_subscribe(None, 'ca.desrt.dconf.Writer',
                'Notify', None, None, self.Gio.DBusSignalFlags.NONE, self.dconf_changed)
        except Exception as error:
            # File monitoring still works if the portal bus is temporarily unavailable.
            print('Appearance portal subscription unavailable: ' + str(error), file=sys.stderr)
        self.GLib.io_add_watch(0, self.GLib.IO_IN | self.GLib.IO_HUP | self.GLib.IO_ERR, self.read_input)
        self.enqueue({'op': 'startup'})
        try:
            self.loop.run()
        finally:
            for monitor in self.monitors.values():
                monitor.cancel()
            if self.bus and self.signal_id:
                self.bus.signal_unsubscribe(self.signal_id)
            if self.bus and getattr(self, 'dconf_signal_id', 0):
                self.bus.signal_unsubscribe(self.dconf_signal_id)
            self.pool.shutdown(wait=True, cancel_futures=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', default='stream', choices=['stream'])
    parser.parse_args()
    try:
        import gi
        gi.require_version('Gio', '2.0')
        from gi.repository import Gio, GLib
        Bridge(Gio, GLib).run()
        return 0
    except Exception as error:
        try:
            value = appearance.status()
        except Exception:
            value = {}
        value.update(ok=False, busy=False, error=str(error))
        # Startup failure only: no bridge output queue exists yet.
        try:
            os.write(1, (json.dumps(value) + '\n').encode())
        except OSError:
            pass
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
