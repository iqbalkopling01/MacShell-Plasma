# Renderer (durable facts)

- Modes: Native Blur (`Balanced`, default, instant fallback `Ctrl+Alt+Shift+G`),
  Advanced Glass (`materialStyle=0`), True Liquid Glass (`materialStyle=1`),
  both over the `dual-kawase-v2` Dual-Kawase frosted pyramid. Clear/Tinted
  variants adjust tint/transparency/highlight in `backend/glass.py`.
- Region flow: `NativeGlassMaterial` → `NativeGlassRegion` descriptor →
  `PlasmaVisuals.flushRegions()` (16 ms) → `glass.py` → effect D-Bus
  `RegisterSurface`; acknowledgement drives `advancedActive`; native blur
  yields only for acknowledged regions.
- `subRects` (max 4) are region-local logical pixels; shader SDF
  (`sminPoly`, `blendRadius`) evaluates in region space. Descriptor window
  clipping does not offset sub-rects. `glass.py` forwards finite numeric
  fields; radius/blendRadius per-region values are preserved over globals.
- Clipping: `MaterialClipGuard` scissor + `viewport.mapToRenderTarget`
  (FlipY); damage expands to glass rect on intersection; idle = no extra work.
- Gates: exact KWin 6.8.3 ABI/fingerprint; 100% output scale only
  (fractional = roadmap P0.4); fullscreen/lock/gaming suspend refraction.
- Activation: user-scoped artifact + SHA-256 + backup + rollback + explicit
  approval + fresh login; plugin reload does not prove new code is resident.
- `bea4dev/true-liquid-glass-shojiwm`: no clear license — concepts only.
