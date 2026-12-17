# MacShell Plasma — Agent Instructions

MacShell Plasma adapts MacShell (MIT, retained notice) for KDE Plasma Wayland:
a Quickshell menu bar, Dock, Spotlight, Control Center and desktop controls over
native KDE services, with optional KWin-native Liquid Glass refraction.
`0.2.0` is the locked stable baseline; `0.3.0` targets ~80% macOS Tahoe 26
visual/interaction parity. Authoritative backlog: `docs/ROADMAP-0.3.0.md`.
Current state: `docs/ARCHITECTURE_CURRENT.md`, score: `docs/TAHOE_DESIGN_SCORECARD.md`.

## Stack and boundaries

- Quickshell 0.3.2 + Qt 6.12.x QML (`MacShell/`, `MacShell/Plasma/` adapters).
- KWin 6.8.3 Wayland; JS bridge (`kwin/main.js`) and optional native effect
  (`effects/macshell-refraction/refraction.cpp`, exact-ABI pinned, 100% scale).
- Python backend + D-Bus bridge (`backend/`), KDE integrations (`integrations/`),
  transactional installer/recovery (`packaging/`).
- Native KDE services own authentication, notifications, clipboard, recording,
  appearance. Never replace them with a second daemon or fake UI state.

## Required skills

Project skills in `.agents/skills/` (load on demand, not all at once):
`macshell-plasma-maintainer`, `macos-tahoe-design-system`,
`quickshell-qml-engineering`, `kwin-glass-rendering`,
`macshell-verification-release`. Global Superpowers (debugging, TDD, plans,
code review, verification) and Qt skills (qt-qml, qt-qml-review, qt-qml-test,
qt-qml-test-run, qt-ui-design, qt-qml-profiler) apply where installed; do not
vendor copies into this repo.

Project memory index: `.agents/memory/MEMORY.md` — read only the file relevant
to the task.

## Safety (non-negotiable)

- Never touch NVIDIA/PRIME, kernel, bootloader, gaming setup, browser profiles,
  or recovery backups. Never restart the active KWin compositor automatically.
- Every Plasma/GTK/KWin/autostart/env mutation must verify `KDE` in
  `$XDG_CURRENT_DESKTOP`, journal the original value, and restore only values
  MacShell still owns (compare-and-swap). Niri/Hyprland sessions stay untouched.
- Never install/activate an experimental native effect in the main compositor
  without verified artifact + ABI check + backup + rollback + explicit approval.
  Test in nested KWin / synthetic scenes first.
- Preserve renderer modes and instant Native Blur fallback (`Ctrl+Alt+Shift+G`):
  Native Blur, Advanced Glass, True Liquid Glass (`dual-kawase-v2`).
- Do not merge/rebase/reset/force-push `main` or `feat/0.3.0-tahoe-parity`, and do
  not push or publish without explicit instruction. Local commits after
  verification are allowed.

## Licensing and provenance

Clean-room MIT implementation. Tahoe/Apple material is a visual benchmark only:
no Apple code, logos, fonts, icons, wallpapers, or proprietary artwork.
Do not copy code from repositories without a verified compatible license
(notably `bea4dev/true-liquid-glass-shojiwm` — concepts only). Keep
`THIRD_PARTY_NOTICES.md` accurate; the root MIT notice is not a blanket license.

## Engineering workflow

Inspect exact files → identify user-visible behavior → trace ownership →
concise plan + acceptance criteria → failing regression test → smallest coherent
change → targeted validation → relevant regression suite → diff review
(security/license/perf/architecture) → update docs/memory → commit.
One primary agent writes files sequentially; read-only review agents are fine.
Do not start multiple unrelated P1/P2 features in one batch.

## Performance budget

60 FPS on i5-1035G1 + Intel UHD G1 / MX330 2 GB: presentation P95 ≤ 16.7 ms,
zero frames > 20 ms in the defined benchmark, auto-suspend expensive rendering
on fullscreen/lock/gaming, instant Native Blur fallback. No performance claim
without comparable before/after evidence (`BENCHMARK.md` method).

## Evidence-based completion

Distinguish unit / mocked-service / synthetic-scene / nested-compositor /
main-desktop acceptance. Never mark PASS from documentation or screenshots
alone; untested stays NOT TESTED, blocked stays BLOCKED with the reason.
Report per milestone: files changed, tests run with results, remaining risks,
next task. See `docs/QUALITY_GATES.md` for commands and gates.
