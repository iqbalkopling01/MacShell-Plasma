# Architecture — Current (0.3.0 development)

Snapshot of the real implementation on `feat/0.3.0-tahoe-parity`.
Decision record: `ARCHITECTURE_DECISION.md`; backlog: `docs/ROADMAP-0.3.0.md`;
evidence: `VALIDATION.md`, `FEATURE_MATRIX.md`.

## Component map

| Layer | Implementation | Owns | Failure behavior |
|---|---|---|---|
| Shell presentation | Quickshell 0.3.2 / Qt 6.12 QML: `MacShell/MacBar.qml` (menu bar, Spotlight, Control Center, popovers, HUD), `MacDock.qml` (Dock, grouped previews), widgets, `shell.qml` | Layout, motion, glass surfaces, input regions | Reflects service state; no fabricated success |
| KDE adapters | `MacShell/Plasma/`: `PlasmaBackend`, `PlasmaVisuals`, `PlasmaWindow`, `PlasmaAppMenu`, `PlasmaAppearance`, Milou runner, `DockIdentity.js` | Bridge client, renderer state/region registry, app menus, appearance | Optional modules capability-gated; native fallbacks |
| KWin bridge | `kwin/main.js` scripting | Window UUID identity, geometry/actions, desktop/activity/output filters | Stale/ambiguous targets rejected |
| Backend | `backend/macshell-plasma-bridge`, `bridge_core.py`, `appmenu.py` (Python + D-Bus) | TaskManager/appmenu transport, bounded async calls | Stale-window/owner checks; marker released on disconnect |
| Glass controller | `backend/glass.py` | Preferences (profile/renderer/variant/options), surface registry, effect acknowledgement, fallback | Unacknowledged ⇒ Native Blur; lock/fullscreen/gaming suspend |
| Native effect | `effects/macshell-refraction/refraction.cpp` (optional, exact KWin 6.8.3 ABI, `0.5x–4.0x` output scale; nested-qualified at `1.0x/1.25x/1.5x/2.0x`) | Advanced + True Liquid Glass refraction, `dual-kawase-v2`, SDF `subRects` | Unknown ABI/out-of-range scale stays disabled; clipping & HiDPI contracts self-tested |
| Integrations | `integrations/*.py` | KDE-guarded reversible config: appearance, CSD/GTK, OSD policy, plasma services, shortcuts | Clean no-op outside KDE; CAS restore of owned values only |
| Packaging | `packaging/*.py`, `install-plasma.sh` | Transactional install/doctor/uninstall, recovery, public export | Backups + concurrent-write checks; no system packages/effect activation |
| Themes | `themes/` (SDDM, lock preview), `newthemes/` (GTK pair) | Login/lock visuals, GTK traffic lights | KScreenLocker remains sole auth boundary |

## Glass data flow

`GGlass`/`LGlass` (local liquid shader) or `NativeGlassMaterial` →
`NativeGlassRegion` descriptor (window identity, logical rect, radius, dark,
opacity, optional `blendRadius` + `sub0..sub3`) → `PlasmaVisuals` registry
(16 ms flush) → `glass.py` (option merge, Clear/Tinted adjustment, finite-field
filter) → effect `RegisterSurface` D-Bus → acknowledgement → `advancedActive`.
Native blur yields only for acknowledged regions.

## Boundaries that must not move

Native KDE owns authentication, notifications, clipboard, recording,
appearance config. No second shell/daemon. PipeWire previews only for the
visible hovered window. Bounded material regions, never full-screen glass.
Multi-DE isolation and CAS reversibility on every config mutation
(see `AGENTS.md`).
