# Appearance integration — 0.2.0

`integrations/appearance.py` owns explicit native appearance operations. Its `status()` is read-only. `apply(mode, sync, macos_buttons)` accepts `light`, `dark`, or `auto`, and actual booleans. The JSON status returns `mode`, `sync`, `effectiveMode`, `macosButtons`, native scheme/decoration, available assets, and warnings. `reconcile()` observes external changes without writing native settings. The persistent bridge forwards this state to MacShell components.

## Native paths and installed assets

| Concern | Implementation |
| --- | --- |
| Dark palette | Preserve valid current/inherited palette; audited native choice is `Darkly`. Remember it when explicitly switching to Light. |
| Light palette | Remember an existing Light choice; otherwise use an installed family counterpart, then `BreezeLight`. WhiteSur is an installed fallback, not a forced reset. |
| Dark native decoration | Installed Aurorae `McSur-dark`, `__aurorae__svg__McSur-dark` |
| Light native decoration | Installed Aurorae `WhiteSur`; a `McSur-light` ID is **not** assumed |
| Decoration engine | `org.kde.kwin.aurorae.v2` with native KWin reconfigure |
| Window buttons | Native KWin `ButtonsOnLeft=XIA` (close, minimize, maximize); right side empty |
| Icons / cursor recovery | Explicit `migrate_baseline()` verifies WhiteSur icons and WhiteSur-cursors, including `~/.icons`; cursor uses `plasma-apply-cursortheme`, preserving configured size |
| Qt palette / KDE GTK integration / portal | The native color-scheme application path supplies KDE's palette change and integration notifications. MacShell does not forge a portal preference or rewrite application-private settings. |
| Plasma style | Preserve installed adaptive `default` Plasma style; do not apply a Global Theme |

The host has the Qt6 Kvantum style plugin, but its separate theme is `MaterialAdw`. Default recovery deliberately preserves the native Qt style so this independent engine does not override the synchronized palette. `migrate_baseline(restore_widget_style=True)` is an explicit optional recovery of the audited style key after checking the Qt6 plugin. It is not the default migration.

The assets are checked at runtime before application. Detection confirms installation, not visual acceptance across every application. Runtime screenshots and application checks belong in VALIDATION.md.

## Sync and Auto

With sync enabled, the KDE palette is the source of truth for the effective mode, including changes made in System Settings. Luminance of `Colors:Window/BackgroundNormal` supports arbitrary scheme names. Choosing Light or Dark applies the installed palette natively; it also disables `KDE/AutomaticLookAndFeel` through a notified, journaled KConfig key so a global-theme scheduler cannot overwrite the explicit selection.

Auto means **follow the current KDE system appearance and any existing system automatic switching**. The installed KDE `lookandfeelautoswitcher` and `lookandfeelsettings.kcfg` support automatic *Global Themes*, which can alter other desktop settings. MacShell therefore does not enable that scheduler or apply a Global Theme. If no system automatic switch is enabled, Auto follows the current system mode until the user changes it. No sunrise/sunset or 07:00/19:00 MacShell timer is created.

With sync disabled, explicit Light/Dark changes only MacShell preferences. Auto can still follow the system. The window-button toggle is a deliberate native decoration action: turning it off restores the previous decoration keys if they have not subsequently been changed externally. Border size, shadow, maximize behavior, and unrelated settings are untouched.

## Event contract

The bridge watches the relevant parent directories, filtering changes to `kdeglobals`, `kwinrc`, and `appearance.json`, and subscribes to the portal appearance setting change signal. Events are coalesced. An external palette change calls `reconcile()` and publishes status; it never reapplies the palette. Reconcile never writes decoration, GTK or palette keys. It publishes drift so another desktop writer cannot trigger a write loop. There is no periodic whole-config polling, focus-triggered application, or unlock-triggered Global Theme reset.

`requestedMode` records the saved policy. When sync is active with an explicit Light/Dark selection, `mode` and `effectiveMode` both reflect the current KDE palette, so an external system change updates the selected UI option. Auto retains `mode=auto`. Turning sync off adopts the current effective explicit mode.

## Application boundaries

Aurorae buttons affect server-side KWin decorations. Chrome, Electron, and GTK client-side titlebars own their own buttons. Official application settings such as Chrome's “Use system title bar and borders” must be chosen in the application; no fake button overlay is installed. Applications with their own explicit theme preference may not follow the portal/palette. Qt widget-style changes may require an application restart. GTK4/libadwaita behavior depends on application support; native integration is not a promise to override application preferences.

No SDDM, PAM, KScreenLocker authentication, panel layout, wallpaper, kernel, driver, or GPU choice is changed by this module.

## Verified GTK family integration

The preexisting GTK family is `adw-gtk3-dark` (also present in the earlier iNiR defaults snapshot), and both `adw-gtk3` and `adw-gtk3-dark` are installed. Native palette application updates the central dark preference but alone does not switch this explicitly dark theme. Appearance now calls the installed `org.kde.GtkConfig.setGtkTheme` API to select the matching member **only when this exact family is already selected**. Unrecognized custom families and application-private preferences remain untouched. Existing GTK clients may retain their startup `gtk-application-prefer-dark-theme` property while receiving a live theme-name update through XSettings or the desktop integration. Actual measurements distinguish these properties.

The journal includes generated GTK3/4 INI keys, GTK2 theme name, XSettings theme name, and the two scoped dconf user values `gtk-theme` and `color-scheme`. Original absence is preserved by dconf reset. No complete dconf database or XSettings configuration is replaced. Native GTK errors are surfaced as warnings while retaining successful Qt/palette application.

## Historical GTK override limitation (before CSS recovery)

`validation/appearance-runtime-0143-gtk-rendered/result.json` records a controlled Dark → external KDE Light → MacShell Dark cycle with owned synthetic GTK3/4 windows on Wayland and X11. The native GTK theme name changed correctly in all four cases. GTK4 on Wayland also changed its rendered window background from RGB(34,34,38) to RGB(250,250,251) and back.

GTK3 on both backends remained RGB(16,16,18), including applications newly started in Light. Inspection found the existing user `gtk-3.0/gtk.css` contains an iNiR-generated, hardcoded dark stylesheet overriding the system theme. GTK4 X11 remained light in this test, with a separate large custom GTK4 user stylesheet present. Neither user stylesheet was removed by this measurement. These are recorded failures/limitations, not successful visual Light/Dark validation. Recovery of those overrides must be scoped and backed up separately; changing only the native theme-name property does not prove rendered pixels changed. Existing application preferences are not forcibly rewritten.

### Historical rendered recheck after scoped GTK3 migration

`validation/appearance-runtime-0143-gtk-css-migrated/result.json` supersedes the earlier GTK3 hardcoded-override failure for newly launched applications. New GTK3 Light windows on Wayland and X11 rendered background RGB(250,250,251), foreground RGB(50,50,51); new Dark windows rendered RGB(34,34,38), foreground white. GTK3 windows started in Light also changed to Dark live. Windows started in Dark retained GTK's application-level dark preference and still required restart to render Light. No application preference was forcibly changed.

GTK4 Wayland continued to render the correct live Light/Dark colors. GTK4 X11 remained light in the synthetic tests, including a new Dark process; its unknown static user CSS was preserved. Do not report universal GTK synchronization or a GTK4 X11 visual pass. The scoped CSS backup's after-hash still matched after the entire native theme cycle, confirming rollback remains available.

### Intermediate CSD family rendered recheck (before explicit GTK4 palette)

`validation/appearance-runtime-0143-csd-rendered/result.json` records the later main-session cycle with `macshell-gtk` / `macshell-gtk-dark` selected. Existing GTK3 windows started in Dark now render RGB(34,34,38) → RGB(250,250,251) → RGB(34,34,38) on both Wayland and X11. New Light and Dark windows also render the matching palette. The paired theme explicitly resolves both gtk.css and gtk-dark.css to the selected family member, so this fixes the earlier startup-preference limitation **for this opted-in family**; it does not alter application preferences or claim the same result for unmodified adw-gtk3. Dark, synchronized macOS decorations, and the selected CSD family were retained at completion.

GTK4 is not a universal pass: the existing Wayland probe follows the cycle, but its new-Light sample reported dark styling; X11 remained light even in Dark. The unprovenanced global GTK4 stylesheet remains intact. Actual Helium maps GTK3, so that GTK4 limitation does not explain its reported light browser. Read-only native state in `validation/appearance-csd-native-state.json` confirms dark GTK3 settings, GSettings and portal values, plus dark unmapped GTK3 style contexts on both protocols. Browser rendering after the live refresh still requires direct browser verification; these GTK probe results alone do not establish it.

### GTK4 cause isolated without touching user CSS

The later control test `validation/gtk4-paired-css-isolated.json` compared isolated configuration directories containing the existing gtk-Dark.css, gtk-Light.css, or no user stylesheet. All three GTK4 X11 cases still resolved a light palette under the selected dark family. Thus the retained custom CSS alone does **not** explain the X11 failure, and replacing it would be an unjustified repair. The real user gtk.css is byte-for-byte gtk-Dark.css followed by the KDE colors.css import; the adjacent pair's origin is still unproven. Neither file was rewritten.

Installed adw-gtk3 and adw-gtk3-dark GTK4 libadwaita.css files have identical SHA256 `cf76e3e1c88f632736d25058d3e5de0958ef3fbc0a9fc77d1c417b0ec3aa200f`. Their dark colors depend on `@media (prefers-color-scheme: dark)`. Actual GTK4 settings report `gtk-interface-color-scheme=2` (Dark) on Wayland but `0` (Unsupported) on X11 despite the legacy dark preference being true. The installed GTK4 GIR documents the newer interface property; GTK's [X11 settings map](https://raw.githubusercontent.com/GNOME/gtk/main/gdk/x11/gdksettings.c) exposes no native XSettings mapping for it. The similarly named Gtk/ColorScheme is a legacy color-map setting, not this interface preference. A fix should bind the owned explicit GTK4 family to its selected palette, rather than inventing an unsupported native key or rewriting unknown user CSS.

### Explicit GTK4 palette validation

The CSD wrapper's explicit GTK4 palette is validated in `validation/gtk4-explicit-palette-isolated.json`. Source themes were installed only into a temporary XDG_DATA_HOME, and a single unmapped GTK4 Window was retained while its process-local GtkSettings selected Dark → Light → Dark. Both Wayland (interface scheme Dark) and X11 (Unsupported) measured `window_bg_color` RGB(34,34,38) → RGB(250,250,251) → RGB(34,34,38), with matching white/dark/white foreground. The same result held with exact copies of the existing GTK4 user gtk.css and KDE colors.css, retaining the user's 0.96 background alpha. No parser errors occurred. This demonstrates the palette fix without removing user customizations; the test neither changes desktop settings nor independently verifies every application.

## Historical 0.1.4.3 main-session GTK validation

`validation/appearance-runtime-0143-csd-rendered-final/result.json` supersedes the intermediate GTK3/GTK4 limitations **for the opted-in macshell-gtk family**. With the final installed wrappers and all existing user GTK4 CSS retained, existing GTK3 and GTK4 windows on both Wayland and X11 followed Dark → external native Light → MacShell Dark. Every newly launched Light and Dark probe also resolved the correct palette. Backgrounds were RGB(34,34,38) in Dark and RGB(250,250,251) in Light, with white/dark foregrounds. GTK4 retained the user's 0.96 background alpha. GTK4's interface preference tracked 2 → 3 → 2 on Wayland and remained Unsupported (0) on X11; the explicit family palette handles the latter correctly.

The run finished with WhiteSurDark, McSur-dark, sync and native buttons enabled, and the CSD family still selected. All owned probe windows/processes were closed; no browser was closed or its private settings changed. Renderer preferences were not modified. Browser CSS providers and portal notifications are asynchronous; allow native theme events to settle, and distinguish these controlled widget measurements from verification of a particular already-running browser. Owned CSD asset updates use the separately tested one-time cache refresh rather than periodic reapplication.

## Current 0.2.0 private acceptance

The actual installed Chrome 148.0.7778.167 and Helium 0.22.5.1 (Chromium
158.0.8127.88) were launched with GTK4 in disposable profiles on a private KWin
bus/runtime. Both follow Dark/Light, retain their theme on browser restart, and
pass native pointer close/minimize/maximize/restore/drag checks. Hover/inactive
caption pixels and zero extra native caption inset were observed. Maximized
frame/client geometry starts at the visible 20px MacBar boundary. Fullscreen and
return were verified through the owned KWin window API; injected F11 did not
activate and is not claimed. No main browser profile was read or changed.

Current Qt6 Breeze, GTK3 and GTK4 Wayland probes render Dark-Light-Dark correctly.
The running GTK legacy prefer-dark property remained true while the selected
light theme and rendered palette changed correctly; GTK4 interface color-scheme
changed 2-3-2. This establishes the measured palette behavior, not universal
notification of every GTK property. Sanitized evidence is in
`docs/public-validation/browser-gtk-020.json` and `browser-actions-020.json`.

## Session ownership and explicit conflicts

See [SESSION_ISOLATION.md](SESSION_ISOLATION.md). Native writes require KDE in the desktop identity and an active `org.kde.KWin` session-bus owner. Status remains readable elsewhere. Disabling sync changes only MacShell preferences and adopts external choices. Installation and shutdown do not apply appearance. Stream startup is read-only unless the user explicitly enabled the KDE login profile; that profile restores only known before/after values once per session and reports unknown conflicts.

Status adds `sessionOwned`, `appearanceConflicts` (file/group/key only), and `conflictChoices`. `apply` accepts `conflict_choice="keep"` to relinquish conflicting keys, or `"apply"` to accept a new explicit native operation using current external values as its session rollback baseline. NDJSON uses `conflictChoice`; CLI uses `--conflict-choice`. Without a choice the operation fails with an explanation. `restore-session` restores only unchanged keys recorded in the current session; `restore` remains the separate historical native rollback. These are explicit commands, never an exit hook. The existing pane exposes Keep Current / Apply MacShell and the opt-in login profile toggle. NDJSON `{ "op": "profile", "enabled": true }` captures currently owned keys; `resume_profile()` restores the bounded profile once per session, gated by native KDE ownership.

Managed BrowserThemeColor diagnostics scan JSON files in Chrome, Chromium and Helium managed directories without reading browser profiles or policy values into status. Directory replacement/recreation is observed through parent-directory monitors. Detection reports conflict; it does not delete or rewrite policies.

The optional version-2 persistence baseline is captured explicitly with
`appearance.py capture_profile` before enabling the existing profile toggle.
Capture is read-only toward native configuration and includes the current Darkly
asset instead of assuming WhiteSur. Successful audited Niri writers may provide
hash-bound receipts through the optional existing guard. On the next primary KDE
session, known output restores the captured keys/assets once; later manual edits
remain conflicts handled by Keep Current / Apply MacShell. See
`SESSION_ISOLATION.md` for the exact fixed scope and untested real-session boundary.
