---
phase: 53-cpufastset-and-runner-result-evidence-integration
plan: 01
subsystem: cpu/hle
tags: [hle, cpufastset, swi, gba, planner, executor]

# Dependency graph
requires:
  - phase: 50-contract-registry-profile-hle-boot-state
    provides: closed HLE registry, per-service planner tags, and the cpuset planner/executor seam
provides:
  - CpuFastSet own decode, planner, executor, dispatch/executor cases, and guard stop
  - hle-cpufastset-guard runner token
  - hle.cpufastset unit selector with copy, count-zero, guard, register-policy, Thumb, and mask-0 coverage
  - parity-gate cpufastset planner tag and wrong-tag control
affects: [53-02, 53-03, 53-04, 54]

actuals:
  tokens: 8727
  tasks: 2
  commits: 2
plan_head_before: fa02814330463dcc55772d363c9ce5a01ab8e8ab
plan_head_after: 0a2994fac7188f0474c346a0293a8221f7a17377

tech-stack:
  added: []
  patterns:
    - Per-service HLE planner tag with a duplicated planner/executor body
    - Rounded-count decode with a 32-bit-wrapped span guard and named terminal stop

key-files:
  created: []
  modified:
    - src/cpu.c
    - src/hle_services.h
    - include/gamebloke/gamebloke.h
    - runner/run.c
    - tests/cpu_test.c
    - tests/runner_test.c
    - tests/gates/test_hle_parity.py

key-decisions:
  - "CpuFastSet always transfers 32-bit units: count = r2 & 0x001FFFFF, bit-24 fill, no bit-26 datasize bit"
  - "The count rounds up to a multiple of eight words; the executor iterates the rounded count and documents the up-to-seven-word destination overshoot"
  - "Count 0 and a rounded 32-bit-wrapped source span below 0x02000000 are a named terminal stop (hle-cpufastset-guard) that sets Z and writes nothing"
  - "r0/r1 advance to the rounded end, r2 is preserved, and r3 is left unspecified (no effect emitted)"
  - "The CpuSet planner/executor body is untouched; CpuFastSet gets a deliberate duplicate"

requirements-completed: [HLE-21]

coverage:
  - id: D1
    description: "CpuFastSet SWI 0x0C has its own 32-bit rounded decode, planner, executor, dispatch case, and wrapped-span guard stop"
    requirement: HLE-21
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#hle.cpufastset"
        status: pass
    human_judgment: false
  - id: D2
    description: "hle.cpufastset selector covers copy rounding, count-zero abort, guard start/end, register policy, Thumb DF0C, and the mask-0 control"
    requirement: HLE-21
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle.cpufastset (26/26)"
        status: pass
    human_judgment: false
  - id: D3
    description: "The runner serializes hle-cpufastset-guard and the EF0C0000 runner case stops through the CpuFastSet guard"
    requirement: HLE-21
    verification:
      - kind: unit
        ref: "build/ci/runner_test"
        status: pass
    human_judgment: false
  - id: D4
    description: "The parity gate pins the cpufastset planner tag and its wrong-tag control"
    requirement: HLE-21
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R gates\\.hle\\.parity\\.unit"
        status: pass
    human_judgment: false

duration: 5 min
completed: 2026-12-10
status: complete
---

# Phase 53 Plan 01: CpuFastSet Decode, Planner, and Executor Summary

**CpuFastSet SWI 0x0C runs through its own 32-bit rounded decode, wrapped-span guard, and `hle-cpufastset-guard` stop, with `CpuSet` byte-identical behind the dispatcher.**

## Performance

- **Duration:** 5 min
- **Started:** 2026-12-10T14:16:32Z
- **Completed:** 2026-12-10T14:21:11Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- Added `GBL_HLE_PLANNER_CPUFASTSET` (=6) and the `GBL_HLE_PLANNER_cpufastset` token-paste alias; the registry row now names `cpufastset` instead of `none`.
- Added `gbl_cpu_hle_plan_cpufastset`: 21-bit count, bit-24 fill, no bit-26, 8-word rounding, rounded 32-bit-wrapped source guard, count-0 abort, `4 + 2 x rounded` cycle charge, and r0/r1 advance effects with r2/r3 untouched.
- Added `gbl_cpu_hle_swi_execute_cpufastset` as a deliberate duplicate of the CpuSet executor loop over the rounded count, plus the dispatch/executor switch cases.
- Added `GBL_CPU_STOP_HLE_CPUFASTSET_GUARD` (=27), the `hle-cpufastset-guard` runner token, and the run-loop guard-effect commit arm.
- Added the `hle.cpufastset` selector (26 assertions) and updated the runner EF0C0000 expectation and the parity gate.

## Task Commits

Each task was committed atomically:

1. **Task 1: End-to-end CpuFastSet decode, plan, and execute path** - `9df3d10e` (feat)
2. **Task 2: Guard, register-policy, and mask-0 unit coverage** - `0a2994fa` (test)

**Plan metadata:** `SUMMARY commit` (docs: complete plan)

## Files Created/Modified

- `src/cpu.c` - constants, planner enum/alias, stop-result mapping, planner, dispatch case, executor, executor case, and guard-effect commit arm
- `src/hle_services.h` - cpufastset planner tag changed from `none` to `cpufastset`; header vocabulary updated
- `include/gamebloke/gamebloke.h` - `GBL_CPU_STOP_HLE_CPUFASTSET_GUARD = 27`
- `runner/run.c` - `hle-cpufastset-guard` result token
- `tests/cpu_test.c` - `hle_prepare_arm_cpufastset`, seven tests, `hle.cpufastset` group; removed `test_hle_cpufastset_named_stop` and adjusted the `hle` group count
- `tests/runner_test.c` - EF0C0000 now expects `hle-cpufastset-guard`
- `tests/gates/test_hle_parity.py` - `cpufastset` planner entry and updated wrong-tag control

## Decisions Made

- Count 0 is a named terminal guard stop (not a continuing no-op), matching the Phase 53 CONTEXT decision and the BIOS Reference "aborted by the guard" wording.
- The guard evaluates the rounded, 32-bit-wrapped source span, so a low start or a wrapped rounded end both refuse before any read or write.
- `r3` is left unspecified: no register effect is emitted, and tests assert its seeded value is unchanged.
- The CpuSet planner/executor body was not refactored; the CpuFastSet executor duplicates the small loop to keep CpuSet byte-identical.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Corrected CPU_TEST_GROUP assertion counts**
- **Found during:** Task 1 and Task 2 verification
- **Issue:** The plan specified `CPU_TEST_GROUP("hle.cpufastset", 2u, ...)` (and `7u` after Task 2), but this harness's group count is the number of `test_case` assertions, not test functions. The `hle` group also needed `95u - 9u = 86u`, not `94u`, after removing the old named-stop test's nine assertions.
- **Fix:** Declared `hle` = 86u, Task 1 `hle.cpufastset` = 8u, and final `hle.cpufastset` = 26u so each TAP plan matches the emitted assertion count.
- **Files modified:** `tests/cpu_test.c`
- **Verification:** `build/ci/cpu_test hle.cpufastset` and `build/ci/cpu_test hle` both exit 0 with matching plans.
- **Committed in:** `9df3d10e` (Task 1) and `0a2994fa` (Task 2)

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** Correctness fix required to satisfy the plan's own "declared count equals emitted TAP plan" criterion; no behavior or scope change.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- CpuFastSet decode/planner/executor and its unit selector are in place; plans 53-02 through 53-04 can build the contract, owned synthetic ROM, runner evidence, and relocation check on this seam.
- CpuSet remains byte-identical: `hle` (86/86) and `hle.determinism` pass, and `gates.hle.parity.unit` passes with the new tag.
- The full `cmake --workflow --preset ci` lane remains the wave-merge/phase-gate check, not a per-task gate.

## Self-Check: PASSED
