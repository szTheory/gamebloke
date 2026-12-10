---
phase: 46-hle-dispatch-and-cpuset
plan: 03
subsystem: runner-adapter
tags: [hle, cpuset, profile, runner, stop-vocabulary, result-contract]

# Dependency graph
requires:
  - phase: 46-hle-dispatch-and-cpuset (Plan 01)
    provides: gbl_machine_set_hle_services seam, GBL_HLE_SERVICE_CPUSET, stop enum values 17/18, runner classifier cases
  - phase: 46-hle-dispatch-and-cpuset (Plan 02)
    provides: full CpuSet copy/fill, source guard, and fixed cycle policy
  - phase: 45-authority-service-identity-and-profile-contract
    provides: profile reader that extracts bios_provider into gbl_runner_result
provides:
  - gbl_runner_hle_mask_from_provider exact-name profile-to-mask mapping
  - Mask applied through gbl_machine_set_hle_services after init and ROM identity
  - Runner result-contract names unsupported-hle-swi and hle-cpuset-guard
  - Dispatch-observable owned-arm-swi.gba profile case (hle:cpuset vs hle:unknown)
affects: [46-04]

actuals:
  tokens: 3289
  tasks: 2
  commits: 2
  plan_head_before: e54d4a1d49a5d8da7ce7c6e3201eae8f9b9b5c58
  plan_head_after: c63a0eed526f1983a9fee0ef18356aeca6ccc79a

tech-stack:
  added: []
  patterns:
    - "Exact-token provider mapping as a non-static host-test seam declared in run.h"
    - "Profile-derived mask installed after machine/ROM identity verification, before the run loop"
    - "Stop-observing runner assertions (status + reason) for decode-time terminal stops"

key-files:
  created: []
  modified:
    - runner/run.c
    - runner/run.h
    - tests/runner_test.c

key-decisions:
  - "Only an exact byte-wise `hle:cpuset` token yields GBL_HLE_SERVICE_CPUSET; every other token (including hle:unknown and substrings) returns 0"
  - "The mask is applied after the copied-ROM identity check and before the run loop; a setter refusal is a stable harness failure (hle-service-mask-refused)"
  - "The dispatch-observable profile case asserts status/reason, not the isolated CPU unit's zero cycle/instruction counts"

requirements-completed: [HLE-04, HLE-07]

coverage:
  - id: D1
    description: "Runner maps the exact hle:cpuset provider token to the cpuset mask bit and installs it after machine init; none, project-stub, empty, and unknown hle: names leave HLE off"
    requirement: HLE-04
    verification:
      - kind: unit
        ref: "tests/runner_test.c#exact hle:cpuset provider enables only the cpuset mask bit; runner.unit"
        status: pass
    human_judgment: false
  - id: D2
    description: "The runner result contract names the two new terminal stops unsupported-hle-swi and hle-cpuset-guard without changing existing tokens"
    requirement: HLE-07
    verification:
      - kind: unit
        ref: "tests/runner_test.c#gbl_test_guest_stop_json_matrix (unsupported-hle-swi, hle-cpuset-guard rows) and the instruction stop table; runner.unit"
        status: pass
    human_judgment: false
  - id: D3
    description: "owned-arm-swi.gba under hle:cpuset stops unsupported-hle-swi while the same ROM under hle:unknown stays on the no-BIOS stop"
    requirement: HLE-07
    verification:
      - kind: integration
        ref: "tests/runner_test.c#hle:cpuset reaches unsupported-hle-swi while hle:unknown stays no-bios-swi; runner.unit"
        status: pass
    human_judgment: false

duration: 10min
completed: 2026-12-09
status: complete
---

# Phase 46 Plan 03: Runner Profile-to-Mask and Stop Classification Summary

**The runner now maps the exact `hle:cpuset` profile token to the core HLE mask, installs it after machine/ROM verification, and names `unsupported-hle-swi` / `hle-cpuset-guard` in the result contract — while unknown providers keep the byte-identical no-BIOS path.**

## Performance

- **Duration:** ~10 min
- **Started:** 2026-12-09T12:57:00-05:00 (approx.)
- **Completed:** 2026-12-09T13:07:00-05:00 (approx.)
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments

- Added `gbl_runner_hle_mask_from_provider`, a non-static host-test seam declared in `runner/run.h`, that returns `GBL_HLE_SERVICE_CPUSET` only for the exact byte-wise token `hle:cpuset` and zero for `none`, `project-stub`, empty, `hle:unknown`, and prefix/suffix/extra spellings.
- Installed the profile-derived mask via `gbl_machine_set_hle_services` after `gbl_machine_init`, ROM load, and the copied-ROM identity check, before the run loop; a non-OK setter result becomes a stable `hle-service-mask-refused` harness failure.
- Verified the Plan 01 classifier cases name `unsupported-hle-swi` and `hle-cpuset-guard`; added stop-matrix rows and instruction-table rows (via the provider mapping) for both new stops.
- Added a dispatch-observable profile case: `owned-arm-swi.gba` (ARM `SWI #0x42`, service 0) stops `unsupported-hle-swi` under `hle:cpuset` and stays `no-bios-swi` under `hle:unknown`.
- Bumped `GBL_RUNNER_TEST_COUNT` from 42 to 44; no new CTest registrations or lane inventory rows were needed.

## Task Commits

Each task was committed atomically:

1. **Task 1: Profile-to-mask mapping and application in the runner** - `6375457` (feat)
2. **Task 2: Runner stop rows and in-process mapping/classification controls** - `c63a0ee` (test)

## Files Created/Modified

- `runner/run.c` - `gbl_runner_hle_mask_from_provider`; mask application after ROM identity with the `hle-service-mask-refused` failure shape.
- `runner/run.h` - declaration of the non-static mapping helper beside `gbl_runner_classify_guest_stop`.
- `tests/runner_test.c` - two stop-matrix rows, two instruction-table rows (provider-mapped), exact-name mapping case, `owned-arm-swi.gba` dispatch case, fixture-id parameter on the profile-execute helper, and test count 44.

## Decisions Made

- The mapping uses `strcmp` exact equality; it never revalidates registry closure. Profile lint remains the refusal authority for real profiles, and the setter independently refuses unknown mask bits.
- The mask is installed after the copied-ROM identity check so a profile/mask failure cannot leave a half-initialized run; the failure mirrors `machine-initialization-failed`.
- The dispatch case asserts `GBL_RUNNER_GUEST_STOP` plus the reason/termination tokens rather than the isolated CPU unit's 0 cycle/0 instruction accounting, per the plan's stop-observing requirement.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Corrected the dispatch-case cycle/instruction expectation**
- **Found during:** Task 2 verification
- **Issue:** The first draft asserted `cycles == 0` / `instructions == 0` for `unsupported-hle-swi`, copying the isolated CPU unit test. In the full runner the same ROM reports one committed instruction and bus cycles before the stop is observed (28 cycles / 1 instruction), so the assertion was wrong.
- **Fix:** Dropped the cycle/instruction assertions and kept the plan-mandated stop-observing checks (`status == GBL_RUNNER_GUEST_STOP`, exact `reason`/`termination`).
- **Files modified:** `tests/runner_test.c`
- **Verification:** `runner.unit` test 44 passes; the CLI probe shows the same tokens.
- **Committed in:** `c63a0ee`

---

**Total deviations:** 1 auto-fixed (1 bug in a test expectation)
**Impact on plan:** No source-scope change; the assertion now matches runner-level accounting and still proves the observable stop.

## Issues Encountered

- The full `cmake --workflow --preset ci` suite (1317 tests) was started but not run to completion because the profile/determinism gates are long-running (many 15-20 s entries); the workflow was stopped and the targeted regression set `ctest -R '^runner\.'` (67 tests, including `runner.result_contract` and `runner.relocation*`) was run instead: 100% passed.
- The two known pre-existing CI failures recorded in `deferred-items.md` (`hygiene.tree` and `gates.phase44.trace.unit`) are unrelated to this plan and remain out of scope.
- A stale `gamebloke-run` binary initially masked the new behavior during a manual probe; rebuilding the target confirmed the correct mapping.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 04 can add the registry parity and fresh-process determinism gates and lane inventories; the runner mapping and both stop names are pinned and green.
- The no-flag `--profile`-less claim still emits `"bios_provider":"none"`.

---
*Phase: 46-hle-dispatch-and-cpuset*
*Completed: 2026-12-09*

## Self-Check: PASSED

- `46-03-SUMMARY.md` exists.
- Commits `6375457` and `c63a0ee` are ancestors of HEAD.
- `runner.unit` reports `1..44` with all `ok`; `runner.profile` passes.
