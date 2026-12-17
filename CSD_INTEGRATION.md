# Native GTK captions

The optional `macshell-gtk` and `macshell-gtk-dark` family supplies native red
close, yellow minimize and green maximize/restore controls, hover symbols and
inactive gray states. Chromium's GTK provider renders these inside its tabbar;
there are no overlay controls, browser binary patches or sandbox changes.
The wrappers import the installed adw-gtk3 base. GTK4 additionally uses an explicit
mode palette; see the component-local LGPL notices.

## Selection and limits

Choose the browser's **Use GTK** appearance and disable **Use system title bar
and borders** when integrated tabbar controls are wanted. The desktop GTK
caption layout determines placement. GTK styling also affects the browser's
native toolbar; it does not universally theme page content or application-drawn
Electron controls. Qt/KDE server-side decorations use a separate native theme.
Do not overwrite running browser preferences on disk.

GTK3/GTK4 palettes, caption operations and browser behavior have separate test
scopes. Historical GTK4 checks cover version 4.24.1, not every older GTK release.
The current 0.2.0 acceptance status belongs in `FEATURE_MATRIX.md` and
`VALIDATION.md`; previous successful tests are not new release acceptance.
Application-specific CSS and explicit style preferences may override desktop
appearance. Custom Electron titlebars remain application-owned; a native
system titlebar can add a separate bar and is not forced by this integration.

## Browser startup provider

Chrome can choose Qt as its startup UI toolkit on KDE even when a profile uses
GTK for captions. `--gtk-version=4` selects the GTK major version, not the global
OS settings provider. In a historical Chrome 148 test, a fresh temporary GTK
profile in the actual desktop environment had dark captions but a light web
color-scheme preference. A fresh startup with Chromium's supported
`--ui-toolkit=gtk` aligned the provider with GTK. This is a targeted startup
option, not a universal recommendation or an automatic installer mutation.

Use Qt later in the same process can instantiate the Qt provider again; a fresh
GTK startup and a same-process toolkit switch are different test cases. Actively
choosing Chrome's separate Dark mode can remove its GTK supplier and therefore
its native trafficlights. A previously saved explicit color-scheme value does
not itself override an active GTK supplier: Chrome 148's Linux theme service
returns System while a system-theme supplier is active. The exact persisted-Dark
temporary-profile test propagated native Dark → Light → Dark web media values.

Helium 0.22.5.1 / Chromium 158's GTK3 temporary-profile baseline did not require
that extra toolkit option. Do not copy Chrome-specific launch changes to other
applications without reproducing their behavior. No browser launcher or security
policy changes are implicit in installation.

## Ownership and rollback

`integrations/csd.py` validates both owned theme packages, CSS, palettes, caption
assets and notices before installation. It refuses unowned or modified installed
assets. Enabling records the previous theme; disabling restores it only while
an owned family remains selected, preserving subsequent user choices.

An update changing existing owned assets while that family is selected refreshes
its native GTK provider after all writes finish, with transitions journaled and
restoration attempted on failure. No-op installs and status queries do not do
that. CSS-provider caching was reproduced in isolation; that does not establish
the history of a particular user's browser.

To survive `kde-gtk-config` and `dconf` overwrites across Dark ↔ Light cycles
and logout/login transitions without touching Niri or Hyprland sessions,
`integrations/csd.py` (`sync_session`) also maintains a reversible
`macshell-traffic-lights.css` import (`/* macshell-plasma-csd */`),
`gtk-decoration-layout=close,minimize,maximize:`, and `dconf` button-layout
whenever `$XDG_CURRENT_DESKTOP` contains `KDE`. `cleanup_for_uninstall()`
removes the managed CSS snippet and import cleanly on `--uninstall`. Main-session
Chrome and Helium traffic lights passed Dark ↔ Light ↔ Dark and logout/login
persistence on 2026-12-11. Current session/write boundaries are documented in
`SESSION_ISOLATION.md`.

A managed Chrome appearance-color policy can block GTK selection. Inspect such
policies separately and preserve unrelated keys. The project does not silently
remove administrator policy or change browser update/security settings.

## Primary sources

- [Chromium native GTK captions](https://chromium.googlesource.com/chromium/src/+/main/ui/gtk/nav_button_provider_gtk.cc)
- [Chrome 148 toolkit factory](https://chromium.googlesource.com/chromium/src/+/refs/tags/148.0.7778.167/ui/linux/linux_ui_factory.cc)
- [Chrome 148 GTK settings provider](https://chromium.googlesource.com/chromium/src/+/refs/tags/148.0.7778.167/ui/gtk/os_settings_provider_gtk.cc)
- [Chrome 148 Linux theme service](https://chromium.googlesource.com/chromium/src/+/refs/tags/148.0.7778.167/chrome/browser/themes/theme_service_aura_linux.cc)
- [adw-gtk3 v6.5](https://github.com/lassekongo83/adw-gtk3/tree/v6.5)
- [WhiteSur GTK](https://github.com/vinceliuice/WhiteSur-gtk-theme), [Chromium rendering report](https://github.com/vinceliuice/WhiteSur-gtk-theme/issues/1257), [Helium report](https://github.com/imputnet/helium-linux/issues/303)
- [Electron custom titlebars](https://www.electronjs.org/docs/latest/tutorial/custom-title-bar)
