---
name: macos-tahoe-design-system
description: Apply macOS Tahoe 26 design parity rules to MacShell Plasma UI work — Liquid Glass materials, Dock, Menu Bar, Control Center, Spotlight, popovers, widgets, motion. Use when designing or reviewing any visible surface.
---

# macOS Tahoe Design System (MacShell Plasma)

Benchmark: Apple's public Tahoe 26 materials. Clean-room only — original
assets and implementation; never copy Apple code, logos, fonts, icons,
wallpapers, or artwork. Detail: `docs/TAHOE_DESIGN_SYSTEM.md`; scoring:
`docs/TAHOE_DESIGN_SCORECARD.md`.

## Principles

- Content first, chrome recedes: borderless transparent Menu Bar, floating
  translucent Dock, glass only where it aids hierarchy — bounded material
  regions, never full-screen transparent glass when a region suffices.
- One material system everywhere: Native Blur / Advanced Glass / True Liquid
  Glass with Clear and Tinted variants; a surface must look right in all modes
  and in Light/Dark (adaptive foregrounds, never hardcoded white/black).
- Continuity of silhouette: related shapes morph/coalesce (analytical
  `subRects` SDF blending) instead of crossfading unrelated cards.
- Honest state: controls reflect real KDE service state; no fabricated
  coverage, timers, or success states.

## Surface rules

- Dock: floating pill, magnification, grouped live previews in translucent
  glass cards, smart overlap hide + edge reveal, trash, running indicators.
- Menu Bar: transparent by default; frosted only when a maximized window abuts
  it; app menus are real DBusMenu or absent — never fabricated File/Edit/View.
- Control Center: grouped glass tiles, chevron subpages, interactive media,
  timed Focus; tiles share one backdrop capture per panel.
- Spotlight: search pill + round mode buttons; results fuse into one glass
  card (`joined` state); keyboard-first (Alt+1..4 tabs as they land).
- Popovers/menus/HUD: anchored glass, spring open/close, no mid-animation FBO
  churn; HUD anchored top-right under the Menu Bar.
- Widgets/icons/folders: consistent corner radii, typography scale, original
  iconography; widgets follow Light/Dark/Clear glass modes.

## Motion

Damped springs (`Spring.qml`) and short OutCubic reveals; no bounce on reveal,
no animation that blocks input, respect reduce-motion/gaming (≤80 ms).
Transforms (scale/opacity/translate) over layout thrash; geometry tracked by
`NativeGlassRegion.sceneRect`, not frame timers.

## Visual acceptance criteria

A surface scores only with evidence: correct in Light+Dark, Clear+Tinted,
Native Blur fallback, reduced motion; readable text over busy backdrops;
hit-testing matches the visible silhouette; 60 FPS budget held
(`BENCHMARK.md`). Screenshot-only correctness earns no full points.
