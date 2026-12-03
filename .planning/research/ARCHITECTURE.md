# Architecture Patterns

**Domain:** Gamebloke v11 runtime-performance diagnosis for the GBA core and Libretro adapter
**Researched:** 2026-12-03
**Overall confidence:** HIGH for the current source and fixture flow; MEDIUM for the profiling-method guidance

## Recommended Architecture

Measure the exact headless Release workload first, with fixture admission, machine behavior, logical input, frame limits, and output checks held constant. Add one observation boundary at a time: canonical core run, raw media capture, Libretro adapter conversion, and host callbacks. Use a system sampling profiler only after repeatable wall-time measurements confirm the slowdown. Keep the benchmark local and separate from the normal diagnostics workflow unless evidence later justifies recurring CI cost.

The diagnostic is an external harness around the existing canonical machine. It should not add clocks, log formatting, allocation, or per-instruction probes to production execution. The GBA machine remains deterministic: the harness supplies the ROM, exact profile, bounded guest-cycle/input schedule, and caller-owned outputs. Host wall time and callback duration remain harness observations.

### Component Boundaries

| Component | Responsibility | Existing seam | Performance evidence |
|---|---|---|---|
| Fixture admission and build | Validate source, lock, patch, MIT notices, guest toolchain, profile, and artifact digest; create the raw image once | `tests/gates/homebrew_rkanoid.cmake`, the manifest row, and `tests/fixtures/rkanoid-modern-source.lock` | Admission/build time is recorded separately from emulator runtime |
| Headless core driver | Create fresh machine state, install the fixed input timeline, run a fixed cycle budget, and capture status, counters, frame, and optional PCM | `gamebloke-run`, `gbl_cpu_run`, and `gbl_cpu_run_audio` | Monotonic wall time around guest execution; guest cycles, instructions, bus/internal/DMA cycle counters, valid-frame state, and raw-output hashes |
| Canonical machine | Execute ARM/Thumb CPU work and DMA through time-preflighted bus/device operations; advance PPU and audio state deterministically | `gbl_cpu_run_audio` → `gbl_cpu_build_time_operations` → `gbl_machine_prepare_operations` → commit | Sampling profiler stacks, enabled only after the fixed workload reproduces the low rate |
| Libretro adapter | Sample logical buttons, run to the next frame deadline, optionally capture/deliver PCM, convert the complete BGR555 frame to XRGB8888, and call frontend callbacks | `retro_run`, `gbl_retro_copy_completed_frame`, `gbl_retro_audio_deliver` | Compare adapter boundary timings using the same core build, content, input, frame count, and output checks |
| Evidence recorder | Assert admission, guest stop/progress, output validity, raw bytes, and replay; report benchmark and workflow time separately | Existing rkanoid receipt and CTest/JUnit inventory | A run is comparable only when the exact workload and build identity match |

### Data Flow

```text
Pinned public rkanoid source
  → strict manifest admission + source lock + fast-boot patch
  → host-specific pinned ARM guest build
  → generated raw fixture (agb v16 / direct-start / BIOS-none / ROM-only)
  → fresh canonical machine + fixed logical input + fixed cycle limit
  → CPU/DMA units preflight their ordered time operations
  → PPU line events capture rows; audio state advances on guest cycles
  → bounded run result + valid raw BGR555 frame + optional raw S16LE PCM
  → [separate adapter pass] BGR555-to-XRGB8888 conversion + audio queue + callbacks
  → assertions and hashes outside the measured interval where possible
```

The checked-in route currently builds the artifact at `generated/fixtures/rkanoid-fast-smoke.bin`. It is raw and has no standard cartridge header; no such ROM is committed. The build recipe pins source commit `b61cb1e8d6646789c833522a7d3d64adda27581a`, an 84-path source lock, the fast-boot patch, the MIT license/notices, and image SHA-256 `b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48`. Preserve that exact path/identity when the task brief calls it `rkanoid-fast-smoke.gba`; do not silently substitute a similarly named file.

The canonical CPU loop prepares a candidate machine-time preview for each unit before it mutates the machine. Preparation includes bus reads/writes and timed device work; a checked commit preserves refusal atomicity. Visible PPU line capture currently projects a row to calculate its digest, checked commit projects captured rows again, and materialization projects them into the frame buffer. This repeated rendering is a **profiling candidate**, not a confirmed bottleneck. The same applies to repeated time-prefix preparation in the CPU path and audio sample generation. Preserve those checks until measurement identifies their cost and output-preserving changes can be demonstrated.

### Concrete Build and Measurement Order

1. **Bind the baseline.** Record the source revision and dirty-file list, host/architecture, C compiler and version, `CMAKE_BUILD_TYPE=Release`, effective C flags, guest-toolchain identity, profile version, manifest row, patch/source-lock digests, and generated-image digest. The current worktree is dirty, so a revision alone does not identify all source inputs. The reported 3.75–4.70 FPS range is a task-brief input; no retained receipt with host, source identity, flags, or frame count was found.
2. **Build in an isolated ignored directory.** Reuse the `diagnostics-arm` Release configuration and the existing pinned ARM guest toolchain. Build the canonical core, `gamebloke-run`, and `gamebloke_libretro`; generate/admit the rkanoid artifact once. Keep configure/build/source-import time out of emulator throughput. Do not replace or clean the existing `build/diagnostics-arm` tree for this experiment.
3. **Reproduce the existing route before extending it.** Run the same three fresh cases, input event schedules, cycle limit, profile, valid-frame checks, and replay/changed-input comparisons as `homebrew.rkanoid.gameplay`. Confirm image identity and the recorded frame epoch before collecting any FPS figure. Capture wall time around only the guest execution interval in a separate benchmark record; retain the existing route receipt for correctness.
4. **Measure steady guest throughput.** Use a dedicated local headless driver that keeps one fresh machine per trial and runs a fixed number of guest frame intervals or a fixed master-cycle budget with the same deterministic input timeline. Warm up, collect multiple independent trials, and report the median plus the range. Compute guest frames from the bounded cycle/frame observations, never from CTest case count. Keep trace masks off and perform hashes after the timed section when the output buffers permit it.
5. **Isolate the core from delivery.** First measure direct core stepping with video validity checks and no trace records. Then run the same path with raw audio capture enabled and no adapter. Compare machine state, cycle/instruction counts, valid raw frame bytes, and captured PCM across identical runs. This isolates the extra cost of capture while preserving the guest schedule; it does not remove the audio device state updates that are already part of canonical machine time.
6. **Isolate adapter work.** Load the same module and ROM in a headless Libretro driver. Keep the same poll cadence and fixed button state. Compare a no-op frontend callback with a checksum callback to estimate callback consumer cost. Measure audio-disabled and audio-batch-callback runs separately; enabling audio callbacks also enables the adapter's bounded audio capture, staging, queue copies, and PCM delivery. Treat their difference as the whole audio-output path until a narrower boundary is measured.
7. **Profile only after confirmation.** If the unprofiled Release benchmark reproduces the range, use Apple Instruments Time Profiler on macOS or `perf record`/`perf report` on Linux to find hot call stacks. Keep the exact optimized build and workload; add symbols or frame pointers only in a separately identified profile build if needed. Sampling identifies candidate CPU-heavy paths, not exact per-call durations. For an identified hotspot that still needs attribution, add short-lived benchmark-only counters/timers around that boundary and compare their overhead against the unprofiled run.
8. **Recheck the same outputs after any optimization.** Repeat the exact fixed input, cycle budget, guest progress/stop reason, frame epoch, raw frame, and raw audio checks before comparing throughput. A changed digest without an expected semantic reason is a correctness failure, not a performance win.

The existing `diagnostics-arm` workflow is useful for rebuilding/admitting the pinned guest and retaining its correctness route. It configures, builds, runs a broad two-job CTest set, then performs an inventory post-check. The old Phase 31 report measured 18.2752 seconds for the route test, 5.406 seconds for its admission controls, and 114.87 seconds for the complete local workflow. Those values include different scopes and cannot be converted to emulator FPS or added as marginal workflow time.

## Patterns to Follow

### Pattern 1: Fixed-workload measurement envelope

**What:** Pin one ROM image and machine profile, fresh machine state per trial, exact logical input events, exact cycle/frame bounds, and the same observable outputs. Measure host time only around execution, then report guest work and output identity beside it.

**When:** Any Release throughput comparison, including before/after optimization and core-versus-adapter comparison.

**Example:** The existing rkanoid route admits one immutable source-built image, runs `right`, `right-repeat`, and `no-right` in fresh guest processes, expects a valid 76,800-byte raw frame at epoch 21, checks replay equality, and checks that the changed input changes the output. Extend its workload for longer timing only after first reproducing this existing route.

### Pattern 2: One boundary per comparison

**What:** Change only one observation layer at a time: raw capture, adapter conversion, callback consumer, or profiler. Keep guest input and run limits unchanged, and preserve output assertions in every variant.

**When:** Separating CPU/device cost from audio capture, frame conversion, or host callback work.

**Example:** With the same Libretro module and ROM, a no-op video callback and a checksum callback both receive the same converted frame. Their timing difference estimates callback-consumer work; `retro_run` still performs frame conversion in both variants.

### Pattern 3: Report machine work and host throughput separately

**What:** Pair wall-time rate with guest cycles, retired instruction count, run termination, valid-frame state/epoch, and output hashes. Record setup/build, fixture import, CTest, workflow, and hosted-job times in separate fields.

**When:** Comparing local emulation performance, diagnosing regressions, and deciding whether a recurring CI benchmark is justified.

**Why:** The existing route is one CTest case containing source import/build, three runner launches, output validation, and comparisons. A CTest duration includes those costs, while the 114.87-second ARM workflow includes configure, build, all selected tests, and the inventory post-check.

## Anti-Patterns to Avoid

### Anti-Pattern 1: Treating workflow time as emulator FPS

**What:** Divide the CTest or complete `diagnostics-arm` duration by expected frame count and call it core throughput.

**Why bad:** Fixture import/build, process startup, JSON parsing, hashing, test controls, and parallel test scheduling sit outside the core's guest execution interval.

**Instead:** Time the guest loop inside a dedicated headless driver. Keep CTest/JUnit and full-workflow measurements as CI critical-path evidence.

### Anti-Pattern 2: Disabling machine features to create a cheap benchmark

**What:** Turn off PPU composition or audio clocking to approximate CPU-only cost.

**Why bad:** The benchmark no longer reproduces the guest route or holds frame/audio behavior fixed; a performance change can hide missing device work.

**Instead:** Keep canonical device work active and use boundary comparisons, output checks, and sampling profiles. Audio callbacks can be varied while machine time still advances audio state.

### Anti-Pattern 3: Enabling full trace or per-unit timers for the baseline

**What:** Run instruction/bus tracing or add a host-clock read to every CPU operation before recording ordinary Release throughput.

**Why bad:** Trace output and timer calls add work to a hot loop and distort the symptom.

**Instead:** First gather coarse wall time and existing machine counters with tracing disabled. Profile sampled call stacks only after repeatable slowdown, then narrowly instrument a confirmed hotspot.

### Anti-Pattern 4: Reusing the existing frontend test as an uncontrolled benchmark

**What:** Treat `libretro_frontend_test live` as the rkanoid result or overwrite its timing behavior.

**Why bad:** Its current timed mode uses a project-authored marker guest, sets both audio callbacks to null, and asserts that the Right button changes the marker. The task-owned file also has uncommitted user changes.

**Instead:** Add a separate local benchmark driver for the admitted rkanoid artifact; leave `tests/libretro_frontend_test.c` untouched and retain its current behavior.

## Scalability Considerations

For a local emulator, user count does not multiply work inside one machine instance. The relevant scale is the experiment and its recurring verification cost:

| Scope | Measurement | Advance when |
|---|---|---|
| Existing route reproduction | Exact three-case route and guest-only wall interval | Artifact/profile/output checks match; the slow rate repeats on a named host/build |
| Boundary isolation | Direct core, core raw-capture, adapter, and no-op/checksum callbacks | Each comparison changes one path and preserves the machine timeline and outputs |
| Hotspot attribution | Sampling profile, then temporary focused counters if needed | A named core/PPU/audio/adapter region accounts for repeatable CPU time |
| Recurring CI decision | Optional deterministic correctness gate only; no noisy FPS threshold by default | A distinct recurring regression class and useful runtime/maintenance benefit are demonstrated |

Emulator throughput is workload- and host-dependent. CI job duration is a separate operational measure. Neither measure alone establishes GBA hardware accuracy, guest compatibility, or playability.

## Evidence Limits and Unknowns

- The 3.75–4.70 FPS range is supplied in the task scope, but its source run, machine, build flags, exact counted interval, and output checks are not present in retained evidence. Reproduce it before selecting a hot path.
- The current admitted rkanoid route proves patched input-to-video replay and changed-input output under `agb v16`, direct-start, BIOS-none, ROM-only, save-none, peripheral-none. It does not prove a semantic game checkpoint, original startup speed, raw audio correctness, Libretro frontend presentation, or interactive playability.
- The Phase 31 route's wall time includes an existing source build and three separate runner processes. Its recorded CTest and workflow durations are not core-only throughput measurements.
- `docs/verification.md` reports 14.19–14.82 FPS for a different project-authored Playable 0 diagnostic path. That historical result cannot confirm or refute the rkanoid range.
- The current `libretro_frontend_test live` path disables audio callbacks, while `retro_run` captures PCM only when a frontend callback is installed. A no-audio-callback measurement excludes adapter audio capture/staging/delivery but still advances audio machine state.
- The existing rkanoid receipt has raw-frame observations and no audio observation. If the image does not produce a meaningful PCM signal, use the already reviewed local audio diagnostic for audio-path cost and keep that result separate from the rkanoid guest claim.
- The source tree and several planning/build files are currently modified. Bind any baseline to the full current input state, and do not attribute it to the last commit alone.

## Sources

- Current machine state and bounded preview contract: [include/gamebloke/gamebloke.h:345-410](../../include/gamebloke/gamebloke.h#L345), [CPU run/preparation path](../../src/cpu.c#L4126), [machine row capture](../../src/machine.c#L2375), [checked PPU commit](../../src/machine.c#L4091), [audio capture span](../../src/audio.c#L1279).
- Current Libretro frame conversion, run deadline, audio delivery, and callback boundaries: [adapter](../../adapters/libretro/gamebloke_libretro.c#L157), [frame conversion](../../adapters/libretro/gamebloke_libretro.c#L237), [retro_run](../../adapters/libretro/gamebloke_libretro.c#L424).
- Release build and diagnostics workflow: [CMakePresets.json](../../CMakePresets.json#L44), [rkanoid route registration](../../CMakeLists.txt#L708), [admitted route gate](../../tests/gates/homebrew_rkanoid.cmake#L393), [fixture manifest](../../tests/fixtures/manifest.json#L726).
- Existing measurements and their scope: [Phase 31 summary](../milestones/ws-oss-compatibility-ladder-2026-12-03/milestones/v10.0-phases/31-modern-rkanoid-route/31-01-SUMMARY.md#L82), [current verification guide history](../../docs/verification.md#L262).
- Apple Instruments sampling guidance: [Apple Developer, Determining execution frequency](https://developer.apple.com/tutorials/instruments/determining-execution-frequency?changes=_9). Source confidence: MEDIUM, classified through the research confidence seam as `websearch --verified`; the source is official documentation.
- Linux process sampling and call-graph options: [perf-record(1)](https://man7.org/linux/man-pages/man1/perf-record.1.html). Source confidence: MEDIUM, classified through the same seam; official perf documentation is available from the Linux tooling manuals.
