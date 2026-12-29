# MacShell Plasma v0.3.0 — macOS 26 Tahoe Parity Audit & Engineering Roadmap

- **Branch:** `feat/0.3.0-tahoe-parity` (branched from locked `v0.2.0` stable baseline `03d7880` / exported source `ac6432d`)
- **Target Runtime:** KDE Plasma / KWin `6.8.x` Wayland + Quickshell `0.3.2` (Qt `6.12.x`)
- **Hardware Performance Budget:** Locked 60 FPS (`presentation P95 <= 16.7 ms`, `0` frames > 20 ms, automatic active-fullscreen shader suspension) on Intel Core i5-1035G1 (Mesa Intel UHD G1) + NVIDIA GeForce MX330 2 GB
- **License & Clean-Room Policy:** All `v0.3.0` QML, GLSL, C++, and Python implementations MUST be authored clean-room under **MIT** (or use public KDE D-Bus / KConfig APIs). External macOS 26 Tahoe documentation and community Linux/Wayland dotfiles are used **strictly as visual/interaction design references**; no code, shaders, or proprietary assets may be copied from unlicensed or GPL-incompatible repositories.
- **Multi-DE & Reversibility Mandate (`AGENTS.md`):** Every daemon, autostart script, environment hook, D-Bus claim, and config mutation (`plasmashellrc`, `kwinrc`, GTK CSS/dconf) MUST verify `KDE` in `$XDG_CURRENT_DESKTOP` so Niri and Hyprland sessions remain 100% untouched, and MUST journal original values for compare-and-swap restoration on `--uninstall`.

---

## 1. Executive Gap Summary (`v0.2.0` Baseline vs. macOS 26 Tahoe)

`v0.2.0` established a rock-solid technical foundation: real GPU backdrop refraction with a 3-level Dual-Kawase frosted blur pyramid (`dual-kawase-v2`, `85 µs` mean CPU submit on live KWin), grouped PipeWire Dock live previews, single-`Super` Spotlight with Baloo-independent folder search, persistent Chrome/Helium GTK3/GTK4 traffic lights, and a dedicated Battery & Power Popover.

Comparing the full `v0.2.0` codebase (`MacShell/*.qml`, `effects/macshell-refraction/refraction.cpp`, `backend/`, `integrations/`, `themes/sddm-macshell/`) against **macOS 26 Tahoe** reveals four concrete architectural gaps that still make parts of the desktop feel "half-Plasma / pre-Tahoe":

1. **System Chrome Collisions & Visual Edge Cases (P0):** Pressing hardware Volume/Brightness keys spawns KDE's center-screen `plasmashell` OSD simultaneously with MacShell's top-right HUD; MacShell's HUD (`levelOsd`) hardcodes `"white"` icons/segments even in Light Mode; the top Menu Bar still paints a default `0.10` dark full-width strip (`barBgWin`) instead of Tahoe's signature borderless transparent Menu Bar; and `refraction.cpp` currently disables True Liquid Glass on fractional HiDPI scales (`scale != 1.0`).
2. **Dormant Analytical Liquid Morphing (P0):** `refraction.cpp` (`sminPoly`, `sub0..sub3`) and `NativeGlassRegion.qml` (`subRects`, `blendRadius`) already implement multi-shape smooth-minimum metaball refraction, yet **zero QML components populate `subRects`** — Spotlight pill-to-results merging and Dock previews still fall back to flat opacity crossfades or opaque inner cards (`#28282c`).
3. **Incomplete Tahoe Productivity Flows in Spotlight & Control Center (P1):** Spotlight's Clipboard tab (`spSetMode("clip")`) immediately closes Spotlight and opens KDE's raw Klipper menu instead of using the built-in Tahoe `clipPanel` UI (`Cmd/Alt+4`); Control Center lacks timed Focus presets, interactive MPRIS scrub/player switching, in-panel Sound/Display device subpages, Pin-to-Menu-Bar controls, and a pre-capture Tahoe Screen Recording/Screenshot HUD bar.
4. **Missing Continuity & Live Activities Ecosystem (P1/P2):** `/usr/bin/kdeconnect-cli` (`org.kde.kdeconnect`) is available on the host but completely unintegrated (no AirDrop-style Share, Phone Battery, Universal Clipboard trigger, or Find My Phone), no Tahoe Menu Bar **Live Activities** pill exists for active timers/recordings/transfers, and `themes/sddm-macshell/` still depends on `Qt5Compat.GraphicalEffects`.

---

## 2. P0 — Critical UX Bugs, Liquid Glass Consistency & Motion Polish

### P0.1 — Eliminate Duplicate Volume & Brightness OSD + Upgrade Tahoe Top-Right HUD
- **Current Codebase Finding:**
  - `MacShell/MacBar.qml:9161-9257` renders MacShell's top-right `osdWin` (`WlrLayer.Overlay`, namespace `macshell-plasma-osd`) whenever hardware volume/brightness changes outside `osdQuiet`.
  - Simultaneously, `plasmashell` 6.8.3 owns `org.kde.osdService` (`/org/kde/osdService`) and renders KDE's center-screen OSD popup.
  - **Empirical `/usr/bin/plasmashell` 6.8.3 Binary Verification:** `plasmashell` reads `KSharedConfig::openConfig("plasmashellrc")` → group `"OSD"` (`UTF-16LE` `QStringLiteral`) → `readEntry("Enabled", true)` and links `KConfigWatcher` (`org.kde.kconfig.notify.ConfigChanged`), while exposing `org.kde.osdService.hide()` plus signals `osdProgress(icon, percent, maxPercent, text)` and `osdText(icon, text)`.
  - **Secondary Bug Found (`MacBar.qml:9234, 9248`):** `levelOsd` hardcodes `color: "white"` on both the `Glyph` and all 22 progress segments, losing contrast in Light Mode (`!root.effDark`), and does not display mute-slash states, numeric percentage/device labels, or Mic/Keyboard-Backlight/Power-Profile OSD events.
- **v0.3.0 Engineering Design:**
  1. **Reversible `integrations/osd_policy.py` + `macshell-plasma-service osd-policy {enable|restore|status}`:**
     - **Multi-DE Guard:** Abort as a clean no-op unless `$XDG_CURRENT_DESKTOP` contains `KDE`.
     - **Transactional Lease (`~/.local/state/macshell-plasma/osd-lease.json`):** Record prior `~/.config/plasmashellrc` `[OSD] Enabled` state (`absent`, `true`, or `false`) and file hash before writing.
     - **Live Suppression without `plasmashell` Restart:** Invoke `kwriteconfig6 --notify --file plasmashellrc --group OSD --key Enabled --type bool false` (broadcasts `KConfigWatcher` reload via `--notify`) AND subscribe passively in `macshell-plasma-bridge` / QML to `org.kde.osdService` (`osdProgress`, `osdText`): if `plasmashell` emits an OSD event before a fresh login, immediately call `org.kde.osdService.hide()` while forwarding Mic Mute, Keyboard Backlight, Touchpad, and Power Profile events to MacShell's Tahoe HUD.
     - **Clean Uninstall / Stop Restoration:** `packaging/install.py --uninstall` (and `osd-policy restore`) verifies compare-and-swap ownership and deletes `[OSD] Enabled` (if originally absent) or restores the user's prior value.
  2. **Tahoe Menu-Bar-Anchored Liquid Glass HUD (`MacBar.qml`):**
     - Migrate `levelOsd` to `NativeGlassMaterial` / `NativeGlassRegion` so it receives real `dual-kawase-v2` True Liquid Glass refraction instead of unrefracted fallback fill.
     - Fix Light/Dark adaptive foreground colors (`panelPal.fg` / `panelPal.fg2`), add mute-slash glyph + device subtitle + smooth interactive pointer drag-to-scrub when hovered.

### P0.2 — Signature Tahoe Borderless Menu Bar & Clear / Tinted Glass Variants
- **Current Codebase Finding:**
  - `MacShell/MacBar.qml:3686, 4369-4393` sets `barBgOpacity: 0.10` by default, mapping a full-width dark `barBgWin` rectangle across the top of the screen (macOS Monterey/Sequoia look rather than macOS 26 Tahoe's borderless floating Menu Bar).
  - Tahoe introduces an explicit **Clear** vs **Tinted** Liquid Glass appearance choice so users can trade pure optical refraction against higher contrast over busy windows.
- **v0.3.0 Engineering Design:**
  - Add a **Tahoe Menu Bar Mode** (`"transparent"` default vs `"frosted-bar"` when maximized window touches top vs `"always-filled"`), automatically transitioning to frosted glass when an active maximized window abuts `root.barH`.
  - Add **Liquid Glass Variant (`"clear"` | `"tinted"`)** in `backend/glass.py` and MacShell Settings → Appearance, mapping cleanly to `tint` / `transparency` / `highlight` presets in `PlasmaVisuals.qml` while keeping `Ctrl+Alt+Shift+G` instant Native Blur fallback.

### P0.3 — True Liquid Glass Surface Unification & `subRects` Metaball Morphing — IMPLEMENTED (Nested-Verified; Main Acceptance Open)

- **Spotlight slice implemented (2026-12-17):** `NativeGlassMaterial`/`GGlass` forward `subRects` + `blendRadius` to the registered `NativeGlassRegion`; Spotlight's results card registers pill + results-body morph sub-rects (region-local, UI-scale adjusted) when `joined`, and `backend/glass.py` preserves per-region `blendRadius` over the global option.
- **MacBar dropdowns, Dock preview translucency & zero-FBO Spring popovers implemented (2026-12-26):** `LGlass` and `menuPop` (`menuMorphRegion`) fuse the active Menu Bar title pill (`sub0`) with the dropdown body (`sub1`, `blendRadius = 18 * effS`) in True Liquid Glass mode while keeping Native Blur / classic Advanced Glass strictly bounded to `menuPop`; `GroupedWindowPreview.qml` and `NativeWindowPreview.qml` replace opaque inner cards with translucent Tahoe glass cards, rounded `MultiEffect` live-capture masks, hover close (`×`) pills wired to KWin `close` by UUID, and damped `Spring.qml` hover scale; all 7 `layer.enabled: morphing` transient `MultiEffect` blur FBOs in `MacBar.qml` (`volPop`, `batPop`, `notifPop`, `wifiPop`, `btPop`, `cc`, `appsPanel`) are replaced with zero-FBO damped `Spring` transforms. Verified at unit/contract (`glass_morph.test.cjs`), Qt 6 `qmllint` + `qmlcachegen` (64/64 QML files), and live `MacShell/shell.qml` nested KWin 6.8.3 (`1.25x` scale, `0` QML runtime errors, live `subCount=2` dropdown morph + Native Blur fallback). Main-desktop acceptance: **NOT TESTED**.
- **Current Codebase Finding:**
  - `effects/macshell-refraction/refraction.cpp:107-118` and `MacShell/NativeGlassRegion.qml:63-75` already implement up to 4 `subRects` with smooth-minimum polynomial blending (`sminPoly`, `blendRadius`), but **no QML surface wires `subRects` yet**.
  - `MacShell/GroupedWindowPreview.qml:46-55` paints opaque `#28282c` / `#f4f4f6` inner rectangles inside the refracted Dock preview tooltip.
  - Top-bar popovers (`wifiPop`, `btPop`, `volPop`, `notifPop` in `MacBar.qml`) enable a dynamic `MultiEffect` FBO blur (`layer.enabled: morphing`) during their 520 ms `OutBack` open animation, causing transient offscreen FBO allocations on integrated GPUs.
- **v0.3.0 Engineering Design:**
  - Wire `NativeGlassRegion.subRects` on **Spotlight** (search pill smoothly fusing with `resPanel` as results appear) and **MacBar active dropdowns** for authentic liquid silhouette coalescence.
  - Replace opaque inner preview cards in `GroupedWindowPreview.qml` with translucent Tahoe glass cards, rounded live-capture masks, close (`×`) hover pill, and damped spring hover scale (`Spring.qml`).
  - Standardize popover open/close transitions on zero-FBO damped spring curves (`Spring.qml` / `Scale` + `Opacity` transforms tracked by `NativeGlassRegion.sceneRect`) to eliminate mid-animation `layer.enabled` FBO churn on Intel UHD G1.

### P0.4 — Fractional HiDPI Scale Qualification (`125%` / `150%` / `200%`) in `refraction.cpp` — IMPLEMENTED (Nested-Verified; Main Acceptance Open)

- **Implemented & nested-verified (2026-12-26):** `effects/macshell-refraction/refraction.cpp` now supports output scales `0.5x–4.0x` (`supportsFractionalScale: true`, `outputScales` telemetry in `Status()`): device-pixel scissor clipping maps through floating-point `RenderViewport::mapFromDeviceCoordinates(RectF)` → `mapToRenderTarget(RectF).rounded()` (preserving off-grid 1-device-pixel damage strips without leak or drop), projection translation and quad size scale by `viewport.scale()`, `kUnifiedGlassFrag` applies `pixelScale` for 1-device-pixel crisp SDF coverage, Dual-Kawase blur radius scales proportionally with `viewport.scale()`, and fractional non-integer output edges (e.g. `800/1.5 = 533.33` vs `534`-wide panel) clamp cleanly without triggering `fail()`. Verified via `RunSelfTest()` pixel-readback (`scale125/150/200FlipYClipLeaked == 0`, `scale125/200SubRectsWaistRendered == true`, `fractionalOutputOvershootHandled == true`) and warmed-up nested KWin 6.8.3 + Mesa Intel UHD G1 benchmarks at `1.0x`, `1.25x`, `1.5x`, and `2.0x` (`300` frames each, presentation `P95 = 16.67 ms`, `0` frames > 20 ms). Main-compositor plugin staging and main-desktop HiDPI acceptance: **NOT TESTED** (requires explicit approval + fresh login).

---

## 3. P1 — Core macOS 26 Tahoe Features Missing or Incomplete

### P1.1 — Spotlight Tahoe 4-Tab Parity, Inline Klipper History & Always-On Quick Keys — IMPLEMENTED (Nested-Verified; Main Acceptance Open)

- **Implemented & nested-verified (2026-12-27):**
  1. **Native Klipper-Backed Inline Clipboard Tab (`spSetMode("clip")`, `spotOpen("clip")`, `Alt+4`):** Opens the built-in `clipPanel` directly over `org.kde.klipper /klipper` via `integrations/plasma_services.py clipboard {list|copy|delete|clear}` (zero extra clipboard daemon; bare `clipboard` popup alias preserved), with text/URL/color-swatch preview (Qt-normalized `rgb()`/`rgba()`/`#RRGGBBAA`), `Enter` to copy with hash verification, `Delete` to remove (refusing destructive rewrite if non-text entries exist), two-step `Clear All`, and retention selector (`30m` / `8h` / `7d` / `Keep Klipper Default`) preserving full-history pruning and earliest observed timestamps.
  2. **Keyboard Tab Switching (`Alt+1` Apps, `Alt+2` Files, `Alt+3` Actions, `Alt+4` Clipboard):** Wired via `ui.spSelectTab()` and `ui.spKey()` across all Spotlight input fields without hijacking plain typing.
  3. **Baloo-Independent Local Files & Folders (`search-local --kind all|folders|files`):** Extends `search-folders` (kept as a backward-compatible alias) with bounded `< 100 ms` `os.scandir` BFS (18.9 ms on real `$HOME`), surfacing PDFs, documents, images, and archives alongside folders even with Baloo disabled, with `--` option guards and stale-query filtering.
  4. **Always-On Instant Math, Conversions & Quick Actions:** `mergeSpotlightResults()` always prepends `calcValue()`, expanded `conversion()` (length, mass, volume, temperature `C/F/K`, SI+IEC data `KB/MB/GB/TB` & `KiB/MiB/GiB/TiB`, time), and Quick Actions (`timer 10m`, `dnd 1h`, `dark`, `light`, `wifi on/off`, `bt on/off`, `eject` limited strictly to safe `/run/media/`/`/media/` removable drives, `empty trash`) even when Milou is active, with query stamping in `spActivate()` so stale query results never execute.
  - Verified via unit/mocked-D-Bus (`test_plasma_services.py` 46 tests, `integrations` 156/156 host + headless CI, `backend` 58/58 private bus, `packaging` 45/45), Node contracts (`control_center.test.cjs` + 5 others), Qt 6.12 `qmllint` + `qmlcachegen` (64/64 QML files), `smoke.py`, `public_export.py`, and live nested KWin 6.8.3 (`MacShell/shell.qml`, `0` QML runtime errors). Main-desktop acceptance: **NOT TESTED**.
- **Current Codebase Finding:**
  - `MacShell/MacBar.qml:4518-4523`: `spSetMode("clip")` closes Spotlight (`pop = ""`) and fires `nativeClipboardDelay` (opening KDE's standalone Klipper menu), bypassing MacShell's built-in `clipPanel` UI (`MacBar.qml:9700+`).
  - `MacShell/MacBar.qml:2950-3030`: When `Milou.ResultsModel` is active, MacShell's instant local `calcValue()` and `conversion()` are only used in `!nativeSearch.available` fallback mode, and `search-folders` only returns directories, not common user documents/files when Baloo is disabled.
- **v0.3.0 Engineering Design:**
  1. **Native Klipper-Backed Inline Clipboard Tab (`Cmd/Alt+4`):** Connect `clipPanel` directly to KDE Klipper D-Bus (`org.kde.klipper /klipper` — zero extra clipboard daemon, preserving KDE ownership!) with text/URL/color-swatch preview, `Enter` to copy, `Delete` to remove, Clear All, and Tahoe privacy retention selector (`30m` / `8h` / `7d` / `Keep Klipper Default`).
  2. **Keyboard Tab Switching (`Alt+1` Apps, `Alt+2` Files, `Alt+3` Actions, `Alt+4` Clipboard):** Extend `plasma_services.py search-folders` into `search-local` (`--kind all|folders|files`) with the same `< 100 ms` bounded `os.scandir` BFS so documents, PDFs, images, and archives appear alongside folders even with Baloo disabled.
  3. **Spotlight Quick Keys & Instant Math/Conversion:** Always merge zero-latency local `calcValue()`, expanded `conversion()` (length, mass, volume, temp, data `KB/MB/GB/KiB/MiB/GiB`, time), and Tahoe Quick Actions (`timer 10m`, `dnd 1h`, `dark`, `light`, `wifi on/off`, `bt on/off`, `eject`, `empty trash`) at the top of `mergeSpotlightResults()`.

### P1.2 — Tahoe Control Center Overhaul (Multi-Page Rail, Pin-to-Menu-Bar, Interactive Media & Timed Focus) — IMPLEMENTED (Nested-Verified; Main Acceptance Open)

- **Implemented & nested-verified (2026-12-27):**
  1. **Interactive Now Playing Scrub & Active MPRIS Player Switcher (`cNowPlaying`):** Added click/drag scrub seeking via `seekPlayerToFraction()` → `MprisPlayer.position` / D-Bus `SetPosition` across both `2x2` and `4x2` tile layouts (strictly reflecting real `lengthSupported` / `positionSupported` / `canSeek` state; never fabricating positions) plus a top-right source pill cycling active MPRIS players via `cycleMprisPlayer()` / `preferredPlayerKey`.
  2. **Timed Focus Subpage (`cFocus` chevron → `ui.ccPage = "focus"`, `ccFocusPage`):** Wired directly to KDE's `NotificationManager.Settings.notificationsInhibitedUntil` via `NativeDnd.setUntil()` / `NativeDndSettings.setUntil()`, providing **Do Not Disturb**, **For 1 Hour**, **Until This Evening (19:00)**, and **Until Tomorrow Morning (07:00)** presets with live reactive `SystemClock`-driven subtitles and honest unavailable/externally-managed states.
  3. **In-CC Sound & Display Subpages (`ccSoundPage`, `ccDisplayPage`):** Extracted shared `soundContent` (`volCol` model: Output + Input device selectors + per-app PipeWire volume sliders, reused by both `volPop` and `ccSoundPage`) and added `displayContent` (Brightness, Dark Mode toggle via `PlasmaAppearance.setMode`, Night Shift toggle, and `2500K–6500K` color temperature slider backed by KDE-guarded `plasma_services.py nightlight temperature`).
  4. **Pin-to-Menu-Bar (`ui.ccEdit`) & Vertical Category Dots Rail (`ccRail`):** Added top-right Pin-to-Menu-Bar badges in CC Edit Mode mapped cleanly to persisted `barWidgets` (`settings.json`) with live Menu Bar icons, plus a zero-FBO vertical Tahoe side rail (`All` / `Connectivity` / `Media & Display`) supporting click and scroll wheel switching.
  - Verified via unit/mocked-D-Bus (`test_plasma_services.py` 49/49, `integrations` 159/159, `backend` 58/58 private bus, `packaging` 45/45), 6 Node contracts (`control_center.test.cjs`), Qt 6.12 `qmllint` + `qmlcachegen` (64/64 QML files), temp-`HOME` `smoke.py`, `public_export.py`, and live nested KWin 6.8.3 (`MacShell/shell.qml`, mock MPRIS2 `SetPosition` scrub + player cycle, real `NotificationManager` Focus preset, Sound/Display/NightTemp subpages, category rail, pin persistence, `0` QML runtime errors, `427` RenderLoop presentation samples at `P95 = 16.667 ms`, `0` frames > 20 ms, `0` new FBOs). Main-desktop acceptance: **NOT TESTED**.
- **Current Codebase Finding:**
  - `MacBar.qml:7809-8060`: `cWifi` and `cBt` already open rich in-panel subpages (`ui.ccPage = "wifi" | "bt"`), **but** `cSound`, `cDisplay`, and `cFocus` have no subpages; `cNowPlaying` progress bar is non-interactive (cannot seek/scrub or switch active MPRIS players); and Control Center is limited to a single 8-row page without Pin-to-Menu-Bar.
- **v0.3.0 Engineering Design:**
  1. **Interactive Now Playing Scrub & Source Switcher:** Add click/drag seeking (`MprisPlayer.position` / D-Bus `SetPosition`) on `cNowPlaying`'s progress bar plus a pill cycling active MPRIS players (e.g., Spotify ↔ Browser).
  2. **Timed Focus Presets (`cFocus` Subpage):** Add chevron subpage for **Do Not Disturb**, **1 Hour**, **Until This Evening (19:00)**, and **Until Tomorrow Morning (07:00)** wired directly to KDE's `NotificationManager.Settings.notificationsDoNotDisturbUntil`.
  3. **In-CC Sound & Display Subpages:** Expand chevron on Display (`Night Shift` toggle + color temperature slider `2500K–6500K` + Dark Mode) and Sound (Output + Input device selector + per-app PipeWire volume sliders, reusing `volCol` model).
  4. **Pin-to-Menu-Bar & Multi-Page Grouping:** Add `"Pin to Menu Bar"` toggle in Control Center Edit Mode (`ui.ccEdit`) and vertical Tahoe category dots (All / Connectivity / Media & Display) on the Control Center side rail.

### P1.3 — Tahoe Floating Screen Capture & Recording HUD (`Meta+Shift+5`) — IMPLEMENTED (Nested-Verified; Main Acceptance Open)
- **Implemented & nested-verified (2026-12-28):**
  1. **Bottom-Center Capture Glass Pill (`captureWin`, `macshell-plasma-capture`):** Triggered via `Meta+Shift+5` (`kwin/main.js` `macshell-capture-hud` → bridge `CaptureHudToggle` fail-closed on screen lock → `ipc capture toggle`) and Control Center's `Capture & Record` tile (`cRecord`, replacing immediate `spectacle --gui` spawn). Offers all 5 modes (`Entire Screen`, `Window`, `Region`, `Record Screen`, `Record Region`) plus anchored glass Options popover (`Timer: None/3s/10s`, `Save to: Folder/Desktop/Clipboard`, `Show Mouse Pointer`). Zero new FBOs (`NativeGlassMaterial` + `MenuBorder`), adaptive Light/Dark × Clear/Tinted × Native Blur fallback, tight `mask: Region` click-through.
  2. **Native Spectacle Non-GUI Dispatch & Red Recording Pill:** Screenshots run via `plasma_services.py screenshot` (`--background`, `--fullscreen`/`--activewindow`/`--region`, `--delay`, `--pointer`); recording hands off to Spectacle Wayland recording (`recording screen|region`) with cancellable pre-record countdown and lock-screen cancellation; active recording surfaces a red Stop + elapsed-time pill (`recordingPill`) in `MacBar` that cleanly finishes recording via Spectacle's StatusNotifierItem (`spectacleTray.activate()` / `recording stop`, zero auto-activation).
  3. **Reversible KDE-Guarded Shortcut (`plasma_shortcuts.py`):** Registers `"capture": "Meta+Shift+5"` through the existing CAS lease + conflict check path (strictly KDE-guarded, zero `kglobalaccel` auto-activation outside KDE).
  - Verified via unit/mocked-Spectacle (`integrations` 162/162, `backend` 59/59 private bus, `packaging` 45/45, `kwin/tests/bridge.test.cjs`, `control_center.test.cjs`), Qt 6.12 `qmllint` + `qmlcachegen` (64/64), and live nested KWin 6.8.3 (`MacShell/shell.qml`, HUD open/dispatch, mock Spectacle SNI recording pill appear + stop, `0` QML errors, `513` warmed-up RenderLoop samples at `P95 = 16 ms`, `0` frames > 20 ms). Main-desktop acceptance: **NOT TESTED**.
- **Current Codebase Finding:**
  - `MacBar.qml:2863, 7892`: `cRecord` immediately spawns Spectacle's desktop window (`spectacle --gui --record screen`).
- **v0.3.0 Engineering Design:**
  - Add a compact bottom-center **Tahoe Capture Glass Pill** (`Meta+Shift+5` or Control Center `Capture / Record` tile):
    - Modes: `Capture Entire Screen`, `Capture Window`, `Capture Region`, `Record Screen`, `Record Region`.
    - Options menu: Timer (`None`, `3s`, `10s`), Destination (`configured folder`, `Desktop`, `Clipboard Only`), `Show Pointer`.
    - Executes Spectacle's native non-GUI flags (`spectacle -b -f/-a/-r ...`) for screenshots and hands off cleanly to Spectacle Wayland recording while displaying an active red **Stop / Elapsed Time pill** directly in `MacBar`.

### P1.4 — KDE Connect Continuity ("AirDrop / iPhone Mirroring" Equivalent) & Menu Bar Live Activities — IMPLEMENTED (Nested-Verified; Main Acceptance Open)
- **Implemented & nested-verified (2026-12-28):**
  1. **Zero-Polling KDE Connect Continuity (`integrations/kdeconnect.py`, `macshell-plasma-bridge` `watch_kdeconnect()`, `PlasmaBackend.kdeConnectAvailable`):** Passively watches `org.kde.kdeconnect` ownership via D-Bus `NameOwnerChanged` + `name_has_owner` (strictly zero polling and zero daemon auto-activation when absent). Strictly filters to paired & reachable devices with validated D-Bus IDs; exposes device name, battery `%` + charging badge (also surfaced in Battery Popover's `Connected Devices` section), cellular network type/strength, `Send File` (`shareUrl` via native KDE `org.freedesktop.portal.FileChooser.OpenFile` on a private GLib mainloop), `Push Clipboard` (`sendClipboard`), and `Ring Device` (`ring`) in Control Center's Continuity card (`ccContinuityCard`), `cContinuity` tile, and `ccContinuityPage` subpage (all lock-screen guarded; hidden/disabled cleanly with zero fabricated devices when daemon is absent).
  2. **Tahoe Live Activities Capsule (`liveActivityPill` + `liveActivityPop` in `MacBar.qml`):** Sits next to the right Menu Bar cluster; surfaces active **Screen Recordings / Countdowns** (reusing P1.3 state), **Clock Timers** (`ClockApp.qml`, gated `nowMs` binding to avoid idle churn), and **KDE Connect Transfers**; hover or click expands a zero-FBO `Spring` glass progress popover (`TopLeft`-aligned `PopGlassCtx`) with live progress bars and actions, disappearing cleanly when idle.
  - Verified via unit/mocked-D-Bus (`test_kdeconnect.py` 6/6, `integrations` 168/168, `backend` 60/60 private bus, `packaging` 45/45, `control_center.test.cjs`), Qt 6.12 `qmllint` + `qmlcachegen` (64/64), and live nested KWin 6.8.3 (`MacShell/shell.qml`, absent-daemon clean state, dynamic mock `org.kde.kdeconnect` pairing/filtering, live `sendClipboard`/`ring`/`shareUrl`, Live Activities transfer display, teardown, `0` QML errors, `438` warmed-up RenderLoop samples at `P95 = 16 ms`, `0` frames > 20 ms). Main-desktop acceptance: **NOT TESTED**.
- **Current Codebase Finding:**
  - `/usr/bin/kdeconnect-cli` (`org.kde.kdeconnect` D-Bus daemon) is present on EndeavourOS/KDE, but unintegrated in MacShell.
- **v0.3.0 Engineering Design:**
  1. **Continuity Module (`integrations/kdeconnect.py` + `MacBar` Continuity Pill / CC Tile):**
     - Discover paired & reachable devices over `org.kde.kdeconnect` D-Bus (`zero` polling when daemon has no owner).
     - Show Phone name, battery percentage + charging badge (also surfaced in Battery Popover!), connectivity status, **"Send File… (AirDrop)"** (`shareUrl` via native KDE portal file picker), **"Push Clipboard"**, and **"Ring Device"**.
  2. **Tahoe Live Activities Capsule in `MacBar`:**
     - Dynamic Liquid Glass pill next to the right Menu Bar cluster that appears automatically during active **Clock Timers** (`ClockApp.qml`), **Screen Recordings**, or **KDE Connect file transfers**, expanding into a live progress popover on hover/click.

### P1.5 — Out-of-the-Box Tahoe Dynamic Wallpaper Pair & Seamless Monitor Sync — IMPLEMENTED (Nested-Verified; Main Acceptance Open)
- **Implemented & nested-verified (2026-12-28):**
  1. **Original Clean-Room MIT Vector/Gradient SVG Pair (`MacShell/assets/wallpapers/tahoe-day.svg`, `tahoe-night.svg`):** Pure SVG gradients and matching alpine-lake Bezier silhouettes (`3840x2160`, zero embedded rasters, zero external URLs, zero Apple artwork; documented in `MacShell/assets/ASSET_PROVENANCE.md`).
  2. **Safe Auto-Populate & Seamless `PlasmaAppearance.darkMode` Sync (`MacShell/MacBar.qml`):** `resolveWallpaperPairDefaults()` / `ensureDefaultWallpaperPair()` auto-populates `wpPairLight`/`wpPairDark` with the MIT pair when unconfigured, never overwriting a user's existing custom pair or explicit single-wallpaper choice (`wpPairExplicit`); `wpPairOf()` supports both `*-Light`/`*-Dark` and `*-day`/`*-night`; `wpPendingPath` queues rapid Dark ↔ Light toggles cleanly.
  3. **Atomic Multi-Monitor Switching + KDE Guard + CAS Lease (`integrations/plasma_services.py`, `packaging/install.py`):** `wallpaper_script()` validates and collects all target desktops before mutating any monitor in one atomic `evaluateScript` batch, enforces `_require_kde_session()` on mutations (`--restore` is a clean no-op outside KDE), journals original per-monitor `(plugin, url, fillMode)` atomically (`0600`) in `wallpaper-lease.json`, restores only CAS-owned monitors (preserving non-`org.kde.image` plugins untouched), and hooks into `packaging/install.py --uninstall`.
  - Verified via unit/mocked tests (`integrations` 171/171, `backend` 60/60 private bus, `packaging` 45/45, `control_center.test.cjs`), Qt 6.12 `qmllint` + `qmlcachegen` (64/64), `packaging/public_export.py` audit PASS with both SVGs, and live nested KWin 6.8.3 (`MacShell/shell.qml`, both unconfigured auto-populate + Dark ↔ Light switch and pre-configured custom-pair preservation, `0` QML errors). Main-desktop acceptance: **NOT TESTED**.
- **Current Codebase Finding:**
  - `MacBar.qml:4264-4325` implements `wallpaperAppearance` (`auto | light | dark | dynamic`) and `wpPairLight` / `wpPairDark`, **but** ships without a default MIT dynamic Day/Night wallpaper pair and requires manual pairing.
- **v0.3.0 Engineering Design:**
  - Ship an original clean-room **MIT Tahoe Day / Night vector/gradient wallpaper pair** (`MacShell/assets/wallpapers/tahoe-day.svg` & `tahoe-night.svg`), auto-populate `wpPairLight`/`wpPairDark` when unconfigured, and add multi-monitor atomic wallpaper switching in `plasma_services.py wallpaper` synchronized with `PlasmaAppearance.darkMode`.

---

## 4. P2 — Nice-to-Have & Ecosystem Deepening

### P2.1 — Tahoe Window Tiling Popover (Green Traffic-Light Menu & Keyboard Snap) + Optional Stage Manager Strip
- **Scope:** Add a Tahoe **Window → Move & Resize** glass menu (Halves, Quarters, Center, Fill with balanced margins, Restore) backed by KWin's existing bridge geometry actions (`backend/macshell-plasma-bridge`), plus an opt-in **Stage Manager** left-edge recent-window strip reusing `NativeWindowPreview.qml` (strictly capped at 4 concurrent PipeWire streams and auto-hidden on window overlap or fullscreen).
- **Status (`0.3.0`):** Implemented & nested KWin 6.8.3 verified (`WindowTiling.js`, `tile`/`setGeometry` KWin actions with exact prior-geometry/state Restore, green traffic-light popover + keyboard snap, `StageManagerStrip.qml` zero-cost `Loader` off by default with global 4-stream hard cap). Main-desktop acceptance: NOT TESTED.

### P2.2 — Pure Qt 6 SDDM Tahoe Login Theme & Lock-Screen Visual Parity
- **Current Codebase Finding:**
  - `themes/sddm-macshell/Scene.qml:3, 38` still imports `Qt5Compat.GraphicalEffects` (`FastBlur`, `OpacityMask`).
  - Per `LOCKSCREEN.md`, `KScreenLocker` 6.8.3 remains the sole authentication boundary (no custom Wayland lock daemon).
- **Scope:** Port `themes/sddm-macshell/Scene.qml` from `Qt5Compat.GraphicalEffects` to pure Qt 6 `MultiEffect`, upgrade typography/specular clock & glass login capsule to match macOS 26 Tahoe, and provide an opt-in readable wallpaper sync helper for SDDM without altering PAM or `KScreenLocker` security policies.
- **Status (`0.3.0`):** Implemented & verified (`Scene.qml`/`Main.qml` pure Qt 6 `MultiEffect` with zero `Qt5Compat`, specular clock + adaptive Light/Dark glass login capsule, user-scoped KDE-guarded CAS helper `integrations/sddm_wallpaper_sync.py`; Qt 6.12 `qmllint`/`qmlcachegen`, Light/Dark standalone renders, unit tests, and `public_export.py` PASS; KScreenLocker/PAM/host SDDM untouched). Main-desktop SDDM acceptance: NOT TESTED (by design, no host SDDM changes).

### P2.3 — Graduate Offline-First Desktop Widgets from `ExtraWidgets.qml`
- **Current Codebase Finding:**
  - `MacShell/ExtraWidgets.qml` contains dormant **Batteries**, **Notes**, **Reminders**, and **Photos** widgets not exposed in `WidgetVisual.qml`, and `MacWidgets.qml:48` hardcodes `darkGlass: true`.
- **Scope:** Enable **Batteries** (Laptop UPower + Bluetooth + KDE Connect Phone rings) and local **Notes / Reminders** in `WidgetVisual.qml`, and allow desktop widgets to follow Light / Dark / Clear Tahoe glass modes.
- **Status (`0.3.0`):** Implemented & nested KWin 6.8.3 verified (`WidgetData.js`, `ExtraWidgets.qml`, `WidgetVisual.qml`, `MacWidgets.qml`, `MacDock.qml`, `Desktop.qml`; hardcoded `darkGlass` removed, offline-first local `notes.md`/`reminders.md` persistence, UPower+KDE Connect battery rings with clean empty-state degradation, dynamic hit-test regions, 0 QML errors, 0 frames > 20ms). Main-desktop acceptance: NOT TESTED.

### P2.4 — Native Portal Dialog & Context-Menu Consistency Guide / Helper
- **Scope:** Optional KDE-guarded session helper ensuring Chrome/Helium/Electron use `xdg-desktop-portal-kde` native file pickers (`GTK_USE_PORTAL=1` opt-in) and aligning Breeze/Darkly popup corner radii and margins with MacShell's menu chrome.
- **Status (`0.3.0`):** Implemented & verified (`integrations/portal_menu_consistency.py`, `integrations/appearance.py` consistency hooks, `packaging/install.py` uninstall CAS restore, `integrations/README.md` guide; unit + Niri/Hyprland no-op + CAS external-edit preservation + isolated real-`kwriteconfig6`/temp-HOME install/uninstall cycle PASS). Main-desktop acceptance: NOT TESTED.

---

## 5. Recommended `v0.3.0` Execution Sprints & Verification Gates

| Sprint | Deliverables | Mandatory Verification Gate |
|---|---|---|
| **Sprint 1 (P0 UX & OSD)** | `P0.1` Reversible Plasma OSD suppression + adaptive Tahoe HUD, `P0.2` Borderless Menu Bar + Clear/Tinted glass modes | Unit tests (`test_osd_policy.py`), temp-`HOME` install/uninstall CAS check, live hardware Volume/Brightness/Mute test in Dark & Light modes, Niri/Hyprland no-op check |
| **Sprint 2 (P0 Glass & HiDPI)** | `P0.3` `subRects` Spotlight/Menu morphing + translucent `GroupedWindowPreview` + spring curves, `P0.4` Fractional HiDPI scale support in `refraction.cpp` | Nested KWin 6.8.3 `RunSelfTest()` at `1.0x`, `1.25x`, `2.0x` + 60 FPS Intel UHD G1 benchmark (`0` frames > 20 ms) |
| **Sprint 3 (P1 Spotlight & CC)** | `P1.1` Inline Klipper Clipboard tab + `Alt+1..4` + `search-local` files + always-on Quick Keys, `P1.2` CC interactive media scrub + timed Focus + Sound/Display subpages + Pin-to-Bar | JS contracts + `qmllint`/`qmlcachegen` + live Spotlight/CC acceptance |
| **Sprint 4 (P1 Capture, Continuity & Wallpaper)** | `P1.3` Tahoe Capture/Record HUD pill, `P1.4` KDE Connect Continuity + Menu Bar Live Activities pill, `P1.5` MIT Tahoe Day/Night Dynamic Wallpaper | Live Spectacle capture/record check, `org.kde.kdeconnect` mock + live device test, Dark ↔ Light wallpaper sync |
| **Sprint 5 (P2 Polish & Release `0.3.0`)** | Selected `P2.1–P2.4` items, full `public_export.py` audit, isolated temp-`HOME` cycle, main-desktop Gates 1–7 re-verification | Full 7-gate main-desktop acceptance + clean `0.3.0` release candidate archive |
