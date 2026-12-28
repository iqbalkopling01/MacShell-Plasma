# Tahoe Design Scorecard — 0.3.0

Weighted 100-point parity score vs macOS Tahoe 26, scored 0–5 per category
from observable implementation + evidence. Points only for features that
exist; incomplete behavior earns no full points for a correct screenshot.
Baseline scored 2026-12-17 at `1659ef4` (before P0.3 slice), from
`VALIDATION.md` gates, `FEATURE_MATRIX.md`, roadmap gap audit, and source.

| Category | Weight | Score /5 | Points | Evidence / gap |
|---|---:|---:|---:|---|
| Liquid Glass material system | 20 | 4.50 | 18.00 | Real `dual-kawase-v2` `0.3.0` `.so` main-desktop PASS at `100%/125%/150%/200%` (`supportsFractionalScale: true`), Light/Dark × Clear/Tinted, Spotlight `advanced` `subRects` fix (`167a4c8`), instant `Ctrl+Alt+Shift+G` fallback, `0` QML errors, `0` frames > 20 ms (`avg = 16.68 ms`, `fullscreenSuspended = true`). Staged rebuilt `.so` (`eb588de3`, `normalSubRectsTopDown: true` nested PASS) awaits next login for Apple Menu morph Y-axis |
| Dock | 15 | 4.25 | 12.75 | Magnification, grouping, PipeWire previews, smart hide — main-gate PASS; translucent Tahoe preview cards + rounded capture mask + close (`×`) pill + spring hover verified contract/bytecode/nested (dedicated multi-window grouped pointer capture on 0.3.0 open) |
| Menu Bar | 10 | 4.25 | 8.50 | Real DBusMenu app menus; borderless transparent + Clear/Tinted (P0.2) & pin-to-menu-bar persistence (P1.2) main-desktop PASS; Live Activities & Capture HUD pill nested PASS; paired-phone KDE Connect (`0 devices`) & unattended Spectacle recording picker click remain BLOCKED |
| Control Center | 15 | 4.50 | 13.50 | Main-desktop PASS: real VLC MPRIS scrub (`30.3s`), Focus `1h→Off` DND (`fa68e58`), Sound/Display subpages, Night Shift `4500↔5600K`, pin-to-bar restart persistence, category rail, `Meta+Shift+5` Capture HUD + real screen/window screenshots. Unattended Spectacle `RecordScreen` picker & paired phone Continuity remain BLOCKED |
| Spotlight & Launchpad | 10 | 4.50 | 9.00 | Main-desktop PASS: single-Super, 4 tabs (`Alt+1..4`), inline Klipper (`20` items), `search-local`, always-on calc & SI/IEC conversions, Emoji guard (`0ff240c`), `spSelectTab("home")` (`d449a3b`), Spotlight `advanced`/`true-liquid-glass`/`native` glass across `100–200%` × Light/Dark × Clear/Tinted (`167a4c8`), `0` QML errors |
| Window chrome, menus, popovers | 10 | 4.50 | 9.00 | Main-desktop PASS: GTK traffic lights, zero-FBO damped `Spring` popovers, Tahoe Move & Resize Halves/Quarters/Fill/Center + exact Restore + opt-in Stage Manager 4-stream cap/overlap/fullscreen auto-hide (P2.1), opt-in `GTK_USE_PORTAL=1` + reversible Breeze/Darkly menu-chrome CAS alignment + restore (P2.4) |
| Icons, folders, widgets | 10 | 4.25 | 8.50 | Main-desktop PASS: MIT Tahoe Day/Night dynamic wallpaper pair + Dark↔Light sync + exact CAS restore (P1.5), graduated offline-first Batteries (UPower 97%), local Notes, and Reminders widgets Light/Dark/Clear + restart persistence (P2.3). Live paired-phone battery ring BLOCKED (`0 devices`) |
| Motion, themes, consistency | 10 | 4.25 | 8.50 | Main-desktop PASS: P0.1 Plasma OSD CAS suppression + adaptive Light/Dark HUD, Dark/Light sync, `0` frames > 20 ms; P2.2 pure Qt 6 `MultiEffect` SDDM theme verified standalone/lint/compile (host SDDM untouched). Unattended password lock/unlock, physical Niri/Hyprland switch & suspend/resume remain BLOCKED |
| **Total** | **100** |  | **87.75** | Target ≥ 80 exceeded with main-desktop acceptance evidence (`+5.25` from `82.50`; BLOCKED interactive/phone gates honestly retained) |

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
