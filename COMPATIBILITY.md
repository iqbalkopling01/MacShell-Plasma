# Compatibility

0.2.0 has no universal Plasma-version or distribution support claim. The historical
local baseline was Plasma/KWin 6.8.3, Qt 6.12.0 and Quickshell 0.3.2 on a Wayland
session. Those observations are not automatic acceptance of the current branch.
Use `FEATURE_MATRIX.md` and `VALIDATION.md` for current evidence.

| Component | Requirement or boundary |
|---|---|
| Core shell | KDE Plasma Wayland, Quickshell with the required Qt/QML modules, Python 3.10+, native KDE session D-Bus services |
| Service tools | Qt 6 D-Bus CLI, `busctl`, `xdg-open`; the installed doctor lists required and optional tools |
| GTK captions | Native GTK theme provider; external base theme and GTK-major-specific support. App-drawn controls remain application-owned |
| Qt/KDE decorations | Separate native window-decoration configuration; GTK CSS does not theme Qt controls |
| Native compositor effects | Exact supported KWin API/ABI and renderer-specific build guards. Unknown versions must remain disabled |
| Electron/custom titlebars | Not universally themeable through GTK; do not force application titlebar preferences |
| X11/XWayland apps | Application interactions require their own validation; this does not make the entire shell an X11-session port |

Global-menu support depends on the application exporting a supported menu. Theme
choices made explicitly inside applications can differ from the desktop setting.
Output scaling, multiple monitors, fullscreen, lock/unlock, suspend/resume and
login/reboot require actual runtime validation, not only a successful build.

Run `~/.local/bin/macshell-plasma doctor --json` after installation. Do not bypass
session, loaded-plugin or compatibility gates to make a missing dependency appear
supported. CI's headless tests are not a compositor qualification matrix.
