# MacShell Plasma

MacShell Plasma adapts [MacShell](https://github.com/0-ss/MacShell) for KDE Plasma
Wayland: a Quickshell menu bar, Dock and desktop controls backed by native KDE
services. The original MacShell identity and MIT copyright notice are retained.
This port is not an official KDE, Apple or upstream MacShell release.

**0.2.0 is ready for public source release on KDE Plasma Wayland (Quickshell 0.3.2 + KWin 6.8.3).**
Default installations use conservative native KWin blur (`Balanced`), with optional user-scoped
`Ultra` refraction and clean-room MIT True Liquid Glass (`dual-kawase-v2`).
See the [feature matrix](FEATURE_MATRIX.md), [architecture decision](ARCHITECTURE_DECISION.md),
[validation](VALIDATION.md) and [release checklist](RELEASE_CHECKLIST.md) for verified
main-desktop acceptance scope and documented platform boundaries (100% scale KWin 6.8.3 ABI pin for the optional native effect).

## Getting started

Read [compatibility](COMPATIBILITY.md) and [installation](INSTALLATION.md) before
installing. Use a regular user account; the core installer does not install system
packages or automatically activate a native compositor plugin.

```sh
sh install-plasma.sh --dry-run
sh install-plasma.sh --doctor --json
```

A failing doctor check is a diagnostic, not a reason to bypass session or ABI
guards. Optional effects must follow their own documented build and compatibility
checks. Do not install an unknown plugin into the main compositor to test it.

## Documentation

- [Installation](INSTALLATION.md), [uninstall and recovery](UNINSTALL.md),
  [troubleshooting](TROUBLESHOOTING.md)
- [Appearance](APPEARANCE_INTEGRATION.md), [session isolation](SESSION_ISOLATION.md),
  [glass rendering](GLASS_RENDERING.md), [benchmarks](BENCHMARK.md)
- [Contributing](CONTRIBUTING.md), [security reporting](SECURITY.md),
  [roadmap](ROADMAP.md), [authors](AUTHORS.md)
- [Public export](PUBLIC_EXPORT.md) and [component licenses](THIRD_PARTY_NOTICES.md)

Private historical test captures and recovery records are intentionally excluded
from public source exports. Public test summaries identify their scope and gaps.

## License

Original MacShell code: MIT, Copyright (c) 2026 Rickky; see [LICENSE](LICENSE).
Fonts, adapted palettes and optional effects retain their component licenses.
See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); the root MIT notice is not a
blanket license for all dependencies or artwork rights.
