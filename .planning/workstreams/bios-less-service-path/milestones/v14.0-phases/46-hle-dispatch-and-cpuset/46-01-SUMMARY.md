---
phase: 46-hle-dispatch-and-cpuset
plan: 01
subsystem: cpu-core
tags: [hle, swi, cpuset, arm7tdmi, dispatch, stop-reasons]

# Dependency graph
requires:
  - phase: 45-hle-contract-and-profile
    provides: contracts/hle-services.json cpuset identity and profiles/agb-hle.json hle:cpuset provider
provides:
  - gbl_machine_set_hle_services seam and gbl_machine.hle_service_mask
  - src/hle_services.h closed GBL_HLE_SERVICE_TABLE registry
  - Thumb DF0B and ARM EF0B0000 decode-time dispatch to a sequential HLE unit
  - GBL_CPU_STOP_UNSUPPORTED_HLE_SWI and GBL_CPU_STOP_HLE_CPUSET_GUARD vocabulary
  - gbl_bus_project_write_lane non-timing region write projector
  - cpu.hle test selector (setter refusal, Thumb/ARM copy, unsupported stop, condition no-op, mask-0 control)
affects: [46-02, 46-03, 46-04, 47]

actuals:
  tokens: 7862
  tasks: 2
  commits: 3
plan_head_before: 0e8500cb5919af2cc678edb25c50f22a72b92ce7
plan_head_after: 27a8924c4824fb1c88f5eb2eaf18832f8ef94795

tech-stack:
  added: []
  patterns:
    - "Decode-time SWI dispatch behind a per-machine mask (never exception entry)"
    - "Closed X-macro service registry with a contract parity gate"
    - "Non-timing region read/write projection for HLE memory effects"

key-files:
  created:
    - src/hle_services.h
  modified:
    - include/gamebloke/gamebloke.h
    - src/machine.c
    - src/bus.c
    - src/cpu.c
    - runner/run.c
    - tests/cpu_test.c
    - tests/core.cmake
    - tests/gates/core_mutation.cmake
    - tests/gates/mutation_objects.cmake
    - tests/inventory/ci.txt
    - tests/inventory/asan.txt

key-decisions:
  - "HLE dispatch replaces the SWI exception schedule at decode, so a registered service never enters SVC or vector 8"
  - "ARM service number is bits 23:16; Thumb service is the low byte (opcode & 0xFF)"
  - "Mask 0 is the unchanged no-BIOS path; a mask-on unregistered service is a terminal stop, never a BIOS fallback"
  - "The tracer slice copies exactly one 16-bit unit with no time charge; the fixed cycle policy and guard arrive in later plans"

patterns-established:
  - "Dispatch helper: mask 0 -> existing exception scheduler; registered -> sequential HLE unit; otherwise -> terminal HLE stop"
  - "HLE effects run in a named run-loop branch after the cycle charge and before the next fetch"
  - "Both exhaustive stop-reason switches gain the new values in the same commit as the enum"

requirements-completed: [HLE-04]

coverage:
  - id: D1
    description: "Thumb DF0B dispatches to cpuset, copies one 16-bit unit, and continues without vector 8 or SVC entry"
    requirement: HLE-04
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#cpu.hle (test_hle_thumb_cpuset_copy)"
        status: pass
    human_judgment: false
  - id: D2
    description: "ARM EF0B0000 dispatches via bits 23:16; EF00000B is an unsupported terminal stop; condition-false SWI is a no-op; mask 0 keeps SWI_NO_BIOS"
    requirement: HLE-04
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#cpu.hle (test_hle_arm_dispatch, test_hle_arm_unsupported_stop, test_hle_arm_condition_false_noop, test_hle_mask_zero_no_bios_control)"
        status: pass
    human_judgment: false
  - id: D3
    description: "The HLE mask setter refuses unknown bits without mutation and accepts zero"
    requirement: HLE-04
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#cpu.hle (test_hle_setter_refusal)"
        status: pass
    human_judgment: false

duration: 12min
completed: 2026-12-09
status: complete
---

# Phase 46 Plan 01: HLE Dispatch and CpuSet Summary

**Decode-time HLE dispatch for `cpuset`: Thumb DF0B and ARM EF0B0000 run a sequential 16-bit copy without SVC entry or vector 8, and an unregistered SWI stops as `unsupported-hle-swi`.**

## Performance

- **Duration:** 12 min
- **Started:** 2026-12-09T17:09:13Z
- **Completed:** 2026-12-09T17:21:02Z
- **Tasks:** 2
- **Files modified:** 12

## Accomplishments
- Added the additive public seam `gbl_machine_set_hle_services` with unknown-bit refusal and a reset-cleared `hle_service_mask`.
- Added the closed `GBL_HLE_SERVICE_TABLE` registry (`cpuset`, SWI 11, bit 0) in `src/hle_services.h`.
- Dispatched Thumb `DF0B` and ARM `EF0B0000` at decode to `GBL_CPU_UNIT_HLE_SWI`, which fetches the next instruction and copies one 16-bit unit through non-timing region projectors.
- Added `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI` / `GBL_CPU_STOP_HLE_CPUSET_GUARD` to both exhaustive stop-reason switches, with the runner tokens `unsupported-hle-swi` / `hle-cpuset-guard`.
- Added the `cpu.hle` selector with 28 assertions; the full `^cpu\.` suite (119 tests) passes.

## Task Commits

Each task was committed atomically:

1. **Task 1: HLE core seam and Thumb DF0B -> cpuset count-1 16-bit copy** - `2ada1f5` (feat)
2. **Task 2: ARM bits-23:16 dispatch, condition-false no-op, unsupported stop** - `98abab8` (test)
3. **Mutation-sandbox header fix** - `27a8924` (fix)

## Files Created/Modified
- `src/hle_services.h` - Closed X-macro HLE service registry.
- `include/gamebloke/gamebloke.h` - Mask macros, two stop values, machine field, setter and write-lane declarations.
- `src/machine.c` - Setter implementation and mask reset.
- `src/bus.c` - Public `gbl_bus_project_write_lane` non-timing region write projector.
- `src/cpu.c` - Dispatch helper, HLE unit kinds, copy executor, run-loop branch, terminal stop, stop-result mapping.
- `runner/run.c` - Exhaustive classifier cases for the two new stops.
- `tests/cpu_test.c` - `hle` group: setter refusal, Thumb/ARM copy, unsupported stop, condition no-op, mask-0 control.
- `tests/core.cmake` - Registers the `cpu.hle` selector.
- `tests/gates/core_mutation.cmake`, `tests/gates/mutation_objects.cmake` - Copy/hash `src/hle_services.h` in the mutation sandboxes.
- `tests/inventory/ci.txt`, `tests/inventory/asan.txt` - `cpu.hle` lane rows.

## Decisions Made
- ARM dispatch landed with the Task 1 commit because the shared dispatch helper and enum made a second edit to the same function unnecessary; Task 2's commit is tests only.
- The Thumb end-to-end case runs two units so `instructions == 2` while proving the SWI returns to the next instruction.
- The setter-refusal case lives in `cpu.hle` because the plan's threat model (T-46-01) requires that evidence there.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Mutation sandboxes did not copy the new core header**
- **Found during:** Full `cmake --build build/ci` after Task 2
- **Issue:** The semantic mutation controls compile `src/cpu.c` from a copied input set; `src/hle_services.h` was not copied or hashed, so the mutation-object preparation failed with `hle_services.h file not found`.
- **Fix:** Added `src/hle_services.h` to `gbl__mutation_identity` and to the bus/loader/cpu sandbox copy functions.
- **Files modified:** `tests/gates/core_mutation.cmake`, `tests/gates/mutation_objects.cmake`
- **Verification:** Full ci build prepares fresh objects; all 20 `cpu.nc.*`/`cpu.pos.clean` controls pass.
- **Committed in:** `27a8924`

**2. [Rule 2 - Missing Critical] Lane inventory rows for the new selector**
- **Found during:** Task 1 configure
- **Issue:** The configure-time inventory compare fails when a registered CTest test has no lane row; the plan's `files_modified` did not list the inventory files.
- **Fix:** Added `cpu.hle core,cpu,unit` in sorted position to `tests/inventory/ci.txt` and `tests/inventory/asan.txt` (hygiene registers no `cpu.*` tests).
- **Files modified:** `tests/inventory/ci.txt`, `tests/inventory/asan.txt`
- **Verification:** ci configure inventory compare passes.
- **Committed in:** `2ada1f5`

---

**Total deviations:** 2 auto-fixed (1 blocking, 1 missing critical)
**Impact on plan:** Both were required for the build and lane parity to stay green. No behavior scope creep.

## Issues Encountered
- Running `ctest` after a targeted build hit stale mutation-object identity (`reuse-identity-mismatch`); the default `cmake --build build/ci` target refreshes them. Not a code regression.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- The dispatch seam, registry, and `cpu.hle` selector are ready for Plan 02's CpuSet matrix (fill/width/count/guard/register effects) and Plan 03's runner mapping.
- `src/hle_services.h` must stay in the mutation input lists for any future core header.

## Self-Check: PASSED

- `src/hle_services.h` exists.
- Commits `2ada1f5`, `98abab8`, `27a8924` are ancestors of HEAD.
- `cpu.hle` reports `1..28` with 28 `ok` lines and exit 0.

---
*Phase: 46-hle-dispatch-and-cpuset*
*Completed: 2026-12-09*
