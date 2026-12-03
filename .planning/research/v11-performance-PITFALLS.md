# Domain Pitfalls

**Domain:** GBA core performance diagnosis, profiling, and regression checks
**Researched:** 2026-12-03
**Overall confidence:** MEDIUM

The local timings are direct observations, but they do not yet identify a hot function or establish that the headless Arkanoid and RetroArch reports share a cause. The benchmark methodology recommendations are supported by official Google Benchmark, LLVM, GitHub Actions, Libretro, and Linux kernel documentation.

## Critical Pitfalls

### Pitfall 1: Treating the Arkanoid probe as the same workload as the RetroArch symptom

**What goes wrong:** The 3.75–4.70 FPS result is reported as a reproduction of the user's RetroArch gameplay slowdown, or as proof that Arkanoid gameplay is slow.

**Why it happens:** The probe loaded the local arm64 Release Libretro module into a small headless host, bypassing RetroArch. It used the test-patched fast-start Arkanoid image, which removes startup waits and fades. The capture remained at the title menu; the v10 route has no semantic menu-to-gameplay witness. The admitted v10 route itself ran `gamebloke-run` and its roughly 18-second route duration includes source import, build, and guest controls; that is not a per-frame Libretro measurement. Earlier Playable 0 measurements in `docs/verification.md` use a different guest and harness, so their roughly 14–15 FPS figures are not a matched before/after baseline either.

**Consequences:** Work may optimize a menu or test-host artifact while leaving the user's title, game scene, host presentation, or input issue untouched. It can also lead to unsupported claims about normal startup, gameplay, or compatibility.

**Prevention:** Keep three workloads distinct: a deterministic core reproduction, the exact guest state/input that demonstrates the suspected cost, and the installed core through RetroArch. Bind each result to the same commit, build type and flags, toolchain, fixture digest, profile, input schedule, and host whenever making a comparison. Use a semantic witness for any title-menu-to-gameplay claim. The fast-start probe is useful evidence that this particular headless path is very slow, but it cannot identify the user's exact cause.

**Detection:** Compare the receipt and capture against the claimed route. The probe note records no RetroArch, a patched test image, and a title-menu image; Phase 31 records the evidence ceiling as patched input-to-video replay and the gameplay witness as absent.
**Evidence confidence:** HIGH for the probe setup and observed state; LOW for attributing it to the user's distinct RetroArch workload.

### Pitfall 2: Attributing callback and capture time to machine emulation

**What goes wrong:** The difference between audio-disabled and audio-enabled runs is labeled as the cost of Gamebloke audio synthesis, or as proof of host audio underruns.

**Why it happens:** Libretro permits `retro_run()` to invoke video, audio, and input callbacks during a frame. The measured wall time therefore includes synchronous callback and host-side sink work. In the local probe, the audio-disabled configuration averaged 212.829 ms/frame (4.70 FPS); the audio-enabled video/audio capture configuration averaged 267.013 ms/frame (3.75 FPS). That is a difference between two configurations, not an isolated measurement of the core audio mixer. The headless host did not include RetroArch's audio backend.

**Consequences:** Optimizing the software mixer, or claiming an audio-backend fault, may target the wrong component. Capture or callback bookkeeping can also distort a performance comparison.

**Prevention:** Measure wall time and process CPU time separately. Keep the guest, input, build, and output checks fixed while recording callback counts and separately timing core execution, callback delivery, and capture/sink work. Compare audio-disabled and audio-enabled runs as distinct modes; label whether callbacks are null, no-op, checksum-only, or copying/capturing. Treat frontend playback and underrun evidence as a separate RetroArch test.

**Detection:** If an optimization changes callback count, bytes, audio mode, video mode, or capture behavior, it changed the workload. Recheck semantic guest behavior and raw output before interpreting the timing delta.
**Evidence confidence:** HIGH that callback work can occur inside `retro_run()`; MEDIUM that callback/capture differences explain the observed delta, because the probe did not isolate those costs.

### Pitfall 3: Calling stable slowness a runaway slowdown

**What goes wrong:** A long watchdog timeout or a low frame rate is described as the emulator progressively slowing down, leaking work, or degrading over time.

**Why it happens:** Total wall time and a failed frame target are mistaken for a time trend. In the 120-frame probe, the first and second 60-frame means were 265.674 and 268.353 ms/frame with audio/capture, and 212.501 and 213.157 ms/frame without audio. Those windows were stable. An earlier audio-enabled 180-of-600-frame watchdog run was noisier and averaged 323.386 ms/frame; it does not establish a worsening slope.

**Consequences:** The investigation may chase memory growth, thermal behavior, or accumulating state without evidence, and the report may overstate the failure mode.

**Prevention:** Preserve per-frame samples and report early/late windows, median, tail latency, and an explicit trend estimate for a sufficiently long fixed workload. State whether the result is a consistently slow frame, a transient spike, or a measured degradation over time. A watchdog is only a bound on the test duration.

**Detection:** A runaway claim requires an increasing per-frame or windowed cost under a constant workload; total elapsed time and a timeout alone do not satisfy it.
**Evidence confidence:** HIGH for the recorded stable windows; the earlier run establishes between-run variation, not a within-run slowdown.

### Pitfall 4: Optimizing before profiling, or making the machine faster by doing less emulation

**What goes wrong:** A whole-frame FPS result is treated as a CPU hotspot diagnosis, or a change is accepted because it runs faster despite changing guest behavior.

**Why it happens:** Frame time aggregates CPU execution, bus/device work, PPU rendering, audio, Libretro callbacks, and harness behavior. The local probe could not sample the running process, so it identifies no specific hot function. Performance edits can also accidentally skip timing, device work, audio/video output, or required input transitions.

**Consequences:** The code becomes faster but less correct, nondeterministic, or less compatible. A benchmark can appear improved simply because it emits less work.

**Prevention:** Profile the same fixed workload before choosing a target; if host sampling is unavailable, add narrow counters or component timings rather than guessing. For each optimization, hold the guest, profile, input, emulated frame/cycle bound, and build constant. Require the existing semantic guest checks and deterministic replay, plus exact machine-state/raw-video/raw-audio comparisons where applicable. Hash equality establishes repeatability; pair it with a semantic oracle rather than treating a digest as correctness by itself.

**Detection:** Reject a timing win when machine progress, input application, valid-frame status, callback/output counts, or semantic results differ from the baseline.
**Evidence confidence:** HIGH for the project's separation and evidence contract; LOW for any proposed hotspot until a profile or targeted measurement names it.

### Pitfall 5: Choosing a performance threshold from one host or one run

**What goes wrong:** A fixed CI FPS floor, a small percentage regression limit, or a p95 ceiling is selected from the 120-frame Arkanoid result and treated as portable.

**Why it happens:** One run has no estimate of run-to-run variance. Different content, guest state, callbacks, optimization flags, CPUs, and runner images change the observed distribution. Google Benchmark defaults to one repetition and documents repeated measurements, warmup, and variance statistics; LLVM warns that reducing noise alone does not eliminate measurement bias.

**Consequences:** CI either rejects healthy changes due to host noise or misses regressions because the bound is too loose. A threshold may also reward changing the measured work.

**Prevention:** First collect repeated, same-host baselines for each explicitly named workload and callback mode, with compiler, flags, host/runner image, warmup, sample count, mean/median, standard deviation or coefficient of variation, and per-frame tails retained. Do not pool Darwin arm64 results with Linux x64 results or apply one architecture's threshold to another. The nominal AGB cadence of about 59.7275 Hz (about 16.74 ms/frame) is a product real-time target, not a CI baseline proven by this headless test. Set regression percentages and tail limits only after measuring normal variation on the intended runner class; keep audio-on, audio-off, capture, and no-capture thresholds separate.

**Detection:** Add a real negative control for the gate: a deliberately degraded benchmark or controlled injected delay must fail, while missing, skipped, malformed, or unselected measurements must also fail visibly. Test the comparator itself with boundary values. Do not use the single 3.75–4.70 FPS observation to set a percentage threshold.

**Evidence confidence:** MEDIUM for the measurement guidance; LOW for any numeric regression limit until repeated baselines are collected.

### Pitfall 6: Mistaking a core throughput check for a RetroArch hotkey check

**What goes wrong:** A headless frame-rate result is used to explain F1/F3 behavior, menu access, keyboard delivery, or other frontend symptoms.

**Why it happens:** The headless probe bypasses RetroArch. The host hotkey path, app configuration, keyboard mapping, menu presentation, core input polling, and machine execution are separate boundaries. The existing guide documents F1 as the RetroArch menu shortcut, while the probe never launched RetroArch or observed F1/F3 handling.

**Consequences:** A core optimization is mistaken for a fix to frontend interaction, or a frontend key issue is used as evidence of core CPU cost.

**Prevention:** Keep a core performance reproduction separate from an installed RetroArch interaction check. For hotkey reports, verify frontend focus/configuration and the actual keyboard-to-frontend path; for core performance, measure `retro_run()` on a named deterministic workload. Do not infer hotkey behavior from callback throughput.

**Detection:** Any claim about F1/F3 requires a frontend observation; the headless core receipt cannot satisfy it.
**Evidence confidence:** HIGH for the headless route's boundary; no conclusion about the current F3 mapping or behavior was researched here.

## Moderate Pitfalls

### Pitfall 1: Adding a noisy benchmark to the existing CI critical path without pricing it

**What goes wrong:** A per-commit performance loop is added as a new matrix or a large repeated test without measuring incremental workflow cost.

**Prevention:** Start with a local repeatable command and record the benchmark cost separately from setup/build/test/post time. The v10 local diagnostics-ARM workflow measured 114.87 seconds total, with 112.36 seconds in tests/post-processing and about 18.3 seconds for the selected Arkanoid route; those figures came from a cached Darwin arm64 tree and two CTest jobs, not a hosted timing baseline. The project also targets Linux x64 lanes, so a single cross-host FPS floor would mix different CPUs, compilers, and runner environments. Add a CI case only when it catches a distinct recurring regression class at useful cost, preferably in the existing lane. GitHub-hosted jobs generally use fresh VMs and runner images are updated weekly, so record runner-image and toolchain context and avoid tight cross-image timing comparisons.

**Detection:** Inspect measured critical path after each CI run. If benchmark repeats dominate runtime without a stable gating signal, keep the detailed performance reproduction local and CI only on correctness or coarse catastrophic regressions.

### Pitfall 2: Letting an unchecked or skipped benchmark report green

**What goes wrong:** A benchmark command exits successfully without running the intended fixture or measurement, or the CI job silently skips the performance assertion.

**Prevention:** Reuse the repository's exact-selection, missing/skipped, and negative-control practices. Emit the workload identity and completed sample count; require all expected samples and a valid output record before comparing a threshold. A passing build or a generated FPS line is not proof that the intended sample ran.

**Detection:** Run a deliberately failing performance-gate control and verify that it fails before a pass summary. Report missing measurements as an error, not zero cost or an ignored test.

### Pitfall 3: Comparing the patched title menu against unpatched startup or active gameplay

**What goes wrong:** The fast-start fixture's frame cost is treated as original startup cost or gameplay performance.

**Prevention:** Keep the patch and its exact digest visible in the benchmark name and result. The patch bypasses intro waits/fades but leaves the title menu and game loop logic; original startup timing and gameplay transition remain unestablished. If the intended product target is gameplay, add a source-grounded semantic witness and time a named in-game state before using its result as a gameplay baseline.

## Minor Pitfalls

### Pitfall 1: Reporting only average FPS

**What goes wrong:** One average conceals spikes, per-frame tail cost, sample count, or actual guest progress.

**Prevention:** Retain per-frame wall time and CPU time where available, include mean/median and p95 or p99 with the run duration, and report guest frame/cycle progress and callback counts separately. Choose tail sample size only after the workload and repetition count are fixed.

## Phase-Specific Warnings

| Phase Topic | Likely Pitfall | Mitigation |
|-------------|---------------|------------|
| Performance reproduction | Arkanoid menu/callback timing is treated as the user's RetroArch gameplay case | Name the headless and frontend workloads separately; use the same exact core and guest state for comparisons; add semantic gameplay evidence only if claiming gameplay |
| Core optimization | Whole-frame timing is used to guess CPU, PPU, bus, or audio hotspot | Profile the fixed workload or add narrow component timings; preserve semantic outputs and deterministic replay |
| Performance CI gate | Arbitrary thresholds generate false failures or a skipped benchmark passes | Establish same-runner repeated baselines; use explicit sample/selection checks and a deliberate regression negative control |
| RetroArch hotkeys | F1/F3 symptoms are attributed to emulator throughput | Validate hotkeys through the frontend path; keep them outside the headless core performance claim |

## Minimum Evidence Before Accepting a Performance Claim

1. Bind the run to the exact Gamebloke commit, compiler/toolchain, build type and flags, content digest, machine profile, input schedule, host/runner image, and callback/capture mode.
2. Use a named, repeatable guest state and confirm semantic progress and output. A title-menu frame supports a menu-frame claim only; it does not establish gameplay.
3. Repeat the same workload enough to measure ordinary variation. Report per-frame wall time and CPU time where available, plus mean/median, tails, guest progress, and callback counts. Do not infer a trend from an endpoint or watchdog.
4. Identify the hot component through profiling or narrow component timings before optimizing. Re-run the same workload after the change and keep its correctness/replay evidence unchanged.
5. Add a CI threshold only after same-runner baselines show a stable distribution and a deliberate regression control proves that the gate catches a slowdown. Record incremental critical-path cost before expanding the CI matrix.

## Sources

### Project evidence

- `.planning/PROJECT.md` — current product scope and v10 evidence ceiling.
- `.planning/milestones/ws-oss-compatibility-ladder-2026-12-03/milestones/v10.0-phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json` — fixture/build binding, absent semantic witness, bounded input-to-frame replay, and measured local workflow cost.
- `tests/fixtures/rkanoid-homebrew-NOTICE.md` and `tests/fixtures/rkanoid-fast-boot.patch` — source, patch behavior, and fixture evidence limits.
- `docs/verification.md` — historical Playable 0 throughput results and documented RetroArch interaction boundary.
- Task-local observation, 2026-12-03 — `/private/tmp/gamebloke-rkanoid-isolated-20261203/probe-summary.md`; 120-frame timings and title-menu observation summarized above. These values are one host's observation, not a matched historical baseline.

### Primary technical sources

- [Google Benchmark User Guide](https://github.com/google/benchmark/blob/main/docs/user_guide.md) — warmup, repetitions, run context, and variance statistics. **Confidence: MEDIUM** (official source returned through web search and cross-checked).
- [Google Benchmark Comparison Tools](https://github.com/google/benchmark/blob/main/docs/tools.md) — result comparison, noise, and interpretation limits. **Confidence: MEDIUM**.
- [LLVM Benchmarking Tips](https://llvm.org/docs/Benchmarking.html) — repeated runs, environmental noise controls, and measurement bias. **Confidence: MEDIUM**.
- [Libretro Core Development Overview](https://docs.libretro.com/development/cores/developing-cores/) — `retro_run()` is a per-frame call that may invoke video, audio, and input callbacks. **Confidence: MEDIUM**.
- [GitHub-hosted runners](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners) — hosted VM and runner-image update behavior relevant to CI timing context. **Confidence: MEDIUM**.
- [Linux kernel workload tracing](https://docs.kernel.org/6.12/admin-guide/workload-tracing.html) — Linux `perf` hardware-counter and measurement overview. **Confidence: MEDIUM**.
- [perf-record(1)](https://www.man7.org/linux/man-pages/man1/perf-record.1.html) — samples a command or process for later inspection with `perf report`; use only where the host and permissions support it. **Confidence: MEDIUM**.
