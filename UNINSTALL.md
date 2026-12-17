# Uninstall and recovery

Stop the shell, inspect the plan, then uninstall as the same user and with the
same XDG environment used for installation:

```sh
~/.local/bin/macshell-plasma stop
sh install-plasma.sh --uninstall --dry-run
sh install-plasma.sh --uninstall
```

The installed launcher also supports `macshell-plasma uninstall`. The source
installer remains useful if the launcher has been damaged.

Uninstall restores the files that existed before the first installation. It
retains a pre-removal copy of the currently installed trees, including user edits,
under `$XDG_STATE_HOME/macshell-plasma/backups/uninstall-*` (default
`~/.local/state/macshell-plasma/backups/`). The command prints its exact location.
Settings and backups remain available. Repeating uninstall is harmless when no
installation manifest remains.

If a transaction fails, do not delete its backups or edit its manifest to force
completion. Stop any writer and investigate the error; detected concurrent writes
abort replacement. A failed replacement rolls back already-replaced destinations.
Snapshots consume disk space and are deliberately not pruned automatically.

Package uninstall is not a global desktop reset. It handles package destinations
and the shortcut lease. Separately enabled GTK/CSD, browser-launch, appearance or
native-renderer integrations have their own explicit rollback instructions and
ownership checks. Disable or restore those deliberately before removing helpers
that you still need. A loaded compositor plugin may require a new login to leave
memory; never kill the main compositor as an uninstall shortcut.

## Downgrade and emergency stop

Uninstall is not a previous-version rollback: it restores the first-install
baseline. To downgrade, stop MacShell, verify a retained previous source checkout,
then use the current transactional installer with `--source /path/to/previous-source`
(first with `--dry-run`). This creates an update backup while retaining settings
and original restore points. Review version-specific optional integrations before
replacing their helpers. A successful copy does not prove compatibility with
newer system libraries; run `macshell-plasma doctor` in the graphical KDE session
before starting the older version.

From a TTY, log in as the same user and run `~/.local/bin/macshell-plasma stop`
with the same XDG environment. The command targets the recorded MacShell session,
not all Quickshell instances. If the installed launcher is damaged, the retained
source `packaging/macshell_plasma.py stop` provides the same bounded operation.
A missing session bus can prevent shortcut cleanup; use the existing same-user
bus, not a new D-Bus session. Inspect errors instead of using `killall` or `pkill`.
Return to the existing graphical session for doctor/start. Do not stop KWin,
plasmashell, or personal applications as part of this core recovery procedure.
