---
phase: 39-gate-hardening
plan: 01
subsystem: gates
tags: [ctest, python-unittest, mutation-control, owner-pin]
requires: []
provides:
  - gates.phase37.{arm,compare}.unit CTest registrations (ci lane)
  - tests/gates/python_gate_controls.py mutation-control driver
  - gates.python.nc.{broken_arm,broken_compare} and gates.python.pos.clean_copy
affects: [39-02, 39-04]
tech-stack:
  added: []
  patterns: [copy-mutate-run control driver with exact-count anchors]
key-files:
  created: [tests/gates/python_gate_controls.py]
  modified: [tests/gates/phase37_arm.py, tests/gates/test_phase37_arm.py, tests/ci_gates.cmake, tests/inventory/ci.txt]
decisions:
  - "LIVE_UNCHECKED gains tests/inventory/ci.txt; OWNER_FILES unchanged"
metrics:
  tasks: 2
status: complete
actuals:
  tasks: 2
  commits: 2
plan_head_before: 2a0f8ff
plan_head_after: 95526604198098949a5b72719a7f62846f5abffb
requirements-completed: [GATE-01]
---

# Phase 39 Plan 01: Gate unit tests in CTest with broken-gate controls Summary

The arm and compare Python unit tests now run as named ci-lane CTest tests listed in `tests/inventory/ci.txt`. A control driver proves a deliberately broken gate fails its own tests for a named reason, and the owner-pin guard no longer refuses `tests/inventory/ci.txt` drift.

## Commits

- bf7b37d: Task 1, registration, inventory rows, LIVE_UNCHECKED relaxation
- 9552660: Task 2, control driver and three control tests

## Task 1 evidence

- RED by name (before the production edit): `test_widening_guard`, `test_identical_tree_passes`, `test_ci_inventory_drift_passes_and_is_recorded`, `test_ci_inventory_drift_passes` printed FAIL/ERROR; the grep assertion exited 0.
- GREEN: 23 tests across arm and compare pass.
- `python3 -B tests/gates/phase37_arm.py preflight`: `preflight ok; 10 owner files checked; live-unchecked: AGENTS.md live differs, tests/inventory/ci.txt live differs`.
- CMakeLists.txt drift still refuses (`test_build_file_drift_refuses`, `test_cmakelists_is_the_build_relevant_negative_control`).
- A4: confirmed - selection and audio consumers pass with the new ci.txt rows (59/59 passed, run after both the Task 1 and Task 2 row additions).

## Task 2 evidence

RED then GREEN reason strings per case:

| Case | Identity mutation (RED) | Real mutation (GREEN) |
|---|---|---|
| broken_arm | `control: unexpectedly-passed`, exit 1 | `control broken_arm: ok` naming test_widening_guard and test_cmakelists_is_the_build_relevant_negative_control |
| broken_compare | `control: unexpectedly-passed`, exit 1 | `control broken_compare: ok` naming test_preview_rejects_result_masking_properties_on_selected_tests |

- `clean_copy` prints the targets it ran (`test_phase37_arm test_phase37_compare`) and `control clean_copy: ok`.
- Unknown case exits 2 with usage. An anchor not present (scratch copy with a bogus anchor) printed `mutate: no-match` and exited 3.
- `ctest -R '^gates\.'`: 5/5 passed.

### Real-lane demonstration (one-off, not committed)

With `build/ci` configured, the single `refuse("ci-test-result-masking-property", ...)` line in `tests/gates/phase37_compare.py` was changed to `pass`. `ctest -R '^gates\.phase37\.compare\.unit$'` exited 8 (red) and failed `test_preview_rejects_result_masking_properties_on_selected_tests` (four subTests: WILL_FAIL, PASS_REGULAR_EXPRESSION, SKIP_REGULAR_EXPRESSION, SKIP_RETURN_CODE). After `git checkout -- tests/gates/phase37_compare.py` the same ctest exited 0, and `git diff --quiet -- tests/gates/phase37_compare.py` passes.

## Skipped checks

- Full ci lane and `CI required` hosted run were not executed in this plan; only the `gates.*` group and the phase10-15 selection and audio exclusion consumers were run locally.
- The post-junit inventory check (`scripts/check-junit.sh`) was not run; the configure-time inventory compare and sortedness check passed.

## Deviations from Plan

None - plan executed as written. The comment on `LIVE_UNCHECKED` spans several lines but the assignment itself is a single physical line, as required by the broken_arm anchor.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

Files tests/gates/python_gate_controls.py and this SUMMARY exist; commits bf7b37d and 9552660 are on the branch.
