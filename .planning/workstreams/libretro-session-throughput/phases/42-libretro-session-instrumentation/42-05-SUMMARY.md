---
phase: 42-libretro-session-instrumentation
plan: 05
subsystem: libretro-session-ctest-registration
tags: [libretro, ctest, diagnostics-arm, inventory, session-gate]
requires: ["42-03", "42-04"]
provides:
  - "CTest homebrew.rkanoid.libretro-session (supervised gate with five controls) and homebrew.rkanoid.libretro-session-controls (offline twin) in the diagnostics ARM group"
  - "DISABLED treatment of both tests outside the admitted Release configuration"
key-files:
  created: []
  modified:
    - tests/diagnostics.cmake
    - tests/inventory/diagnostics-arm.txt
key-decisions:
  - "Consumer is located by path inside the gate; only -DMODULE uses $<TARGET_FILE:gamebloke_libretro> (the module target exists in all configurations)"
  - "CTest TIMEOUT 180 for the gate (above the 160 s supervisor timeout), 60 for the controls"
  - "No CI budget, workflow or timeout-calibration file edited; calibration deferred to a later PR"
requirements-completed: [SESS-01, SESS-02, SESS-03]
status: complete
commits: 1
plan_head_before: 5e9da4e926112c6fef5f2003e531294f9cf03d35
plan_head_after: dd37958360faa70262920f7fb232f05adc11e687
actuals:
  tokens: 1500
  tasks: 1
  commits: 1
---

# Phase 42 Plan 05: CTest registration of the session gate Summary

Registered the Libretro session gate and its offline controls twin in the diagnostics ARM group with literal, sorted inventory lines, so both the passing real run and the failing controls (stalled, early-press, throttled, sink-starved, corrupted-image, plus 44 offline synthetic cases) execute in CTest.

## What was built

- **Task 1 (dd37958):** two `gbl_add_test` registrations after the witness pair in `tests/diagnostics.cmake`; two matching DISABLED lines in the non-admitted/non-Release else-branch; two inventory lines in byte-sorted position between `homebrew.rkanoid.gameplay` and `homebrew.rkanoid.witness`.

## Verification

- Task verify command: exit 0. Both tests passed in the timed run and again in the repeat; Debug ARM configure in a throwaway directory (removed afterwards) exited 0 with both tests `Not Run (Disabled)`.
- `cmake --workflow --preset diagnostics-arm`: exit 0 (inventory.junit post: expected 557, ran 557, skipped 0).
- `sh scripts/verify-phase37-fast.sh`: exit 0 on the clean-tree run. One earlier run exited 2 with `refused cleanup: owner-worktree-changed` (admitted route itself passed); the cause was my own commit landing while that run was starting, and the rerun with no tree changes passed. Not a plan defect.

## Local timings (local Apple Silicon macOS measurements, for a later calibration PR)

| Item | Seconds |
|------|---------|
| homebrew.rkanoid.libretro-session | 26.8 (run 1), 26.1 (repeat), 25.5 (inside workflow) |
| homebrew.rkanoid.libretro-session-controls | 0.28 |
| Added wall time of the pair, one ctest run | 27 |
| Whole ARM CTest run in workflow (`cmake --workflow --preset diagnostics-arm`, incl. configure/build) | about 182 wall; CTest "Total Test time (real)" 178.8 |
| `verify-phase37-fast.sh` total | 185 (rerun), 229 (raced run) |

Timing stop condition: added local time 27 s against the 150 s allowance (hosted ARM headroom 390 s observed vs 585 s cap, about 195 s) is well inside it, with the caveat that hosted ARM runners may be several times slower than local; the first hosted run should decide any recalibration (1.5x-observed rule). No budget was edited.

## Deviations from Plan

None - plan executed as written.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- tests/diagnostics.cmake and tests/inventory/diagnostics-arm.txt modified; commit dd37958 is an ancestor of HEAD; `git diff --name-only 5e9da4e..dd37958` lists only those two files.
