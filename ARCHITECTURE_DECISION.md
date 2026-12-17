# Architecture decision — 0.2.0

Decision date: 2026-12-05. Baseline port: `669932a9349b19aac9124a413f1b8a3e9348a95d`. MacShell design/source baseline: [`a4144b3db29f9c075545524efc268e6f66e77ba5`](https://github.com/0-ss/MacShell/tree/a4144b3db29f9c075545524efc268e6f66e77ba5).

Keep MacShell as the presentation layer over KDE Plasma Wayland. Keep the existing KWin bridge and proven Dock identity/actions. Integrate public native services only where the current implementation lacks an actual capability. Do not replace the desktop with NextKDE, install a second shell, or import its platform daemon and compositor window-control overlays.

## Alternatives evaluated

| Approach | Findings | Decision |
| --- | --- | --- |
| A: baseline MacShell Plasma | Preserves established UI, window identity, native authentication, CSD themes and recovery. Missing native application menus and live previews; several controls report optimistic/incomplete state. The Advanced renderer has a reported hover regression. | Preserve working behavior; correct the bounded failures. A rollback to all baseline code would also remove useful fixes. |
| B: MacShell with selected KDE APIs | Public TaskManager window UUID streams work outside Plasma applets. Milou supplies native runner results. DBusMenu can use the existing bridge and active-window identity. Native appearance operations already exist. | Selected. Small adapters at existing boundaries retain upstream UI without a second general task model, search daemon or appearance enforcer. |
| C: NextKDE | Strong Plasma-first architecture and explicit Wayland glass shapes; source also includes a separate platform service, theme/preset system and compositor overlays. Adopting it wholesale changes project identity and adds maintenance. | Reference and isolated renderer comparison only. No shell replacement. |

The baseline MacShell directory comparison found 77 unchanged, 18 modified, 22 added and 11 removed files. The exact inventory is [upstream-diff-020.json](docs/public-validation/upstream-diff-020.json). Counts describe the baseline source, not runtime acceptance or a limit on justified compatibility changes. Original geometry, typography, animation and widget composition remain the design reference.

## Component boundaries

| Component | Implementation and ownership | Failure behavior |
| --- | --- | --- |
| Dock/window actions | Retain KWin scripting → existing bridge → PlasmaBackend, stable window UUIDs, desktop-entry identity, activity/desktop/output filters and pin order. | Reject stale/ambiguous targets; use the existing desktop launcher for stopped applications. |
| Live window preview | Optional public `org.kde.taskmanager.ScreencastingRequest` → KPipeWire source for the hovered window UUID. Loaded only for a visible eligible preview. | Destroy stream on hide, lock, disconnect, minimization or identity change; show an honest unavailable state. No continuous desktop capture. |
| Application menu | Public TaskManager exporter endpoint metadata; bounded asynchronous DBusMenu calls in the existing bridge. Real AboutToShow, layout and action events with stale-window/owner checks. | No fabricated File/Edit/View menu. Release the native menu-provider marker when the actual shell consumer disconnects or disables application menus. |
| Spotlight | Public Milou ResultsModel for KRunner applications, settings, calculator and indexed file/folder results; preserve MacShell presentation and original Launchpad/emoji entry points. | Native KRunner fallback when the optional QML module is absent. No unbounded recursive HOME search. Do not execute stale query results. |
| Clipboard and notifications | Existing Klipper, Plasma notification services and their native UI. | Report unavailable services. MacShell does not become a clipboard or notification daemon. |
| Control Center/media | Existing NetworkManager, BlueZ, PipeWire, PowerDevil/backlight, UPower, MPRIS and Spectacle paths. | Reflect actual capabilities/results; failed brightness/radio changes do not remain visually successful. Spectacle owns recording stop/save; MacShell does not invent a recording timer. |
| Appearance | Existing native KDE color-scheme/GtkConfig operations, per-key rollback and event watcher. Preserve inherited Darkly and the working macshell-gtk pair. | External changes are observed, not fought. Explicit conflict choice precedes replacement; optional bounded login restoration runs once per KDE session. |
| Authentication/session | Native KScreenLocker, KSMServer and logind. | Fail closed when lock cannot be established; suspend follows verified lock. No fake lock overlay or PAM replacement. |
| Dolphin | Optional native configuration preset, shared Qt palette/icons/native window controls. | Preserve file operations, Places, toolbar and readable content. No custom file manager or forced transparent file area. |

## Renderer comparison and decision boundary

| Candidate and pin | Actual assessment | Product status |
| --- | --- | --- |
| Existing MacShell effect | Small MIT implementation with explicit registered material regions, status acknowledgement, existing fallback and exact ABI guards. Scoped scissor state restoration and render-target coordinate mapping fix two independently reproduced clipping defects. Natural hover recordings did not reproduce the reported glitch even without that repair. | Selected component: exact clipping contracts and actual private refraction/hover gates passed; main desktop acceptance remains open. Native blur stays the default until those gates and explicit approval. |
| [NextKDE glass](https://github.com/NextKde/NextKde/tree/0908c8406c2c58daabac4a282b51a8f8fe0a5a2e/kwin/glass) | Built locally; a minimal separate native shape client exercised actual MacShell in nested KWin. Explicit multiple shapes and compositor damage integration are useful. Candidate fixes address inherited GL state, unchecked capture and vector pointer invalidation. Client proxy availability alone is not renderer acknowledgement. | Research comparison; no wholesale adoption or production fallback claim. |
| [4v3ngR Glass](https://github.com/4v3ngR/kwin-effects-glass/tree/a589608d036b3742b3cbae1632428419ededadb3) | Contemporary KWin 6.8 API paths; built against local headers. Window-oriented blur-region/rule integration rather than the explicit MacShell shape contract. | Source/build comparison; no runtime or performance acceptance claimed. |
| [Better Blur DX](https://github.com/xarblu/kwin-effects-better-blur-dx/tree/811bce88af12b15be01d1b388dc5174451450362) | Source review confirms a real refraction pass and current KWin API adaptation. | Reference; not installed or runtime-qualified. |
| [artyom glass / plasma-liquid-glass](https://github.com/artyommargaryan/kwin-effects-better-blur-dx/tree/49d351b0aafe18e3714384b7aa5356016dad9d0f) | Both requested repositories resolved to this effect source. Dock/bar material heuristics exist; no full Dock, task manager or Control Center implementation was found. | Renderer reference only. Do not claim nonexistent shell components were reused. |

Only one Advanced renderer may own MacShell regions. Native blur must yield for acknowledged Advanced regions and recover on failure. A loaded plugin or increasing frame counter is not evidence of correct refraction. Natural animation recordings, synthetic clipping diagnostics and main-session acceptance are separate evidence classes. See [GLASS_RENDERING.md](GLASS_RENDERING.md).

## Other Linux references

- [Latte Plasma 6 fork](https://github.com/Ardegan/latte-dock/tree/242344aa2825c27573da0166bec565a0a8f73445): verified native window-stream lifecycle and readiness contracts. Use public KDE APIs; do not vendor its private taskmanager backend merely for thumbnails.
- [XMacTahoe](https://github.com/chapdel/xmactahoe/tree/7ffdaab099220c603c39fbb4503739beee17768c): native panel/theme composition reference. Its broad installer/global-theme migration is outside this port's bounded integration.
- [WhiteSur KDE](https://github.com/vinceliuice/WhiteSur-kde/tree/1e4d960945572d05a3d96bec5253dd83971239f2) and [WhiteSur GTK](https://github.com/vinceliuice/WhiteSur-gtk-theme/tree/d5782652d412137e26fb8ff55b55a5572e4c6995): inspect actual installed assets and pairs. The working MacShell GTK wrapper uses adw-gtk3 v6.5; it is not described as an unmodified WhiteSur GTK theme.
- KDE headers, installed schemas and KWin source are matched to the tested 6.8.3 runtime. Public QML imports are optional capability gates. No compatibility with all Plasma/Qt versions is inferred.

## External design references

Windhawk (`929b711c063b7b976b3e1727bde30dd34823e68c`), Rainmeter (`3cb5eb57c7d865973bd02975440c1f4e7e5cba05`) and ExplorerBlurMica (`5fd0b0b83b3564f7d51c9be966ec190f5e70f0f9`) were source/design references only. Transfer modular ownership, native controls, readable sidebar/content hierarchy and MPRIS capability handling. No Windows hooks, DLLs, injection, Wine foundation or copied skins are used.

The two requested YouTube watch pages could not be viewed; only official oEmbed metadata was available. Night Owl and wallpaper downloads were inaccessible. The MyDockFinder shortlink returned 403; its separately found publisher page is not proof of that redirect. Big Sur 26 and SquarePlayer descriptions were accessible, with CC BY-NC-SA 3.0 notices; their assets are not bundled. No visual or animation conclusions are invented for unseen material.

## Licensing, installation and recovery

Preserve MacShell MIT notices. Public KDE API use does not mean copying KDE implementation. Research renderer trees retain GPL/per-file notices separately; do not describe an optional combined GPL component as MIT. Font and palette notices are recorded in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

The user installer backs up managed destinations, preserves later edits on uninstall, checks concurrent writes and supports a non-mutating plan. It does not modify other desktops or install/activate a system effect. Public export excludes private backups, device logs, browser profiles, native build artifacts and unreviewed captures. The source bundle preserves the previous development history privately; public export is a separately reviewed source tree.

Experimental main-compositor activation needs explicit approval after a concrete candidate, checksum, ABI check and recovery path exist. Qt may retain an unloaded plugin library: replacing the file and calling reload does not establish that new code is running. A changed same-path plugin requires a coordinated fresh compositor before acceptance. Driver, kernel, PRIME, boot and gaming configuration remain outside this change.
