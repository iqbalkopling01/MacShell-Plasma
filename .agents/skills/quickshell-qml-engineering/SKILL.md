---
name: quickshell-qml-engineering
description: Write and review Qt 6 QML for MacShell Plasma's Quickshell shell — component lifecycle, bindings, LayerShell windows, glass regions, animation efficiency, QML testing. Use for any MacShell/*.qml change.
---

# Quickshell QML Engineering

Target: Quickshell 0.3.2, Qt 6.12.x, KWin 6.8.3 Wayland (`1.0x–2.0x` output
scale nested-verified in P0.4; main session stays on locked `0.2.0` binary until
approved staging + fresh login). Pair with the global
`qt-qml` / `qt-qml-review` skills where installed.

## Conventions in this codebase

- `MacBar.qml`/`MacDock.qml` are large single-file shells with inline
  `component` definitions (`GGlass`, `LGlass`, `GlassCtx`, `CCTile`, …).
  Match local style: dense comments explaining *why*, geometry constants named,
  state in `root`/`ui` objects. Do not refactor wholesale.
- Glass: `GGlass`/`LGlass` draw local liquid-glass shader when `liquid`,
  otherwise `NativeGlassMaterial`, which registers a `NativeGlassRegion` for
  compositor blur/refraction. New surfaces use these, not ad-hoc rectangles.
- `NativeGlassRegion` tracks scene geometry via ancestor transforms (no frame
  timer); `materialOpacity` walks ancestor opacity/visibility imperatively —
  do not replace with a naive binding (re-entrancy with blur masks).
- Region descriptors flow QML → `PlasmaVisuals.flushRegions()` (16 ms debounce)
  → `backend/glass.py` → effect D-Bus. Descriptor fields must be finite
  numbers/bools to survive `glass.py` filtering.

## Lifecycle and state

- LayerShell windows (`WlrLayershell`, namespaces like `macshell-plasma-osd`,
  `macspot`): set `mask` input regions to the visible silhouette; transparent
  areas must pass clicks through.
- Loaders for optional/heavy content (PipeWire previews, backdrop capture):
  activate only while visible, destroy streams on hide/lock/disconnect.
- Bindings over imperative updates; guard stale async results (window UUID,
  query generation) before applying. Never execute stale Spotlight results.
- Avoid `layer.enabled` during animations (transient FBO allocation on Intel
  UHD); prefer scale/opacity transforms + spring curves.

## Animation efficiency

`PlasmaVisuals.motion(ms)` gates durations (reduced motion/gaming ≤80 ms).
Backdrop captures are shared per panel (`GlassCtx`), half-resolution when blur
is strong, and start after open animations settle. No per-frame JS timers for
geometry; no screenshot loops.

## Testing

- `qmllint` + `qmlcachegen` via `packaging/smoke.py --qmllint … --qmlcachegen …`
  (Quickshell imports need the real runtime; syntax/bytecode checks still run).
- Node contract tests extract and execute real QML functions
  (`backend/tests/*.test.cjs`) — add contracts there for logic changes.
- `qmltestrunner` for standalone components; nested KWin for rendering and
  hit-testing. Headless: `QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software`.
