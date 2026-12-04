---
phase: 35-matched-release-baseline
plan: "01"
subsystem: performance
tags: [c, cmake, python, release, libretro, arm64, benchmarking]

requires: []
provides:
  - Reproducible local Release baseline receipt with five matched modes and five samples per mode
  - Exact core/neutral replay and profiler-window handoff for Phase 36
affects: [36-sampled-bottleneck-and-targeted-change]

actuals:
  tokens: 36629
  tasks: 2
  commits: 4
commits: 4
plan_head_before: 98cc58281fca4d1689003b52029343ed4a8cc150
plan_head_after: d141afcc8d80ede1af7ef7fa479d65a76fddfbab

tech-stack:
  added: []
  patterns:
    - Dedicated benchmark-only translation unit for observing the production Libretro adapter
    - Strict receipt validation binds invocation paths, retained fixture bytes, source inputs, and replay evidence
key-files:
  created:
    - tests/benchmarks/phase35_rkanoid.c
    - tests/benchmarks/phase35_libretro.c
    - tests/gates/phase35_benchmark.py
  modified:
    - tests/gates/homebrew_rkanoid.cmake
    - tests/diagnostics.cmake
key-decisions:
  - Keep mask 0 from initialization through warm-up and every measured operation; changed-input checks remain untimed correctness evidence.
  - Select core/neutral as the Phase 36 profiling baseline and keep adapter/audio/video costs as separate measured boundaries.
  - Preserve the full matrix and report the lost outer worker duration as unavailable instead of inferring it.
patterns-established:
  - Benchmark modes share a fixed guest workload and compare only their stated observation boundaries.
  - A retained private fixture path is recorded separately from the original generated invocation path.
requirements-completed: [PERF-01, PERF-02]

coverage:
  - id: D1
    description: Source-bound Release receipt with five matched modes and five accepted neutral samples per mode.
    requirement: PERF-01
    verification:
      - kind: integration
        ref: private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json; phase35_benchmark.py validate --self-test
        status: pass
    human_judgment: false
  - id: D2
    description: Existing ARM diagnostics row proves one positive characterization and a genuine insufficient-work refusal.
    requirement: PERF-01
    verification:
      - kind: integration
        ref: private/phase35-matched-release-baseline/evidence/phase35-arm-single.xml; phase35_benchmark.py validate-arm
        status: pass
    human_judgment: false
  - id: D3
    description: Selected core/neutral replay and source/build handoff are recorded for Phase 36.
    requirement: PERF-02
    verification:
      - kind: integration
        ref: private/phase35-matched-release-baseline/evidence/selected-core-neutral-replay.json
        status: pass
    human_judgment: false

duration: 120min
completed: 2026-12-04
status: complete
---

# Phase 35 Plan 01: Matched Release Baseline Summary

**A source-bound Release receipt now compares five fixed-work modes and hands Phase 36 a verified core/neutral replay and measurement window.**

## Performance

- **Duration:** about 211 minutes from the first retained inventory capture through final verification.
- **First retained evidence:** 2026-12-04T14:08:45Z.
- **Completed:** 2026-12-04T16:09:10Z.
- **Tasks:** 2.
- **Files changed:** 5 benchmark and gate files.

## Accomplishments

- Added a native benchmark driver and benchmark-only build of the actual Libretro adapter. The required ARM CTest row emits one valid positive characterization and refuses a real short-work run as `invalid-guest-work`.
- Collected five serial fresh-process samples in each of `core`, `core-pcm`, `retro-min`, `retro-video-hash`, and `retro-audio`. Every timed operation used neutral mask 0, with 24 warm-up frames followed by 120 measured guest frames.
- Produced and validated receipt schema `gamebloke.phase35-release/1`. The selected Phase 36 workload is `core/neutral`; the retained same-mode untimed replay, fixture reconstruction, as-run and collection source manifests, build commands, executable digest, and profiler marker format are included.
- Bound the receipt's compile-command arrays to the hash-checked `compile_commands.json` and Ninja output; self-tests reject edits to either recorded array.
- Kept RIGHT/no-RIGHT observations outside the timing matrix as correctness evidence. The short-work control also ran separately and was not counted as throughput.
- Verified the owner input overlay still matches all 10 captured SHA-256 digests; the index is unstaged, and the two task commits contain only the five Phase 35 files.

## Measured Results

| Mode | Median FPS | Minimum | Maximum | Spread |
| --- | ---: | ---: | ---: | ---: |
| `core` | 4.596684 | 4.515561 | 4.654380 | 0.138820 |
| `core-pcm` | 3.560006 | 3.509726 | 3.630694 | 0.120968 |
| `retro-audio` | 3.582458 | 3.526926 | 3.599385 | 0.072459 |
| `retro-min` | 4.586682 | 4.538968 | 4.613672 | 0.074704 |
| `retro-video-hash` | 4.563075 | 4.501093 | 4.614842 | 0.113748 |

The retained matrix contains 25 timed samples and an internal collection interval of 1,089.997 seconds. The final canonical run separately measured 1.813 seconds for configure, 0.278 seconds for build, and 58.161 seconds for the ARM CTest/oracle run. The outer matrix-worker duration is unavailable: the first receipt validation failed before that outer timing was persisted. It was not reconstructed from the inner collection interval.

## Evidence and Phase 36 Handoff

Evidence is retained under the ignored, access-controlled `private/phase35-matched-release-baseline/` tree. The final receipt SHA-256 is `870724701c424d4c7cf2dd7072103a0b3187025acc0179861814454e6ddf5b5b`. It separately binds the original as-run source manifest (`284166d…`), the collection source snapshot (`e0d5a54…`), and the metadata-only source changes made after each snapshot.

The receipt records the selected mode as `core/neutral`, the exact Release configure/build argv, the executable digest, and the admitted source-built fixture digest. Its neutral replay uses `phase35_rkanoid --rom <retained fixture> --mode core --scenario neutral --untimed`. Profiling can attach to the same executable with `--window-markers`; the markers bracket the measured loop using `CLOCK_MONOTONIC` and include PID, timestamp, mode, and scenario.

## Task Commits

1. **Task 1: Admit the locked fixture and prove one bounded Release sample in the ARM gate** - `dda3fb1` (`feat`).
2. **Task 2: Measure matched modes and validate the Phase 36 handoff** - `d141afc` (`fix`).
3. **Post-review hardening: Close process, deadline, and short-work validation gaps** - `3ae5e19` (`fix`).
4. **Post-review receipt-integrity fix: Bind recorded build commands to hashed evidence** - `b7f7d3d` (`fix`).

The GSD executor could not stage metadata from its sandbox because `.git/index.lock` is not writable there. The orchestrator persisted the phase summary and workstream state with the file-scoped GSD commit flow. The final security audit closed all registered high findings; no Phase 36 profiling was started.

## Files Created/Modified

- `tests/benchmarks/phase35_rkanoid.c` - Fixed-work native guest driver and measurement markers.
- `tests/benchmarks/phase35_libretro.c` - Benchmark-only compile of the production adapter with read-only observations.
- `tests/gates/phase35_benchmark.py` - Admission, collection, strict receipt validation, negative controls, replay, and JUnit validation.
- `tests/gates/homebrew_rkanoid.cmake` - Bounded admitted fixture route, positive characterization, and real short-work refusal.
- `tests/diagnostics.cmake` - Release/ARM/admitted target guard and exact required CTest integration.

## Decisions Made

- The measured workload remains neutral through initialization, warm-up, and all timed frames. RIGHT/no-RIGHT is used only for untimed correctness evidence.
- `core/neutral` is the profiling authority for Phase 36. The mode table distinguishes core PCM extraction, Libretro scheduling/video handling, and combined adapter audio delivery work without attributing the differences to audio synthesis alone.
- Keep both the generated fixture invocation path and the stable retained replay path in the evidence, and hash-bind them independently.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Corrected sample JSON window closure and kept elapsed time at sample scope**
- **Found during:** Task 1.
- **Issue:** The emitted record did not close its nested `window` object before top-level elapsed time, so the record was invalid JSON.
- **Fix:** Closed the object after its start/end timestamps and left `elapsed_ns` at the sample level.
- **Files modified:** `tests/benchmarks/phase35_rkanoid.c`.
- **Verification:** ARM characterization and receipt parsing passed.

**2. [Rule 1 - Bug] Preserved generated invocation path separately from retained fixture path**
- **Found during:** Task 2.
- **Issue:** The worker argv correctly used the generated fixture, but post-run receipt replacement changed the path used to validate historical argv.
- **Fix:** Record and bind both `fixture.invocation_path` and the stable retained `fixture.path`; validate actual argv against the former and replay against the latter.
- **Files modified:** `tests/gates/phase35_benchmark.py`.
- **Verification:** Existing 25-sample evidence passed strict receipt validation without rerunning the matrix; selected replay passed.

**3. [Rule 1 - Bug] Kept PCM capture frames separate from adapter callback frames**
- **Found during:** Task 2.
- **Issue:** Native core PCM capture could be counted as host callback delivery.
- **Fix:** Removed the assignment that conflated captured PCM frames with Libretro callback frames.
- **Files modified:** `tests/benchmarks/phase35_rkanoid.c`.
- **Verification:** Exact ARM CTest/JUnit and receipt self-test passed.

**4. [Rule 2 - Missing correctness guard] Bound the target and receipt to the admitted Release lane**
- **Found during:** Review of Task 2.
- **Issue:** The target guard and exact configure argv did not initially make the admitted ARM Release requirement explicit, and the final success summary could appear before both classifications passed.
- **Fix:** Added the ARM/admitted/Release guard, included `-DCMAKE_COMPILE_WARNING_AS_ERROR=ON` in the receipt configure argv, and emitted the success summary only after positive and short-work checks pass. Kept the preserved inner matrix duration distinct from the outer duration, which was not persisted.
- **Files modified:** `tests/diagnostics.cmake`, `tests/gates/homebrew_rkanoid.cmake`, `tests/gates/phase35_benchmark.py`.
- **Verification:** Exact bounded configure/build and ARM CTest/JUnit passed; receipt self-test passed.

**5. [Rule 2 - Missing security check] Refused symlinked retained fixture paths before resolution**
- **Found during:** Final receipt review.
- **Issue:** Resolving a candidate path before checking its lexical path could hide a symlinked fixture directory or image.
- **Fix:** Check the exact private evidence path and reject symlinked directory/image components before canonical resolution; apply the same check during receipt reuse and validation.
- **Files modified:** `tests/gates/phase35_benchmark.py`.
- **Verification:** Both symlink negative controls returned `unsafe-fixture`; exact bounded receipt and replay checks passed.

**6. [Rule 2 - Review hardening] Bound process cleanup, collection deadlines, and callback-bearing short work**
- **Found during:** Final code and goal review.
- **Issue:** Process-group descendants could outlive an interrupted command; selector initialization was outside cleanup; child launch/wait timing could exceed the absolute collection deadline; malformed manifest entries could escape the stable refusal path; and incomplete guest work was not permanently checked alongside positive adapter callbacks.
- **Fix:** Clean the owned group in `finally`, including selector setup failure; enforce the minimum of local and absolute deadlines without a wait floor; type-check manifest paths; and reject a retro-audio sample with positive callbacks when measured guest work is short.
- **Files modified:** `tests/gates/phase35_benchmark.py`.
- **Verification:** Focused self-tests cover a SIGTERM-ignoring descendant, delayed process launch, selector creation failure, malformed manifest input, and callback-bearing short work. The final receipt, ARM JUnit, selected replay, code review, and security audit passed.

**7. [Rule 2 - Receipt integrity] Compare recorded build-command arrays with their hash-bound evidence**
- **Found during:** Final Phase 35 code review.
- **Issue:** The validator checked the evidence digests and used the observed compile commands to verify compiled files, but it did not compare the receipt's command arrays with those observations.
- **Fix:** Compare the receipt's `compile_commands` with the parsed hash-checked `compile_commands.json` and `effective_target_commands` with the hash-checked Ninja output. Add independent receipt self-test controls that mutate each array while retaining its digest.
- **Files modified:** `tests/gates/phase35_benchmark.py`.
- **Verification:** `python3 -B tests/gates/phase35_benchmark.py validate --receipt private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json --self-test` passed. The final code review confirmed the warning is closed; the 25-sample matrix was not rerun.

**Total deviations:** 7 auto-fixed correctness/security issues. No new dependencies were added, and no Phase 36 implementation was started.

## Issues Encountered

- The initial matrix completed all 25 timed samples and separate correctness/control runs, but its first post-run receipt validation rejected argv because of the generated-versus-retained fixture path difference. The records were preserved and reused after correcting the validator. Since benchmark-relevant inputs were unchanged, the full matrix was not repeated.
- The first failed receipt validation occurred before outer matrix-worker duration was persisted. The receipt marks that outer duration unavailable with its cause; the measured inner collection duration and later configure/build/CTest timings remain separate.
- The private source clone created a nested transient evidence directory during negative controls. Its retained first-failure XML files were moved into the task evidence root, the nested transient directory was removed, and cleanup checks found no task-created Python cache or active fixture scratch directory.

## User Setup Required

None. No owner UAT is needed for the machine-checkable acceptance criteria.

## Next Phase Readiness

Phase 35 requirements PERF-01 and PERF-02 are met. Phase 36 can profile the selected `core/neutral` window and replay the identical neutral workload from the retained evidence. This execution stops at the Phase 36 boundary; no Phase 36 work has started.

---
*Phase: 35-matched-release-baseline*
*Completed: 2026-12-04*

## Self-Check: PASSED

- Summary exists at the required workstream phase path.
- Both task commits (`dda3fb1`, `d141afc`) are ancestors of HEAD.
- The plan's five source files exist, and both task commits contain only plan-declared files.
