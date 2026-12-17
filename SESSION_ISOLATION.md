# Session ownership — 0.2.0

MacShell uses KDE's native palette, KWin decoration and GtkConfig APIs. The audited desktop uses inherited Darkly (`~/.config/kdedefaults/kdeglobals`), explicit Breeze widget style, McSur-dark Aurorae decoration and the macshell-gtk dark/light pair. Reading only the explicit kdeglobals previously missed Darkly. Effective reads now merge KDE defaults; rollback records raw per-key values so deleting an explicit override restores inheritance.

Explicit native operations and the optional, explicitly enabled KDE login profile can write shared configuration. They require KDE desktop identity and an active KWin bus owner. The existing Appearance child process watches relevant files and portal signals, debounces events and publishes status. External palette or GTK changes are observed without correction. There is no new daemon, timer, whole-home isolation or automatic logout restore. The existing stream invokes the opted-in profile once per session; absent/disabled preferences keep startup read-only.

Each successful or partially successful native operation records changed keys in both the historical recovery journal and a session journal keyed by session ID, Wayland display and bus address (hashed in the filename). Before the next native apply, changed owned values produce a conflict. Keep relinquishes those entries; Apply explicitly accepts the external values as a new session rollback baseline. Historical recovery keeps its original baseline. Restore-session compares current values against MacShell's recorded writes and preserves later edits. The profile can restore known baseline values at KDE login after explicit opt-in. Unknown values cause a visible conflict and suspend the entire profile restore. A session marker prevents bridge restarts from repeatedly applying it. This is bounded recovery, not a blanket cross-desktop settings switcher.

## External writer discovery and isolation boundary

`~/.config/quickshell/inir/scripts/colors/apply-gtk-theme.sh` rewrites the entire HOME-based kdeglobals near line 624, GTK3 CSS near 637, GTK4 CSS near 772 and GTK settings near 942–943. `colors/modules/20-gtk-kde.sh` invokes it. `switchwall.sh` also writes shared GSettings. Niri's environment configuration exports QT_STYLE_OVERRIDE=Darkly, and the inir launcher imports Qt variables into systemd's user environment. These are writer capabilities, not evidence they executed during this audit. Niri and inir services were inactive when audited.

The manually applied guard described below covers the writer entry points themselves, since callers can invoke them directly. It rejects KDE/Plasma and requires a responsive owned Niri IPC socket in the current session runtime. Scope any systemd environment import to the Niri session and restore only imported values on its explicit teardown. Verify with fake KDE/Niri environments before an actual session test. Do not change other desktop scripts automatically from MacShell's installer. Blanket XDG_CONFIG_HOME isolation cannot contain the writer's hardcoded HOME paths and does not isolate shared dconf.

These audited writer guards prevent the known iNiR entry points from running in KDE. MacShell still detects conflicting values from other writers and asks for an explicit choice; it cannot prevent arbitrary applications from writing shared settings. The per-key journal is not a security boundary against malicious writers or concurrent edits during native KDE operations.

## Reference evidence and limits

* WhiteSur KDE local reference: commit `1e4d960945572d05a3d96bec5253dd83971239f2` at `~/Downloads/WhiteSur-kde`; [upstream pinned source](https://github.com/vinceliuice/WhiteSur-kde/tree/1e4d960945572d05a3d96bec5253dd83971239f2). Installed WhiteSur/WhiteSurDark palettes and WhiteSur light decoration are optional assets, not the active Darkly palette.
* WhiteSur GTK reference: remote HEAD resolved to `d5782652d412137e26fb8ff55b55a5572e4c6995`; [pinned source](https://github.com/vinceliuice/WhiteSur-gtk-theme/tree/d5782652d412137e26fb8ff55b55a5572e4c6995). Its documented install options include light/dark and control variants. It is not installed or copied into MacShell. The actual GTK wrapper uses adw-gtk3 v6.5, as recorded in THIRD_PARTY_NOTICES.md. No equivalence with WhiteSur GTK is claimed.
* Official installed KDE schema `/usr/share/config.kcfg/lookandfeelsettings.kcfg` defines AutomaticLookAndFeel as global-theme switching, default false. MacShell does not enable it. Installed kde-gtk-config provides `gtkconfig.so`, colorreload and window-decorations GTK modules; native GtkConfig remains the supported write path. The online 6.8 gtkconfig source URL was unavailable during this audit; no unverified implementation claim relies on it.
* Installed palettes checked: user Darkly, McSurDark, WhiteSur, WhiteSurAlt, WhiteSurDark; system BreezeLight/BreezeDark. Darkly has no verified light sibling here. Existing Breeze widget style remains untouched by normal appearance operations.

Temporary-config regression tests cover inherited Darkly preservation, external iNiR-like whole-file replacement, no fightback, explicit keep, session-limited recovery, non-KDE rejection and browser policy recreation. Live Dark/Light visual acceptance and actual cross-desktop login/logout remain separate checks; these tests do not claim those passed.

## Applied manual iNiR guard

The reviewed five-target plan was applied manually within this task, with compare-before-write hashes, preserved modes and readback verification. The exact plan and private backups are under `~/.local/state/macshell-plasma-020-work/inir-guard-plan`; consult its manifest for application state. The source helper is `integrations/niri-session-guard.sh`. It rejects KDE/Plasma first, then requires an owned NIRI_SOCKET under the current runtime and successful read-only Niri version IPC. The installed writer preambles invoke it before creating locks, logs or settings. Normal Niri GTK/Qt/wallpaper writer bodies remain unchanged.

The browser pipeline has a separate cross-session conflict: `apply-chrome-theme.sh` edits profiles and writes persistent BrowserThemeColor, while `modules/40-chrome.sh` respects the existing `appearance.wallpaperTheming.enableChrome` preference. The applied config change is semantically exactly that existing preference from true to false. Direct browser-writer invocation now fails closed unless valid config and jq explicitly enable it; missing/invalid configuration cannot reach profile or policy writes. This preserves native GTK browser styling across sessions and does not edit any /etc policy or browser profile. It is a manual task integration, never an automatic installer modification of another desktop. Six isolated guard tests, eight staged-script guard/disabled/malformed/missing-input checks and conflict-preserving rollback verification pass. All three installed writer entry points were then invoked under KDE and exited without native config or managed-policy hash changes; actual Niri-session operation remains untested because no Niri session is running.

Manual rollback: run `python ~/.local/state/macshell-plasma-020-work/inir-guard-plan/manage.py restore`. It restores only targets still matching the applied hashes and reports later edits without overwriting them. iNiR updates may replace patched scripts; inspect this manifest and the native policy-conflict diagnostic after such updates.

### Receipt-bound return from Niri (0.2 source extension)

The explicit `appearance.py capture_profile` command records only the KDE palette,
widget style, four decoration fields, GTK theme/layout fields and the existing
scoped GTK/dconf keys. It also privately records Darkly.colors and GTK3/4 user CSS,
including absence. It does not apply a theme or enable the profile. The profile
stays under the user's private MacShell configuration directory, outside this
repository. The main version-2 profile has now been captured and enabled by the authorized
manual deployment: 137 scoped keys, three assets and two recognized writers.
Capture and enable did not change native configuration according to the
point-in-time deployment hash check; they created private profile state and
changed the MacShell opt-in preference. The profile retains inherited Darkly,
Breeze widget style, McSur-dark and the macshell-gtk theme baseline.

For the two audited writers, the optional guard hook is
`macshell_begin_appearance_receipt "$(basename "${BASH_SOURCE[0]}")"`, immediately
after the successful Niri session guard. This hook is **not automatically
installed**. It calls the installed appearance integration before the writer and
again only after exit status zero. The exact writer SHA256 must match the private
captured registry. Receipts contain only changed file hashes for that writer:
apply-gtk-theme owns KDE/GTK settings, Darkly.colors and GTK CSS; switchwall owns
only the two scoped dconf values. The browser policy writer has no receipt scope.

At a primary KDE login, an enabled version-2 profile restores only when every
changed owned value/asset is covered by the matching successful-writer receipt.
Any later edit to a covered file invalidates its whole-file receipt, conservatively
preserving manual changes and showing the existing conflict actions. A nested
compositor cannot capture or resume this profile. There is no periodic reapply,
exit-time restoration, global environment import or new daemon. The existing
once-per-session journal prevents bridge restarts from fighting user choices.

Isolated tests verify Darkly palette/asset restoration, manual-edit refusal,
malformed receipt refusal, nested/non-KDE refusal, changed-writer refusal and the
fixed scope. Real Niri login/logout remains **NOT TESTED**. Source guard receipt
hooks have now been manually deployed after review, with private backups,
compare-before-write checks, preserved modes and readback. The three targets are
apply-gtk-theme.sh, switchwall.sh and the session guard helper. Their deployed
hashes and modes, the installed appearance integration hash, and the captured
profile metadata were independently verified read-only. This is a manual
authorized integration, not an automatic installer change to another desktop.
The installed core revision was `06d4964`; exact hashes are recorded in
`docs/public-validation/session-isolation-020.json`.

Receipt publication additionally requires a hash of the exact generated staging
bytes registered **before** destination replacement. Merely observing a changed
file between writer start and exit is insufficient and produces no ownership.
CSS uses its existing temporary file; KDE/Darkly output and GTK settings use a
same-directory staging file. Switchwall registers the exact two intended dconf
values before its existing gsettings calls. A same-key manual edit between stage
and completion is therefore rejected. Inherited KConfig values retain raw
absence in the baseline, with their effective value stored only as provenance.

Restore revalidates receipts after preflight and before each file/asset operation,
then compares each pending key again before its native write. This is conservative
optimistic concurrency, not an atomic multi-file transaction: the tiny native
read/write gap cannot be eliminated by KConfig APIs. An interrupted restore can
leave a partial owned change; only successfully written expected values enter the
rollback journal. Later conflicting user values are not claimed as owned.

The scoped baseline includes native ColorEffects groups and removes new
receipt-proven palette/WM keys that were absent originally, including nested
KConfig groups. Fonts/icons outside that scope remain as chosen by their owner.
Keep Current permanently relinquishes adopted keys instead of rediscovering them
as new conflicts. A final GtkConfig refresh is permitted only for a captured
homogeneous family and after all known theme side-effect keys still match the
validated snapshot; intentionally mixed toolkit themes are preserved.

The finalized full GTK generator also passed an isolated deployment smoke test:
its KDE and Darkly pipelines, CSS writes and staged GTK settings produced six
matching receipt outputs, with exactly one finish at the parent EXIT trap and
no premature publication from subshells. Five temporary-home management tests
cover source mismatch, rollback preserving later content or mode changes,
symlink refusal and partial-apply recovery. These tests and successful manual
deployment do not establish real Niri writer execution or cross-desktop login
restoration; both remain **NOT TESTED**. No main palette was reapplied by the
profile capture/enable step.
