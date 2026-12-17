# Component licenses and provenance

The original MacShell code is MIT licensed, Copyright (c) 2026 Rickky:
<https://github.com/0-ss/MacShell>. Preserve `LICENSE` in source and installed
copies. The root license does not override the following component licenses.

| Component | License and source | Included notice |
|---|---|---|
| Open Runde fonts, including SDDM copies | SIL OFL 1.1; <https://github.com/lauridskern/open-runde> | `MacShell/assets/fonts/OFL.txt`, `themes/sddm-macshell/fonts/OFL.txt` |
| GTK4 explicit palettes | LGPL-2.1-only; adw-gtk3 v6.5, <https://github.com/lassekongo83/adw-gtk3/tree/v6.5> | Each `newthemes/macshell-gtk*/COPYING.adw-gtk3` and `THIRD_PARTY_NOTICES` |
| Optional native effects | See each component's own SPDX and notices under `effects/` (`effects/macshell-refraction/LICENSE` is MIT) | Component-local licenses take precedence; not covered by a blanket MIT assertion |
| Synthesized UI sounds & original 0.2.0 SVGs | MIT (project-generated/authored; see `MacShell/assets/ASSET_PROVENANCE.md`) | Root `LICENSE`, `MacShell/assets/ASSET_PROVENANCE.md` |

## External dependencies and trademarks

GTK base widgets and WhiteSur/McSur desktop themes are external dependencies;
the project does not grant a license to the user's installed themes. Do not
bundle copies of those themes without their upstream notices and provenance.
WhiteSur-kde declares GPL-3.0: <https://github.com/vinceliuice/WhiteSur-kde>.

Apple Inc. trademarks (including the Apple logo SVG) and unverified third-party
rasters (`apple-logo-*.svg`, `idle-music-note.png`, `music-app.svg`,
`music-note.svg`, `credits/0-ss.jpg`, `credits/vsoultann.png`, and
`macshell-logo.png`) were removed from the public source tree and replaced with
original MIT vector assets where needed; see `MacShell/assets/ASSET_PROVENANCE.md`.
Users who want a custom menu-bar icon may point `Menu Bar logo -> Custom` at a
local image file on their own machine.

The optional `arch` menu-bar glyph in `MacShell/MacBar.qml` / `MacShell/WGlyph.qml`
depicts the Arch Linux® mark for community Linux desktop identification; no
official endorsement by Arch Linux is implied. Code licenses do not imply
endorsement or trademark rights. Public screenshots require their own privacy
review.

## Native binaries and shaders

The historical KWin 6.8.3 plugin binary is excluded from source exports. Its
source and binary hashes were audited locally, but that is neither portability
certification nor a complete binary-license audit. KWin and Qt remain separately
licensed dependencies. Publish a native binary only with its corresponding
source/build inputs, dependency notices and tested compatibility constraints.

Shader bundles with matching GLSL files are included for runtime compatibility.
`liquidglass-fixed.frag.qsb` has no matching named source and is excluded from
public exports; no runtime reference was found during the audit. The nine paired
sources were baked with Qt qsb 6.12.1 (`--qt6`); eight retained bundles match
every extracted target payload and reflection byte-for-byte. The Dock bundle was
rebuilt from its unchanged upstream source to replace inconsistent compiled
targets. Its three OpenGL payloads preserve the original token sequence after
comment/whitespace removal and IEEE754 binary32 literal normalization. See
`docs/public-validation/shader-provenance-020.json` for source, compiler and
artifact hashes. This establishes bounded source correspondence, not historical
compiler provenance, byte-identical QSB serialization or rendered equivalence.
