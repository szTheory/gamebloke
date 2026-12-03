# Feature Landscape

**Domain:** Performance diagnosis for a deterministic Game Boy Advance emulator and its Libretro/RetroArch delivery path
**Project:** Gamebloke v11 performance diagnosis
**Researched:** 2026-12-03
**Overall confidence:** MEDIUM

## Scope and Evidence Boundary

This is a feature landscape for a bounded performance milestone, not a claim that Gamebloke currently runs games at full speed. The research combines project records, primary Libretro/RetroArch documentation, and the GBATEK community hardware reference. Treat recommendations and proposed thresholds below as research recommendations, not accepted owner decisions.

The current probe figures supplied for this research are **4.70 guest frames/second with no audio callback** and **3.75 frames/second with capture enabled**, measured in a bounded local Release run using the pinned MIT `rkanoid-fast-smoke.gba` fixture. Against the GBA nominal 59.737 Hz display cadence, those figures are about 0.079x and 0.063x real time respectively. They show a severe measured headless throughput bottleneck for this exact run. The lower capture-enabled rate is an observation, not proof that the audio callback or audio generation caused the difference; capture, file I/O, output work, and other run differences have not been isolated.

The v10 route produced valid, repeatable raw frames under timed input, but its title-menu-to-gameplay witness is absent and original startup timing and audio correctness were not established. No RetroArch GUI/hotkey performance evidence is available. Therefore the probe does not establish representative gameplay throughput, end-to-end input-to-visible latency, host-audio quality, or a general GBA compatibility result. See the [Phase 31 route receipt](../milestones/ws-oss-compatibility-ladder-2026-12-03/milestones/v10.0-phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json), [v10 assessment](v10-open-gba-compatibility/SUMMARY.md), and [v9 closeout audit](../milestones/ws-drill-dozer-startup-route-2026-12-03/v9.0-MILESTONE-AUDIT.md).

## Table Stakes

Features an objectively useful emulator-performance milestone should deliver.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Reproducible benchmark identity and receipt | A speed number is only comparable when the exact build, machine, guest workload, settings, and input are known. | Medium | Bind commit, Release configuration, compiler, host OS/CPU, profile/version, fixture source/build/digest and patch, fresh-state policy, input timeline, warmup, timed interval, and output/stop status. Keep CI wall time separate from emulator runtime. |
| Sustainable emulated throughput versus nominal cadence | A handheld emulator must keep guest time moving near the hardware rate; a frontend-reported 60 FPS can hide repeats, buffering, or a slow core. | High | Use monotonic wall time and guest cycles/frames. Report cycles per wall second and real-time factor (`guest cycles / 16,777,216 / wall seconds`), valid frames per second, and nominal frame cadence. The GBATEK reference gives 280,896 cycles per frame, 16.743 ms, approximately 59.737 Hz. Label the claim with the exact profile and workload. |
| Known guest progress and valid-output count | Throughput over a hang, startup loop, or changing guest state can be fast and repeatable without representing useful play. | Medium | Record a semantic start/progress/stop witness alongside cycle bounds, valid-frame count, and guest stop reason. Until a witness exists, label results as throughput for the exact patched smoke route; do not call it gameplay performance. |
| Warmup, repeated runs, and steady-state distribution | One short run can be dominated by startup, cache state, or host scheduling noise. | Medium | Use fresh state for each run, a documented warmup, and multiple timed repetitions on the same reference host. Report each run plus median and spread, not a single best FPS. Keep host identity and build fixed when comparing a change. |
| Slowdown-over-time measurement | Average FPS can conceal drift, resource growth, or a late audio/video stall. | Medium | Add a bounded soak with per-window cycle rate, valid-frame rate, frame-time distribution, memory use, and audio underrun/blocking observations where available. Recommended first acceptance window: 10 minutes with 60-second windows. Publish the minimum and trend against the first steady window; a proposed stability gate is no more than 5% throughput loss from first to last steady window. |
| Input-to-visible latency with an explicit endpoint | A responsive emulator needs a timed input to affect output promptly, and developers need to know whether delay is in the core or frontend. | Medium–High | Measure timestamped logical input to the first semantically changed valid raw frame in cycles and wall time; then measure the first changed frame presented by RetroArch if claiming a host-visible response. A raw-frame callback alone is only `input-to-frame`. Physical input-to-photon latency needs a display-level measurement and remains unproven. |
| Separate core audio, capture, and host-audio observations | Raw PCM generation and delivery, capture cost, and audible RetroArch output cross different boundaries and need separate evidence. | High | Record callback type/rate, callback count, samples accepted, sample count/hash where meaningful, callback time, capture mode and duration. Run matched no-callback, callback-to-discard, raw-capture, and installed RetroArch host-audio variants only when each isolates a distinct cost. In RetroArch, record host underruns/blocking and actual frontend frame rate separately. |
| Correctness invariants across performance changes | Faster execution that changes emulated behavior is a regression, not an optimization. | High | Replay from fresh state with identical profile, input, cycle budget, and workload. Preserve semantic result, guest time, input application, valid-frame and callback counts, and raw output expectations. Keep independent oracles for correctness; hashes alone show repeatability, not accuracy. |

The nominal cadence is a guest-time reference, not a host display target. The GBA display timing reference reports 228 lines and 280,896 cycles per frame at a 16,777,216 Hz system clock ([GBATEK LCD timings](https://mgba-emu.github.io/gbatek/)). Use guest cycles divided by the clock for emulated seconds, then compare those seconds with a monotonic host interval. Libretro separately requires accurate core FPS and sample-rate metadata and defines `retro_run()` as one frame step with one video callback per run ([Libretro core development](https://docs.libretro.com/development/cores/developing-cores/)). Neither API metadata nor callback count measures achieved host throughput by itself.

**Recommended targets:** for a “runs in real time” claim, sustain at least 1.0x guest time on one named, rights-reviewed, representative workload in Release mode, with valid video and correctness invariants intact, in every 60-second window of a bounded 10-minute soak. For slowdown stability, keep the first-to-last steady-window throughput loss within 5% and publish memory trend. These are proposed research thresholds, not project decisions. If the milestone only diagnoses or improves the current smoke route without reaching the real-time bar, report the measured factor and explicitly limit the outcome to that route. Do not select a performance target by comparing against the current 4.70 FPS figure alone.

## Differentiators

Features that make the performance result more useful than a speed score.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| One machine-readable performance receipt | Makes before/after results reviewable and repeatable without confusing setup time, core work, and host presentation. | Medium | Emit the full benchmark identity, per-run series, real-time factor, valid outputs, latency boundary, audio mode, profiler summary, and correctness disposition in one structured artifact. Mark missing/skipped observations explicitly. |
| Evidence-led bottleneck attribution | Directs optimization at measured costs and prevents work on a subsystem that is not limiting the selected workload. | Medium–High | Use a low-overhead sampling profile or subsystem timing to identify CPU/decode, memory/bus, PPU, APU, conversion, callback, or capture cost. Re-run the same fixed workload after one material change. Do not treat instrumentation-heavy timings as production throughput. |
| Layered latency report through the installed core | Separates guest response, core callback delivery, and frontend presentation so developers know where latency is added. | High | Measure logical-input-to-raw-frame headlessly, then the same timed event through RetroArch to a timestamped changed frame in the presented window. Report each interval separately. Do not claim physical input-to-photon latency without a measurement that reaches the display itself. |
| Repeatable audio-cost matrix | Answers whether slowdown is in emulation, callback delivery, capture, or the host audio path. | Medium–High | Keep the exact workload/build/input fixed and change one output path at a time. Libretro's batch callback is a raw core-to-frontend transport option; RetroArch's audio underrun/blocking and buffering concern frontend synchronization. A host audio pass does not prove raw sample correctness, and a raw PCM hash does not prove audible quality. |
| Stable performance regression guard | Catches a recurring throughput regression while avoiding false failures from noisy shared CI machines. | Medium | Add a recurring automated threshold only after a reference runner and observed variance are known and the check protects a distinct failure class. Otherwise retain the bounded local Release benchmark as a diagnostic command and keep correctness CI independent. |

## Anti-Features

| Anti-Feature | Why Avoid | What to Do Instead |
|--------------|-----------|-------------------|
| Treating reported FPS or callback count as achieved real-time speed | A core can report nominal AV timing while taking longer than the guest frame budget; a frontend can also repeat or pace frames. | Compare guest cycles or frames with monotonic wall time, then report frontend presentation separately. RetroArch documents core AV_INFO FPS separately from actual Video FPS and exposes audio underrun/blocking diagnostics ([optimal VSync guide](https://docs.libretro.com/guides/optimal-vsync/)). |
| Calling raw-frame response “input-to-visible” | A `retro_video_refresh` callback passes a frame to the frontend; it does not prove the operating system, compositor, display, or pixels emitted light. | Name the measured boundary precisely: input-to-machine effect, input-to-valid raw frame, callback-to-frontend, or input-to-display. Keep physical display latency out of scope until directly measured. |
| Attributing the 4.70-to-3.75 FPS difference to audio | The current comparison changes from no audio callback to capture-enabled, so callback work, sample generation, capture, and I/O are not isolated. | Compare matched no-callback, null/discard callback, raw capture, and RetroArch host-audio runs; change one path at a time and retain the same guest output/correctness checks. |
| Optimizing based on hunches or a single subsystem counter | Guess-driven optimization can add complexity without improving the measured critical path. | Profile the exact benchmark first; identify the dominant cost, change one bounded area, then replay the same workload and correctness controls. |
| Treating a successful frame or changed-image hash as gameplay or accuracy proof | The existing rkanoid receipt lacks a menu-to-gameplay witness and says its audio correctness is unestablished; output hashes establish identity/replay only. | Require a semantic guest witness for gameplay claims and an independent oracle for correctness claims. Keep the smoke route's lower evidence ceiling visible. |
| Mixing CI/CD time with emulator performance | Configure/build/test and serial setup cost is not emulator throughput and makes optimization claims misleading. | Time core execution separately from setup, build, test, and artifact stages. |
| Promoting a noisy shared-host benchmark into a hard CI gate immediately | CPU frequency scaling, host contention, and instrumentation can produce unstable thresholds. | Establish a pinned reference environment and variance first. Keep correctness checks deterministic and use local profiling until recurring regression value is demonstrated. |
| Widening into commercial titles, BIOS, save access, or new fixtures just to make the benchmark look representative | Those choices introduce independent authority, profile, save, and fixture gates and do not identify the measured bottleneck. | Start with the exact rights-reviewed MIT smoke fixture or a project-owned deterministic workload. Promote another workload only for a named performance question and evidence need. |

## Feature Dependencies

```text
Exact build/profile/fixture/input binding
  → repeatable fresh-state workload and semantic progress witness
    → guest-cycle + wall-clock throughput and valid-frame measurements
      → time-series slowdown measurement
      → profiler-guided bottleneck attribution
        → one targeted performance change
          → same-route replay with correctness invariants

Timestamped logical input
  → first changed valid raw frame (headless input-to-frame)
    → installed Libretro callback delivery
      → RetroArch frontend pacing and host-audio observations
        → direct display measurement (only if claiming input-to-photon)

Raw audio sample generator
  → Libretro sample/batch callback
    → raw capture sink
      → RetroArch host audio driver and synchronization
```

## MVP Recommendation

Prioritize:

1. **Make one bounded Release benchmark reproducible.** Bind the exact pinned fixture, profile, host, compiler/build, timed inputs, fresh state, guest cycles, valid frames, audio mode, and wall-clock interval. Treat the currently reported 4.70/3.75 FPS pair as a baseline lead until a structured receipt binds it to those fields.
2. **Establish useful throughput and progress measures before optimization.** Report real-time factor against the 59.737 Hz/16,777,216 Hz guest-time reference and add a semantic witness or explicitly retain the smoke-only claim. The existing no-menu-to-gameplay evidence means it cannot yet stand for a confirmed gameplay workload.
3. **Run a bounded soak and isolate output costs.** Report per-minute speed and drift. Separate no callback, callback/capture, and RetroArch host audio; do not attribute the current difference without controlled reruns.
4. **Profile and fix only the measured bottleneck.** Preserve same-input, same-guest-time, valid-video/audio-output and replay/correctness checks through the change. Make ≥1.0x sustained real time the recommended threshold for a named “real-time capable” claim, not an implied result of finishing diagnosis.

Defer actual input-to-photon qualification, physical controller latency, broad multi-game benchmarking, commercial-title routes, BIOS/profile expansion, save support, and hardware-accuracy claims. Add the installed RetroArch presentation run when an end-to-end host latency or audio-synchronization claim is in scope; the current probe has no GUI/hotkey evidence. RetroArch's documented frame-delay, GPU synchronization, swapchain, refresh-rate, and audio-buffer settings can change host latency and pacing, so record the effective configuration if that route is later used ([RetroArch latency guide](https://docs.libretro.com/guides/latency/), [optimal VSync guide](https://docs.libretro.com/guides/optimal-vsync/)).

## Sources

- [Libretro Core Development Overview](https://docs.libretro.com/development/cores/developing-cores/) — callback lifecycle, one-frame `retro_run()` semantics, core AV timing, raw audio callback options. **Confidence: MEDIUM** (official documentation cross-checked; it does not define actual host playback/presentation).
- [RetroArch Optimal VSync Performance](https://docs.libretro.com/guides/optimal-vsync/) — core requested FPS vs actual frontend output, frame pacing, audio underrun/blocking, and host settings. **Confidence: MEDIUM** (official documentation; exact host behavior remains configuration-specific).
- [RetroArch Latency Guide](https://docs.libretro.com/guides/latency/) — frontend latency controls and output stages. **Confidence: MEDIUM** (official feature documentation; exact latency is host/configuration-specific).
- [GBATEK LCD Dimensions and Timings](https://mgba-emu.github.io/gbatek/) — 280,896 cycles/frame and approximately 59.737 Hz. **Confidence: MEDIUM**; this is a community hardware reference, not a Nintendo primary document.
- [Phase 31 rkanoid route receipt](../milestones/ws-oss-compatibility-ladder-2026-12-03/milestones/v10.0-phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json) — exact MIT fixture, profile, input/video replay result, absent semantic witness, and unestablished audio correctness. **Confidence: HIGH** for what the recorded route proves.
- [v10 open GBA compatibility assessment](v10-open-gba-compatibility/SUMMARY.md) — evidence ceilings and fixture-admission context. **Confidence: HIGH** for project-record observations.
- [v9.0 milestone audit](../milestones/ws-drill-dozer-startup-route-2026-12-03/v9.0-MILESTONE-AUDIT.md) — the Drill Dozer route stopped before launch and is not a performance diagnosis. **Confidence: HIGH** for project-record disposition.
- 2026-12-03 research input: local Release probe reported 4.70 FPS without an audio callback and 3.75 FPS with capture enabled on `rkanoid-fast-smoke.gba`; no structured receipt or RetroArch GUI/hotkey evidence was supplied. **Confidence: MEDIUM** for the numbers, LOW for any causal or gameplay interpretation.
