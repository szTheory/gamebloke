---
phase: 39-gate-hardening
plan: 02
subsystem: gates
tags: [fresh-clone, private-evidence, guard, python-unittest]
requires: [39-01]
provides:
  - require_private_evidence choke-point guard in phase37_arm.py and phase37_compare.py
  - gates.phase37.fresh_clone.unit CTest registration (ci lane)
affects: [39-04]
key-files:
  created: [tests/gates/test_phase37_fresh_clone.py]
  modified: [tests/gates/phase37_arm.py, tests/gates/phase37_compare.py, tests/gates/test_phase37_arm.py, tests/gates/test_phase37_compare.py, tests/gates/python_gate_controls.py, tests/ci_gates.cmake, tests/inventory/ci.txt]
decisions:
  - "Exit 2 plus token private-evidence-missing is the single documented fresh-clone result; lane stays guard-free"
metrics:
  tasks: 3
status: complete
actuals:
  tasks: 3
  commits: 3
plan_head_before: 51a3d4dae75657a1712cf1f8629cd2eb3d8ca039
plan_head_after: fd1384424c52cc69955b391ee1f05ee746c87b60
requirements-completed: [GATE-03]
---

# Phase 39 Plan 02: Fresh-clone refusal for private-dependent gates Summary

Every Phase 37 arm and compare command that needs ignored `private/` evidence, plus `scripts/verify-phase37-fast.sh`, now exits 2 on a tree without it, with `private-evidence-missing` and `local-only` on stderr, empty stdout, no traceback, and no `private/` or `build/` created. The contract runs in CTest as `gates.phase37.fresh_clone.unit`.

## Commits

- dbb9f23: Task 1 (RED), contract tests
- dccf097: Task 2 (GREEN), guard, classification constants, leaked-error handler
- fd13844: Task 3, ci registration, inventory row, clean_copy target

## Evidence

- RED by name (Task 1): test_every_dependent_command_refuses_without_private (9 of 10 rows failed; only `arm preflight` already met the contract), test_every_subcommand_is_classified, test_lane_stays_guard_free, test_arm_guard_refuses_missing_private, test_compare_guard_refuses_missing_private. 19 failures/errors; existing tests unaffected. No production file touched in the RED commit.
- GREEN: 35 tests across fresh_clone, arm, compare pass. `phase37_arm.py self-test` passes; `preflight` prints `preflight ok; 10 owner files checked`.
- `ctest -R '^gates\.'`: 6/6 passed; inventory rows (6) equal registered gates.* tests; ci.txt sorted. phase10-15 selection and audio exclusion consumers: 59/59 passed. `python_gate_controls.py --case clean_copy` ran all three modules and passed.
- `lane` is in PRIVATE_FREE_COMMANDS; test_lane_stays_guard_free proves a refusing guard does not stop `lane` but does stop `admitted`.
- phase35_benchmark.py, phase36_profile.py, CMakeLists.txt untouched.

## Skipped checks

- Full ci lane and hosted `CI required` were not run; only the `gates.*` group and phase10-15 selection and audio exclusion consumers.
- `scripts/check-junit.sh` post-junit inventory check was not run.
- The guard-disabled lane controls (broken_guard, broken_compare_guard) and the docs/verification.md section are Plan 04 by design; the function-level tests they will key on exist.

## Deviations from Plan

None - plan executed as written. (Minor: the first sed attempt for Task 3 edits failed on BSD sed; redone with Python before any commit, no effect on results.)

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

tests/gates/test_phase37_fresh_clone.py exists; commits dbb9f23, dccf097, fd13844 are on the branch.
