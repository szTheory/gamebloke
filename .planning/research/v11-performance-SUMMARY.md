# Project Research Summary

**Project:** Gamebloke  
**Domain:** Native runtime-performance diagnosis for a deterministic GBA core and its Libretro delivery path  
**Researched:** 2026-12-03  
**Confidence:** MEDIUM

## Executive Summary

Gamebloke is a portable, deterministic Game Boy Advance emulator with a canonical machine core and small host adapters. This research addresses a bounded performance-diagnosis workstream, not a new emulator feature or a compatibility claim. The recommended approach is to reproduce the slow path with the existing rights-reviewed, source-built Arkanoid fixture, collect repeated unprofiled Release timings on one identified host, then use a native sampling profiler to identify a bottleneck before changing machine or adapter code.

The supplied owner-local probe measured 3.75–4.70 FPS on a patched Arkanoid title-screen workload in a headless Libretro host. It did not launch RetroArch, reach gameplay, or isolate audio synthesis: the slower run also enabled callback and capture work. Its two measured 60-frame windows show no progressive slowdown in that run. Treat these as useful evidence of a severe cost in this exact headless path, not as proof of the RetroArch UI symptom or a gameplay result. Keep CI focused on deterministic correctness for now; do not set an absolute FPS gate from one machine or run.

## Key Findings

### Recommended Stack

Keep the existing C17 core, CMake 3.25.3 floor, Ninja presets, and pinned `rkanoid-fast-smoke` fixture. Use unprofiled Release runs on the same identified macOS arm64 host for throughput comparisons, and Apple Instruments Time Profiler (`xctrace`, locally observed version 16.0) for sampled CPU attribution. Use a separate `RelWithDebInfo` build only for profiling, then verify any change with the normal Release measurement. Linux `perf` is an optional cross-host tool when available; it is not a CI dependency. A small dedicated C harness and the existing monotonic clock should be sufficient; no benchmark or profiler package is recommended. See [STACK.md](v11-performance-STACK.md).

The fixture is already pinned, built from source, and rights-reviewed for public testing. Preserve its exact profile and source, patch, lock, and artifact identities. Do not create another ROM for performance work.

**Core technologies:**

- C17 and the existing Libretro consumer — exercise the real machine and adapter without adding runtime dependencies.
- CMake 3.25.3 + Ninja — keep existing Release and diagnostics workflows; use a distinct symbolized profile build if needed.
- Apple Instruments / `xctrace` — first local CPU sampler on the available macOS host; sampling is for attribution, not throughput numbers.
- Linux `perf` — optional Linux sampling/counter cross-check; host permissions may prevent use.
- Existing source-built MIT Arkanoid fixture — stable, public workload under the existing `agb` v16, direct-start, BIOS-none, ROM-only, no-save profile.

### Expected Features

The next useful result is a reproducible local measurement, not a broad performance dashboard. Bind each sample to the full source/build/host/workload identity; run fresh, fixed guest work repeatedly; pair timing with guest progress, valid output, and replay checks; and record callback/capture modes distinctly. A machine-readable receipt should make those fields and missing samples visible. See [FEATURES.md](v11-performance-FEATURES.md).

**Must have (table stakes):**

- Exact benchmark identity, fixed input and work bounds, and a receipt that separates guest runtime from setup/build/test time.
- Fresh-state repeated Release samples with per-run timing and a median/spread, plus guest work, progress, valid-frame status, and output checks.
- Correctness invariants and deterministic replay preserved across any performance change.

**Should have (competitive):**

- Sampling-based hotspot attribution before selecting code to optimize.
- Controlled callback/capture comparisons that vary one boundary at a time.
- One structured receipt containing build identity, workload, sample distribution, mode, outputs, and profiling summary.

**Defer (v2+):**

- RetroArch presentation, hotkey, host-audio, and input-to-display measurements; those need a separate installed-frontend observation.
- A semantic gameplay workload, multiple-game matrix, commercial content, BIOS/profile changes, save access, and hardware-accuracy claims.
- A long soak or performance CI gate unless later evidence shows it is needed to answer a distinct question.

### Architecture Approach

Keep host clocks, sampling, callback work, and performance receipts outside the deterministic machine. Reuse fixture admission and the existing core/adapter seams, measure a single boundary at a time, and keep output checks outside the timed interval where possible. The research disagrees on whether to extend the current Libretro test host; the architecture review notes that its existing `live` mode tests a different marker guest, disables audio callbacks, and has local uncommitted changes. For this workstream, a dedicated local benchmark driver is the safer, clearer seam. See [ARCHITECTURE.md](v11-performance-ARCHITECTURE.md).

**Major components:**

1. Fixture admission/build — validate the pinned source, patch, toolchain, profile, notices, and generated artifact.
2. Headless benchmark driver — run fresh machine state, fixed logical input and guest work, collect monotonic timing and output/status evidence.
3. Canonical machine and Libretro adapter — keep machine work deterministic; compare core, conversion, callback, and capture paths separately.
4. Evidence recorder — bind results to inputs and keep workload time distinct from workflow time.

**Candidate instrument locations (hypotheses only):** CPU time-operation preparation/commit, repeated PPU row projection/capture, audio sample generation, Libretro frame conversion, and callback/audio delivery. These are code seams suggested by the architecture, not identified hotspots; profile evidence must select any target.

### Critical Pitfalls

1. **Calling the probe a RetroArch gameplay reproduction** — it was a patched title-menu run in a headless host. Keep the claim to that workload unless a distinct gameplay/installed-frontend route is measured.
2. **Attributing the 3.75 vs 4.70 FPS gap to audio synthesis** — the compared modes bundle callback, capture, and output work. Add a controlled sink/capture comparison before assigning cost.
3. **Calling slow throughput progressive slowdown** — measured 60-frame windows were stable; a low average or watchdog is not a trend. Preserve per-frame/window timings for any later soak claim.
4. **Optimizing by hunch or by doing less emulation** — frame time aggregates CPU, bus/device, PPU, audio, adapter, and harness work. Profile first and preserve guest progress, inputs, valid frames, callback/output counts, and replay.
5. **Setting a portable CI threshold from one host/run** — collect a same-host distribution first; if considering a recurring gate, establish runner-specific noise and a meaningful negative control. Missing or skipped measurements must fail visibly.

## Owner-Local Probe: Observation and Limits

The 2026-12-03 probe loaded the local arm64 Release Libretro module directly in a small headless host and used the patched MIT `rkanoid-fast-smoke` fixture (SHA-256 `b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48`). It measured 120 frames at 212.829 ms/frame (4.70 FPS) with audio callbacks disabled and at 267.013 ms/frame (3.75 FPS) with audio/capture enabled; every measured frame exceeded the nominal 16.74 ms budget. The audio/capture windows averaged 265.674 and 268.353 ms/frame; the no-callback windows averaged 212.501 and 213.157 ms/frame. No progressive slowdown was observed across those measured windows.

These are observations from one local host and two differently configured runs. Callback, capture, and any associated sink work are confounded, so the delta does not isolate audio generation or establish RetroArch audio underruns. The captured image remained at the title menu; the run did not establish gameplay, RetroArch UI/hotkey behavior, presented frame rate, or user-visible latency. The probe is a strong reason to diagnose the exact headless route, not a basis for broader claims.

## Implications for Roadmap

Recommended next milestone: **local runtime-performance diagnosis**. Keep it bounded to the existing MIT fixture, the current `agb` v16 BIOS-none/ROM-only/no-save profile, and a named host. Start with reproduction and attribution; do not commit to a speculative machine optimization or a CI FPS threshold before the evidence names a cause.

### Phase 1: Reproduce and Attribute the Headless Cost

**Rationale:** The current result is severe but not a complete matched baseline and does not identify a hot function. Reproduce the exact route before changing code.  
**Delivers:** A source/build/host-bound receipt; at least five independent fresh-state Release trials per measured mode, each with the same warm-up and 120-frame interval; per-run values plus median and spread; guest-progress, frame-validity, output/replay, callback-count, and mode evidence; and a bounded sample profile if the slowdown reproduces. Separate no-callback, discard-callback, and capture modes when the harness can do so without changing guest work.  
**Addresses:** Reproducible identity, throughput/progress, callback-cost isolation, repeatability, and evidence-led attribution.  
**Avoids:** Mistaking the title screen for gameplay, callback/capture cost for the audio mixer, or whole-workflow duration for emulator throughput.  
**Research flag:** Planning should inspect the exact local harness and profiler command path and bind to the current dirty source state. The general patterns are well documented; no new profiler/dependency research is needed.

### Phase 2: One Profile-Backed Change, Only If Justified

**Rationale:** Only a named, repeatable hot path can justify an optimization.  
**Delivers:** At most one bounded change, compared with the same unprofiled Release workload and the same guest/output checks. If profiling finds no clear target, record that finding and stop without speculative code changes.  
**Uses:** Existing C17 core/adapter, a separate symbolized profile build for attribution, and the unchanged Release path for before/after throughput.  
**Avoids:** Changing deterministic machine behavior, removing device work, or mistaking profiler overhead for a speedup.  
**Research flag:** Research only the subsystem actually named by Phase 1; do not pre-plan CPU, PPU, bus, audio, or adapter changes as if any were already implicated.

### Phase Ordering Rationale

- Reproduction and benchmark identity must precede profiling or optimization; otherwise the measured workload and source state are ambiguous.
- A sampled profile is cheaper and less distorting than adding per-operation timers to the ordinary Release path. Focused counters are a follow-up only when the sample profile leaves a concrete attribution question.
- Keep any future RetroArch or gameplay work as a separate route. It answers different questions and needs its own evidence boundary.
- Do not add a CI performance gate in this milestone. First establish repeated same-runner distributions and a negative control; preserve existing deterministic correctness CI.

### Threshold Policy

Use guest cycles/time against the nominal GBA cadence (about 59.7 Hz, 16.74 ms/frame) to describe real-time factor for this exact workload. That cadence is a reference, not an absolute CI FPS threshold. A “real-time capable” claim would need a representative named workload and sustained evidence; the research's proposed 1.0x/10-minute soak is a future candidate, not an owner-approved milestone requirement. Consider a regression gate only after same-runner repeated baselines quantify normal spread, a threshold is outside that noise, missing/skipped samples fail, a deliberate slowdown control fails, and the recurring check earns its CI cost. Do not derive a gate from 3.75–4.70 FPS.

### Explicit Exclusions

- RetroArch window/UI scheduling, F1/F3 hotkeys, host audio quality/underruns, controller response, and input-to-photon latency.
- Arkanoid gameplay or original unpatched startup claims; the current evidence is a patched title-screen state without a gameplay witness.
- Commercial ROMs, BIOS inputs or implementation, save access, new ROM fixtures, broad compatibility, and hardware qualification.
- Third-party benchmark/profiler dependencies, global optimization/LTO changes before attribution, and an absolute hosted-CI FPS threshold.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | MEDIUM | Existing project build and fixture paths are directly inspected; macOS profiler availability was probed locally. Hosted performance variance is unmeasured. |
| Features | MEDIUM | Evidence boundaries are well grounded in project records and Libretro/RetroArch docs; soak and threshold values remain recommendations. |
| Architecture | HIGH for current seams; MEDIUM for profiling method | Existing core, adapter, fixture, and receipt boundaries are inspected. Candidate hot paths remain hypotheses. |
| Pitfalls | MEDIUM | Probe setup and observed windows are documented; causal interpretation and future-run noise still need controlled samples. |

**Overall confidence:** MEDIUM

### Gaps to Address

- **Matched repeated baseline:** The supplied probe identifies host class, Release mode, fixture, and frame counts, but does not bind all source/build flags and repeated trials in one retained receipt. Capture the full dirty input state, toolchain, flags, mode, warm-up, and distribution.
- **Callback/capture attribution:** The two measured modes change multiple output-path details. Add matched boundaries before assigning the cost to audio generation, callback delivery, or capture.
- **Hotspot identity:** No usable sample profile was collected. Do not modify candidate CPU/PPU/audio/adapter locations until the profile supports one.
- **Frontend symptom:** No RetroArch UI or gameplay route was observed. If the milestone later claims either, scope a separate installed-frontend measurement with its own configuration and endpoint evidence.
- **Threshold evidence:** Hosted runner and same-runner variance are unknown. Retain correctness CI; revisit performance gating only with an evidence-backed distribution and negative control.

## Sources

### Primary technical sources

- [Apple: Addressing CPU bottlenecks](https://developer.apple.com/documentation/xcode/addressing-cpu-bottlenecks) and [Xcode command-line tool reference](https://developer.apple.com/documentation/xcode/xcode-command-line-tool-reference) — Instruments/`xctrace` use and trace export.
- [Libretro Core Development Overview](https://docs.libretro.com/development/cores/developing-cores/) — `retro_run()` callback boundary and core AV metadata.
- [RetroArch Optimal VSync](https://docs.libretro.com/guides/optimal-vsync/) and [Latency Guide](https://docs.libretro.com/guides/latency/) — distinction between core timing and frontend presentation/audio.
- [GBATEK LCD timing reference](https://mgba-emu.github.io/gbatek/) — nominal GBA cycles/frame and cadence; community hardware reference.
- [Google Benchmark User Guide](https://github.com/google/benchmark/blob/main/docs/user_guide.md) and [LLVM Benchmarking Tips](https://llvm.org/docs/Benchmarking.html) — repetition, warmup, variance, and measurement bias.
- [Linux `perf record`](https://man7.org/linux/man-pages/man1/perf-record.1.html) and [GitHub-hosted runners](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners) — optional sampling constraints and hosted-runner variability.

### Project evidence

- [STACK.md](v11-performance-STACK.md), [FEATURES.md](v11-performance-FEATURES.md), [ARCHITECTURE.md](v11-performance-ARCHITECTURE.md), and [PITFALLS.md](v11-performance-PITFALLS.md) — v11 findings and their detailed source lists.
- [Phase 31 Arkanoid route receipt](../milestones/ws-oss-compatibility-ladder-2026-12-03/milestones/v10.0-phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json) and [fixture notice](../../tests/fixtures/rkanoid-homebrew-NOTICE.md) — admitted fixture, profile, and existing evidence ceiling.
- 2026-12-03 owner-local probe summary (`/private/tmp/gamebloke-rkanoid-isolated-20261203/probe-summary.md`) — exact headless setup, timing windows, callback/capture limits, and title-menu observation; retained outside the repository.
- [Project scope and evidence policy](../PROJECT.md), [CMake presets](../../CMakePresets.json), [fixture gate](../../tests/gates/homebrew_rkanoid.cmake), and [Libretro adapter](../../adapters/libretro/gamebloke_libretro.c) — current build, fixture, and component seams.

---
*Research completed: 2026-12-03*  
*Ready for roadmap: yes*
