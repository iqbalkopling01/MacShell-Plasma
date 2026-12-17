# Public source export

The working repository may contain private machine evidence and historical
recovery instructions. Do not publish it with a recursive copy or push its
existing history. Keep the original checkout and backups intact.

Inspect an export plan without writing a destination:

```sh
python3 packaging/public_export.py --output /path/to/new-export --dry-run
```

The allowlist includes runtime source, tests, component licenses and selected
portable documentation. It excludes Git history, raw validation/evidence,
compiled native plugins, build trees and machine recovery documents. Only the
selected `effects/macshell-refraction` source is included; research comparisons
and unselected renderer implementations remain private unless separately
reviewed into a public summary. Only
reviewed summaries under `docs/public-validation/` may supply public evidence.
The tool reports filenames, never matched secret values, and refuses a real
export containing credential-pattern candidates, specific home-directory paths,
missing required notices or shader bundles without matching sources. Removed
proprietary/unverified assets (`apple-logo-*.svg`, `idle-music-note.png`,
`music-app.svg`, `music-note.svg`, `0-ss.jpg`, `vsoultann.png`,
`macshell-logo.png`) are also blocked by `DENIED_FILES`.

Status boundary: all seven mandatory 0.2.0 main-desktop acceptance gates (Dock
hover/grouped live previews, single-`Super` Spotlight with Baloo-independent
folder search, Dark ↔ Light ↔ Dark + Chrome/Helium GTK traffic lights, fresh
KWin `dual-kawase-v2` True Liquid Glass + `Ctrl+Alt+Shift+G` fallback,
fullscreen video/real game auto-suspend, authenticated password lock/unlock &
physical suspend/resume, and Plasma ↔ Niri ↔ Hyprland multi-DE session
isolation) have passed on the main desktop (`READY FOR PUBLIC RELEASE`). Keep
hardware/scale boundaries in `COMPATIBILITY.md` and `GLASS_RENDERING.md` intact.

After reviewing the plan, run the same command without `--dry-run`. The output
must not already exist and must be outside the checkout. `EXPORT-MANIFEST.json`
records every copied file's SHA256. Nothing is uploaded. The scanner is a bounded
heuristic, not proof that an export contains no private information; manually
review artwork, text, dependencies and any selected evidence before publication.

The source export excludes historical KWin binaries. The exporter requires
matching shader source filenames; the separate recorded qsb 6.12.1 audit verifies
all extracted payloads for eight retained bundles and records the Dock bundle
rebuilt from unchanged source. See `THIRD_PARTY_NOTICES.md` and
`docs/public-validation/shader-provenance-020.json`. The exporter itself does not
recompile shaders. Historical compiler identity, byte-identical serialization
and artwork clearance are not certified. No passing desktop or public-release
claim follows from creating an export.

## Installer recovery scope

The per-user installer stages and compares content before replacing managed
files. Identical content is a no-op. Updates retain original restore points and
also snapshot the immediately previous installed trees. Uninstall preserves a
complete pre-removal snapshot under the private install-state backups directory,
including user edits inside managed trees, before restoring originals. Detected
concurrent writes abort the transaction; applications must be stopped first.
Snapshots are retained, not automatically deleted.

Dry runs create no destination or snapshot. Settings are retained. The installer
restores its own package destinations and shortcut lease; independently enabled
appearance, CSD, browser-launch and renderer integrations have separate explicit
rollback procedures. Uninstall does not silently change global appearance or
claim to restore every desktop setting.

The selected effect also includes explicitly reviewed `BUILD.json` and
`VALIDATION.json`: synthetic private-compositor measurements, artifact/source
hashes and stated limitations. Other effect JSON files remain excluded. These
reports do not imply main-session or stable-release acceptance.
