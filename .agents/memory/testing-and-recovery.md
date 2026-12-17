# Testing & Recovery

Suites and commands: `docs/QUALITY_GATES.md`; skill:
`.agents/skills/macshell-verification-release/`.

- Evidence levels: unit / mocked service / synthetic scene / nested KWin /
  main-desktop acceptance — always state the level.
- CI is headless (packaging + integrations + backend on private bus + Node
  contracts + temp-HOME smoke + public export). It is not compositor
  qualification.
- Integrations tests need KDE host tools (`kwriteconfig6`, dolphin kcfg,
  adw-gtk3) and `python3-dbus`/`python3-gi`; absence = BLOCKED, not PASS.
- Recovery: installer journals managed destinations; uninstall restores only
  still-owned values (CAS) and preserves later user edits. Renderer rollback:
  `renderer-rollback.sh` / `renderer-disable.sh`; emergency TTY disable must
  exist before any main-compositor effect activation.
- Never restart KWin or log the user out automatically; changed same-path
  plugin needs coordinated fresh login + fingerprint check.
