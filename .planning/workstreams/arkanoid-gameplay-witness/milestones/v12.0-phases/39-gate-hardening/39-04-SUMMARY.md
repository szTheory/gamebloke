---
phase: 39-gate-hardening
plan: 04
subsystem: gates
tags: [ci-lane, mutation-controls, fresh-clone, phase-gate]
requires: [39-03]
provides:
  - "gates.phase37.receipts.unit plus four guard/validate controls registered in the ci lane and inventory"
  - "docs/verification.md section Local-only gate evidence"
  - "Phase 39 gate evidence (workflow, fast route, shared-clone probe)"
affects: []
key-files:
  modified: [tests/gates/python_gate_controls.py, tests/ci_gates.cmake, tests/inventory/ci.txt, docs/verification.md]
decisions:
  - "Phase 39 plan files use repo-relative @refs so the hygiene home-path gate passes"
metrics:
  tasks: 2
status: complete
actuals:
  tokens: 14000
  tasks: 2
  commits: 3
plan_head_before: e9d7349
plan_head_after: ccc4798c76299b8f73d247b3a7e8625086309a13
requirements-completed: [GATE-02, GATE-01, GATE-03]
---

# Phase 39 Plan 04: Controls registration and phase gate Summary

The receipts unit module and four new mutation controls (broken_guard, broken_compare_guard, broken_validate_schema, broken_validate_stale) now run in the ci lane (11 `gates.*` tests, equal to the 11 inventory rows), the fresh-clone result and `validate` are documented, and the full local ci workflow, the Phase 37 fast route and an independent shared-clone probe all pass.

## Commits

- f11f71f: Task 1 (CASES rows, registrations, inventory rows, docs section)
- 2a4fe3d: Task 2 fix (plan files, home-path hygiene; see Deviations)
- ccc4798: Task 2 (39-VALIDATION.md update)

(The SUMMARY/state commit follows and is not counted.)

## Controls: RED then GREEN (by reason string)

| Case | Identity replacement | Real replacement |
|---|---|---|
| broken_guard | `control: unexpectedly-passed` | `control broken_guard: ok` (fails test_every_dependent_command_refuses_without_private, test_arm_guard_refuses_missing_private) |
| broken_compare_guard | `control: unexpectedly-passed` | `control broken_compare_guard: ok` (fails test_compare_guard_refuses_missing_private) |
| broken_validate_schema | `control: unexpectedly-passed` | `control broken_validate_schema: ok` (fails test_wrong_schema_each_kind_pair_rejected) |
| broken_validate_stale | `control: unexpectedly-passed` | `control broken_validate_stale: ok` (fails test_stale_retained_report_bytes_rejected) |

clean_copy (now including test_phase37_receipts), broken_arm and broken_compare still pass. `ctest -R '^gates\.'`: 11/11 passed, equal to 11 inventory rows. The phase10-15 selection and audio.guest.local-exclusion tests passed (59/59).

## Phase gate evidence

| Step | Result | Wall-clock |
|---|---|---|
| Four unit modules (arm, compare, receipts, fresh_clone) | 53 tests OK | under 1 s |
| `cmake --workflow --preset ci`, first run | exit 8: `hygiene.tree` failed on home paths in the phase 39 PLAN files (not a code defect; fixed, see Deviations) | 128 s |
| `cmake --workflow --preset ci`, after fix | exit 0; `inventory: expected 1292, ran 566, skipped 726 (allowed 726)`; no missing/extra/failed/skipped-not-allowed finding; the 11 gates.* tests passed; `signature.owner_local` skipped (allowed, owner-local) | 135 s |
| `sh scripts/verify-phase37-fast.sh` | exit 0; admitted route passed, canonical total 145.3 s against a 1200 s deadline | 146 s |
| Shared clone (`git clone --shared`, no private/) | arm preflight, arm measure-cost, compare collect, compare ci-selector-check, verify-phase37-fast.sh: each exit 2 with `private-evidence-missing`, no Traceback; `private/` absent afterwards | seconds |
| Shared clone, `lane --receipt /nonexistent-outside/lane.json` | exit 2 with `unsafe-receipt-path`, no `private-evidence-missing` (lane stays guard-free) | - |
| Shared clone, `self-test` | exit 0 | - |
| Shared clone, `validate --kind lane` on a one-character `{` receipt | exit 2 with `report-malformed`, no `private-evidence-missing`, no Traceback | - |
| Shared clone, four unit modules | 53 tests OK | under 1 s |

Observed Phase 35/36 codes on a fresh clone (documented as out of scope): `phase36_profile.py candidate` and `preflight` exit with `unsafe-input-path`; `phase35_benchmark.py validate` with the task-owned receipt path refuses with `unsafe-output-directory` (missing private directory); none created `private/` or printed a traceback. With a non-task-owned receipt path phase35 validate refuses earlier with `unsafe-path`; the docs sentence about `unsafe-output-directory` holds for the task-owned path, so docs were left unchanged.

CI wall-clock before/after: no pre-change local baseline was captured, so no delta is claimed. After the change the full local workflow took 135 s (hosted budgets 720 s ubuntu, 840 s macos); the new tests add about 4 s of test time (gates.* total 3.8 s).

Skipped or not run:
- measure-cost smoke: not run (replaced by lane probe + test_lane_stays_guard_free)
- `signature.owner_local`: skipped by design (allowed in the inventory)
- 726 ARM-toolchain-dependent tests skipped (allowed; toolchain absent locally)

`git status --porcelain` after the runs showed only the pre-existing `.planning/sessions/` and the workstream `state.json` (modified before this plan started); no `__pycache__`, receipts or `private/` content were staged. Docs verification wording needed no change.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Home paths in phase 39 plan files failed hygiene.tree**
- **Found during:** Task 2, first ci workflow run
- **Issue:** absolute home-directory `@` paths context references in 39-01..04-PLAN.md tripped the home-path hygiene gate
- **Fix:** replaced with repo-relative `@path` references (24 lines across four plan files); no code touched
- **Files modified:** 39-01-PLAN.md, 39-02-PLAN.md, 39-03-PLAN.md, 39-04-PLAN.md
- **Commit:** 2a4fe3d

## Known Stubs

None.

## 39-VALIDATION.md

Set `wave_0_complete: true`, `nyquist_compliant: true`, `status: executed`; Wave 0 boxes, row statuses and sign-off boxes ticked from the runs above. `**Approval:** pending` left untouched for the verifier.

## Self-Check: PASSED

Commits f11f71f, 2a4fe3d, ccc4798 exist; modified files present; ci.txt sorted with 11 gates rows.
