# Benchmark — 0.2.0

The private observational comparison found similar CPU use in the common scenarios, with overlapping shell PSS ranges. This short run does not establish a statistically significant improvement or prove main-session/gaming performance. In particular, hover still has presentation intervals near 33 ms in both versions.

## Method

Baseline `669932a9349b19aac9124a413f1b8a3e9348a95d` and the frozen 0.2.0 candidate `3a214e858f2080528c252e3766fa566900da41df` used the same Quickshell 0.3.2 rebuilt against Qt 6.12.1, KWin 6.8.3, Intel Mesa, 1280×720 nested output at scale 1, synthetic scene, default Dock cells and input driver. One private shell ran at a time. Build jobs and recorders were stopped. The selected effect was loaded in both runs for presentation instrumentation, but baseline scenarios used native blur or Gaming only.

Each scenario has three 10-second observations, after 3 seconds initial warm-up and 2 seconds per scenario. Order was fixed, baseline first; this is not a randomized or thermal-soak study. Hover uses a 20 Hz sinusoidal pointer sweep. Advanced was measured only in the final run after verifying acknowledged active material regions. Its result measures incremental cost, not a comparison with the previously rolled-back Advanced renderer.

[Reviewed measurements](docs/public-validation/benchmark-020.json) include each metric's sample count, median, range, source/driver fingerprints and limitations. Raw private runs are retained separately. The candidate was refreshed after native DND integration; the previous candidate report and raw samples are preserved and are not pooled. The baseline preceded the main core upgrade; this later refresh ran with the main 0.2.0 core including DND steady in Native Balanced. Shared host conditions therefore differ, and changes cannot be attributed causally to DND. The baseline remains unchanged.

The native notification settings library and QML plugin were observed loaded in the candidate. The private bus had no notification-server owner, so DND controls were unavailable. No private Plasma notification server or PipeWire workload was added, matching the baseline scope; the expected absent-PipeWire warning is not a QML module-load failure.

## CPU and memory

CPU percentages are fractions of **one logical CPU**, calculated from `/proc` user+system ticks and monotonic elapsed time. Values below are medians; PSS is measured after each sample in MiB.

| Scenario | Shell CPU old → new | Nested KWin CPU old → new | Shell PSS old → new |
| --- | ---: | ---: | ---: |
| Idle | 0.1% → 0.1% | 0.3% → 0.2% | 209.65 → 206.90 |
| Moving backdrop, Balanced | 0.1% → 0.1% | 5.8% → 5.9% | 209.65 → 206.43 |
| Dock hover, Balanced | 22.0% → 22.2% | 7.4% → 6.9% | 210.82 → 207.93 |
| Control Center open | 0.1% → 0.1% | 0.2% → 0.2% | 208.97 → 207.31 |
| Moving backdrop, Gaming | 0.2% → 0.2% | 3.3% → 3.3% | 214.40 → 209.42 |
| Moving backdrop, Advanced (new only) | 0.3% | 6.2% | 209.93 |

Hover shell CPU ranges overlap: baseline 21.60–22.30%, candidate 22.10–22.70%. Idle shell PSS ranges also overlap: baseline 199.93–212.51 MiB, candidate 199.40–209.14 MiB. These observations do not justify calling the candidate faster.

Idle bridge CPU rounded to 0.0% in both; its PSS was 17.13 → 18.13 MiB. The separate parent Plasma observation was 0.4% → 0.4% CPU and 143.17 → 154.44 MiB PSS. That process is part of the shared host, not a second private shell or a controlled Plasma comparison. Nested KWin PSS was permission-denied and remains unavailable.

## Presentation and GPU timing

These are **actual KWin RenderLoop presentation intervals**, not frame execution durations, guaranteed FPS or dropped-frame counts. Values summarize per-observation quantiles; they are not quantiles pooled over all observations.

| Scenario | P95 old → new | P99 old → new | Intervals per observation old / new |
| --- | ---: | ---: | ---: |
| Moving Balanced | 16.672 → 16.671 ms | 16.674 → 16.674 ms | 597–603 / 601–602 |
| Dock hover | 16.672 → 16.673 ms | 33.322 → 33.323 ms | 589–598 / 588–594 |
| Moving Gaming | 16.671 → 16.671 ms | 16.674 → 16.673 ms | 601–602 / 601–603 |
| Moving Advanced (new only) | 16.672 ms | 16.675 ms | 598–602 |

Idle and the static Control Center produced zero presentation intervals during the measured windows: their quantiles are unavailable, not zero milliseconds.

Advanced material GPU draw elapsed time had median per-observation mean **0.204 ms**, P95 **0.273 ms**, P99 **0.298 ms**, with 1,206–1,208 completed timed material passes per observation. These asynchronous GPU queries cover material passes (which can issue several clipped GL draws), including clipping-state work and pipeline bubbles inside the query. They exclude backdrop copies and the rest of composition; pending queries are not synchronously drained. CPU submission time is not presented as GPU execution time.

## Limits and failed setups

Nested timing includes the parent compositor, shared host activity and scheduling. GPU memory, full-frame GPU execution, input-to-photon hover latency and dropped-frame counts were not directly measured. Real fullscreen gaming remains NOT TESTED and requires coordination. Synthetic Gaming mode is not a real-game result.

An earlier uncontrolled main-session observation used the wrong shell process name and omitted Quickshell; it is excluded from this comparison. Two preparation failures occurred before measurement: an overlong private socket path, then a nonexistent root assets directory in the snapshot helper. Both were corrected, retained in private evidence and did not supply performance samples. Historical 0.1.4.3 figures with different scenarios/runtime are not mixed into this comparison.

## Main shortcut observations, 2026-12-06

On the main desktop, three read-only generic IPC requests through the validating launcher took 494/505/554 ms; direct requests through the already startup-verified runtime took 30/31/35 ms. These are process/dispatch round trips, not input-to-photon timings or a general speed claim. Native shortcut dispatch now uses that verified runtime directly.

One first-open focus polling trace after the retained-surface change observed open at 65 ms and focus only at 1463 ms. Subsequent native typing with the harness's 650 ms wait passed, and the user separately confirmed physical Super plus complete immediate typing. That warm confirmation does not erase the cold result. Cold-login timing, retained-surface fullscreen/direct-scanout impact and Fishing Planet performance remain untested. The earlier private renderer benchmark above is unchanged and does not measure these final core changes.

## True Liquid Glass (`dual-kawase-v2`) observations, 2026-12-11

Controlled nested KWin 6.8.3 measurements on Mesa Intel(R) UHD Graphics (ICL GT1) (`1280×720`, scale `1.0`, staged `qs` binary, animated high-contrast backdrop plus animated partial-damage foreground dot, 5.0-second windows after 1.5-second warm-up, `blur=8.0`):

| Surface & Mode | Frames (5.0 s) | CPU submit mean | GPU draw mean / P95 / P99 | Presentation P95 / P99 | Frames > 20 ms | Allocated FBO bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `460×80` pill, True Liquid Glass (`materialStyle=1`) | 300 | 124 µs | 0.188 / 0.240 / 0.249 ms | 16.670 / 16.673 ms | 0 | 195,520 B |
| `420×400` Control-Center/Spotlight surface, True Liquid Glass (`materialStyle=1`, `largeSurface=true`) | 299 | 121 µs | 0.650 / 0.668 / 0.681 ms | 16.670 / 16.674 ms | 0 | 892,600 B |

On the live 1920×1080 main KDE Plasma Wayland session after fresh login, `org.macshell.Refraction1.Status` reported `blurPipeline: "dual-kawase-v2"`, `cpuSubmitMeanUs: 85` across 12,249 rendered compositor frames (`allocatedFboBytes: 286,080`). Real fullscreen video/game benchmarks on the main desktop remain open.
