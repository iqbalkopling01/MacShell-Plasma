# Testing & Recovery

Suites and commands: `docs/QUALITY_GATES.md`; skill:
`.agents/skills/macshell-verification-release/`.

- Evidence levels: unit / mocked service / synthetic scene / nested KWin /
  main-desktop acceptance — always state the level.
- CI is headless (packaging + integrations + backend on private bus + Node
  contracts + temp-HOME smoke + public export). It is not compositor
  qualification.
- Integrations tests use real `kwriteconfig6` on KDE hosts and hermetic temp-HOME
  fixtures on headless Ubuntu CI runners (`python3-dbus`, `python3-gi`,
  `python3-pyqt6`, `dbus-x11`); `plasma_shortcuts.py` guards non-KDE / offline-bus
  `restore` cleanly without D-Bus auto-activating `kglobalacceld`.
- Recovery: installer journals managed destinations; uninstall restores only
  still-owned values (CAS) and preserves later user edits. Renderer rollback:
  `renderer-rollback.sh` / `renderer-disable.sh`; emergency TTY disable must
  exist before any main-compositor effect activation.
- Never restart KWin or log the user out automatically; changed same-path
  plugin needs coordinated fresh login + fingerprint check.
