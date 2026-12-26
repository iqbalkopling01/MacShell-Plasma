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
- Clipping & HiDPI: `MaterialClipGuard` scissor maps device damage through
  floating-point `mapFromDeviceCoordinates(RectF)` → `mapToRenderTarget(RectF)`
  (FlipY + off-grid 1-device-pixel fractional strips); projection translation &
  quad size scale by `viewport.scale()`, shader `pixelScale` keeps 1-device-px
  SDF anti-aliasing, and non-integer fractional output edges clamp safely.
- Gates: exact KWin 6.8.3 ABI/fingerprint; `0.5x–4.0x` output scale (nested
  verified at `1.0x/1.25x/1.5x/2.0x`; main session keeps locked 0.2.0 plugin
  until approved staging + fresh login); fullscreen/lock/gaming suspend refraction.
- Activation: user-scoped artifact + SHA-256 + backup + rollback + explicit
  approval + fresh login; plugin reload does not prove new code is resident.
- `bea4dev/true-liquid-glass-shojiwm`: no clear license — concepts only.
