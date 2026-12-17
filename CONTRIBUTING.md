# Contributing

Work on a branch or isolated worktree. Preserve upstream copyright and
component-local licenses. Keep changes scoped and describe the problem, resulting
behavior, verification and remaining limitations.

Useful checks from the source root:

```sh
python3 -m unittest discover -s packaging/tests -v
python3 -m unittest discover -s integrations -p 'test_*.py' -v
python3 packaging/smoke.py
node backend/tests/dock_identity.test.cjs
node kwin/tests/bridge.test.cjs
```

Some backend tests require `python3-dbus`, PyGObject and a private session bus:

```sh
dbus-run-session -- env MACSHELL_TEST_PRIVATE_DBUS=1 python3 -m unittest discover -s backend/tests -v
```

The packaging smoke test uses a temporary HOME; it does not start a real shell.
Optional QML compilation and native compositor checks are documented separately.
Record skipped checks explicitly. Do not label a mocked or nested result as main
session acceptance.

Never run tests against someone else's browser profile, close unrelated windows,
or change global theme/shortcut settings without the intended test scope. Use
synthetic pages, temporary profiles and isolated buses for reproducible evidence.
Do not attach raw user logs, screenshots or recovery files to public issues.

Public exports use `packaging/public_export.py`; see `PUBLIC_EXPORT.md`. Keep
release gates open until corresponding evidence exists. Do not add remote fetches,
ABI bypasses or automatic native-plugin activation to simplify a test.
