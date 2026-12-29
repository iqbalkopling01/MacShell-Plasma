# Tahoe Design System — MacShell Plasma

Clean-room design rules for ~80% macOS Tahoe 26 parity. Skill:
`.agents/skills/macos-tahoe-design-system/`. Score: `TAHOE_DESIGN_SCORECARD.md`.

## Material hierarchy

1. **Native Blur** — default, conservative, instant fallback.
2. **Advanced Glass** — bezel refraction over `dual-kawase-v2` frost.
3. **True Liquid Glass** — analytical SDF silhouette (up to 4 `subRects`,
   smooth-min blending), circular-lens bevel, rim dispersion.
Variants **Clear** (pure refraction) and **Tinted** (contrast over busy
windows) apply across modes. Every surface must remain readable and correct
in Light/Dark × Clear/Tinted × fallback × reduced motion.

Bounded material regions only. Content areas stay readable; glass carries
chrome (Dock, Menu Bar popovers, Spotlight, Control Center, HUD, menus,
tooltips, Settings sidebar), not documents.

## Surfaces

- **Dock:** floating translucent pill, magnification, grouped live previews in
  translucent cards, smart overlap hide/edge reveal, running indicators, trash.
- **Menu Bar:** borderless transparent by default; frosted when a maximized
  window abuts it; real app menus or none; HUD anchored top-right.
- **Control Center:** grouped glass tiles sharing one backdrop capture,
  chevron subpages, interactive media/Focus (P1.2).
- **Spotlight:** search pill + round mode buttons; results fuse into one glass
  silhouette (`joined` + `subRects` morph); keyboard-first.
- **Popovers/menus:** anchored glass, spring transitions, silhouette-matched
  hit-testing, no mid-animation FBO allocation.
- **Widgets/icons/folders:** one corner-radius and typography scale, original
  iconography, Light/Dark/Clear-aware glass.

## Motion

Damped springs (`Spring.qml`), short OutCubic reveals, no reveal bounce, input
never blocked by animation, `PlasmaVisuals.motion()` caps reduced-motion/
gaming at 80 ms. Prefer transforms over layout changes; geometry follows
`NativeGlassRegion.sceneRect`.

## Licensing

Original assets only. No Apple code/logos/fonts/icons/wallpapers/artwork.
Record provenance in `THIRD_PARTY_NOTICES.md` / `MacShell/assets/ASSET_PROVENANCE.md`.
