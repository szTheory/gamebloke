---
phase: 43-in-game-profile-and-bounded-fix
plan: 03
subsystem: ci-registration
tags: [ctest, inventory, libretro-session-throughput, mutation-controls]
requires:
  - phase: 43-02
    provides: tests/gates/test_phase43_profile.py hermetic module
provides:
  - gates.phase43.profile.unit CTest (labels gate unit, TIMEOUT 60)
  - one sorted tests/inventory/ci.txt row
  - registration, inventory, no-threshold and Python 3.8 compat checks with mutation controls
affects: [43-04]
tech-stack:
  added: []
  patterns: [check_inventory/check_registration reason-returning helpers mirrored from Phase 41]
key-files:
  created: []
  modified: [tests/ci_gates.cmake, tests/inventory/ci.txt, tests/gates/test_phase41_measure.py, tests/gates/test_phase43_profile.py]
key-decisions:
  - "ROW_AFTER in the Phase 41 test is the only Phase 41 file edit; the new cmake text carries no literal phase41 token"
requirements-completed: [PROF-04]
status: complete
duration: 20min
completed: 2026-12-05
commits: 2
plan_head_before: e5111c2
plan_head_after: 1807a75
actuals:
  tokens: 9000
  tasks: 2
  commits: 2
---

# Phase 43 Plan 03: CI registration of the hermetic profile unit test Summary

The only CI addition for the in-game profile is one hermetic CTest, `gates.phase43.profile.unit`, with no speed threshold, budget, environment or private input.

## Tasks

| Task | Commit | Result |
|------|--------|--------|
| 1 register, inventory row, ROW_AFTER | cf01845 | `cmake --preset ci` reconciles the inventory; phase41 and phase43 unit tests both pass through CTest (2 of 2) |
| 2 registration/compat/no-threshold controls | 1807a75 | RegistrationTests (5), NoThresholdTests (2), CompatTests (3) added; module now 82 tests OK; Phase 41 module 94 tests OK |

## Verification

- cmake text holds exactly three `phase43` and exactly three `phase41` tokens; no other `tests/**/*.cmake` file mentions either.
- Diff against `main` is empty for `.github`, `cmake/CiJobBudgets.*`, `cmake/CiPreflight.cmake`, `docs/verify.md`.
- Local measurement (not a CI figure): `gates.phase43.profile.unit` about 3.3 s wall via CTest; TIMEOUT 60 unchanged.
- `bash scripts/hygiene.sh --tree` ok; `bash scripts/verify-phase37-fast.sh` passed (canonical total 137.3 s; the script is not executable in this checkout, so it was run through bash). It reports `tests/inventory/ci.txt` as live-unchecked, as expected.
- Python 3.8 was not run (no 3.8 interpreter on this host); the compat scan passes and has a planted-API control.

## Deviations from Plan

The inventory mutation list reaches `other-phase43-row` only in principle: any extra phase43 row adjacent to the real row already trips `row-position`, as in Phase 41. The check remains in the helper, and a not-sorted control was added instead.

## Known Stubs

None.

## Self-Check: PASSED
