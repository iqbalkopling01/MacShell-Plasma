# Development Workflow — 0.3.0

Branch: `feat/0.3.0-tahoe-parity`. `main` is the 0.2.0 stable baseline;
divergence is intentional — never merge/rebase/reset/force-push or push
without explicit instruction. Local commits after verification are allowed.

## Per-change loop

1. Inspect exact files and current behavior; verify roadmap status in code +
   tests before trusting it (`docs/ROADMAP-0.3.0.md` is the backlog).
2. State the user-visible defect/behavior and acceptance criteria.
3. Trace ownership (QML → Plasma adapter → bridge/integration → native service).
4. Add/update a failing regression test (Python unittest, Node contract,
   QML test, synthetic renderer contract).
5. Implement the smallest coherent change; one primary agent writes files
   sequentially; read-only review agents allowed.
6. Targeted validation, then relevant regression suites (`QUALITY_GATES.md`).
7. Review diff: security, licensing, performance, architecture, multi-DE
   isolation, reversibility.
8. Update roadmap status, scorecard, docs, `.agents/memory/` when durable
   knowledge changes. Statuses: TODO / IN PROGRESS / PASS / BLOCKED / NOT TESTED.
9. Commit locally with evidence in the message. Report files changed, tests
   run + results, remaining risks, next task.

## Environment

- Target runtime: KDE Plasma Wayland, KWin 6.8.3, Quickshell 0.3.2, Qt 6.12.x.
- Headless QML work: Qt 6.12 `qmllint`/`qmlcachegen`/`qmltestrunner` with
  `QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software`.
- Nested KWin for renderer/hit-testing; never restart the main compositor or
  activate experimental effects there without the full approval procedure
  (`GLASS_RENDERING.md`).
- Project skills: `.agents/skills/`; memory index: `.agents/memory/MEMORY.md`.
  Load on demand; keep logs in files, summaries concise.
