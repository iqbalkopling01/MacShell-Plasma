# Native lock and MacLock — 0.1.4.2

## Confirmed cause

The 0.1.4.1 Apple Menu pointer test and native Meta+L both started KScreenLocker, but the greeter ran with `--nolock`. The local `kscreenlockerrc` contained `Daemon/RequirePassword=false`. `GetActive=true` can describe this passwordless screensaver, so it is insufficient by itself. The previous helper also returned success immediately after sending Lock.

Plasma 6.8.3 [KSldApp](https://github.com/KDE/kscreenlocker/blob/v6.8.3/ksldapp.cpp) explicitly adds `--nolock` when password protection is disabled. Its [D-Bus interface](https://github.com/KDE/kscreenlocker/blob/v6.8.3/interface.cpp) requests immediate locking, but does not override that policy.

The helper now checks password protection, reloads KDE's screen-lock settings, requests native Lock, and requires two consecutive active-state observations. D-Bus failure, timeout or disabled password protection produces an error notification and a nonzero exit status. Suspend retains its immediate pre-suspend lock check. Apple Menu, Spotlight action, Control Center and MacShell Settings all call this helper. Meta+L remains KDE's own action.

The scoped policy migration changes only `Daemon/RequirePassword` to true. Idle timeout, automatic locking, themes, PAM and system authentication files are untouched. It is explicit rather than silently performed by every installation:

```sh
python packaging/lock_policy.py enable
python packaging/lock_policy.py status
```

The original key is journalled in `~/.local/state/macshell-plasma-lock-policy/lease.json`. `python packaging/lock_policy.py restore` restores only this key if it still has our applied value; external changes are preserved. Restoring a previous false value disables password protection again. Full pre-change recovery is also available in the dated recovery snapshot. Code changes are a separate Git commit and can be reverted independently before reinstalling.

## Authentication and validation

Only KDE handles authentication. No password is read, logged, saved or supplied by testing tools. Native lock/unlock tests require user coordination. Current live results and remaining limitations are recorded in VALIDATION.md; historical 0.1.4 results are not evidence for this release.

## MacLock compatibility

Upstream MacLock uses Quickshell's session-lock protocol and a Hyprlock PAM context. These are not substituted for KDE's lock implementation. In installed KScreenLocker 6.8.3, [ShellIntegration::defaultShell](https://github.com/KDE/kscreenlocker/blob/v6.8.3/settings/shell_integration.cpp) reads Plasma's ShellPackage, and [UnlockApp::setShell](https://github.com/KDE/kscreenlocker/blob/v6.8.3/greeter/greeterapp.cpp) loads `Plasma/Shell`'s lockscreen entry. A global look-and-feel directory alone is not a supported standalone lock-screen override on this version.

The stable native screen locker remains the fallback. A separate visual preview is developed without changing ShellPackage, replacing the Plasma shell, overlaying system shell files, or installing another authentication stack. A preview is not a security boundary or a working lock screen.

## Live 0.1.4.2 result

Apple Menu and Control Center pointer clicks held GetActive=true and logind LockedHint=yes, with an authenticated greeter (no --nolock). Meta and Meta+Space left Spotlight closed while locked. The user confirmed successful password unlock for both. Native Meta+L also launched the greeter and the user confirmed password unlock; it was opened after about five seconds, before the ten-second Spotlight probe, so that probe is not claimed for the Meta+L run. Dock and Spotlight native input regressions passed after unlocking and restarting MacShell. No password or locked-screen image was collected. Suspend/login/reboot were not repeated for this release.
