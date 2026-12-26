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
- P1.1–P1.5 (Spotlight tabs/Klipper, Control Center overhaul, capture HUD,
  KDE Connect/Live Activities, dynamic wallpaper): TODO.
- P2.1–P2.4 (tiling popover, SDDM Qt6 port, widgets, portal helper): TODO.
- Design score: 70.75/100 after Sprint 2 nested verification (baseline 66/100,
  `docs/TAHOE_DESIGN_SCORECARD.md`), target ≥80.
