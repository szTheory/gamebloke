# Phase 36: Sampled Bottleneck and Targeted Change - Research

**Researched:** 2026-12-04  
**Domain:** Native C GBA emulator profiling and bounded optimization  
**Confidence:** MEDIUM

## User Constraints

- The initial research proceeded without a context file. The autonomous discussion subsequently recorded the established phase scope in `36-CONTEXT.md`.
- The final Phase 35 receipt is retained at `private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json`. This research does not embed its digest: Phase 36 preflight must validate the receipt, bind its actual SHA-256 and selected invocation, and require completed Phase 35 verification before any build or capture. [OBSERVED: orchestrator update, 2026-12-04; receipt at `private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json:1`]
- Keep the workload to the pinned `rkanoid-fast-smoke.bin` on `agb v16`, direct-start, BIOS-none, ROM-only, no-save, and no-peripheral settings. Use only the measured mode selected by the Phase 35 receipt.
- Do not add a profiler dependency or CI speed threshold. Do not use commercial ROMs, BIOS files, saves, frontend presentation, gameplay compatibility, or hardware-accuracy claims.
- Preserve the existing user-owned dirty files. Change production code only after profile evidence names a repeatable path and a safe bounded change.
- If no stable dominant path or safe target is established, retain attribution and blocker and make no speculative optimization.

## Project Constraints (from AGENTS.md)

- Keep deterministic machine behavior separate from host clocks, file access, controller discovery, windowing, media presentation, persistent writes, and multiplayer transport; keep one canonical machine with small adapters. [VERIFIED: `AGENTS.md:23-28`]
- Prefer a small, flat dependency tree; a new dependency needs concrete value beyond its lifetime, platform, license, and supply-chain cost. [VERIFIED: `AGENTS.md:29-32`]
- Do not put commercial ROMs, BIOS bytes, private saves, credentials, or unlicensed test content in source control or public CI. Preserve each fixture’s provenance, recipe, digest, license, notices, BIOS requirements, and permitted use; a matching hash proves identity only. [VERIFIED: `AGENTS.md:33-37`]
- Limit accuracy/compatibility claims to the exact machine, BIOS mode, cartridge/save device, peripherals, and test evidence. A boot, title screen, score, digest, or emulator agreement alone does not prove broad compatibility or hardware accuracy. [VERIFIED: `AGENTS.md:38-41`]
- Automate objective behavior and target zero owner UAT. Test distinct boundaries only when each proves something new; keep genuinely human-only judgments blocking. [VERIFIED: `AGENTS.md:106-107,128-134`]
- Keep deterministic input, fresh state, guest progress, emulated time, logical input, raw media, and host presentation as separate observations. Pair output hashes with semantic behavior. [VERIFIED: `AGENTS.md:128-135`]
- Separate emulator throughput from CI/CD duration and add recurring CI work only for a distinct failure class at useful cost. [VERIFIED: `AGENTS.md:136-142`]
- Treat fixture/cartridge inputs as untrusted or rights-bearing; validate bounds before allocation/state mutation, document refusal postconditions, and never infer rights from a public download or digest. [VERIFIED: `AGENTS.md:159-166`]

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| PERF-03 | “A sampling profile tied to an identified symbolized build attributes the dominant runtime cost to named code paths before optimization targets are selected. Profiled runs are used for attribution; unprofiled Release runs determine throughput.” [VERIFIED: `.planning/REQUIREMENTS.md:28-31`] | Use the completed Phase 35 receipt as workload/mode authority; bind each native sample report to it and the distinct optimized symbolized profile binary; require repeated sampling or focused corroboration of the same named path; preserve replay and affected-boundary checks before retaining one candidate change. |

</phase_requirements>

## Summary

The final retained Phase 35 receipt includes `"schema": "gamebloke.phase35-release/1"`, `"selected_mode": "core"`, `"scenario": "neutral"`, `"warmup_frames": 24`, `"measured_frames": 120`, and `"logical_mask": 0`. It also records the `agb` v16 direct-start, BIOS-none, ROM-only profile and passing gate/replay fields. Phase 36 must compute the final receipt digest at preflight and use the receipt's actual mode, argv, source, build, and result fields. This research deliberately embeds no digest. [VERIFIED: `private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json:1`; final status from orchestrator update, 2026-12-04]

The final receipt's Phase 36 handoff selects `core/neutral`, points to the headless benchmark and admitted fixture, and includes `--window-markers`. The driver accepts that flag and emits PID plus `CLOCK_MONOTONIC` begin/end markers around the measured section. The marker is not itself the measured interval: the begin record is written before the driver's measured `start_ns`, and the end record carries `end_ns`, so the capture report must still prove its interval is inside the measured window. [VERIFIED: final receipt `:1`; `tests/benchmarks/phase35_rkanoid.c:756-790`]

**Implementation inference:** The existing driver markers appear sufficient for process/window correlation, so a capture-only source copy should not be needed to add marker support. This does not remove the requirement to compare the sampler's actual invocation interval with the driver's measured timestamps. [INFERENCE: current receipt handoff and `tests/benchmarks/phase35_rkanoid.c:756-790`]

On this Darwin arm64 host, `/usr/bin/sample` is present. Its local `sample(1)` manual documents periodic suspension and call-stack capture, `-fullPaths` for binaries with debug information, and `-file` for explicit output. Use it for attribution only. `xctrace` is available as a CLI, but `xcrun xctrace list instruments` returns `No instruments found`; it is not needed for the planned native sampling path. [VERIFIED: local `sample(1)` manual and `/usr/bin/sample -h`; `uname -a`; `xcrun xctrace version`; `xcrun xctrace list instruments`]

Use the final receipt's measured duration and the observed Phase 36 profile window to choose capture duration rather than hard-coding a value from this report. Release timing establishes a workload window, not a sampled hot path. [VERIFIED: final receipt `:1`]

**Primary recommendation:** Use the exact receipt-selected `core/neutral` invocation and admitted image; create a separate optimized build with debug information while preserving the receipt's source, compiler, and effective optimizer/codegen settings; then take two independent, fresh-process `/usr/bin/sample` captures whose intervals are proven inside the measured window. Report named stacks and relative sampled weight, not function call counts or per-call time. Select at most one bounded change only if the same path is corroborated; use unprofiled Release runs for throughput. On symbol, identity, window, or path-stability failure, retain the evidence and blocker and stop. [VERIFIED: `.planning/workstreams/gba-runtime-performance/ROADMAP.md:82-96`; receipt `:1`; `tests/benchmarks/phase35_rkanoid.c:756-790`] [CITED: [Apple call-tree guidance](https://developer.apple.com/documentation/xcode/analyzing-cpu-profiles-with-call-tree-views); [Apple execution-frequency guidance](https://developer.apple.com/tutorials/instruments/determining-execution-frequency)]

The Phase 35 receipt establishes a workload and throughput baseline, not Phase 36 sampled attribution. Do not turn the owner's earlier FPS observation or paths listed as candidates in the v11 reports into a measured hot path. [VERIFIED: receipt `:1`; `.planning/research/v11-performance-SUMMARY.md`; `.planning/research/v11-performance-ARCHITECTURE.md`]

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Fixture admission and fixed workload | Benchmark/test harness | Canonical machine | The manifest and fixture gate bind the admitted input/profile and replay checks; Phase 35 receipt selects the measured mode. [VERIFIED: `tests/gates/homebrew_rkanoid.cmake:3-38,393-467`] |
| Guest execution and deterministic state | Canonical GBA machine | Headless benchmark harness | CPU run code prepares and commits machine time; host sampling stays outside the deterministic machine. [VERIFIED: `src/cpu.c:4126-4164,4786-4825,5134-5158`; `src/machine.c:3728-3828,4190-4248`] |
| Receipt-selected guest execution | Canonical GBA machine | Headless benchmark harness | `core` is the direct mode; the receipt-selected profile run excludes Libretro adapter callbacks and audio/video delivery costs. [VERIFIED: `tests/benchmarks/phase35_rkanoid.c:34-40,681-688`; receipt `:1`] |
| Sampling and host timing | Host developer tooling | Benchmark harness | `/usr/bin/sample` observes the benchmark process; keep host sampling outside deterministic machine execution. [VERIFIED: local `sample(1)` manual; `.planning/research/v11-performance-ARCHITECTURE.md:9-11`] |
| Attribution report and candidate evidence | Benchmark/test tooling | Affected core or adapter tests | The report binds workload/build/sampler identity; candidate checks follow the path actually identified. [VERIFIED: `.planning/ROADMAP.md:82-96`] |

## Standard Stack

### Core

| Component | Version | Purpose | Why Standard |
|-----------|---------|---------|--------------|
| Canonical machine, headless runner, Libretro adapter | Existing C17 project | Run pinned workload while retaining machine/adapter boundaries | Exact source: `set(CMAKE_C_STANDARD 17)`, `set(CMAKE_C_STANDARD_REQUIRED ON)`, `set(CMAKE_C_EXTENSIONS OFF)`. [VERIFIED: `CMakeLists.txt:60-62`] |
| CMake + Ninja | Existing project build | Create separate symbolized optimized profile build | Source contains `"generator": "Ninja"` and `"CMAKE_BUILD_TYPE": "Release"`. [VERIFIED: `CMakePresets.json:6-9,44-62`] |
| macOS `/usr/bin/sample` | Present on this Darwin arm64 host; macOS `sample(1)` | Sample stacks from the exact receipt-selected benchmark process | Built-in process sampler emits a call tree and supports source paths when debug information is available. No project dependency. [VERIFIED: local `sample(1)` manual and command lookup] |

### Supporting

| Component | Version | Purpose | When to Use |
|-----------|---------|---------|-------------|
| Apple Instruments / `xctrace` | `16.0 (17F113)` installed; current CLI lists no instruments | Optional trace UI/export on another host | Not required for this phase; use only if the execution host exposes a usable Time Profiler. [VERIFIED: local `xcrun xctrace version`; `xcrun xctrace list instruments`] |
| Apple clang | Receipt compiler: `Apple clang version 21.0.0 (clang-2100.1.1.101)` | Host compiler, subject to Phase 35 receipt | Preserve the exact compiler and effective flags recorded by Phase 35. [VERIFIED: `private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json:1`] |

**Installation:** None. Do not add benchmark or profiler packages; “New benchmark/profiler dependencies” is out of scope. [VERIFIED: `.planning/REQUIREMENTS.md:68-69`]

**Version verification:** No packages are installed. The receipt records CMake `cmake version 4.4.3`, Ninja `1.13.2`, and the Apple clang version shown above; use these receipt values as the baseline, then confirm the toolchain at execution. [VERIFIED: `private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json:1`]

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `/usr/bin/sample` on this macOS host | Instruments Time Profiler via `xctrace` | The current CLI enumerates no instruments. Recheck on the execution host; do not depend on an unlisted instrument. [VERIFIED: `xcrun xctrace list instruments`] [CITED: [Apple CPU profile call-tree guidance](https://developer.apple.com/documentation/xcode/analyzing-cpu-profiles-with-call-tree-views)] |
| Native host sampler | Linux `perf` | `perf` is for a Linux-specific run and was not found on this host’s `PATH`. It does not replace reference-host profiling. [VERIFIED: local command lookup] |
| Native sampler and existing benchmark | Third-party profiler or custom per-instruction timers | Neither is justified before a sampled path names a concrete gap; new dependencies and invasive instrumentation expand maintenance or alter the hot loop. [VERIFIED: `.planning/REQUIREMENTS.md:68-69`; `.planning/research/v11-performance-ARCHITECTURE.md:9-11`] |

**Package Legitimacy Audit:** Not applicable; no package installation is recommended.

## Architecture Patterns

### System Architecture Diagram

```text
Phase 35 admitted Release receipt + selected workload mode
  → Verify fixture, profile, guest work, and replay identity
  → Build a separately identified optimized binary with symbols
  → Run the same fixed guest workload in a fresh process/state
  → /usr/bin/sample records stacks for the exact benchmark PID
  → Compare named stacks and relative sample weight across captures
       ├─ stable dominant path + safe narrow change
       │    → one candidate edit → affected behavior checks + fresh replay
       │    → candidate source identity for Phase 37
       └─ symbols/path/change unresolved
            → retain profile report + blocker; no optimization
```

The retained Phase 35 receipt is the mode/workload authority and unprofiled throughput source; the profiler does not supply the throughput result. [VERIFIED: `.planning/workstreams/gba-runtime-performance/ROADMAP.md:51-70,82-96`; receipt `:1`; local `sample(1)` manual] Apple explains that Time Profiler records active stacks at sampling points and sampled counts do not reveal invocation count or exact per-call duration. [CITED: [Apple execution-frequency guidance](https://developer.apple.com/tutorials/instruments/determining-execution-frequency); [Apple call-tree guidance](https://developer.apple.com/documentation/xcode/analyzing-cpu-profiles-with-call-tree-views)]

### Phase 35 Receipt Handoff and Window Markers

The currently retained receipt records the workload and Phase 36 command fields. Its values include `"selected_mode": "core"`, `"scenario": "neutral"`, `"warmup_frames": 24`, `"measured_frames": 120`, `"logical_mask": 0`, and a `profile_window_argv` ending in `"--window-markers"`. Use the final revalidated receipt's argv as the execution source; do not rebuild a Libretro-mode command from the other matrix rows. Bind the final receipt digest and all fields from that final file; do not treat this refresh's receipt digest or measured row summaries as final. [VERIFIED: current receipt `:1`]

The benchmark driver's source accepts the exact flag `"--window-markers"`. It emits a begin record containing a PID and monotonic timestamp before it records measured `start_ns`, then emits an end record using measured `end_ns`. Thus the existing seam provides process/mode/scenario correlation without a capture-only source fork, while the retained runner record must use the benchmark's actual measured `start_ns` and `end_ns` when checking sample containment. [VERIFIED: `tests/benchmarks/phase35_rkanoid.c:661-679,756-790`]

The receipt's `"marker_format": {"enabled": false, ...}` describes the Phase 35 matrix measurement, while the separate Phase 36 argv opts into markers. Do not interpret the false baseline flag as a missing Phase 36 driver feature; assert that the actual profile run emitted both records before accepting it. [VERIFIED: receipt `:1`; `tests/gates/phase35_benchmark.py:1595-1610`; `tests/benchmarks/phase35_rkanoid.c:756-790`]

### Profile and Workload Identity

The current gate declares these workload values verbatim:

```cmake
set(fixture_id "rkanoid-fast-smoke")
set(profile_machine "agb")
set(profile_boot "direct-start")
set(profile_bios "none")
set(profile_cart "rom-only")
set(profile_version 16)
set(profile_save "none")
set(profile_peripherals "none")
```

[VERIFIED: `tests/gates/homebrew_rkanoid.cmake:3-4,22-28`]

The manifest recipe states verbatim: `profile=agb/direct-start/none/rom-only; save=none; peripherals=none`. [VERIFIED: `tests/fixtures/manifest.json:726`]

Bind every capture to the Phase 35 Release receipt and measured mode; fixture/image/source/patch identity; fixed input and work bounds; guest progress/output checks; profile binary hash and source fingerprint; compiler/version/effective flags; host architecture; sampler path/version/settings; target PID, executable path and arguments; and report path/digest. Record any profile-build flag differences. Add debug information in a separate build while keeping effective optimizer settings aligned; do not assume `RelWithDebInfo` is equivalent without checking actual flags. [VERIFIED: `.planning/ROADMAP.md:51-54,82-91`; `CMakeLists.txt:24-35`; macOS `sample(1)`]

### Pattern 1: Use the exact Phase 35 handoff

**What:** Read and validate the final retained receipt and stop if fixture, build, progress, output validity, replay evidence, or formal Phase 35 verification differs. Bind the final receipt SHA-256. The current receipt selects `core/neutral` and includes the profile argv and marker format, but those values must be taken from the final file at execution. [VERIFIED: current receipt `:1`; `.planning/workstreams/gba-runtime-performance/ROADMAP.md:67-70,82-91`]

**When:** Before any Phase 36 build, capture, or target selection. Use the receipt's preserved source locator and selected command as inputs; do not infer a different process or mode from the five-mode matrix. [VERIFIED: receipt `:1`; `tests/gates/phase35_benchmark.py:1595-1616`]

### Pattern 2: Profile for attribution; Release for throughput

Preserve the Phase 35 source snapshot, compiler, and effective optimization flags in a distinct symbolized profile build. Report any flag differences. Use sampled runs for stack attribution and unprofiled Release samples for throughput. [VERIFIED: `.planning/REQUIREMENTS.md:28-31`; `.planning/ROADMAP.md:82-89`]

### Pattern 3: Select one path only after corroboration

Choose a code path only when repeated samples or a focused observation support the same dominant path in the same measured mode. Do not invent a percentage threshold; report counts and observed relative shares. If symbols are missing, runs disagree, or a safe behavior-preserving edit is unclear, retain the blocker and stop. [VERIFIED: `.planning/ROADMAP.md:82-96`]

### Anti-Patterns to Avoid

- **Treat marker edges as the measured edges:** the benchmark marker begin precedes measured `start_ns`; compare sampler timing against the recorded measured timestamps instead of assuming the marker is an exact edge. [VERIFIED: `tests/benchmarks/phase35_rkanoid.c:756-790`]
- **Use a profile run for FPS:** macOS `sample(1)` suspends the target at sample intervals; use unprofiled Release receipts for throughput. [VERIFIED: local `sample(1)` manual; `.planning/REQUIREMENTS.md:28-31`]
- **Infer invocations from sample counts:** Counts are sampled stack observations, not call counts or exact durations. [CITED: [Apple execution-frequency guidance](https://developer.apple.com/tutorials/instruments/determining-execution-frequency)]
- **Borrow a hot path from a different mode/build:** Do not transfer call trees across source identity, compiler/flags, callback/capture mode, guest input, or process. [VERIFIED: `.planning/ROADMAP.md:82-91`]
- **Optimize a candidate named by prior research:** CPU, PPU, audio, and adapter locations remain hypotheses until this profile supports one. [VERIFIED: `.planning/research/v11-performance-ARCHITECTURE.md:40,50`]
- **Make the machine faster by omitting guest work:** Preserve the existing fixture’s fixed input, bounded progress/stop, valid frame, replay, and changed-input checks. The gate checks `right`/`right-repeat` equality and a differing `no-right` output. [VERIFIED: `tests/gates/homebrew_rkanoid.cmake:398-465`]

## Don’t Hand-Roll

| Problem | Don’t Build | Use Instead | Why |
|---------|------------|-------------|-----|
| Host call-stack sampler | Custom sampler, per-instruction timer, or profiler dependency | macOS `/usr/bin/sample` | Native tool collects process stacks and emits a call tree without modifying the deterministic core or adding a package. [VERIFIED: macOS `sample(1)`; `.planning/REQUIREMENTS.md:68-69`] |
| Symbol names/source locations | Project-specific symbolizer | Symbols/debug information in identified profile build and `sample -fullPaths` where debug info exists | Keep names tied to the binary; unresolved symbols mean no target selection. [VERIFIED: macOS `sample(1)`] |
| Throughput from profiler timestamps | Profiler-derived FPS | Phase 35/37 unprofiled Release receipt | Sampling suspends the process and project requirements reserve throughput for unprofiled Release runs. [VERIFIED: macOS `sample(1)`; `.planning/REQUIREMENTS.md:28-31`] |

**Key insight:** A profile can show code present on sampled stacks; it cannot replace workload identity, establish exact per-call cost, or prove guest behavior remains correct. [CITED: [Apple execution-frequency guidance](https://developer.apple.com/tutorials/instruments/determining-execution-frequency)]

## Adversarial Pass

The strongest case for Instruments is its interactive call-tree, flame-graph, and run-comparison views, which can make caller/callee relationships easier to inspect. The current host's `xctrace` CLI reports no available instruments, while `/usr/bin/sample` is present and its built-in report is enough for the required named-stack attribution; do not make `xctrace` a dependency. [CITED: [Apple call-tree guidance](https://developer.apple.com/documentation/xcode/analyzing-cpu-profiles-with-call-tree-views)] [VERIFIED: `xcrun xctrace list instruments`; `/usr/bin/sample -h`]

The strongest objection to `sample` is that periodic suspension can miss brief functions and distort elapsed runtime; a frequent caller can also dominate stack weight even when its own work is small. Mitigate by reporting active-thread stacks and sample denominators across two independent runs, use one focused observation only to resolve a named ambiguity, and never interpret profile runtime as throughput. If the path or ranking remains ambiguous, stop before changing code. [VERIFIED: local `sample(1)` manual] [CITED: [Apple execution-frequency guidance](https://developer.apple.com/tutorials/instruments/determining-execution-frequency)]

## Common Pitfalls

### Pitfall 1: Ignoring the Phase 35 receipt selection

**What goes wrong:** The profile uses a different runner, Libretro mode, fixture path, or workload instead of the receipt-selected `core/neutral` invocation.

**Why:** Phase 35 has five measured modes and a separate Phase 36 handoff. Only the handoff binds the exact profile invocation and selected path. [VERIFIED: receipt `:1`; `tests/gates/phase35_benchmark.py:1595-1616`]

**Prevention:** Validate the receipt, replay evidence, source locator, and exact argv before building or sampling. If missing or mismatched, stop at the dependency gate. [VERIFIED: receipt `:1`; `.planning/workstreams/gba-runtime-performance/ROADMAP.md:67-70,94-96`]

**Warning signs:** Report lacks receipt, mode, fixture image, input schedule, or guest work bounds.

### Pitfall 2: Build or workload identity mismatch

**What goes wrong:** A stack from a different checkout, callback mode, binary, fixture, or input is selected.

**Why:** The sampler attaches by generic process name or report omits dirty source/build inputs. Current worktree changes mean `HEAD` alone is not a complete build identity. [VERIFIED: current `git status --short`; `CMakeLists.txt:24-35`; `.planning/research/v11-performance-ARCHITECTURE.md:44`]

**Prevention:** Bind the capture to receipt, profile binary hash/fingerprint, compiler/flags, PID, executable path/arguments, mode, fixture, and capture interval. Exclude setup/build time. [VERIFIED: `.planning/ROADMAP.md:51-54,82-91`; local `sample(1)` manual]

**Warning signs:** Ambiguous PID; capture includes setup/build or another mode; profile codegen differs beyond documented symbols.

### Pitfall 3: Sampler overhead distorts interpretation

macOS `sample(1)` suspends the target, records all thread stacks, then resumes it; sampling can miss functions between observations. [VERIFIED: local `sample(1)` manual] Use it for attribution only, record interval/duration, and use unprofiled Release receipts for throughput. [VERIFIED: `.planning/REQUIREMENTS.md:28-31`]

### Pitfall 4: A wide stack is mistaken for direct work

Call-tree, flame-graph, inclusive weight, and self weight describe different aggregations; sample counts do not establish invocation counts or exact call duration. [CITED: [Apple call-tree guidance](https://developer.apple.com/documentation/xcode/analyzing-cpu-profiles-with-call-tree-views); [Apple execution-frequency guidance](https://developer.apple.com/tutorials/instruments/determining-execution-frequency)] Inspect full named stacks, compare self/inclusive weight where available, and corroborate the same path. If frames are unsymbolized or the path varies, do not select a target. [VERIFIED: `.planning/ROADMAP.md:82-96`]

### Pitfall 5: Candidate changes guest/output behavior

A faster rate is not enough if the edit skips timing, device work, input, callbacks, or frame output. Preserve fixed input/bounds, fresh state, guest progress/stop, valid-frame semantics, replay, changed-input control, and affected-boundary refusal/timing checks. [VERIFIED: `.planning/research/v11-performance-PITFALLS.md`; `tests/gates/homebrew_rkanoid.cmake:398-465`; `.planning/ROADMAP.md:87-96`]

## Code Examples

macOS `sample(1)` accepts a PID or partial process name, duration in seconds, interval in milliseconds, `-fullPaths` for source paths when debug info exists, and `-file` for output. Use a verified PID and task-owned temporary path. [VERIFIED: local `sample(1)` manual]

```sh
# Use the receipt-selected child PID and keep this invocation inside its measured window.
/usr/bin/sample "$pid" "$duration_seconds" "$sampling_interval_ms" \
  -fullPaths -file "$task_tmp_dir/rkanoid-profile.sample.txt"
```

Keep raw output local during analysis and retain only the necessary attribution summary/identity fields in the Phase 36 artifact. [VERIFIED: temporary-output instructions in `AGENTS.md`; local `sample(1)` manual]

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Guess a hot path from whole-frame FPS | Sample the same receipt-bound workload and select only a corroborated named path | v11 PERF-03 / Phase 36 | No speculative edit; keep optimization pending if the path is unstable. [VERIFIED: `.planning/REQUIREMENTS.md:28-31`; `.planning/ROADMAP.md:82-96`] |
| Use profiled elapsed time as throughput | Profile for attribution; unprofiled Release for throughput | Explicit in PERF-03 | Avoid mistaking observer overhead for improvement. [VERIFIED: `.planning/REQUIREMENTS.md:28-31`; macOS `sample(1)`] |
| Treat sample counts as exact calls/durations | Report relative samples and inspect stack weights | Current Apple documentation | Require repeated or focused support before selecting code. [CITED: [Apple call-tree guidance](https://developer.apple.com/documentation/xcode/analyzing-cpu-profiles-with-call-tree-views); [Apple execution-frequency guidance](https://developer.apple.com/tutorials/instruments/determining-execution-frequency)] |

**Deprecated/outdated:** Any target inferred solely from the owner-local probe or prior candidate list is unconfirmed; the Phase 35 receipt selects the workload, but Phase 36 samples must still establish a target. [VERIFIED: `.planning/research/v11-performance-SUMMARY.md`; `.planning/workstreams/gba-runtime-performance/ROADMAP.md:72-96`; receipt `:1`]

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | [ASSUMED] The optimized profile binary will expose enough C symbols for `/usr/bin/sample` to name dominant Gamebloke functions once debug information is added. | Profile and Workload Identity | If not, retain the available evidence and blocker; do not guess a target or add a profiler dependency. |

## Open Questions

The final receipt resolves mode, command, and marker-format uncertainty. Symbols, sample attachment, capture-window containment, and repeated attribution remain execution checks; no profile was run as part of this research refresh. [OBSERVED: research scope; final receipt at `private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json:1`]

1. **Which process, mode, and command are authorized?** [RESOLVED FOR PLANNING]
   - What is known: The final receipt selects `core/neutral`, records `profile_window_argv`, and the driver emits PID/mode/scenario markers when passed `--window-markers`. [VERIFIED: final receipt `:1`; `tests/benchmarks/phase35_rkanoid.c:661-679,756-790`]
   - What remains an execution check: Preflight must calculate and record the final receipt SHA-256, and the spawned child must match the receipt's executable and argv and emit both markers.
   - Planning disposition: Validate the final receipt, bind its SHA-256 and source identity, launch its exact argv in a fresh process, and bind the capture report to that child PID. Do not sample a process by partial name.

2. **Will the optimized symbolized build resolve stable function names?** [RESOLVED FOR PLANNING]
   - What is known: `sample(1)` supports full source paths when debug information exists; `/usr/bin/sample` is present on the current Darwin arm64 host. [VERIFIED: local `sample(1)` manual and command lookup]
   - What remains an execution uncertainty: Whether symbols and inlined frames resolve in the actual optimized profile build is not known until it is sampled.
   - Planning disposition: Require named, symbolized Gamebloke stacks tied to the actual profile binary before target selection. If the build or sample output cannot provide them, retain the blocker and stop without selecting or changing a target.

3. **Can every accepted sample be proven to fall within the measured guest window?** [RESOLVED FOR PLANNING]
   - What is known: The driver reports `window.start_ns` / `window.end_ns`; its begin marker is emitted before `start_ns`, and its end marker carries `end_ns`. `sample(1)` can take a PID and a bounded duration. [VERIFIED: `tests/benchmarks/phase35_rkanoid.c:756-790`; local `sample(1)` manual]
   - What remains an execution uncertainty: No sample has established successful attachment or interval containment.
   - Planning disposition: Record `CLOCK_MONOTONIC` immediately before invoking `/usr/bin/sample` and after it returns. Accept the capture only when that full interval lies within the child process's actual measured `start_ns` / `end_ns`; otherwise discard it and block attribution. Use the existing marker seam without adding a capture-only copy.

4. **What corroboration will resolve sampler/workload bias?** [RESOLVED FOR PLANNING]
   - What is known: The roadmap requires repeated sampling or focused corroboration; sampling observes periodic states. [VERIFIED: `.planning/workstreams/gba-runtime-performance/ROADMAP.md:82-96`; local `sample(1)` manual]
   - What remains an execution uncertainty: Whether the independent captures support the same named dominant path is not known until Phase 36 runs.
   - Planning disposition: Require two independent captures from fresh processes using the final receipt argv. Use one focused corroborating observation only to resolve a documented ambiguity. If the captures do not support the same named dominant path, or focused corroboration cannot resolve the ambiguity, retain a blocker and stop before candidate selection.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|-------------|-----------|---------|----------|
| macOS `/usr/bin/sample` | Native stack attribution | ✓ | Present; Darwin arm64, macOS `26.6.2`; local `sample(1)` manual | None on current host; if attachment or symbols fail, retain a blocker. |
| Apple `xctrace` / Instruments | Optional trace UI/export | CLI ✓; `xcrun xctrace list instruments` returns `No instruments found` | `16.0 (17F113)` | `/usr/bin/sample` on current host; re-probe before using Instruments elsewhere. |
| Apple clang | Host C compiler | ✓ | Current receipt compiler: `Apple clang version 21.0.0 (clang-2100.1.1.101)` | Re-read the final receipt and verify the compiler still matches at execution. |
| CMake + Ninja | Build setup | ✓ | Current receipt: CMake `4.4.3`, Ninja `1.13.2` | Re-read the final receipt and use existing pinned/container lane if absent on another host. |
| Linux `perf` | Optional Linux sampler | No path returned by current `command -v` probe | — | Not needed for current macOS reference-host sampling. |

**Missing dependencies with no fallback:** None identified for the current macOS host. Symbol resolution and exact process attach remain runtime checks.

**Missing dependencies with fallback:** Linux `perf` was not found on this host’s `PATH`; it is optional and not needed for current macOS sampling.

## Validation Architecture

Nyquist validation is enabled; config contains exactly `"nyquist_validation": true`. [VERIFIED: `.planning/config.json:21-26`]

### Test Framework

| Property | Value |
|----------|-------|
| Framework | CMake + CTest; project C standard is C17. [VERIFIED: `CMakeLists.txt:60-62,710-725`] |
| Config file | `CMakeLists.txt` registers the admitted route in the diagnostics ARM lane. [VERIFIED: `CMakeLists.txt:708-725`] |
| Quick run command | `ctest --test-dir build/diagnostics-arm -R '^homebrew\.rkanoid\.gameplay$' --output-on-failure` after Phase 35 build/receipt exists. Test name is verbatim `NAME homebrew.rkanoid.gameplay`. [VERIFIED: `CMakeLists.txt:57-62,718-725`; `CMakePresets.json:6-9`] |
| Full suite command | Use config’s current command, `sh scripts/verify-phase12-fast.sh`, only if change spans beyond the focused route. Exact config: `"test_command": "sh scripts/verify-phase12-fast.sh"`. [VERIFIED: `.planning/config.json:56`] |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PERF-03 | Report matches the Phase 35 selected fixture/mode/build/sampler identity, includes resolved named stacks/weights, and supports the same dominant path across captures or focused corroboration. | Artifact consistency check plus bounded profile review | `python3 tests/gates/phase36_profile.py attribution --receipt "$PHASE36_BASELINE_RECEIPT" --profile "$PHASE36_PHASE_DIR/36-PROFILE.json" --capture-dir "$PHASE36_CAPTURE_DIR" --self-test`; preflight the receipt/source before launch. Do not profile in CI. | Receipt and workload handoff exist; profile checker and captures are Phase 36 deliverables. |
| PERF-03 | Candidate preserves guest behavior and deterministic output at changed boundary. | Focused integration/replay plus affected regression checks | `ctest --test-dir build/diagnostics-arm -R '^homebrew\.rkanoid\.gameplay$' --output-on-failure` plus subsystem test selected only after profiling. | Existing fixture route and controls exist. [VERIFIED: `tests/gates/homebrew_rkanoid.cmake:443-465`] |

### Sampling Rate

- **Per candidate task:** Run focused behavior/refusal/timing checks for the selected path.
- **Per candidate verification:** Run exact fixture route with fresh state and replay/changed-input controls.
- **Phase gate:** Retain profile report, profile-binary identity, receipt binding, and candidate source identity for Phase 37. Keep profiled timing out of throughput comparison. [VERIFIED: `.planning/ROADMAP.md:82-96`]

### Wave 0 Gaps

- [ ] Recheck formal Phase 35 completion/verification and the receipt digest before any Phase 36 build or sample. The receipt and exact `core/neutral` process argv now exist.
- [ ] The Phase 36 profile-report consistency checker and captures do not exist yet. Reject missing samples, unresolved symbols, source/build/workload mismatch, window-overlap failure, and contradictory capture summaries before choosing a candidate.
- [ ] Targeted regression selection depends on the profiled path; do not guess a subsystem test in advance.

## Security Domain

Security enforcement is enabled at level 1. Exact config values: `"security_enforcement": true`, `"security_asvs_level": 1`, and `"security_block_on": "high"`. [VERIFIED: `.planning/config.json:49-51`]

Use current ASVS 5.0.0 numbering. OWASP lists 5.0.0 as stable, published May 30, 2025; the standard targets web applications/services, so apply only controls relevant to this native C workload, process arguments, report files, and candidate code. [CITED: [OWASP ASVS project](https://asvs.owasp.org/); [ASVS 5.0.0 official requirements JSON](https://raw.githubusercontent.com/OWASP/ASVS/master/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.flat.json)]

### Applicable ASVS 5.0.0 Categories

| ASVS 5.0.0 Category | Applies | Standard Control |
|---------------------|---------|------------------|
| V1 Encoding and Sanitization | Yes, if candidate touches C memory/bounds or command/report input | Preserve checked bounds, refusal behavior, and argument separation. [CITED: official ASVS V1] |
| V2 Validation and Business Logic | Yes, for report fields and workload selection | Validate receipt/build/mode identity; reject missing, malformed, or mismatched values. [CITED: official ASVS V2] |
| V5 File Handling | Yes, for fixture gate and task-owned profile output | Reuse fixture admission and locked identity; use controlled output paths and bounded files. [CITED: official ASVS V5] |
| V11 Cryptography | Limited: digests identify artifacts only | Reuse standard digest support; do not implement cryptography or interpret hashes as rights/authenticity. [VERIFIED: `AGENTS.md:33-37`; `CMakeLists.txt:29-35`] [CITED: official ASVS V11] |
| V14 Data Protection | Limited: raw samples may reveal host/process/source paths | Keep raw output local; retain only the summary needed for review. [VERIFIED: `AGENTS.md`; local `sample(1)` manual] [CITED: official ASVS V14] |
| V6 Authentication, V7 Session Management, V8 Authorization, V9 Self-contained Tokens, V10 OAuth and OIDC, V12 Secure Communication | No network service, account, session, token, or authorization surface in scope | Revisit only if a new external interface is added. [CITED: official ASVS 5.0.0 categories] |

### Known Threat Patterns for Native C Profiling/Reporting

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Wrong fixture/mode/binary shown as profile | Tampering | Fail closed against Phase 35 receipt, fixture, source/build fingerprint, compiler/flags, executable, and PID. |
| Untrusted fixture enters new diagnostic path | Tampering / DoS | Continue existing fixture admission/bounds checks; do not add fixture types or bypass source lock. [VERIFIED: `tests/gates/homebrew_rkanoid.cmake:3-38`] |
| Shell/path injection in wrapper | Tampering | Pass arguments directly; quote paths; use generated task-owned output path, not evaluated report/user strings. |
| Local paths/host data disclosed from raw stack output | Information Disclosure | Keep raw output local and retain only needed attribution summary. |
| Optimization changes refusal/timing/output | Tampering | Focused boundary checks and exact fixed-input replay, valid-frame, and changed-input controls. [VERIFIED: `tests/gates/homebrew_rkanoid.cmake:398-465`] |

## Sources

### Primary project sources (HIGH for current repo facts)

- `AGENTS.md` — architecture, dependency, rights, verification, and data-validation constraints.
- `.planning/workstreams/gba-runtime-performance/STATE.md`, `.planning/workstreams/gba-runtime-performance/ROADMAP.md`, `.planning/workstreams/gba-runtime-performance/REQUIREMENTS.md`, `.planning/config.json` — current workstream state, PERF-03, phase dependency/scope, validation/security settings.
- `.planning/research/v11-performance-ARCHITECTURE.md`, `.planning/research/v11-performance-SUMMARY.md`, `.planning/research/v11-performance-PITFALLS.md` — architecture and measurement boundaries; candidates remain hypotheses.
- `CMakePresets.json`, `CMakeLists.txt`, `src/cpu.c`, `src/machine.c`, `tests/benchmarks/phase35_rkanoid.c` — current build and selected direct-core execution seams.
- `tests/gates/phase35_benchmark.py`, `tests/gates/homebrew_rkanoid.cmake`, `tests/fixtures/manifest.json` — receipt handoff, workload identity, and replay checks.
- `private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json` — currently retained workload, selected `core/neutral` invocation, compiler/build identity, and Phase 36 handoff; verify the final receipt at Phase 36 preflight.
- macOS `sample(1)` man page and local probes — sampler behavior, `-fullPaths`, explicit output, and reference-host availability.

### Primary external documentation (MEDIUM through websearch + verification)

- [Apple: Analyzing CPU profiles with call tree views](https://developer.apple.com/documentation/xcode/analyzing-cpu-profiles-with-call-tree-views) — sampled call-tree presentation and path inspection.
- [Apple: Determining execution frequency](https://developer.apple.com/tutorials/instruments/determining-execution-frequency) — sampling limits; counts do not equal call counts or exact call duration.
- [Apple: Xcode command-line tool reference](https://developer.apple.com/documentation/xcode/xcode-command-line-tool-reference) — `xctrace` record/export/symbolication.
- [OWASP ASVS 5.0.0 project](https://asvs.owasp.org/) and [official v5.0.0 requirements JSON](https://raw.githubusercontent.com/OWASP/ASVS/master/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.flat.json) — current chapter names/relevant input, file, and data controls.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH for the final Phase 35 receipt handoff and current native sampler availability; MEDIUM for Phase 36 attachment and symbolization, which must be established on the actual run.
- Architecture: HIGH for current repository boundaries; MEDIUM for profiling interpretation.
- Pitfalls: MEDIUM — the selected workload and sampler behavior are known, but Phase 36 attribution and exact interval containment remain unmeasured.

**Research date:** 2026-12-04  
**Valid until:** 2027-01-03 for stable architecture; recheck sampler/compiler availability when Phase 36 executes.
