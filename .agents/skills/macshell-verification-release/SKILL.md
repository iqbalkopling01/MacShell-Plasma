---
name: macshell-verification-release
description: Verify and release MacShell Plasma changes — test suites, QML/shader compilation, nested KWin, temp-HOME install/doctor/uninstall, packaging, checksums, acceptance gates. Use before claiming any change complete.
---

# MacShell Verification & Release

Commands and gates: `docs/QUALITY_GATES.md`. Evidence ledger:
`FEATURE_MATRIX.md`, `VALIDATION.md`, `RELEASE_CHECKLIST.md`, `BENCHMARK.md`.

## Evidence levels (never conflate)

Unit → mocked-service → synthetic scene → nested compositor → main-desktop
acceptance. Report the level with every result. NOT TESTED and BLOCKED are
honest statuses; documentation or screenshots alone never make PASS.

## Standard suites

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s packaging/tests -v
python3 -m unittest discover -s integrations -p 'test_*.py' -v   # needs KDE tools (kwriteconfig6) + python3-dbus/gi
dbus-run-session -- env MACSHELL_TEST_PRIVATE_DBUS=1 python3 -m unittest discover -s backend/tests -v
node backend/tests/dock_identity.test.cjs
node backend/tests/dock_visibility.test.cjs
node backend/tests/qml_adapter.test.cjs
node backend/tests/control_center.test.cjs
node kwin/tests/bridge.test.cjs
python3 packaging/smoke.py            # temp-HOME install/doctor/uninstall
python3 scripts/check-port.py --qmllint <qt>/bin/qmllint --qmlcachegen <qt>/bin/qmlcachegen
```

Environment gaps (missing `kwriteconfig6`, dbus/gi, Quickshell, KWin) are
BLOCKED with the exact missing piece — not failures to hide or bypass.
CI (`.github/workflows/checks.yml`) is headless only: no compositor, QML
rendering, or release publishing.

## Renderer verification

Shader compile (`qsb`, `scripts/check-shaders.py`), effect build against exact
KWin headers, `RunSelfTest()` synthetic clipping/SDF contracts, nested KWin
rendering + hit-testing, fallback switching (Native Blur ↔ Advanced ↔ True
Liquid Glass), fullscreen/lock suspension. Main-compositor activation needs
artifact + SHA-256 + ABI check + backup + rollback + explicit approval +
fresh-login fingerprint verification.

## Release records

Public export is a reviewed source tree (`packaging/public_export.py`,
`PUBLIC_EXPORT.md`) excluding private backups/logs/profiles/artifacts.
Record checksums, benchmark scenario + hardware, and gate results; keep
`FEATURE_MATRIX.md` statuses accurate (PARTIAL/NOT TESTED stay until direct
acceptance). Never push, merge to `main`, tag, or publish without explicit
instruction.
