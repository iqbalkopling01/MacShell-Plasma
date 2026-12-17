# Glass rendering — 0.2.0

The default conservative path is **native KWin backdrop blur** (`Balanced`). Optional `Ultra` refraction supports both **Advanced** (`materialStyle=0`) and clean-room MIT **True Liquid Glass** (`materialStyle=1`), backed by the **`dual-kawase-v2`** multi-pass Dual-Kawase frosted blur pyramid and coherent full-rect backdrop capture. Instant fallback to Native Blur is bound to **`Ctrl+Alt+Shift+G`** (`macshell-plasma ipc visuals fallback`).

| Profile / Renderer | Material contract | Acceptance boundary |
| --- | --- | --- |
| Gaming (`translucent`) | Refraction/blur/magnification off, reduced animation | Profile transitions and real game behavior require separate checks; no driver/power-profile changes. |
| Balanced (`native`) | Native KWin blur, normal MacShell animation and lightweight tint/rim | Preserved default; instant fallback target for `Ctrl+Alt+Shift+G`. |
| Ultra (`advanced` / `true-liquid-glass`) | Acknowledged GPU backdrop refraction + `dual-kawase-v2` frosted blur pyramid (analytical multi-shape SDF + circular-lens bevel + frosted rim dispersion in `true-liquid-glass`) | Auto-suspends on screen lock or active fullscreen windows; verified live on main KWin 6.8.3 session (`dual-kawase-v2`). |

MacBar, Dock, Spotlight, Control Center, Calendar, context menus, tooltips and Settings sidebar use the existing explicit material boundary. Content areas remain readable. The effect accesses backdrop pixels in KWin's GPU composition path, without a screenshot loop. Validation recorders are separate tooling.

## Selected bounded repair

The [architecture decision](ARCHITECTURE_DECISION.md) records candidate pins and scope. Select the existing MIT renderer with `MaterialClipGuard` and render-target coordinate mapping. It explicitly enables scissor testing and restores both the prior box and enable state. KWin's `GLTexture::render(..., hardwareClipping=true)` updates rectangles but does not itself enable the test.

The exact-KWin synthetic diagnostic proves the narrow defect: incoming disabled scissor lets an unguarded 8×8 requested clip paint the entire 32×32 target (1024 pixels). The guard paints only 64 pixels with 960 untouched, and restores state. Two material clips paint 128 with 896 untouched. Incoming enabled scissor also restores correctly; the unguarded control leaks its changed box. This is a contract regression test, not a reproduction of the user's complete natural-scene glitch.

The first matched-Qt run exposed a second defect: the effect acknowledged regions but refraction settings produced identical pixels. KWin's nested Wayland render target includes `FlipY`; untransformed scissor coordinates clipped the opposite side of the target. Mapping the logical clip through `viewport.mapToRenderTarget` fixes that mismatch. The transformed contract verifies the correct pixel positions for normal/FlipY targets and nonzero logical origins, with no drawing outside the expected clip.

NextKDE's multiple-shape protocol is useful but requires a new native client, acknowledgement/fallback integration and several candidate fixes. Proxy availability is not renderer acknowledgement. Its clean short clip does not justify a larger migration. Unselected candidates remain research, not installed product dependencies.

## Natural animation evidence

Three actual MacShell/Dolphin File/Edit/View hover runs were passively recorded through the owned nested-host window. Sampled intermediate labels were clean even on the unmodified renderer. **The original user-reported glitch was not reproduced in those comparisons.** After the coordinate correction, a fresh visibly working artifact passed 60 actual File/Edit/View hover transitions plus Dock magnification and Control Center open/close. Inspected intermediate frames retain crisp foreground labels with no progressive ghosts. The 454-frame descriptive label metric is not a quality score. A requested 22-second damage-driven stream yielded 13.866 seconds of media; that is not a compositor FPS measurement. Main user acceptance remains open. No performance winner follows from these recordings.

Direct nested-output capture can trigger extra repaint and conceal partial-damage behavior. Before/after screenshots, frame counters or capture-perturbed animations alone are insufficient. A failed headless virtual-backend setup yielded no diagnostic result; the later regular private-compositor FBO test is the valid contract evidence.

## Compatibility and fallback

Pin the actual KWin 6.8.3 ABI and loaded-library fingerprint. Current effect support is 100% output scale; unsupported regions retain native blur. Window matching accepts both `"quickshell quickshell"` and staged `"qs qs"` binaries owned by the authenticated shell PID. Fractional scale, HDR, multiple physical outputs, output hotplug and forced GPU reset are not qualified.

An initial single-pass point-sampled blur + partial-damage blit exhibited mosaic tearing and separated high-frequency ghost copies on real desktop text (`pecah-pecah`). Replacing sparse point taps with a 3-level Dual-Kawase downsample/upsample pyramid (`Full → 1/2 → 1/4 → 1/8 → 1/4 → 1/2`, `GL_LINEAR`) and expanding `ScreenPrePaintData::paint` to the full glass rectangle whenever damage intersects its refraction+blur reach (`0` extra work when idle) eliminated mosaic tiles and reduced 2px high-frequency interior mean absolute difference from `108` to `0` (`RunSelfTest()`).

The current user-staged artifact is SHA-256 `3451c6a22a16de7efc350f0488a9ccc78a75a07f3eefb79586ef8eb12c7f1f02` (`blurPipeline: "dual-kawase-v2"`), verified resident on a fresh main KWin 6.8.3 login (`cpuSubmitMeanUs: 85`, 12,249+ live compositor frames) and visually accepted by the user. Historical baseline optical validation (`14fbd7c5d2139dbd2a3c93286f04f63cdd4858eeeaf7069bbe311ba222b9b08f`) remains recorded in [selected validation](effects/macshell-refraction/VALIDATION.json).

Health depends on actual registered/acknowledged regions and failure state. Lock, active fullscreen and Gaming suppress Advanced. Unload/failure must release registration and restore native fallback. The fresh matching-Qt private run passed dynamic geometry, popups, magnification, native/Gaming fallback, unload/reload, synthetic shell lock/unlock and active-fullscreen inhibition. Synthetic lock does not establish real KScreenLocker authentication.

## Main activation and recovery

Core shell installation does not automatically install or activate this experimental system effect. Prepare an exact artifact/checksum, ABI gate, backup, emergency TTY disable and rollback before requesting specific approval.

Qt may retain an unloaded plugin library. Replacing the same file then reloading is not proof new code runs. A changed same-path binary needs a coordinated fresh compositor/login and loaded-fingerprint verification. Do not restart KWin or log out the user without coordination.

Preserve the previous native-blur rollback and plugin backup. A fallback succeeds only if the UI remains usable and reports its actual renderer. Nested/component evidence does not replace main hover, appearance, lock or login acceptance.
