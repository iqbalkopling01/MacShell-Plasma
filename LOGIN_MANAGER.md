# Login integration — 0.1.4.2

The active display manager is SDDM 0.21.0, reached through `display-manager.service`. Its X11 greeter uses `ii-pixel`, selected by `/etc/sddm.conf.d/99-inir-theme.conf`. This is an iNiR theme; it does not mean the user session is Niri. The current session is KDE Plasma Wayland, launched by `/usr/lib/plasma-dbus-run-session-if-needed /usr/bin/startplasma-wayland`. Plasma, Niri and GNOME session entries remain installed. No display manager replacement is needed.

`themes/sddm-macshell` provides a Qt 6 theme using SDDM's existing authentication API. It selects the installed `wayland-sessions/plasma.desktop` entry, while keeping the complete session selector. The username can be changed. Password input is masked, is sent only to `sddm.login`, and is cleared immediately on submit and on success/failure. Failed login re-enables input. No password is logged or stored. No autologin, PAM or service change is included.

The shared scene retains MacLock's large rounded clock, date, wallpaper, avatar fallback, password field, glass styling and fade transition. Open Runde fonts are preserved from upstream (OFL license included). The original MacLock session-lock/PAM controller is not reused. The wallpaper is an original vector asset. This is an adaptation, not a full MacLock port. Media playback and wallpaper refraction are not implemented. `themes/maclock-preview/Preview.qml` is a noninteractive design preview; it cannot lock or unlock a session. KDE's native lock theme remains active.

## Validation and activation

The real `sddm-greeter-qt6 --test-mode --theme themes/sddm-macshell` loads successfully under Qt 6. Synthetic API testing verifies Plasma Wayland selection even when Niri is the remembered session, masked input submission, clearing, and error recovery. The screenshot `validation/evidence/sddm-preview.png` contains synthetic data. Testing does not contact SDDM authentication or prove a real post-logout login.

Review the precise system transaction with:

```sh
python packaging/login_theme.py plan
```

Only after explicit user approval:

```sh
pkexec /usr/bin/python3 /absolute/path/to/packaging/login_theme.py apply
```

This copies the theme to `/usr/share/sddm/themes/macshell-plasma`, writes only `[Theme] Current=macshell-plasma` to `/etc/sddm.conf.d/zz-macshell-plasma.conf`, and preserves prior targets in `/var/lib/macshell-plasma-login/<timestamp>`. It never restarts SDDM or logs the user out. The existing ii-pixel theme remains available. An overriding `/etc/sddm.conf` causes a refusal rather than being overwritten. Actual activation status is recorded in VALIDATION.md.

## TTY recovery

If the next greeter cannot be used, switch to a TTY (Ctrl+Alt+F3), log in yourself, then run:

```sh
sudo /usr/bin/python3 /absolute/path/to/packaging/login_theme.py restore
```

The restore compares the current managed files with the applied hashes and preserves intervening edits. If external changes prevent restoration, inspect `/var/lib/macshell-plasma-login/LATEST` and the retained backup before manually restoring the theme selector. Do not restart SDDM while a user session contains unsaved work. Once the session is safely ended, a normal reboot can reload the restored greeter. No password should be shared with testing tools.

References: [SDDM theme API](https://github.com/sddm/sddm/blob/v0.21.0/docs/THEMING.md), [SDDM session roles](https://github.com/sddm/sddm/blob/v0.21.0/src/greeter/SessionModel.h), [MacShell upstream](https://github.com/0-ss/MacShell/tree/a4144b3db29f9c075545524efc268e6f66e77ba5/MacLock), [Open Runde](https://github.com/lauridskern/open-runde).

## Installed on this laptop

The user approved installation and authenticated through the native administrator dialog. Source/theme byte comparison passed after copying; `/etc/sddm.conf.d/zz-macshell-plasma.conf` selects macshell-plasma. SDDM PID 1083 stayed unchanged. The root backup is `/var/lib/macshell-plasma-login/20261201T142630.339173Z`. A new real greeter/login has not been tested because the user explicitly deferred logout. SDDM's [Seat::createDisplay](https://github.com/sddm/sddm/blob/v0.21.0/src/daemon/Seat.cpp) reloads configuration when creating a display, so the selector is expected to apply on the next greeter display; this is source-based expectation, not a live login result.
