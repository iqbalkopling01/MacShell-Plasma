# Tahoe Design Scorecard — 0.3.0

Weighted 100-point parity score vs macOS Tahoe 26, scored 0–5 per category
from observable implementation + evidence. Points only for features that
exist; incomplete behavior earns no full points for a correct screenshot.
Baseline scored 2026-12-17 at `1659ef4` (before P0.3 slice), from
`VALIDATION.md` gates, `FEATURE_MATRIX.md`, roadmap gap audit, and source.

| Category | Weight | Score /5 | Points | Evidence / gap |
|---|---:|---:|---:|---|
| Liquid Glass material system | 20 | 4.25 | 17.0 | Real `dual-kawase-v2` refraction live-verified; Clear/Tinted (P0.2); Spotlight + MacBar `subRects` morphing (P0.3) & fractional HiDPI `1.0x–2.0x` (P0.4) nested-verified (`P95 = 16.67 ms`, `0` > 20 ms). Main-desktop 0.3.0 acceptance still open |
| Dock | 15 | 4.25 | 12.75 | Magnification, grouping, PipeWire previews, smart hide — main-gate PASS. Translucent Tahoe preview cards + rounded capture mask + close (`×`) pill + spring hover landed (P0.3, contract/bytecode verified; main acceptance open) |
| Menu Bar | 10 | 4.0 | 8.0 | Real DBusMenu app menus; borderless transparent + frosted-on-maximized (P0.2) + active dropdown `subRects` morph (P0.3); red Stop+elapsed recording pill (P1.3), Tahoe Live Activities capsule + zero-FBO `Spring` progress popover (timers, recording, KDE Connect transfers), and Battery Popover phone battery + charging badge (P1.4, nested KWin 6.8.3 verified, `0` QML errors, `438` samples `P95 = 16 ms`, `0` > 20 ms). 0.3.0 behavior not main-accepted yet |
| Control Center | 15 | 4.25 | 12.75 | Rich tiles, Wi-Fi/BT/Focus/Sound/Display subpages, interactive MPRIS scrub + player switcher, timed Focus presets (`NotificationManager`), Night Shift `2500K–6500K` + Dark Mode, CC Edit Mode Pin-to-Menu-Bar + vertical category dots rail (P1.2), plus Tahoe Floating Capture & Recording HUD (`Meta+Shift+5`, 5 modes, Options, red Stop+elapsed MacBar pill, P1.3 — unit/contract + Qt 6.12 compile + live nested KWin 6.8.3 verified, `0` QML errors, `513` samples `P95 = 16 ms`, `0` > 20 ms). Main-desktop acceptance open |
| Spotlight & Launchpad | 10 | 4.0 | 8.0 | Single-Super, Baloo-independent `search-local` (folders + PDFs/images/archives), inline Klipper `clipPanel` + retention selector, `Alt+1..4` tabs, always-on calc/conversions (SI+IEC) & Quick Actions + stale-query guard (P1.1, unit/contract + nested KWin 6.8.3 verified, 0 QML errors); pill↔results `subRects` morphing (P0.3). Main-desktop acceptance open |
| Window chrome, menus, popovers | 10 | 4.0 | 8.0 | GTK traffic lights persistent PASS; zero-FBO damped `Spring` popovers landed across all popovers (P0.3); Tahoe Window → Move & Resize glass menu (green traffic-light hover/click, Halves/Quarters/Center/Fill/Restore with exact prior geometry + multi-monitor/fractional-scale safety, keyboard snap) and opt-in Stage Manager left-edge strip (4-stream global hard cap, overlap/fullscreen auto-hide, zero-cost Loader off by default) landed (P2.1, unit/contract + Qt 6.12 compile + live nested KWin 6.8.3 verified, `0` QML errors, `0` frames > 20 ms). Main-desktop acceptance open |
| Icons, folders, widgets | 10 | 3.75 | 7.50 | Original iconography, clean-room MIT Tahoe Day/Night dynamic wallpaper pair (`tahoe-day.svg`/`tahoe-night.svg`, P1.5), and graduated offline-first Desktop Widgets (**Batteries** merging UPower laptop/Bluetooth + KDE Connect phone rings with clean empty-state degradation, local **Notes** `notes.md`, interactive **Reminders** `reminders.md`) following Light/Dark/Clear/Tinted Tahoe glass modes (`PlasmaAppearance.darkMode`, dynamic click-through Regions, zero new FBOs, P2.3 — unit/contract + Qt 6.12 compile + live nested KWin 6.8.3 verified, `0` QML errors, `0` frames > 20 ms). Main-desktop acceptance open |
| Motion, themes, consistency | 10 | 4.0 | 8.0 | Springs, Dark/Light sync, appearance leases; OSD/HUD fixed in P0.1 (unaccepted); pure Qt 6 `MultiEffect` SDDM Tahoe theme (`Scene.qml`/`Main.qml`, zero `Qt5Compat`, specular clock, adaptive Light/Dark glass login capsule) + opt-in user-scoped KDE-guarded CAS wallpaper staging helper (`sddm_wallpaper_sync.py`) landed (P2.2, unit + Qt 6.12 `qmllint`/`qmlcachegen` + standalone Light/Dark offscreen renders + `public_export.py` verified; KScreenLocker/PAM untouched). Main-desktop acceptance open |
| **Total** | **100** |  | **82.00** | Target ≥ 80 (main-desktop acceptance required for full P0/P1/P2 credit) |

## Dimensions

- **Visual parity** is ahead of **interaction parity**: surfaces look Tahoe-like
  before every flow (clipboard tab, CC subpages, capture HUD) behaves like it.
- **Technical quality** is the strongest dimension: acknowledged-region
  renderer, CAS config leases, multi-DE isolation, seven 0.2.0 gates PASS.
- **Tested acceptance** lags implementation: `FEATURE_MATRIX.md` retains
  PARTIAL/NOT TESTED for secondary controls; P0.1/P0.2 await main-desktop
  acceptance. Scores rise only when acceptance evidence lands, not when code
  merges.

## Path to 80

P0.3 morphing + preview translucency (+3 glass/Dock), P0.4 HiDPI (+2 glass),
P1.1 Spotlight tabs/quick keys (+3), P1.2 Control Center (+4), P1.3 capture HUD
+ P1.4 continuity/live activities (+2), P1.5/P2.3 wallpaper/widgets (+2),
main-desktop acceptance of P0.1/P0.2 (+2 menu bar/motion). Re-score per sprint
with evidence links; never by aspiration.
