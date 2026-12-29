---
name: macshell-plasma-maintainer
description: Maintain and extend MacShell Plasma (Quickshell shell over KDE Plasma Wayland). Use for any feature, bugfix, integration, installer, or architecture change in this repository.
---

# MacShell Plasma Maintainer

Read first: `AGENTS.md`, `docs/ARCHITECTURE_CURRENT.md`, `docs/ROADMAP-0.3.0.md`
(authoritative backlog — do not recreate it).

## Architecture in one pass

- `MacShell/*.qml` — presentation: `MacBar.qml` (menu bar, Spotlight, Control
  Center, popovers, HUD; ~10.6k lines), `MacDock.qml` (Dock, previews),
  `shell.qml` entry, glass components (`NativeGlassMaterial.qml`,
  `NativeGlassRegion.qml`), widgets.
- `MacShell/Plasma/*.qml` — KDE adapters: `PlasmaBackend.qml` (bridge client),
  `PlasmaVisuals.qml` (renderer state + region registry, singleton),
  `PlasmaWindow.qml`, `PlasmaAppMenu.qml`, `PlasmaAppearance.qml`,
  `NativeRunner.qml`/`KRunnerResults.qml` (Milou), `DockIdentity.js`.
- `kwin/main.js` — KWin scripting bridge: window identity (stable UUIDs),
  geometry/actions. Reject stale/ambiguous targets; never fabricate state.
- `backend/` — Python D-Bus bridge (`macshell-plasma-bridge`, `bridge_core.py`,
  `appmenu.py`) and glass controller (`glass.py`: preferences, surface registry,
  effect acknowledgement, fallback).
- `integrations/` — KDE-guarded, reversible config/service adapters
  (appearance, CSD/GTK, OSD policy, plasma services, shortcuts).
- `effects/macshell-refraction/` — optional native KWin effect; see the
  `kwin-glass-rendering` skill before touching it.
- `packaging/` — transactional installer, doctor, recovery/rollback, public
  export. Installer never installs system packages or activates the effect.

## Boundaries

Native KDE owns auth (KScreenLocker), notifications, Klipper, Spectacle
recording, appearance config. MacShell reflects actual service state; failed
operations must not remain visually successful. No second shell/daemon, no
unbounded HOME search, no continuous desktop capture (PipeWire previews only
for the visible hovered window, torn down on hide/lock/disconnect).

## Multi-DE isolation and reversibility

Every mutation: verify `KDE` in `$XDG_CURRENT_DESKTOP` (clean no-op otherwise),
journal original value + hash, write via the native tool (`kwriteconfig6
--notify` etc.), restore on uninstall only if still owned (compare-and-swap).
Follow `integrations/osd_policy.py` as the reference pattern. Niri/Hyprland
must remain 100% untouched.

## Implementing a feature safely

1. Find the roadmap item (P0.1–P2.4); do not repeat completed work — verify
   code + tests before trusting a status.
2. Trace ownership: QML presentation → Plasma adapter → bridge/integration →
   native service. Change the smallest layer that owns the behavior.
3. Add a failing regression test first (Python `unittest`, Node contract in
   `backend/tests/*.test.cjs` / `kwin/tests/`, or QML test).
4. Implement, run targeted + regression suites (`docs/QUALITY_GATES.md`),
   review the diff, update roadmap/docs/memory, commit locally. No push/merge
   without explicit instruction.

## Verification before completion

Evidence levels are distinct: unit ≠ mocked service ≠ synthetic scene ≠ nested
KWin ≠ main-desktop acceptance. State which level each result belongs to.
Use the `macshell-verification-release` skill for commands and gates.
