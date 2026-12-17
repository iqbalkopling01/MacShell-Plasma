# Roadmap

`0.2.0` is locked as the **stable KDE Plasma Wayland baseline** (Quickshell 0.3.2 + KWin 6.8.3, all seven mandatory main-desktop acceptance gates verified on 2026-12-11). Ongoing post-`0.2.0` engineering targets:

1. Maintain native-service and renderer ABI discipline with upstream
   license/provenance records and explicit `Ctrl+Alt+Shift+G` Native Blur fallbacks.
2. Expand macOS 26 Tahoe visual, motion, Control Center, Spotlight, and Continuity
   parity on top of the locked `0.2.0` foundation without compromising multi-DE
   isolation (`KDE` vs Niri/Hyprland).
3. Qualify fractional-scale / multi-output rendering and extended toolkit/dialog
   polish before promoting optional `Ultra` effects beyond 100%-scale outputs.
4. Keep performance budgets locked at 60 FPS on integrated Intel UHD / MX-class GPUs
   with automatic active-fullscreen suspension.
5. Maintain shader/native-binary reproducibility, reviewed source exports,
   transactional installer recovery tests, and reversible user-config mutations.

The authoritative `0.2.0` acceptance records are `RELEASE_CHECKLIST.md`,
`FEATURE_MATRIX.md`, and `VALIDATION.md`.
