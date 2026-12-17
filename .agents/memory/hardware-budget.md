# Hardware & Performance Budget

Target machine (verify by readback before relying on it): Intel Core
i5-1035G1, Intel UHD G1 + NVIDIA GeForce MX330 2 GB, EndeavourOS,
KDE Plasma Wayland, KWin 6.8.3, Quickshell 0.3.2, Qt 6.12.x.
Protected: NVIDIA/PRIME, kernel, bootloader, gaming setup.

Budgets: 60 FPS; presentation P95 ≤ 16.7 ms; zero frames > 20 ms in the
defined benchmark; auto-suspend expensive rendering on fullscreen/lock/gaming;
instant Native Blur fallback.

Measure with identical scenarios (`BENCHMARK.md`): presentation intervals
(not execution durations), CPU submit vs GPU draw separately, FBO bytes,
dropped frames, idle usage. Historical 0.2.0 evidence: `dual-kawase-v2`
CPU submit mean 85 µs live; material GPU draw P95 0.273 ms (nested).
No improvement claim without comparable before/after data. Headless/CI
numbers are not main-desktop performance evidence.
