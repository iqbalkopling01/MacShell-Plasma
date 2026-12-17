# Optional native Dolphin presentation

This is a three-key native configuration preset, not a replacement file manager or an exact Finder clone. It is independently written under the repository's MIT license. Nothing applies it during installation or login.

The installed Dolphin 26.08.3 schema `/usr/share/config.kcfg/dolphin_generalsettings.kcfg` defines these Boolean entries in `dolphinrc`, group `General`:

| Entry | Opt-in value | Native behavior |
| --- | --- | --- |
| `AlwaysShowTabBar` | `true` | Keep the native tab bar visible with one tab. |
| `ShowZoomSlider` | `true` | Enable the native zoom slider where the existing status-bar layout supports it. |
| `EditableUrl` | `false` | Start with the native breadcrumb location navigator; Ctrl+L still allows typing a location. |

The preset preserves the existing native Places/sidebar, toolbar and panel layout, history, tabs, starting locations, view modes, Qt palette, widget style, and window controls. Opaque native file content remains Dolphin's responsibility; the preset adds no transparency or rendering overlay. Existing WhiteSur colors and native controls continue through system Appearance.

Inspect first:

```
python integrations/dolphin_profile.py plan
```

Explicit opt-in and rollback:

```
python integrations/dolphin_profile.py apply
python integrations/dolphin_profile.py restore
```

`plan` is read-only in any session. Mutations require KDE session identity and a live native KWin D-Bus owner, so invoking the CLI from a Niri session refuses changes. `apply` validates the installed schema, locks its own journal, and writes each changed key with native `kwriteconfig6 --notify` through the existing configuration helper. That helper does not run global Appearance, theme changes, or its broad journal for this call. Recovery is saved before each write at `macshell-plasma/dolphin-profile-rollback.json` under the configured XDG configuration directory. Already-matching values are not claimed as owned. The per-key check preserves detected external edits; it is not an atomic transaction against other applications writing concurrently. Restore changes only values still equal to the preset's last write; unrelated keys and external edits are preserved. An external edit produces a conflict report rather than being overwritten, including a user reverting to their previous preference. Running applications may require a new window to consume some settings; the helper never closes or relaunches user windows.

Tests use temporary configuration directories and a private D-Bus session. They cover read-only planning, per-key rollback, unrelated data, existing preferences, external reverts, and incompatible schemas. Real application navigation/tab/palette validation is recorded separately; schema validation alone is not a visual acceptance claim.

The final private native Dolphin gate passed Ctrl+T tab creation, Ctrl+L navigation into an owned synthetic child folder, Alt+Left return, and live WhiteSur Light/Dark palette changes on the same window. Screenshots retain opaque native file content, Places, breadcrumbs, tabs, and toolbar. Apply and restore both succeeded; all three owned keys were removed on restore because they were initially absent. Evidence and source hashes are in `validation/appmenu-020/lifecycle-dolphin-result.json`. The installed default Small status bar did not show a zoom slider despite accepting `ShowZoomSlider=true`; this preset intentionally does not change the user’s status-bar layout. Main-session Dolphin preferences were not modified.
