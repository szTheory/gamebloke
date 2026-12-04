# Phase 35: Matched Release Baseline — Research

**Researched:** 2026-12-04  
**Domain:** Bounded GBA benchmark instrumentation, fixture admission, and Release evidence  
**Confidence:** HIGH for the in-repository fixture and CI route; MEDIUM for timing methodology

## User Constraints

No Phase 35 CONTEXT.md exists. Treat the v11 roadmap, PERF-01/PERF-02, and project instructions below as the active scope. The Phase 36 plan consumes a passing Phase 35 receipt and requires its exact measured mode, executable, source snapshot, input/work bounds, replay, and output observations.

## Summary

**Recommendation:** Add a separate, local benchmark driver and fail-closed receipt validator around the canonical machine. Reuse the admitted rkanoid fixture and its existing correctness route. Time only the bounded guest interval, collect at least five fresh-state Release samples per local mode, and keep fixture build, process setup, output checks, CTest, and CI duration as separate measurements. Add one bounded characterization case to the existing ARM diagnostics lane only after exact test selection and the failure control are proven.

The current fixture gate is a strong correctness seam, not a throughput benchmark: it imports and builds the source fixture, launches three fresh runner scenarios, checks stop/progress and frame results, and compares replay and changed-input outputs. The existing Libretro cadence metric uses a different project marker guest, so it cannot satisfy PERF-01 or the rkanoid workload. The roadmap explicitly requires a separate entry point and says to preserve the owner's current edits to tests/libretro_frontend_test.c.

The build worktree is dirty. A commit hash alone cannot bind the local baseline. Record a sorted digest manifest for the exact source and build inputs used, including the current changes to CMakeLists.txt and the Libretro adapter if they participate in the measured binary, plus the benchmark/test/build recipe. Keep the owner's existing edits byte-for-byte intact and include them in the snapshot identity rather than treating the last commit as the whole source.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|---|---|---|---|
| Deterministic guest work and machine outputs | Canonical machine | Benchmark harness | Machine state and emulated progress must not depend on host timing. |
| Host elapsed time and receipt production | Local benchmark harness | Build/test gate | Host clocks and reporting stay outside production machine behavior. |
| Fixture and toolchain admission | Existing CMake/Python diagnostics gate | Benchmark preflight | Reuse the strict fixture source lock, manifest, license notice, and pinned guest toolchain checks. |
| CI characterization | Existing diagnostics ARM lane | CTest inventory/JUnit gate | CI establishes bounded route behavior and separately reports job/build/test cost; it is not a cross-host throughput oracle. |

## Phase Requirements

| ID | Description | Research Support |
|---|---|---|
| PERF-01 | Bounded local Release samples for the admitted fixture, with fresh state, fixed input/work, complete build/workload identity, and visible missing/skipped observations. | The fixture admission and correctness checks already exist; add the timed 120-frame driver, per-sample receipt, and strict completeness validator. |
| PERF-02 | Separate guest execution from callback/capture and host setup; vary one boundary at a time and do not attribute capture-enabled time to audio synthesis or RetroArch. | Keep the benchmark driver outside the canonical machine; identify callback presence and capture/sink mode explicitly, and label bundled work honestly. |

## Standard Stack

| Component | Observed version or path | Purpose | Recommendation |
|---|---|---|---|
| C | C17; existing build uses AppleClang 21 | Native benchmark harness and emulator core | Use existing compiler and project warnings; add no dependency. |
| CMake / CTest | Local CMake 4.4.3; project floor 3.25 | Release configuration, target and bounded verification | Follow CMakePresets.json and diagnostics test registration patterns. |
| Ninja | Local 1.13.2 | Existing preset generator | Preserve the configured generator in the receipt. |
| Python standard library | Local Python 3.15.2 | Existing strict fixture admission and bounded process supervisor | Reuse the repository's existing helpers or standard library only. |
| ARM guest toolchain | xPack GNU Arm Embedded GCC 15.2.1-1.1; local darwin-arm64 lock check passed | Build the admitted guest fixture | Record the host-specific archive digest and compiler identity. |

No new package or profiler dependency is required for Phase 35. The current host also has /usr/bin/sample; xctrace exists but reports no instruments. Neither tool is required to produce this baseline.

## Project Constraints (from AGENTS.md)

- Keep host clocks, files, audio/video presentation, and reporting outside deterministic machine behavior. [VERIFIED: AGENTS.md:23-25]
- Use a small dependency tree; prefer existing understandable helpers with a clear owner. [VERIFIED: AGENTS.md:29-32]
- The admitted fixture must retain its source, revision, recipe, digest, MIT license/notices, BIOS requirements, and permitted-use record. A matching digest proves identity, not rights. [VERIFIED: AGENTS.md:33-37]
- Keep deterministic timed input, fresh machine state, guest progress, emulated time, logical input, raw video/audio, and presentation as separate observations. Hashes establish repeatability; pair them with semantic behavior. [VERIFIED: AGENTS.md:128-132]
- Benchmark emulator throughput separately from CI setup/build/test and inspect CI critical-path cost before expanding recurring work. [VERIFIED: AGENTS.md:136-142]
- Treat ROMs and cartridge metadata as untrusted or rights-bearing input; reject invalid extents before state changes. Never infer rights from a public URL or digest. [VERIFIED: AGENTS.md:161-166]
- Preserve the admitted public MIT homebrew-only route. Do not use commercial ROMs, BIOS, saves, or owner gameplay files for this phase.

The current Git status lists these owner-modified files: AGENTS.md, CMakeLists.txt, adapters/libretro/gamebloke_libretro.c, cmake/CheckContract.cmake, contracts/evidence.json, docs/evidence-contract.md, docs/retroarch-first-use.md, tests/gates/contract_case.cmake, tests/inventory/ci.txt, and tests/libretro_frontend_test.c. All were unstaged when inspected on 2026-12-04. The two most relevant build changes are CMakeLists.txt and the Libretro adapter; the current CMakeLists.txt computes a core/build fingerprint from CMake, compiler, build type/flags, and selected source paths at lines 15-49. Preserve the complete observed dirty input manifest and hash effective inputs rather than editing or staging these changes.

## Architecture Patterns

### Pattern 1: Preserve the admitted fixture and existing correctness oracle

The authoritative fixture row is rkanoid-fast-smoke, source commit b61cb1e8d6646789c833522a7d3d64adda27581a, with the MIT notice/license, locked source tree, and fast-start patch. The current gate pins agb profile version 16, direct-start, BIOS-none, ROM-only, save-none, and no peripherals. It verifies the generated raw image digest before use. [VERIFIED: tests/gates/homebrew_rkanoid.cmake:4-38]

The existing runner path already verifies fixture identity, profile, cycle-budget stop, logical input events, valid 76,800-byte raw frame, frame epoch/boundary, fresh replay equality, and changed-input distinction. Keep this short correctness route intact as a prerequisite/control. Its output hashes alone are not a semantic gameplay oracle, and its success explicitly says the menu-to-gameplay witness is absent. [VERIFIED: tests/gates/homebrew_rkanoid.cmake:398-467]

### Pattern 2: Separate timing from setup and assertions

Use an explicit benchmark process/entry point that can report monotonic host elapsed time around only the measured guest interval. Construct fresh machine state and input before timing; perform result parsing, file hashing, serialization, and cleanup after timing. Keep build and fixture import durations, benchmark process setup, and test/CI duration in separate fields. LLVM's benchmarking guide recommends a high-resolution timer and repeated runs, while warning that reduced noise alone does not remove measurement bias. [CITED: https://llvm.org/docs/Benchmarking.html]

Each locally compared mode needs at least five independent Release samples, each from fresh machine state, with the same warm-up and exactly 120 measured guest frames. Retain per-sample elapsed time, guest work, throughput, progress/stop result, frame validity, callback counts, and output evidence; summarize median and observed spread. Missing or skipped rows must fail the receipt check rather than being treated as zero cost. [VERIFIED: workstreams/gba-runtime-performance/ROADMAP.md:49-54]

### Pattern 3: Compare one boundary at a time

Keep the guest, build, input timeline, and work bound constant while comparing canonical guest work with the relevant raw-capture or Libretro delivery mode. Record callback kind/count and output/capture behavior. Installing a Libretro audio callback also enables adapter PCM capture, staging, and delivery; label that result as the combined adapter audio path, not audio synthesis or RetroArch output. The existing roadmap states this limitation directly. [VERIFIED: workstreams/gba-runtime-performance/ROADMAP.md:51-54]

### Pattern 4: Integrate a single bounded CI characterization

The existing diagnostics ARM lane registers the admitted rkanoid route and admission controls; diagnostics.cmake owns diagnostics test registration, and tests/inventory/diagnostics-arm.txt is the literal inventory. The diagnostics-arm preset uses Release and the pinned guest toolchain. CI currently runs this lane on ubuntu-26.04/linux-x64 with a six-minute job timeout and macos-26/darwin-arm64 with a ten-minute timeout. Add only the single-mode bounded characterization required by Phase 35, with exact selection and missing/skipped checks. Measure its incremental CI cost; do not add a noisy FPS threshold here.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---|---|---|---|
| Fixture rights, identity, and source admission | A second fixture downloader or permissive ROM path | tests/gates/homebrew_rkanoid.cmake, tests/gates/rkanoid_admission_row.py, and tests/fixtures/rkanoid-modern-source.lock | Existing route binds the pinned source, lock, patch, public MIT notices, profile, and generated image. |
| Bounded process cleanup | An unbounded shell loop or broad process kill | tests/gates/rkanoid_supervise.py pattern | It starts a new process group, uses a deadline, terminates owned descendants, and removes its TemporaryDirectory. |
| CTest inventory and skip detection | A manual list disconnected from configured tests | tests/diagnostics.cmake plus tests/inventory/diagnostics-arm.txt and the existing inventory/JUnit gate | The project treats registration, inventory agreement, and skipped cases as evidence. |
| Host clock inside the emulator | Per-instruction timers or trace logging in production CPU/device code | The external benchmark harness | Instrumenting the hot path changes the measurement and violates the deterministic/host boundary. |

## Common Pitfalls

1. **Treating the current Libretro live metric as the baseline.** It times a different project marker guest, not rkanoid. The roadmap explicitly requires a separate benchmark entry and preservation of tests/libretro_frontend_test.c edits. Do not extend that dirty file.
2. **Calling CTest or workflow duration emulator throughput.** The existing route includes fixture import/build, three runner invocations, hashing, controls, and CI processing. Time the guest call inside the benchmark process.
3. **Confusing one-frame correctness with the 120-frame timed workload.** The existing gate uses a 6,096,200-cycle bound and short input schedules. Keep its right/right-repeat/no-right controls; define a continuous fresh-state 120-frame timing run and prove its final/periodic frame and guest progress separately. Do not assume the short changed-input control remains visible in a final 120-frame image without checking.
4. **Claiming audio synthesis or frontend behavior from callback modes.** Callback-enabled Libretro runs include adapter capture/staging/delivery. There is no RetroArch sink in this headless route.
5. **Using source revision as a complete identity.** The worktree is dirty. Bind the actual content digest of every effective source/build input and record staged/unstaged status; don't rely on HEAD or the in-progress Libretro source fingerprint alone.
6. **Letting a quick/failed run look successful.** Require exact fixture, selected mode, sample count, and completed guest work; retain status/reason and valid frame separately from callback counts. A deliberately stopped or invalid-frame control must fail the same receipt/correctness gate.
7. **Mixing CI duration or host throughput with local Release comparison.** CI is a separate characterization on a different host. Keep setup/configure/build/test/post costs outside the emulation interval and do not set a cross-host FPS threshold.

## Code Examples

This is the existing correctness invocation, not the Phase 35 timed command. Its cycle cap is a one-frame-route bound and must not be mistaken for the required 120-frame measured interval:

~~~sh
gamebloke-run --rom "$rom" --fixture rkanoid-fast-smoke \
  --cycles 6096200 --input-script "$input" --video-output "$video"
~~~

[VERIFIED: tests/gates/homebrew_rkanoid.cmake:303-315]

## Environment Availability

| Dependency | Required By | Available | Version / evidence | Fallback |
|---|---|---|---|---|
| CMake, Ninja, C compiler | Local Release harness and diagnostics lane | Yes | CMake 4.4.3; Ninja 1.13.2; AppleClang 21 | None needed |
| Python 3 and make | Fixture admission, process supervision, guest build | Yes | Python 3.15.2; GNU Make 3.81 | None needed |
| Pinned ARM guest compiler | Admitted fixture build | Yes | scripts/fetch-toolchain.sh --check passed for darwin-arm64, xPack 15.2.1-1.1, archive SHA-256 574082d35e49a2bcbdc355836b2a3ae5e5bb3b9456c9f5e37177db2ab4aad870 | Reuse the existing pinned Docker/container lane before host installation if it becomes unavailable. |
| Existing diagnostics build tree | Current host inspection only | Present | build/diagnostics-arm is Release, diagnostics/arm, compiler path /usr/bin/cc | Do not clean or overwrite it; use a new task-owned output tree. |
| macOS sampler | Phase 36 only | Present | /usr/bin/sample is available; xctrace is installed but its instruments list was empty | No sampler required in Phase 35. |

No benchmark, CTest route, or build was run during this research. Only read-only host/toolchain availability checks were performed.

## Validation Architecture

### Test Framework

| Property | Value |
|---|---|
| Framework | C17, CMake, CTest; Python standard library for existing fixture admission/supervision |
| Config file | CMakePresets.json; diagnostics-arm preset uses Release |
| Existing correctness command | ctest --test-dir build/diagnostics-arm -R '^homebrew\\.rkanoid\\.gameplay$' --output-on-failure |
| Full bounded lane | cmake --workflow --preset diagnostics-arm |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Direction | Existing? |
|---|---|---|---|---|
| PERF-01 | Receipt binds real effective source/build/fixture/profile/input/mode and at least five fresh local samples per compared mode with 120 guest frames; missing rows fail. | Benchmark driver + receipt validator; negative controls | Add one standalone local command and receipt self-test; validate exact fields and actual runner output. | Wave 0: driver/receipt validator absent |
| PERF-02 | Same guest timeline while separating guest timing, callback/capture behavior, and host/build/test cost. | Integration measurement | For each selected local mode, verify the same guest work/output evidence and report only the changed boundary. | Partial: current fixture correctness exists; boundary timing does not |
| PERF-01/02 CI support | One admitted ARM diagnostics characterization uses the same selected fixture/input/work bounds and fails on stopped/invalid output; throughput stays separate from CI time. | CTest + inventory/JUnit | Add one bounded test to diagnostics registration/inventory; run exact selector and a deliberate stop/frame-invalid negative control. | Partial: current route and admission controls exist, benchmark timing/control does not |

### Wave 0 Gaps

- Add the separate benchmark entry point and a machine-readable receipt with strict missing/skipped/mismatch refusal.
- Add a receipt/correctness negative control that deliberately produces a stopped or invalid-frame observation and is rejected before reporting success.
- Add one diagnostics ARM characterization and its exact inventory row only after the local receipt and correctness checker work.

## Security Domain

No authentication, network service, or new package is in scope. The phase crosses the untrusted fixture-manifest/image boundary and writes task-owned evidence. Reuse strict duplicate-key, schema, and embedded-NUL manifest refusal from rkanoid_admission_row.py; use argument arrays rather than shell string evaluation; bound all guest runs and terminate only the task-owned process group. Keep source/receipt/output scratch in a task-specific ignored/temp location and remove it after evidence is retained. Never include owner ROMs, BIOS, save data, or credentials.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|---|---|---|
| A1 | A continuous 120-guest-frame run can be driven by a new harness without changing machine semantics or the current test frontend. | Architecture Patterns | If it requires invasive core or user-owned frontend changes, the plan must stop and narrow the measured mode. |
| A2 | The existing six-/ten-minute ARM diagnostics job has room for one bounded characterization. | Architecture Patterns | If measured added time threatens the lane timeout, keep CI characterization to the smallest required bound and report the cost. |

## Open Questions (RESOLVED FOR PLANNING)

1. **Which exact mode is the Phase 36 sampling authority? [RESOLVED FOR PLANNING]** Select the dedicated driver's `core` mode: direct canonical core execution without PCM capture. Keep the other local modes as separate boundary comparisons; the Phase 35 receipt names the same executable, mode, build, and workload Phase 36 will sample.
2. **How do the current one-frame right/no-right controls relate to a 120-frame measurement? [RESOLVED FOR PLANNING]** Keep the existing v10 `right`, `right-repeat`, and `no-right` cases as independent correctness witnesses. The timed run uses its fixed 24-frame warm-up and 120-frame work window; a separate fresh `right`/`no-right` replay checks the declared checkpoint and actual applied input. Do not infer an input distinction from the timed run's final frame.
3. **Which mode can CI run on the admitted ARM route within cost? [RESOLVED FOR PLANNING]** Run one positive `core` sample and one real short-work refusal through the existing ARM `homebrew.rkanoid.gameplay` row while the admitted fixture worker owns the image. Keep the five-sample-per-mode matrix local and report build/setup/CTest time separately.

## Sources

### Primary

- LLVM, Benchmarking tips — recommends a high-resolution timer and repeated runs, and warns low noise does not eliminate measurement bias: https://llvm.org/docs/Benchmarking.html
- Apple Developer, Xcode command-line tool reference — identifies xctrace as the CLI for recording, importing, exporting, and symbolication of Instruments traces: https://developer.apple.com/documentation/xcode/xcode-command-line-tool-reference

### Project Evidence

- workstreams/gba-runtime-performance/ROADMAP.md:35-70 and 76-90 — Phase 35/36 goals, exact requirements, success criteria, and stop gate.
- workstreams/gba-runtime-performance/REQUIREMENTS.md:14-24 — PERF-01 and PERF-02 text.
- tests/gates/homebrew_rkanoid.cmake:4-38, 303-315, 398-467 — locked fixture/profile, run bounds, progress/frame validation, replay and changed-input controls.
- tests/gates/rkanoid_admission_row.py:1-76 and tests/gates/rkanoid_supervise.py:1-78 — strict manifest parsing and bounded owned process cleanup.
- CMakePresets.json:12-20, 44-63 and .github/workflows/ci.yml:147-199 — Release configuration and existing ARM diagnostics workflow.
- tests/diagnostics.cmake:1-105 and tests/inventory/diagnostics-arm.txt:547-555 — diagnostics registration and literal ARM inventory.
- tests/libretro_frontend_test.c:1815-1850 — current marker-guest cadence metric; explicitly not the rkanoid benchmark.
- .planning/research/v11-performance-ARCHITECTURE.md:7-20, 55-89 and .planning/research/v11-performance-PITFALLS.md:24-35, 50-73 — prior workload and boundary analysis.

## Metadata

**Confidence breakdown:** Fixture/build pattern HIGH (direct source inspection and passing read-only local toolchain check); architecture HIGH for existing boundaries, MEDIUM for the new continuous 120-frame driver; timing methodology MEDIUM (LLVM guidance plus project-specific constraints).  
**Research date:** 2026-12-04  
**Valid until:** 2027-01-03; refresh tool availability and CI runtime only if execution host/configuration changes.
