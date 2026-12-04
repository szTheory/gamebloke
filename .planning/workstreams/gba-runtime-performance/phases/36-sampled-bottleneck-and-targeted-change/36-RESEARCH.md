# Phase 36: Sampled Bottleneck and Targeted Change - Research

**Researched:** 2026-12-04  
**Domain:** Native C GBA emulator profiling and bounded optimization  
**Confidence:** MEDIUM

## User Constraints

- No `CONTEXT.md` exists; the owner chose to continue without one.
- Phase 35 is unplanned and unexecuted. Its receipt, measured mode, and profile inputs do not exist yet. Treat Phase 35 as a hard dependency; do not invent a hot path or claim Phase 35 results.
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

Phase 36 cannot collect or interpret a profile until Phase 35 has produced its admitted Release receipt. Current state reads “Phase: Not started (defining requirements)” and “Plan: —”; the roadmap lists Phase 35 plans as “TBD” and Phase 36 as dependent on Phase 35. [VERIFIED: `.planning/STATE.md:18-23`; `.planning/ROADMAP.md:41-47,72-78`]

On this macOS host, `/usr/bin/sample` is present and its local manual describes suspending the target at configured intervals, recording all thread stacks, and producing a textual call tree. Use it for attribution only. `xctrace` is installed, but its current instrument listing says “No instruments found”; it is not the reliable default on this host. [VERIFIED: local `sample(1)` manual and command probes; `xcrun xctrace version` returned `16.0 (17F113)`; `xcrun xctrace list instruments` returned `No instruments found`]

**Primary recommendation:** Gate profiling on the Phase 35 receipt and selected workload mode. Build a separately identified optimized binary with debug symbols while preserving its source snapshot, compiler, and effective Release optimization flags. Capture repeated or focused corroborating samples with `/usr/bin/sample` and report named stacks and relative sample weights. Select at most one bounded change only when the same path is supported; use unprofiled Release runs for throughput. If symbols, identity, workload, or path stability do not hold, retain the report and blocker and stop. [VERIFIED: `.planning/ROADMAP.md:82-96`] [CITED: [Apple CPU profile call-tree guidance](https://developer.apple.com/documentation/xcode/analyzing-cpu-profiles-with-call-tree-views)]

Do not treat the owner-local 3.75–4.70 FPS observation or candidate paths in prior research as a profile result. [VERIFIED: `.planning/STATE.md:8-13,18-29`; `.planning/research/v11-performance-SUMMARY.md`; `.planning/research/v11-performance-ARCHITECTURE.md`]

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Fixture admission and fixed workload | Benchmark/test harness | Canonical machine | The manifest and fixture gate bind the admitted input/profile and replay checks; Phase 35 receipt selects the measured mode. [VERIFIED: `tests/gates/homebrew_rkanoid.cmake:3-38,393-467`] |
| Guest execution and deterministic state | Canonical GBA machine | Headless benchmark harness | CPU run code prepares and commits machine time; host sampling stays outside the deterministic machine. [VERIFIED: `src/cpu.c:4126-4164,4786-4825,5134-5158`; `src/machine.c:3728-3828,4190-4248`] |
| Libretro frame/audio delivery, if Phase 35 measures it | Libretro adapter | Canonical GBA machine | `retro_run` applies input, runs to a frame deadline, handles audio capture/delivery, and delivers video. The receipt decides whether these costs are in scope. [VERIFIED: `adapters/libretro/gamebloke_libretro.c:424-560`] |
| Sampling and host timing | Host developer tooling | Benchmark harness | `sample(1)` observes the host process; do not add timers or sampling instrumentation to production execution. [VERIFIED: macOS `sample(1)`; `.planning/research/v11-performance-ARCHITECTURE.md:9-11`] |
| Attribution report and candidate evidence | Benchmark/test tooling | Affected core or adapter tests | The report binds workload/build/sampler identity; candidate checks follow the path actually identified. [VERIFIED: `.planning/ROADMAP.md:82-96`] |

## Standard Stack

### Core

| Component | Version | Purpose | Why Standard |
|-----------|---------|---------|--------------|
| Canonical machine, headless runner, Libretro adapter | Existing C17 project | Run pinned workload while retaining machine/adapter boundaries | Exact source: `set(CMAKE_C_STANDARD 17)`, `set(CMAKE_C_STANDARD_REQUIRED ON)`, `set(CMAKE_C_EXTENSIONS OFF)`. [VERIFIED: `CMakeLists.txt:60-62`] |
| CMake + Ninja | Existing project build | Create separate symbolized optimized profile build | Source contains `"generator": "Ninja"` and `"CMAKE_BUILD_TYPE": "Release"`. [VERIFIED: `CMakePresets.json:6-9,44-62`] |
| macOS `/usr/bin/sample` | Present on this host; macOS `sample(1)` | Sample stacks from the exact benchmark process | Built-in process sampler emits a call tree and supports source paths when debug information is available. No project dependency. [VERIFIED: local `sample(1)` manual and command lookup] |

### Supporting

| Component | Version | Purpose | When to Use |
|-----------|---------|---------|-------------|
| Apple Instruments / `xctrace` | `16.0 (17F113)` installed; current CLI lists no instruments | Optional trace UI/export on another host | Use only when the execution host actually exposes a usable Time Profiler. Apple documents `xctrace` as recording, exporting, and symbolizing Instruments traces. [VERIFIED: local `xctrace` probes] [CITED: [Xcode command-line tool reference](https://developer.apple.com/documentation/xcode/xcode-command-line-tool-reference)] |
| Apple clang | `21.0.0` observed locally | Host compiler, subject to Phase 35 receipt | Carry forward the Phase 35 compiler/flags; this observation does not lock a future run. [VERIFIED: local `clang --version`] |

**Installation:** None. Do not add benchmark or profiler packages; “New benchmark/profiler dependencies” is out of scope. [VERIFIED: `.planning/REQUIREMENTS.md:68-69`]

**Version verification:** No packages are installed. The current host reports CMake `4.4.3`, Apple clang `21.0.0`, and `xctrace 16.0 (17F113)`; these are observations, not future locked versions. [VERIFIED: local version commands]

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `/usr/bin/sample` on this macOS host | Instruments Time Profiler via `xctrace` | Instruments has richer views, but the current CLI enumerates no instruments. Recheck on the execution host; do not depend on an unlisted instrument. [VERIFIED: local `xctrace list templates` and `xctrace list instruments`] [CITED: [Apple CPU profile call-tree guidance](https://developer.apple.com/documentation/xcode/analyzing-cpu-profiles-with-call-tree-views)] |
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

The Phase 35 receipt is the mode/workload authority; the profiler does not supply the throughput result. [VERIFIED: `.planning/ROADMAP.md:51-70,82-96`; macOS `sample(1)`] Apple’s call-tree documentation describes weight as a view of recorded samples, not exact per-call timing. [CITED: [Apple call-tree guidance](https://developer.apple.com/documentation/xcode/analyzing-cpu-profiles-with-call-tree-views); [Apple execution-frequency guidance](https://developer.apple.com/tutorials/instruments/determining-execution-frequency)]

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

### Pattern 1: Phase 35 receipt is the gate

**What:** Read the completed receipt and stop if fixture, build, progress, output validity, or replay evidence differs. [VERIFIED: `.planning/ROADMAP.md:67-70,82-91`]

**When:** Before profiling or target selection. Phase 35 is explicitly a dependency and its inputs are absent. [VERIFIED: `.planning/STATE.md:18-23`; `.planning/ROADMAP.md:72-78`]

### Pattern 2: Profile for attribution; Release for throughput

Preserve the Phase 35 source snapshot, compiler, and effective optimization flags in a distinct symbolized profile build. Report any flag differences. Use sampled runs for stack attribution and unprofiled Release samples for throughput. [VERIFIED: `.planning/REQUIREMENTS.md:28-31`; `.planning/ROADMAP.md:82-89`]

### Pattern 3: Select one path only after corroboration

Choose a code path only when repeated samples or a focused observation support the same dominant path in the same measured mode. Do not invent a percentage threshold; report counts and observed relative shares. If symbols are missing, runs disagree, or a safe behavior-preserving edit is unclear, retain the blocker and stop. [VERIFIED: `.planning/ROADMAP.md:82-96`]

### Anti-Patterns to Avoid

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

## Common Pitfalls

### Pitfall 1: Profiling without Phase 35

**What goes wrong:** The profile uses an assumed workload or the historical owner-local FPS probe rather than a retained receipt.

**Why:** Phase 36 is being researched before Phase 35 is planned or executed; the state says “Phase: Not started (defining requirements)” and the roadmap says Phase 35 plans “TBD.” [VERIFIED: `.planning/STATE.md:18-23`; `.planning/ROADMAP.md:56,72-85`]

**Prevention:** Require the Phase 35 receipt and successful workload/replay checks before sampling. If missing or mismatched, stop at the dependency gate. [VERIFIED: `.planning/ROADMAP.md:67-70,94-96`]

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

**Deprecated/outdated:** Any target inferred solely from the owner-local probe or prior candidate list is unconfirmed; wait for Phase 35 receipt and Phase 36 samples. [VERIFIED: `.planning/research/v11-performance-SUMMARY.md`; `.planning/ROADMAP.md:72-96`]

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | [ASSUMED] The optimized profile binary will expose enough C symbols for `/usr/bin/sample` to name dominant Gamebloke functions once debug information is added. | Profile and Workload Identity | If not, keep the blocker or use a native symbolized sampler that is actually available; do not guess. |
| A2 | [ASSUMED] The Phase 35 receipt and benchmark process will expose a stable way to identify the exact measured mode/process during sampling. | Phase 35 dependency | If not, add a narrow identity seam before profiling; do not infer from process name or history. |

## Open Questions (RESOLVED)

The planning dispositions below define the execution inputs and stop gates. The actual receipt, symbols, and corroboration are established at execution.

1. **What exact process and mode will Phase 35’s receipt identify?** [RESOLVED FOR PLANNING]
   - What is known: Phase 35 has no plan or result yet. [VERIFIED: `.planning/STATE.md:18-23`; `.planning/ROADMAP.md:41-47,72-78`]
   - What is unclear: Whether the measured run profiles the canonical headless runner or Libretro adapter, and how the process is held open for a bounded capture.
   - Planning disposition: Task 36-01-01 takes the executable, measured mode, and workload identity from the completed Phase 35 receipt and verifies the actual process and capture interval at execution. Stop before sampling if the receipt or its process and mode binding is missing or ambiguous.

2. **Will the optimized symbolized build resolve stable function names?** [RESOLVED FOR PLANNING]
   - What is known: `sample(1)` supports full source paths when debug information exists; this host has `/usr/bin/sample`. [VERIFIED: local `sample(1)` manual and command lookup]
   - What is unclear: Whether symbols/inlined frames resolve in the eventual compiler/build configuration.
   - Planning disposition: Task 36-01-01 checks actual symbols and named stacks from the optimized symbolized build at execution. If unresolved or inconsistent symbols prevent defensible attribution, retain the supported observations and a blocker, clean up the run, and stop before target selection.

3. **What corroboration will resolve sampler/workload bias?** [RESOLVED FOR PLANNING]
   - What is known: Roadmap accepts repeated sampling or focused corroboration; sampling observes periodic states. [VERIFIED: `.planning/ROADMAP.md:82-96`; macOS `sample(1)`]
   - What is unclear: Whether a repeat alone will make the top path stable after Phase 35 fixes mode and duration.
   - Planning disposition: Task 36-01-01 repeats the capture under identical workload conditions and uses one bounded focused observation only to resolve remaining ambiguity. The observed support for the same dominant path is an execution input to target selection. Retain the blocker and stop if neither allowed corroboration establishes the path. Add no extra counters or dependencies by default.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|-------------|-----------|---------|----------|
| macOS `/usr/bin/sample` | Native stack attribution | ✓ | Present; local macOS 26.6 `sample(1)` manual | None on current host; if symbols are inadequate, retain blocker. |
| Apple `xctrace` / Instruments | Optional trace UI/export | CLI ✓; no instruments found in current listing | `16.0 (17F113)` | `/usr/bin/sample` on current host; re-probe before using Instruments elsewhere. |
| Apple clang | Host C compiler | ✓ | `21.0.0` | Use compiler recorded by Phase 35; local observation is not a lock. |
| CMake | Build setup | ✓ | `4.4.3` | Use the existing pinned/container lane if absent on the future host. |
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
| PERF-03 | Report matches Phase 35 fixture/mode/build/sampler identity, includes resolved named stacks/weights, and supports the same dominant path across captures or focused corroboration. | Artifact consistency check plus bounded profile review | Add/extend a cheap report check rejecting missing samples, unresolved symbols, or receipt/build/mode mismatch; exact command depends on Phase 35 harness output. Do not profile in CI. | Phase 35 receipt/harness is a dependency; profile report check is a phase gap. |
| PERF-03 | Candidate preserves guest behavior and deterministic output at changed boundary. | Focused integration/replay plus affected regression checks | `ctest --test-dir build/diagnostics-arm -R '^homebrew\.rkanoid\.gameplay$' --output-on-failure` plus subsystem test selected only after profiling. | Existing fixture route and controls exist. [VERIFIED: `tests/gates/homebrew_rkanoid.cmake:443-465`] |

### Sampling Rate

- **Per candidate task:** Run focused behavior/refusal/timing checks for the selected path.
- **Per candidate verification:** Run exact fixture route with fresh state and replay/changed-input controls.
- **Phase gate:** Retain profile report, profile-binary identity, receipt binding, and candidate source identity for Phase 37. Keep profiled timing out of throughput comparison. [VERIFIED: `.planning/ROADMAP.md:82-96`]

### Wave 0 Gaps

- [ ] Phase 35 receipt and exact process/mode identity are absent; start with a dependency gate.
- [ ] No Phase 36 profile-report consistency checker exists in current phase artifacts. Reject missing samples, unresolved symbols, source/build/workload mismatch, and contradictory capture summaries before choosing a candidate.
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
- `.planning/STATE.md`, `.planning/ROADMAP.md`, `.planning/REQUIREMENTS.md`, `.planning/config.json` — current phase state, PERF-03, dependency/scope, validation/security settings.
- `.planning/research/v11-performance-ARCHITECTURE.md`, `.planning/research/v11-performance-SUMMARY.md`, `.planning/research/v11-performance-PITFALLS.md` — architecture and measurement boundaries; candidates remain hypotheses.
- `CMakePresets.json`, `CMakeLists.txt`, `src/cpu.c`, `src/machine.c`, `adapters/libretro/gamebloke_libretro.c` — current build/code seams.
- `tests/gates/homebrew_rkanoid.cmake`, `tests/fixtures/manifest.json` — workload/profile identity and replay checks.
- macOS `sample(1)` man page and local probes — sampler behavior, symbol path option, availability, and host versions.

### Primary external documentation (MEDIUM through websearch + verification)

- [Apple: Analyzing CPU profiles with call tree views](https://developer.apple.com/documentation/xcode/analyzing-cpu-profiles-with-call-tree-views) — relative sample weights, stack views, self/inclusive attribution.
- [Apple: Determining execution frequency](https://developer.apple.com/tutorials/instruments/determining-execution-frequency) — sampling limits; counts do not equal call counts or exact call duration.
- [Apple: Xcode command-line tool reference](https://developer.apple.com/documentation/xcode/xcode-command-line-tool-reference) — `xctrace` record/export/symbolication.
- [OWASP ASVS 5.0.0 project](https://asvs.owasp.org/) and [official v5.0.0 requirements JSON](https://raw.githubusercontent.com/OWASP/ASVS/master/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.flat.json) — current chapter names/relevant input, file, and data controls.

## Metadata

**Confidence breakdown:**
- Standard stack: MEDIUM — current build/tools checked; Phase 35 receipt and symbol resolution remain unavailable.
- Architecture: HIGH for current repository boundaries; MEDIUM for profiling interpretation.
- Pitfalls: MEDIUM — sampler behavior is documented, but the Phase 35 workload has not been sampled.

**Research date:** 2026-12-04  
**Valid until:** 2027-01-03 for stable architecture; recheck sampler/compiler availability when Phase 36 executes.
