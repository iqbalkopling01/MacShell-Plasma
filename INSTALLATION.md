# Installation

0.2.0 remains gated integration work. Read `COMPATIBILITY.md` and the release
checklist. Start from a reviewed source directory, not a private evidence archive.

## Inspect first

```sh
sh install-plasma.sh --dry-run
sh install-plasma.sh --doctor --json
```

The doctor reports missing dependencies and session services. Before installation,
its installed-source checks may be unavailable. Install required dependencies with
your distribution's package manager; there is no curl-to-shell bootstrap here.

## Install as the desktop user

Stop an existing installation first:

```sh
~/.local/bin/macshell-plasma stop
```

Skip that command on a first installation when the launcher does not exist.
Then install, check and start:

```sh
sh install-plasma.sh
~/.local/bin/macshell-plasma doctor --json
~/.local/bin/macshell-plasma start
~/.local/bin/macshell-plasma status --json
```

Add `--autostart` to the install command only when you want KDE-session autostart.
An already opted-in autostart survives upgrades. Identical installs are no-ops.
The launcher is placed in `~/.local/bin`; configuration, data and state follow
`XDG_CONFIG_HOME`, `XDG_DATA_HOME` and `XDG_STATE_HOME` (with standard defaults).
Use the same XDG environment when upgrading or uninstalling.

The installer retains original restore points and previous installed files.
It does not select a global theme or auto-load an unknown native KWin plugin.
Optional renderer builds and activations are separate, compatibility-gated steps;
consult the current architecture and glass-rendering documentation. Do not reuse a
historical binary on a different KWin build.

## Distribution packaging

No PKGBUILD or remote-fetch recipe is supplied yet: there is no approved public
0.2.0 release URL and immutable source checksum. Use the local source installer.
A distribution recipe should be added only after the public export and dependency
matrix are reviewed; native effects should be separate optional packages.

## Optional matched Quickshell runtime

If the distribution Quickshell warns that its Qt build version differs from the
current runtime, rebuild that same source against the installed Qt and validate
it before selection. This is not a request to upgrade system Qt or suppress the
warning. The project can stage a previously verified private build separately
from its managed install tree:

```sh
python3 packaging/quickshell_runtime.py stage --prefix /path/to/verified-prefix --evidence /path/to/result.json
python3 packaging/quickshell_runtime.py select /path/printed/by/stage
python3 packaging/quickshell_runtime.py status
```

These are explicit operations, not installer side effects. `stage` uses a
version/hash-specific directory under the user's data location; `select` records
only MacShell's choice and prints its rollback directory. The normal launcher
uses that choice for start, restart, autostart and IPC without changing global
PATH. A stale Qt version or changed binary fails closed until rebuilt/revalidated
or explicitly deselected. System Quickshell and unrelated configurations are not
modified. The staged binary remains dynamically linked to host Qt.

To return to normal PATH-based discovery, run
`python3 packaging/quickshell_runtime.py system`. To restore a prior selection,
use `python3 packaging/quickshell_runtime.py restore /path/to/printed/backup`;
rollback refuses to overwrite a later changed selection. Neither command restarts
a running shell. Retained runtime directories are not automatically removed.

## Build the selected optional effect

```sh
python3 packaging/build_renderer.py --output /path/to/private-build
```

This builds only `effects/macshell-refraction` with two jobs and writes a local
build manifest. It does not install or load a plugin. Unknown KWin compatibility
remains a hard build/activation boundary; historical experiments are not a fallback.

When replacing a native effect at a path previously used by KWin, defer writing
its user approval marker/gate until a coordinated fresh Plasma login. KWin may
retain the old shared library after unload. The renderer installer reports
`pluginPathDiscoverable` separately from `residentCodeVerified: false` and
conservatively requires a fresh compositor; finding the file does not verify
resident code. Do not force-load or automatically restart KWin to bypass this.
