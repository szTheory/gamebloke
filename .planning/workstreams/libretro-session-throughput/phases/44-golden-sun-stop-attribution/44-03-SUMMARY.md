---
phase: 44-golden-sun-stop-attribution
plan: 03
subsystem: testing
tags: [ci-registration, ctest, inventory, mutation-controls]
requires: ["44-02"]
provides:
  - "CTest gates.phase44.trace.unit (labels gate unit, TIMEOUT 60) and one sorted inventory row"
  - "RegistrationTests, Phase43CouplingTests, NoThresholdTests, CompatTests in test_phase44_trace.py"
affects: [44-13]
tech-stack:
  added: []
  patterns: ["Phase 43 registration/coupling shape reused for Phase 44"]
key-files:
  created: []
  modified:
    - tests/ci_gates.cmake
    - tests/inventory/ci.txt
    - tests/gates/test_phase43_profile.py
    - tests/gates/test_phase44_trace.py
key-decisions:
  - "TIMEOUT stays 60; the registration check accepts 60, 90 or 120 so plan 13 can recalibrate from a measured wall time"
requirements-completed: [TRACE-01]
duration: 15min
completed: 2026-12-06
status: complete
actuals:
  tokens: 14000
  tasks: 2
  commits: 2
plan_head_before: fdda604
plan_head_after: 073f27c
---

# Phase 44 Plan 03: CI registration Summary

One hermetic CTest, gates.phase44.trace.unit, is registered beside the Phase 43 test with one sorted inventory row and the Phase 43 ROW_AFTER updated in the same commit; four new test classes prove registration, coupling, no-threshold and Python 3.8 compatibility with mutation controls.

## Commits
- 9ccd19a: registration, inventory row, ROW_AFTER (single commit)
- 073f27c: RegistrationTests, Phase43CouplingTests, NoThresholdTests, CompatTests

## Verification
- `cmake --preset ci` reconciles the inventory; ctest for gates.phase41/43/44 passes 3 of 3 (installed ctest prints "100% tests passed out of 3", not the plan's older ", 0 tests failed" wording).
- Token counts in tests/ci_gates.cmake: phase44=3, phase43=3, phase41=3; no other .cmake file mentions them.
- Unittest modules phase41, phase43, phase44 together: 380 tests OK; the four new classes: 12 tests OK.
- hygiene --tree ok. No .github, budget, preflight or docs/verify.md diff against main.
- Local measurement: gates.phase44.trace.unit wall time 0.20 s under CTest (full 380-test unittest run 5.0 s). TIMEOUT 60 unchanged.

## Deviations from Plan
**1. [Rule 1 - Bug] Plan-02 line tripped the new compat scan.** `{...} | {...}` set-union in RecordTests flagged by the Python 3.9+ pattern; rewritten as `set.add`, behavior identical. Commit 073f27c.

No ROM, owner file or private evidence was touched.

## Known Stubs
None.

## Self-Check: PASSED
