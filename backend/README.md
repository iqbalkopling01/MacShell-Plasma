# MacShell Plasma KWin bridge

This backend replaces MacShell's Hyprland window IPC. It targets Plasma 6.3 or
later in a Wayland session. It does not start a compositor or replace KWin.

## Runtime requirements

- Python 3.10 or later.
- `dbus-python` and PyGObject with GLib. EndeavourOS/Arch packages:
  `python-dbus` and `python-gobject`.
- The session D-Bus and the running KWin service `org.kde.KWin`.
- `XDG_SESSION_TYPE=wayland` and `XDG_RUNTIME_DIR` from the user's login session.

The launcher starts this executable as a child process:

```sh
backend/macshell-plasma-bridge daemon
```

The daemon finds `../kwin/main.js` relative to its own resolved executable path.
An explicit path is also supported:

```sh
backend/macshell-plasma-bridge daemon --script /absolute/path/to/kwin/main.js
```

It loads one transient script named `macshell-plasma-bridge` through KWin's
scripting D-Bus API. It unloads that script on clean exit. It does not change
`kwinrc`, install an always-enabled KWin package, change shortcuts, or modify
desktop/window rules. After an abnormal exit, the next daemon start replaces its
old transient script.

## Quickshell interface

```sh
backend/macshell-plasma-bridge stream
backend/macshell-plasma-bridge status
backend/macshell-plasma-bridge stop
```

`stream` writes one complete JSON snapshot per line. Use `Quickshell.Io.Process`
with a `SplitParser`. Arguments belong in a QML string array, not in a shell
command string. The stream reconnects when the daemon restarts. It publishes an
empty `ready:false` snapshot on disconnect so the UI can discard stale windows.
It does not auto-start the daemon.

`status` emits JSON and exits with code 0 only after the first valid KWin
snapshot. A running daemon that is waiting for KWin exits with code 1.

The socket defaults to:

```text
$XDG_RUNTIME_DIR/macshell-plasma/bridge.sock
```

`MACSHELL_PLASMA_SOCKET` can select a different absolute path. Its parent must
belong to the current user and have mode `0700`. The daemon creates its private
default directory when needed. The socket has mode `0600`, and the server
checks Linux `SO_PEERCRED` for every connection.

## Snapshot schema, version 1

Each snapshot includes:

| Field | Meaning |
| --- | --- |
| `schemaVersion` | `1` |
| `ready`, `connected` | True when a valid current KWin snapshot is available |
| `error` | An empty string when ready, otherwise a diagnostic |
| `sequence` | Increasing sequence number within the current daemon |
| `receivedAt` | Unix timestamp when a changed KWin snapshot arrived |
| `activeWindowId` | KWin UUID string, or an empty string |
| `activeOutputName` | Output name such as `eDP-1` |
| `currentDesktopId` | Current desktop UUID from KWin |
| `currentActivity` | Current Plasma activity ID |
| `windows` | Application windows, ordered from bottom to top |
| `outputs` | Logical display geometry and scale |
| `desktops` | `{id, name, index}`, where index starts at 1 |
| `capabilities` | Supported capabilities; live window capture is false |

The sequence resets when the daemon restarts. Consumers must accept the first
snapshot of a new stream even if its number is lower than a previous number.
Identical snapshots can repeat as a transport heartbeat every 15 seconds.

A window contains:

```json
{
  "id": "{26e597e4-1077-4090-a239-346098b7f300}",
  "title": "Dolphin",
  "appId": "org.kde.dolphin",
  "resourceClass": "dolphin",
  "pid": 1234,
  "active": true,
  "minimized": false,
  "maximized": false,
  "maximizeMode": 0,
  "fullscreen": false,
  "desktopIds": ["desktop-uuid"],
  "onAllDesktops": false,
  "output": "eDP-1",
  "geometry": {"x": 100, "y": 60, "width": 900, "height": 700},
  "stackingIndex": 3,
  "type": "normal",
  "visible": true,
  "onCurrentActivity": true,
  "activities": [],
  "demandsAttention": false,
  "canMinimize": true,
  "canMaximize": true,
  "canClose": true,
  "canFullscreen": true,
  "hasApplicationMenu": true,
  "appMenuService": "",
  "appMenuPath": ""
}
```

Geometry uses KWin's logical desktop coordinates, including negative origins on
multi-monitor layouts. It is not physical pixel geometry. `maximizeMode` is 0
for restored, 1 for vertical, 2 for horizontal, and 3 for full maximization.

Normal application windows and dialogs are included. Desktop surfaces, docks,
popups, outlines, deleted windows, and `skipTaskbar` windows are excluded.
`visible` also checks minimization, the output's current desktop, and activity.
Windows on other desktops remain in the array for application grouping.

An output contains `{name, x, y, width, height, scale, currentDesktopId, active}`.
The script feature-detects KWin's per-output desktop methods. Older supported
Plasma releases report the shared current desktop for every output.

KWin exposes `hasApplicationMenu` to scripts. Its application-menu service/path
accessors are C++-only in the sources checked for this port, so those two strings
are empty. They are not sufficient to implement a global menu. This bridge does
not synthesize application shortcuts or pretend a menu exists.

## Window actions

Pass one JSON object as one argument. Do not interpolate it into `sh -c`.

```sh
backend/macshell-plasma-bridge action '{"action":"focus","windowId":"WINDOW_UUID"}'
backend/macshell-plasma-bridge action '{"action":"close","windowId":"WINDOW_UUID"}'
backend/macshell-plasma-bridge action '{"action":"minimize","windowId":"WINDOW_UUID","value":true}'
backend/macshell-plasma-bridge action '{"action":"maximize","windowId":"WINDOW_UUID","value":"toggle"}'
backend/macshell-plasma-bridge action '{"action":"fullscreen","windowId":"WINDOW_UUID","value":false}'
backend/macshell-plasma-bridge action '{"action":"moveToDesktop","windowId":"WINDOW_UUID","desktopId":"DESKTOP_UUID"}'
backend/macshell-plasma-bridge action '{"action":"switchDesktop","desktopId":"DESKTOP_UUID","outputName":"eDP-1"}'
backend/macshell-plasma-bridge action '{"action":"showDesktop"}'
```

`minimize` defaults to `true`. `maximize` and `fullscreen` default to `"toggle"`.
All three accept a JSON boolean or the string `"toggle"`. `outputName` is
optional for `switchDesktop`. `showDesktop` toggles KWin's native show-desktop
mode. `refresh` explicitly requests a new snapshot.

A window action may use an exact selector instead of `windowId`:

```sh
backend/macshell-plasma-bridge action '{"action":"focus","selector":{"appId":"org.quickshell","title":"MacShell Settings"}}'
```

`appId` and `title` are exact matches, combined when both are present. The command
fails if it matches zero or multiple windows. There is no regex, script, shell,
keyboard-injection, or arbitrary D-Bus method command.

An acknowledgement such as
`{"ok":true,"status":"requested","windowId":"…","requestId":"…"}` means KWin
accepted the operation. A Wayland application can commit its new size/state
later, or constrain it. The next state snapshot is authoritative. A timed-out
action is not retried automatically, because close and toggle actions must not
run twice. Focus restores a minimized window and switches to one of its
desktops/activities before activation.

## Event flow and recovery

KWin pushes snapshots on window, geometry, desktop, activity, and display
changes. A single-shot 16 ms timer coalesces bursts of signals while something
changes. There is no per-frame window polling when idle. Pointer motion only
schedules a snapshot when the active display name changes.

The daemon owns `io.github.macshell.Plasma` at `/io/github/macshell/Plasma`.
`PublishState`, `ReportError`, `NextAction`, and `Complete` accept calls only from the current
unique D-Bus owner of `org.kde.KWin`. `NextAction` is an asynchronous long poll,
released after 10 seconds when idle. It supplies allowlisted data to the script.
The daemon reloads its script if that action channel stops heartbeating for
30 seconds, and reloads after KWin's D-Bus owner changes. Socket clients only
subscribe or submit typed commands.

## Validation

```sh
python3 -m unittest discover -s backend/tests -v
node kwin/tests/bridge.test.cjs
node backend/tests/qml_adapter.test.cjs
```

The tests cover JSON rejection, selectors as data, command bounds, Unix-peer
identity checks, request framing, action queue/cancellation/completion, ready and
offline state, and mocked KWin window operations. The socket integration tests
exercise the actual server and CLI on hosts that permit Unix sockets.

The QML adapter contract executes the actual embedded JavaScript functions with
small QObject stand-ins. It checks stable UUID/object identity, unchanged
heartbeat suppression, reconnect, model lifetime, multi-desktop/activity
visibility, and immutable queued actions. An optional isolated real Qt6 test is
available as `python3 backend/tests/qt_window_smoke.py` when PySide6 is installed
in the test environment. PySide6 is not an installed bridge dependency.

At implementation time, 19 Python tests and the Node KWin mock contract passed.
The adapter JavaScript test and isolated Qt6 window-model test also passed.
Five real socket tests were skipped because the execution sandbox rejects Unix
socket creation with `EPERM`. This environment has no Plasma session and lacks
dbus-python/PyGObject. Live KWin, Qt signal delivery, multi-monitor behavior,
actual application acknowledgement, and login/restart recovery still require
testing in the target Plasma Wayland session. Mock tests do not establish that
the full desktop port is production-ready.

The 0.1.1 compatibility review uses the reported Plasma/KWin 6.8.3,
Qt 6.12.0, and Quickshell 0.3.2 environment. The KWin 6.8 source retains the
script loader, timer, window properties, output geometry/scale signals, and
per-output desktop methods used here. Its `LogicalOutput` objects expose the
same properties consumed by this bridge. No geometry or desktop API shim is
needed for the reported single display at scale 1. The adapter now inherits
Quickshell's `Singleton`, which registers its object tree for the singleton
reload lifecycle. This is a source/API review, not a live compositor test.

Version 0.1.2 uses `GLibUnix.signal_add` when the `GLibUnix` 2.0 typelib is
available. Older installations retain `GLib.unix_signal_add`. Both routes
dispatch SIGINT and SIGTERM through the same shutdown callback. This removes
the deprecation warning on recent PyGObject without changing the daemon's
shutdown behavior.

## API sources

- [KDE KWin scripting API](https://develop.kde.org/docs/plasma/kwin/api/).
- [KDE KWin scripting tutorial](https://develop.kde.org/docs/plasma/kwin/).
- [Plasma 6.3 Window properties and methods](https://github.com/KDE/kwin/blob/Plasma/6.3/src/window.h).
- [Plasma 6.3 script loading, timers, and D-Bus callbacks](https://github.com/KDE/kwin/blob/Plasma/6.3/src/scripting/scripting.cpp).
- [Plasma 6.3 output geometry and scale properties](https://github.com/KDE/kwin/blob/Plasma/6.3/src/core/output.h).
- [Plasma 6.8 workspace scripting API](https://github.com/KDE/kwin/blob/Plasma/6.8/src/scripting/workspace_wrapper.h).
- [Plasma 6.8 script loader and timers](https://github.com/KDE/kwin/blob/Plasma/6.8/src/scripting/scripting.cpp).
- [Plasma 6.8 LogicalOutput properties](https://github.com/KDE/kwin/blob/Plasma/6.8/src/core/output.h).
- [Quickshell Process](https://quickshell.org/docs/v0.3.0/types/Quickshell.Io/Process/) and
  [SplitParser](https://quickshell.org/docs/v0.3.0/types/Quickshell.Io/SplitParser/).
- [Quickshell Singleton](https://quickshell.org/docs/v0.3.0/types/Quickshell/Singleton/)
  and its [0.3.2 implementation](https://github.com/quickshell-mirror/quickshell/blob/v0.3.2/src/core/singleton.cpp).
- [GLibUnix signal API and language-binding signature](https://docs.gtk.org/glib-unix/func.signal_add_full.html).
- [PyGObject 3.58.1 GLibUnix overrides](https://github.com/GNOME/pygobject/blob/3.58.1/gi/overrides/GLibUnix.py).
