---
name: kwin-glass-rendering
description: Work on MacShell Plasma's KWin Liquid Glass renderer — Native Blur, Advanced Glass, True Liquid Glass, material regions, subRects morphing, shaders, ABI guards, nested KWin testing. Use before touching effects/ or glass region code.
---

# KWin Glass Rendering

Source of truth: `GLASS_RENDERING.md`, `effects/macshell-refraction/`
(`refraction.cpp`, `BUILD.json`, `VALIDATION.json`), `backend/glass.py`,
`MacShell/NativeGlassRegion.qml`, `MacShell/NativeGlassMaterial.qml`,
`MacShell/Plasma/PlasmaVisuals.qml`. Do not replace this architecture.

## Modes

- **Native Blur** (`Balanced`, default): KWin backdrop blur; instant fallback
  target, `Ctrl+Alt+Shift+G`.
- **Advanced Glass** (`materialStyle=0`): bezel refraction over the
  `dual-kawase-v2` frosted pyramid.
- **True Liquid Glass** (`materialStyle=1`): analytical multi-shape SDF
  (`sminPoly` over up to 4 `subRects`), circular-lens bevel, rim dispersion,
  same Dual-Kawase backdrop. Clear/Tinted variants adjust tint/transparency/
  highlight in `glass.py`.
- Gaming/fullscreen/lock suspend refraction; only one Advanced renderer may
  own regions; native blur yields only for *acknowledged* regions and recovers
  on failure. A loaded plugin or frame counter is not proof of refraction.

## Material region contract

QML registers regions (`id`, window identity, logical x/y/w/h, radius, dark,
opacity, optional `blendRadius`, `sub0..sub3` X/Y/W/H/R, `subCount`).
`subRects` are **region-local logical pixels**; the shader evaluates
`p = texcoord * extent` against them. Descriptor clipping to the host window
does not offset sub-rects — keep morphing shapes inside the region bounds.
`glass.py` forwards finite numeric fields and merges global options; per-region
values that must survive (radius, blendRadius) are preserved explicitly.

## Rendering constraints

- `MaterialClipGuard`: enable scissor, map logical clip through
  `viewport.mapToRenderTarget` (FlipY targets), restore prior box + enable
  state. Never draw outside the clip; synthetic contract tests guard this.
- Expand damage to the full glass rect when damage intersects refraction+blur
  reach; zero extra work when idle. Bounded regions only — no full-screen
  transparent glass.
- Fractional scale (`0.5x–4.0x`, P0.4): device damage maps via floating-point
  `mapFromDeviceCoordinates(RectF)` → `mapToRenderTarget(RectF).rounded()`,
  projection/quad scale by `viewport.scale()`, and `pixelScale` drives 1-device-px
  SDF edges; nested-verified at `1.0x/1.25x/1.5x/2.0x`.

## ABI and activation safety

Exact KWin 6.8.3 ABI + loaded-library fingerprint pin; unknown versions stay
disabled. Never install/activate in the main compositor without verified
artifact, checksum, backup, rollback, explicit approval, and a coordinated
fresh login (Qt may retain an unloaded plugin; reload ≠ new code running).
Nested KWin (`MACSHELL_NESTED_REFRACTION=1`, dedicated socket) and
`RunSelfTest()` synthetic scenes are the test path.

## Performance budgets

60 FPS, presentation P95 ≤ 16.7 ms, 0 frames > 20 ms (defined benchmark,
`BENCHMARK.md`); CPU submit and GPU draw measured separately; FBO allocations
accounted. Reference implementation `bea4dev/true-liquid-glass-shojiwm` has no
clear license: optical concepts only, independent implementation.
