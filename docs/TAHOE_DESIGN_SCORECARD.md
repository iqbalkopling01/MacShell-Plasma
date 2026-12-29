# Tahoe Design Scorecard — 0.3.0

Weighted 100-point parity score vs macOS Tahoe 26, scored 0–5 per category
from observable implementation + evidence. Points only for features that
exist; incomplete behavior earns no full points for a correct screenshot.
Baseline scored 2026-12-17 at `1659ef4` (before P0.3 slice), from
`VALIDATION.md` gates, `FEATURE_MATRIX.md`, roadmap gap audit, and source.

| Category | Weight | Score /5 | Points | Evidence / gap |
|---|---:|---:|---:|---|
| Liquid Glass material system | 20 | 4.75 | 19.00 | Real `dual-kawase-v2` `0.3.0` `.so` (`eb588de3`) loaded on fresh KWin `6.8.3` and main-desktop PASS at `100%/125%/150%/200%`, Light/Dark × Clear/Tinted, Apple Menu top-down `subRects` liquid morph (`Log Out...` unclipped), Spotlight `advanced`/`true-liquid-glass`/`native` (`167a4c8`), instant `Ctrl+Alt+Shift+G` fallback, clean FBO release on lock & recovery after unlock/suspend/Niri-return, `0` QML errors, `0` frames > 20 ms |
| Dock | 15 | 4.25 | 12.75 | Magnification, grouping, PipeWire previews, smart hide — main-gate PASS; translucent Tahoe preview cards + rounded capture mask + close (`×`) pill + spring hover verified contract/bytecode/nested (dedicated multi-window grouped pointer capture on 0.3.0 open) |
| Menu Bar | 10 | 4.50 | 9.00 | Real DBusMenu app menus; borderless transparent + Clear/Tinted (P0.2), pin-to-menu-bar persistence (P1.2), live Apple Menu `true-liquid-glass` `subRects` morph (`eb588de3`), and live Spectacle red Stop + elapsed (`0:28`) recording pill (P1.3) main-desktop PASS; P1.4 Live Activity transfer skipped by user |
| Control Center | 15 | 4.75 | 14.25 | Main-desktop PASS: real VLC MPRIS scrub (`30.3s`), Focus `1h→Off` DND (`fa68e58`), Sound/Display subpages, Night Shift `4500↔5600K`, pin-to-bar restart persistence, category rail, `Meta+Shift+5` Capture HUD + real screen/window screenshots + physical `1920x1080@60` VP9 recording (P1.3), and live paired phone (`Redmi Note 11 Pro 5G`, `49%→53% Charging`) in Continuity card & subpage (P1.4; Ring/phone receipt skipped by user) |
| Spotlight & Launchpad | 10 | 4.50 | 9.00 | Main-desktop PASS: single-Super, 4 tabs (`Alt+1..4`), inline Klipper (`20` items), `search-local`, always-on calc & SI/IEC conversions, Emoji guard (`0ff240c`), `spSelectTab("home")` (`d449a3b`), Spotlight `advanced`/`true-liquid-glass`/`native` glass across `100–200%` × Light/Dark × Clear/Tinted (`167a4c8`, re-verified on `eb588de3`, post-unlock & post-resume), `0` QML errors |
| Window chrome, menus, popovers | 10 | 4.50 | 9.00 | Main-desktop PASS: GTK traffic lights (preserved across Niri→Plasma return), zero-FBO damped `Spring` popovers, Tahoe Move & Resize Halves/Quarters/Fill/Center + exact Restore + opt-in Stage Manager 4-stream cap/overlap/fullscreen auto-hide (P2.1), opt-in `GTK_USE_PORTAL=1` + reversible Breeze/Darkly menu-chrome CAS alignment + restore (P2.4) |
| Icons, folders, widgets | 10 | 4.25 | 8.50 | Main-desktop PASS: MIT Tahoe Day/Night dynamic wallpaper pair + Dark↔Light sync + exact CAS restore (P1.5), graduated offline-first Batteries (UPower 97%), local Notes, and Reminders widgets Light/Dark/Clear + restart persistence (P2.3). Battery Popover phone ring click skipped by user |
| Motion, themes, consistency | 10 | 4.75 | 9.50 | Main-desktop PASS: P0.1 Plasma OSD CAS suppression + adaptive Light/Dark HUD, Dark/Light sync, `0` frames > 20 ms; P2.2 pure Qt 6 `MultiEffect` SDDM theme verified standalone/lint/compile (host SDDM untouched); physical password Lock/Unlock, physical Suspend/Resume, and live Plasma→Niri→Plasma session switch (`exec-condition` skipped in Niri, `~/.config/niri` & `~/.config/hypr` untouched) PASS |
| **Total** | **100** |  | **91.00** | Target ≥ 80 exceeded (`+3.25` from `87.75`, `+8.50` from `82.50`; user-skipped P1.4 Ring/receipt & Hyprland physical login honestly noted) |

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
