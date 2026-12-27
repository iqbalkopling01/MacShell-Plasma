# Tahoe Roadmap Status Snapshot

Authoritative backlog: `docs/ROADMAP-0.3.0.md` (P0.1–P2.4). This file is a
status snapshot only — update it when a status actually changes.

- Baseline: 0.2.0 stable, seven main-desktop gates PASS (2026-12-11,
  `VALIDATION.md`). Feature ledger: `FEATURE_MATRIX.md` (PARTIAL/NOT TESTED
  remain for secondary controls).
- P0.1 OSD suppression + Tahoe HUD and P0.2 borderless Menu Bar + Clear/Tinted:
  implemented in `1659ef4`; unit/contract tests pass; main-desktop acceptance
  NOT TESTED yet.
- P0.3 `subRects` morphing & surface unification: IMPLEMENTED (unit/contract,
  `qmllint` + `qmlcachegen` 64/64, and live `MacShell/shell.qml` nested KWin
  6.8.3 @ `1.25x` verified; main-desktop acceptance NOT TESTED). Includes
  Spotlight pill↔results morph, MacBar active dropdown pill↔menu morph,
  translucent Dock `GroupedWindowPreview` cards + rounded capture mask + close
  (`×`) pill + spring hover, and zero-FBO `Spring` curves across all 7 popovers.
- P0.4 fractional HiDPI (`1.25x`/`1.5x`/`2.0x` in `refraction.cpp`): IMPLEMENTED
  (`RunSelfTest()` pixel-readback + warmed-up nested KWin 6.8.3 Intel UHD G1
  benchmark PASS across `1.0x/1.25x/1.5x/2.0x`, `P95 = 16.67 ms`, `0` frames >
  20 ms; main-compositor staging & main-desktop acceptance NOT TESTED).
- P1.1 Spotlight 4-tab parity, inline Klipper clipboard, `search-local`, and
  always-on calc/conversions/Quick Actions: IMPLEMENTED (unit/mocked D-Bus,
  6 JS contracts, Qt 6.12 `qmllint` + `qmlcachegen` 64/64, temp-HOME `smoke.py`,
  `public_export.py`, and live `MacShell/shell.qml` nested KWin 6.8.3 verified
  with `0` QML runtime errors; main-desktop acceptance NOT TESTED).
- P1.2 Control Center overhaul (interactive Now Playing scrub + MPRIS player
  switcher, Timed Focus subpage via `NotificationManager`, shared Sound subpage
  with outputs/inputs/per-app PipeWire sliders, Display subpage with Dark Mode +
  KDE-guarded Night Shift `2500K–6500K`, CC Edit Mode Pin-to-Menu-Bar persisted
  via `barWidgets`/`settings.json`, vertical category dots rail): IMPLEMENTED
  (unit/mocked D-Bus, 6 JS contracts, Qt 6.12 `qmllint` + `qmlcachegen` 64/64,
  temp-HOME `smoke.py`, `public_export.py`, and live `MacShell/shell.qml` nested
  KWin 6.8.3 verified with `0` QML runtime errors and 60 FPS RenderLoop
  `P95 = 16.667 ms`, `0` frames > 20 ms; main-desktop acceptance NOT TESTED).
- P1.3 Tahoe Floating Capture & Recording HUD (`Meta+Shift+5`, bottom-center
  glass pill + Options popover, 5 modes, non-GUI Spectacle flags, red Stop +
  elapsed pill in MacBar, KDE-guarded CAS shortcut): IMPLEMENTED (unit/mocked
  Spectacle + JS contracts + Qt 6.12 compile + live nested KWin 6.8.3 verified,
  `0` QML errors, `513` RenderLoop samples `P95 = 16 ms`, `0` > 20 ms;
  main-desktop acceptance NOT TESTED).
- P1.4 KDE Connect Continuity (`integrations/kdeconnect.py`, passive
  `NameOwnerChanged` zero-polling bridge watcher, Control Center Continuity
  card/tile/subpage with Send File portal picker / Push Clipboard / Ring,
  Battery Popover phone battery) & Tahoe Menu Bar Live Activities capsule +
  popover (Clock timers, P1.3 recording, transfers): IMPLEMENTED
  (unit/mocked-D-Bus + JS contracts + Qt 6.12 compile + live nested KWin 6.8.3
  with dynamic mock `org.kde.kdeconnect` verified, `0` QML errors, `438`
  RenderLoop samples `P95 = 16 ms`, `0` > 20 ms; main-desktop acceptance NOT
  TESTED).
- P1.5 Out-of-the-box clean-room MIT Tahoe Day/Night SVG dynamic wallpaper pair
  (`MacShell/assets/wallpapers/tahoe-{day,night}.svg`), safe auto-populate
  (never overwrites custom pair or explicit single wallpaper), seamless
  `PlasmaAppearance.darkMode` sync with rapid-toggle queue, and KDE-guarded
  multi-monitor atomic switching + CAS lease/restore (`plasma_services.py` +
  `packaging/install.py`): IMPLEMENTED (unit/contract + Qt 6.12 compile +
  `public_export.py` + live nested KWin 6.8.3 Dark↔Light verified, `0` QML
  errors; main-desktop acceptance NOT TESTED).
- P2.1–P2.4 (tiling popover, SDDM Qt6 port, widgets, portal helper): TODO.
- Design score: 78.50/100 after Sprint 4 (P1.3–P1.5) nested verification
  (baseline 66/100, `docs/TAHOE_DESIGN_SCORECARD.md`), target ≥80.
