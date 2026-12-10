---
phase: 46-hle-dispatch-and-cpuset
plan: 02
subsystem: cpu-core
tags: [hle, cpuset, arm7tdmi, guard, cycle-policy, determinism]

# Dependency graph
requires:
  - phase: 46-hle-dispatch-and-cpuset (Plan 01)
    provides: decode-time HLE dispatch, GBL_CPU_UNIT_HLE_SWI, region read/write-lane projectors, stop vocabulary
provides:
  - Full CpuSet copy/fill planner and executor with the documented control-word decode
  - BIOS/unused-region source guard with terminal GBL_CPU_STOP_HLE_CPUSET_GUARD and Z
  - Count-0 continuing Z-setting no-op and the r3=0x170 / addressing-mode r0/r1 effects
  - Project-selected fixed cycle policy (4 + count x 1|2) charged once via gbl_bus_internal
  - cpu.hle matrix (75 assertions) and cpu.hle.determinism digest selectors
affects: [46-03, 46-04, 47]

actuals:
  tokens: 11550
  tasks: 3
  commits: 4
  plan_head_before: 38fdb8c83452e6c87cca5359952ca9df1e058937
  plan_head_after: 3c302682947f43725f06f49867462a8f57aa37cf

tech-stack:
  added: []
  patterns:
    - "Plan-at-decode / execute-after-preflight split for HLE memory effects"
    - "Project-selected cycle policy in a dedicated uint64_t field, preflighted and charged exactly once"
    - "Bounded FNV-1a digest selector for fresh-process determinism"

key-files:
  created: []
  modified:
    - src/cpu.c
    - tests/cpu_test.c
    - tests/core.cmake
    - tests/inventory/ci.txt
    - tests/inventory/asan.txt
    - tests/gates/phase41_measure.py
    - tests/gates/test_phase41_measure.py

key-decisions:
  - "Count 0 is a continuing Z-setting no-op that charges dispatch only, never a terminal stop"
  - "The source guard stops terminally at the SWI PC with 0 cycles/instructions, Z set, and no writes"
  - "r3=0x170 only on successful transfers; 16-bit leaves r0/r1 unchanged (project-selected) while 32-bit advances them (fill r0 += 4)"
  - "The 4 + count x (1|2) cycle policy is project-selected, not hardware timing, and charged once through gbl_bus_internal"
  - "The matrix lives in cpu.hle; the fresh-process digest lives in cpu.hle.determinism"

requirements-completed: [HLE-05, HLE-06]

coverage:
  - id: D1
    description: "CpuSet copy/fill over 16-bit and 32-bit units with the documented count/fill/width control bits, odd counts, ignored bits, align-down, and ascending-order overlap"
    requirement: HLE-05
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#cpu.hle (test_hle_cpuset_16bit_copy, 32bit_copy, 16bit_fill, 32bit_fill, ignored_bits, unaligned, overlap)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Source guard (start and wrapped end below 0x02000000) writes nothing and stops terminally; count 0 continues with Z; r3=0x170, r2/flags preserved, r0/r1 addressing-mode rule, no SVC/vector"
    requirement: HLE-05
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#cpu.hle (test_hle_cpuset_count_zero, guard_start, guard_end, mode_effects)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Fixed cycle policy charged exactly once and preflighted; a too-small budget refuses before any write; mask 0 keeps the no-BIOS stop at 15 cycles / one instruction"
    requirement: HLE-06
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#cpu.hle (test_hle_cpuset_cycle_budget, test_hle_no_bios_control_image) and the internal-cycle assertions"
        status: pass
    human_judgment: false
  - id: D4
    description: "Bounded deterministic digest selector (trace, cycles, instructions, mailbox, destination) with a one-source-byte mutation twin"
    requirement: HLE-06
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#cpu.hle.determinism (hle.determinism / hle.determinism.mutated)"
        status: pass
    human_judgment: false

duration: 29min
completed: 2026-12-09
status: complete
---

# Phase 46 Plan 02: HLE CpuSet Semantics Summary

**The `hle:cpuset` handler now copies and fills 16/32-bit units under the full control word, guards the BIOS region before any write, applies the documented register/mode effects, and charges a fixed project-selected cycle policy exactly once — while mask 0 keeps the no-BIOS path byte-identical.**

## Performance

- **Duration:** 29 min
- **Started:** 2026-12-09T17:27:44Z
- **Completed:** 2026-12-09T17:57:00Z
- **Tasks:** 3
- **Files modified:** 7

## Accomplishments

- Decoded the CpuSet control word (count bits 0-20, fill bit 24, 32-bit bit 26; bits 21-23/25/27-31 ignored) and planned copy/fill over 16/32-bit units with align-down and ascending unit order.
- Added the source guard (start and unsigned-wrapped end below `0x02000000`) as a terminal stop with 0 cycles/instructions, Z set, and no destination writes, plus the count-0 continuing no-op with Z.
- Scheduled the successful-transfer effects: `r3 = 0x170`, r2/flags preserved, 16-bit r0/r1 unchanged, 32-bit r0/r1 advanced (fill `r0 += 4`), with no SVC entry or vector 8.
- Integrated the project-selected `4 + count x (1|2)` policy into unit cost, time operations, and preflight, and charged it once through `gbl_bus_internal`.
- Pinned the `cpu.hle` matrix (75 assertions) and added `cpu.hle.determinism` plus the mutation twin selector.

## Task Commits

Each task was committed atomically:

1. **Tasks 1-3: CpuSet transfer/guard/register/cycle semantics and matrix** - `9c4e54e` (feat)
2. **Task 3: determinism selector registration and lane rows** - `cafa293` (test)
3. **T-46-05: cycle-budget refusal test and separate trace digest** - `59a5750` (test)
4. **Plan 01 regression: Phase 41 stop table parity** - `3c30268` (fix)

Tasks 1-3 share one planner/executor function and were committed together; see Deviations.

## Files Created/Modified

- `src/cpu.c` - `gbl_hle_plan`, full CpuSet planner/executor, guard, register/status effects, `hle_internal_cycles`, stop-reason routing, cycle charge.
- `tests/cpu_test.c` - 75-assertion `cpu.hle` matrix and the `hle.determinism` / `hle.determinism.mutated` digest selectors.
- `tests/core.cmake` - Registers `cpu.hle.determinism`.
- `tests/inventory/ci.txt`, `tests/inventory/asan.txt` - `cpu.hle.determinism` lane rows.
- `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py` - stop table parity with the two new HLE stops.

## Decisions Made

- Count 0 is a continuing no-op (Z set, dispatch-only charge), not a terminal stop, per D-04/A3.
- The guard is planned before any effect and stops at the SWI PC with Z set and no writes.
- `r3 = 0x170` only on success; 16-bit fill/copy leave r0/r1 unchanged and 32-bit transfers advance them (project-selected for the unmeasured paths).
- The cycle constants are project-selected and charged once through the canonical time authority.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Lane inventory rows for the new selector**
- **Found during:** Task 3 configure
- **Issue:** The configure-time inventory compare fails when a registered CTest has no lane row; `files_modified` did not list the inventories.
- **Fix:** Added `cpu.hle.determinism core,cpu,unit` to `tests/inventory/ci.txt` and `asan.txt`.
- **Committed in:** `cafa293`

**2. [Rule 2 - Missing Critical] Cycle-budget refusal evidence (T-46-05)**
- **Found during:** threat-model review
- **Issue:** The threat register requires that a too-small budget return TIMEOUT with no partial writes, but no matrix case pinned it.
- **Fix:** Added `test_hle_cpuset_cycle_budget`, which runs a count-2 copy with a 5-cycle budget and asserts TIMEOUT, zero cycles/instructions, and an unchanged destination.
- **Committed in:** `59a5750`

**3. [Rule 3 - Blocking] Phase 41 stop-table parity broke with the Plan 01 enum append**
- **Found during:** full `ctest` verification
- **Issue:** Plan 46-01 appended stops 17/18 to `gbl_cpu_stop_reason`, but `tests/gates/phase41_measure.py` still pinned a 17-entry table, failing `gates.phase41.measure.unit`.
- **Fix:** Added `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI` (17) and `GBL_CPU_STOP_HLE_CPUSET_GUARD` (18) to the measure table and updated the header-parity assertion to 19.
- **Verification:** `gates.phase41.measure.unit` passes.
- **Committed in:** `3c30268`

### Process Deviation

- **Consolidated task commits:** Tasks 1-3 all modify the same `gbl_cpu_plan_cpuset`/executor and are not independently buildable; they were committed as one implementation commit (`9c4e54e`) plus the selector registration (`cafa293`) and the cycle-budget test (`59a5750`) rather than three strictly per-task commits.

---

**Total deviations:** 3 auto-fixed (2 missing critical, 1 blocking) + 1 process note
**Impact on plan:** No scope creep; the auto-fixes are required for CI parity and threat-model evidence.

## Issues Encountered

- The full `ctest -LE '^post$'` run surfaced three pre-existing failures unrelated to this plan: `gates.phase44.trace.unit` (Phase 45 rows inserted between its hardcoded neighbors) and `hygiene.tree` (absolute home paths committed in Phase 45 plans). Both are confirmed on the base commit and recorded in `deferred-items.md`; `gates.phase41.measure.unit` was a Plan 01 regression fixed here.
- Mutation controls fail with `reuse-identity-mismatch` if `tests/cpu_test.c` changes after the build's mutation-object preparation; run the default `cmake --build build/ci` (not just the `cpu_test` target) before the full suite. Not a code defect.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 03 can map the profile `bios_provider` to the mask and add the two named stop classifications; the CpuSet semantics and stops are pinned.
- Plan 04 can build the fresh-process gate on the `cpu.hle.determinism` / `hle.determinism.mutated` selectors; the printed digest includes the trace digest, cycles, instructions, mailbox, and destination.

---
*Phase: 46-hle-dispatch-and-cpuset*
*Completed: 2026-12-09*

## Self-Check: PASSED

- `46-02-SUMMARY.md` exists.
- `deferred-items.md` exists.
- Commits `9c4e54e`, `cafa293`, `59a5750`, `3c30268` are ancestors of HEAD.
- `cpu.hle` reports `1..75` with 75 `ok` lines and exit 0; `cpu.hle.determinism` prints a stable digest.
