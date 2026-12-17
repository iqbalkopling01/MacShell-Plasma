# Troubleshooting

Start with the installed diagnostics:

```sh
~/.local/bin/macshell-plasma doctor --json
~/.local/bin/macshell-plasma status --json
~/.local/bin/macshell-plasma logs --lines 80
```

Inspect logs locally and redact paths, application/window titles and session data
before sharing. A doctor failure outside a live KDE Wayland session can be expected.

- **No shell or duplicate launch:** inspect status and logs; stop the owned instance
  before an upgrade. Do not kill every Quickshell process on the machine.
- **Renderer unavailable:** keep the native fallback. Verify the exact KWin build
  against the selected effect's requirements; don't copy in an old binary or
  bypass compatibility checks. Requested and effective rendering can differ.
- **Caption buttons missing:** verify the application uses its supported native
  GTK theme and that its separate system titlebar is disabled when integrated
  tabbar controls are desired. Custom application titlebars have separate limits.
- **Theme mismatch:** inspect native and per-app settings. Do not repeatedly write
  preference files while an application is running. Follow the appearance guide
  before changing browser toolkit options or global themes.
- **Global menu missing:** the focused application may not export a supported menu.
  A missing exporter is not permission to inspect unrelated application data.
- **Installer reports a changed destination:** stop the writer and retry. Review
  retained snapshots rather than removing manifests or forcing deletion.

Report reproducible problems using the issue template, with the feature matrix's
status and a synthetic test where possible. Historical screenshots cannot prove a
current regression is fixed.
