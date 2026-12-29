# Quality Gates — 0.3.0

Evidence levels: unit → mocked service → synthetic scene → nested compositor
→ main-desktop acceptance. A gate passes only at its stated level; missing
environment pieces are BLOCKED with the exact gap, never silently skipped
into PASS.

## Commands

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s packaging/tests -v
python3 -m unittest discover -s integrations -p 'test_*.py' -v
dbus-run-session -- env MACSHELL_TEST_PRIVATE_DBUS=1 \
  python3 -m unittest discover -s backend/tests -v
node backend/tests/dock_identity.test.cjs
node backend/tests/dock_visibility.test.cjs
node backend/tests/qml_adapter.test.cjs
node backend/tests/control_center.test.cjs
node backend/tests/glass_morph.test.cjs
node kwin/tests/bridge.test.cjs
python3 packaging/smoke.py   # temp-HOME install/doctor/uninstall
python3 scripts/check-port.py --qmllint <qt>/bin/qmllint \
  --qmlcachegen <qt>/bin/qmlcachegen
python3 packaging/public_export.py --output <dir>
```

Prerequisites: Node 22+, `python3-dbus`, `python3-gi`, `python3-pyqt6`, `dbus-x11` (CI).
`integrations/` uses real `kwriteconfig6` when installed on KDE hosts and hermetic
isolated-HOME fixtures when running on headless non-KDE CI runners; live KDE
integration acceptance remains separate from mocked CI unit tests. QML
syntax/bytecode via Qt 6.12 tools; full QML runtime needs Quickshell. Shader
bundles: `scripts/check-shaders.py` (+ PySide6/qsb).

## Gates

| Gate | Level | Requirement |
|---|---|---|
| Unit + contracts | unit/mocked | Suites above green; new behavior has a regression test that failed before the change |
| QML compile | synthetic | `qmllint` clean of new errors, `qmlcachegen` bytecode OK for touched files |
| Renderer contract | synthetic | `RunSelfTest()` clipping/SDF/scale cases; fallback switching verified |
| Nested KWin | nested | Rendering + hit-testing + morph geometry at 1.0x (1.25/1.5/2.0 for P0.4) |
| Install cycle | synthetic | Temp-HOME install → doctor → uninstall restores owned values (CAS), Niri/Hyprland no-op |
| Performance | nested/main | 60 FPS, presentation P95 ≤ 16.7 ms, 0 frames > 20 ms, identical scenario before/after |
| Main-desktop acceptance | main | Coordinated live check (hardware keys, lock, fullscreen, DE switch) — only with approval; required before PASS on user-visible P0/P1 items |
| Release | — | Public export audit, checksums, feature-matrix statuses accurate, no push/merge/tag without explicit instruction |
