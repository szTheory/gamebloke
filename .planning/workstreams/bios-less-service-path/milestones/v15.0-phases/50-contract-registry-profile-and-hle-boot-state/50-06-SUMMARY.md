---
phase: 50-contract-registry-profile-and-hle-boot-state
plan: 06
subsystem: machine-boot-state
tags: [hle, boot-state, machine-api, runner, parity, reset]

# Dependency graph
requires:
  - phase: 50-contract-registry-profile-and-hle-boot-state
    plan: 05
    provides: pinned profile bios_boot_state values and the boot-state doc table
provides:
  - five GBL_HLE_BOOT_* C constants and gbl_machine_apply_hle_boot_state
  - the runner apply call after a nonzero mask install (hle-boot-state-refused)
  - cpu.boot_state selector covering apply, guard, reset/re-apply, mailbox
  - C-constant-to-profile boot-state parity in gates.hle.parity.unit
affects: [51, 52, 53, 54]

actuals:
  tokens: 3778
  tasks: 3
  commits: 3

plan_head_before: f6b787d168edb5ac7ada928ae8a2efd189217335
plan_head_after: 6d2b29bfea5d6eae909869bbf94d85fa47317c03

tech-stack:
  added: []
  patterns:
    - an explicit apply seam with a fresh-reset guard keeps mask-only unit tests and the mask-0 path unchanged
    - the runner applies the boot state only when the installed mask is nonzero
    - a hermetic Python gate pins C boot constants to the profile object with mutation negatives

key-files:
  created: []
  modified:
    - include/gamebloke/gamebloke.h
    - src/machine.c
    - runner/run.c
    - tests/cpu_test.c
    - tests/core.cmake
    - tests/inventory/ci.txt
    - tests/gates/test_hle_parity.py

key-decisions:
  - "The boot state is applied by an explicit gbl_machine_apply_hle_boot_state, never as a side effect of gbl_machine_set_hle_services, so low-level CPU tests that set only the mask keep their state."
  - "The apply refuses a null, uninitialized, clocked (master_cycles != 0), or already-retired machine without mutation, pinning the reset/ROM-load window."
  - "The runner calls the apply only when the installed mask is nonzero, so the mask-0 no-BIOS path is untouched."
  - "The parity gate parses the five C constants and the profile bios_boot_state object, requiring equal values and zero flag-word and handler-pointer values."

patterns-established:
  - "A project-selected boot contract lands as explicit constants, a guarded apply seam, a runner call site, a selector, and a C-to-profile parity control."

requirements-completed: [HLE-13]

coverage:
  - id: D1
    description: "Five GBL_HLE_BOOT_* constants and gbl_machine_apply_hle_boot_state write the three SP banks and zero the flag word and handler pointer on a fresh machine, refusing a clocked or retired machine without mutation."
    requirement: HLE-13
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^(cpu\\.boot_state|cpu\\.hle)$'"
        status: pass
    human_judgment: false
  - id: D2
    description: "The runner applies the boot state once after a nonzero mask install and skips it for a zero mask; the mask-0 no-BIOS path is unchanged."
    requirement: HLE-13
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^(hle\\.runner\\.cpuset|cpu\\.boot_state)$'"
        status: pass
    human_judgment: false
  - id: D3
    description: "gates.hle.parity.unit pins the five C boot-state constants to the profile bios_boot_state values and the zero words, with mutation negatives."
    requirement: HLE-13
    verification:
      - kind: gate
        ref: "ctest --test-dir build/ci -R '^(gates\\.hle\\.parity\\.unit|cpu\\.boot_state)$'"
        status: pass
    human_judgment: false

duration: 8min
completed: 2026-12-10
status: complete
---

# Phase 50 Plan 06: HLE Boot-State Apply Seam Summary

**Explicit project-selected BIOS boot state applied once after a nonzero mask install, proven across apply, guard, reset/re-apply, mailbox, and C-to-profile parity**

## Performance

- **Duration:** 8 min
- **Tasks:** 3
- **Files modified:** 7
- **Commits:** 3

## Accomplishments

- Added `GBL_HLE_BOOT_SP_IRQ`, `_SP_SVC`, `_SP_USR`, `_FLAG_WORD_ADDRESS`, and `_HANDLER_POINTER_ADDRESS` plus the `gbl_machine_apply_hle_boot_state` declaration.
- Implemented the apply seam: it writes the User/System, IRQ, and SVC stack pointers and explicitly zeroes IWRAM `0x03007FF8`-`0x03007FFF`, refusing a null, uninitialized, clocked, or retired machine without mutation. The mask setter and reset are unchanged.
- Called the apply from the runner only after a successful nonzero mask install, mapping a refusal to `GBL_RUNNER_HARNESS_FAIL` / `hle-boot-state-refused` / `not-started` with the standard cleanup. A zero mask skips it.
- Added the `cpu.boot_state` selector (apply, guard, reset/re-apply, mailbox preservation), registered it in `tests/core.cmake`, and added `cpu.boot_state core,cpu,unit` to the ci inventory in sorted order.
- Extended `tests/gates/test_hle_parity.py` with `check_boot_state_parity` and positive plus mutation negatives, keeping the service-table, mask-bit, and cpuset r3 checks.

## Task Commits

1. **Task 1: Boot-state constants and the explicit apply API** - `e1d996bb` (feat)
2. **Task 2: Runner apply call and the cpu.boot_state selector** - `c23475b3` (feat)
3. **Task 3: C constants to profile boot-state parity** - `6d2b29bf` (test)

## Files Created/Modified

- `include/gamebloke/gamebloke.h` - five `GBL_HLE_BOOT_*` macros and the apply declaration.
- `src/machine.c` - `gbl_machine_apply_hle_boot_state` with the fresh-reset guard.
- `runner/run.c` - apply call after a nonzero mask install with the `hle-boot-state-refused` harness failure.
- `tests/cpu_test.c` - four `boot_state` test functions and the group entry.
- `tests/core.cmake` - `boot_state` added to the selector list.
- `tests/inventory/ci.txt` - `cpu.boot_state core,cpu,unit` in sorted order.
- `tests/gates/test_hle_parity.py` - boot-state constant/profile parity and negatives.

## Decisions Made

- The apply is explicit, not a setter side effect, preserving mask-only unit tests.
- The guard uses `retired_instructions == 0 && master_cycles == 0` to pin the reset/ROM-load window.
- The runner gates the apply on `hle_mask != 0u`, keeping the mask-0 path byte-identical.
- The parity gate parses profile address strings with `int(value, 0)` and requires both word values to be zero.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Verification

- Focused task verify 1: `cpu.hle` and `cpu.hle.determinism` passed (7/7 in the filtered run).
- Focused task verify 2: `hle.runner.cpuset`, `cpu.hle`, and `cpu.boot_state` passed (8/8 in the filtered run).
- Focused task verify 3: `gates.hle.parity.unit` and `cpu.boot_state` passed (7/7 in the filtered run).
- Canonical `cmake --workflow --preset ci` exited 0: `junit.xml` reports 1328 tests, 0 failures, 0 errors, 726 allowed diagnostics skips; the inventory post step reports expected 1328, ran 602, skipped 726.
- The mask setter does not call the apply, and `cpu.hle` (mask-only unit tests) stayed green; the runner's no-HLE control in `hle.runner.cpuset` stayed green, proving the mask-0 path skips the apply.

## Threat Model

- T-50-08 mitigated: the apply guards on `retired_instructions == 0` and `master_cycles == 0`, the runner calls it only after ROM load and a nonzero mask install, and the setter never applies it.
- T-50-09 mitigated: the apply writes only `0x03007FF8` and `0x03007FFC`; `cpu.boot_state` asserts the guest mailbox bytes at `0x03007FC0` and `0x03007FD3` are unchanged.

## Next Phase Readiness

- The boot-state apply seam and reset/re-apply sequence are proven, so Phase 51 can build the IRQ trampoline on the zero-handler named-stop policy.
- The C constants and profile values are pinned together, so later phases cannot drift one without failing `gates.hle.parity.unit`.

---
*Phase: 50-contract-registry-profile-and-hle-boot-state*
*Completed: 2026-12-10*

## Self-Check: PASSED

- All seven modified files and this SUMMARY exist.
- Task commits `e1d996bb`, `c23475b3`, and `6d2b29bf` are ancestors of HEAD.
- Full `cmake --workflow --preset ci` passed with 1328 tests and 0 failures.
