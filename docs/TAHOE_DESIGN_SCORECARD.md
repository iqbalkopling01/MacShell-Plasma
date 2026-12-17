# Tahoe Design Scorecard — 0.3.0

Weighted 100-point parity score vs macOS Tahoe 26, scored 0–5 per category
from observable implementation + evidence. Points only for features that
exist; incomplete behavior earns no full points for a correct screenshot.
Baseline scored 2026-12-17 at `1659ef4` (before P0.3 slice), from
`VALIDATION.md` gates, `FEATURE_MATRIX.md`, roadmap gap audit, and source.

| Category | Weight | Score /5 | Points | Evidence / gap |
|---|---:|---:|---:|---|
| Liquid Glass material system | 20 | 3.5 | 14.0 | Real `dual-kawase-v2` refraction live-verified; Clear/Tinted added (P0.2, unit-tested). `subRects` morphing dormant (P0.3); 100% scale only (P0.4) |
| Dock | 15 | 4.0 | 12.0 | Magnification, grouping, PipeWire previews, smart hide — main-gate PASS. Preview inner cards still opaque (P0.3); tear-off NOT TESTED |
| Menu Bar | 10 | 3.5 | 7.0 | Real DBusMenu app menus; borderless transparent + frosted-on-maximized added (P0.2). 0.3.0 behavior not main-accepted yet |
| Control Center | 15 | 3.0 | 9.0 | Rich tiles, Wi-Fi/BT subpages, battery popover PASS. No Sound/Display/Focus subpages, media scrub, pin-to-bar (P1.2) |
| Spotlight & Launchpad | 10 | 3.0 | 6.0 | Single-Super, Baloo-independent folder search PASS. Clipboard tab bypasses inline UI; calc/quick-keys fallback-only (P1.1) |
| Window chrome, menus, popovers | 10 | 3.0 | 6.0 | GTK traffic lights persistent PASS; glass popovers. No tiling popover (P2.1); popover morph FBO churn (P0.3) |
| Icons, folders, widgets | 10 | 2.5 | 5.0 | Original iconography, desktop widgets exist. Dormant widget types, hardcoded dark glass, no dynamic wallpaper pair (P1.5/P2.3) |
| Motion, themes, consistency | 10 | 3.5 | 7.0 | Springs, Dark/Light sync, appearance leases. OSD/HUD fixed in P0.1 (unaccepted); SDDM still Qt5Compat (P2.2) |
| **Total** | **100** |  | **66.0** | Target ≥ 80 |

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
