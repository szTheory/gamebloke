---
phase: 55-re-profile-jsmolka-libfuturo-and-close-out
plan: 01
subsystem: testing
tags: [gba, measurement, profiling, characterization, evidence]

# Dependency graph
requires:
  - phase: 41
    provides: "phase41_measure.py ABBA measurement harness and receipt validation"
  - phase: 43
    provides: "phase43_profile.py sample(1) capture harness and receipt validation"
  - phase: 53
    provides: "CpuFastSet HLE work whose diagnostics.native.boot_state selector exposed the inventory gap"

provides:
  - "Source-bound Phase 55 post-fix re-profile record (55-REPROFILE.md)"
  - "Dated post-fix characterization and leaf profile in docs/verification.md"
  - "Missing diagnostics.native.boot_state rows in all three diagnostics inventories"

affects:
  - "55-05 evidence gate"
  - "v15.0 milestone audit"

actuals:
  tokens: 2668
  tasks: 2
  commits: 2
  plan_head_before: a52099861a7ce6b1880282a37d47811ffde6894c
  plan_head_after: cae1416c6d84cfaaf0824c9222fa76c8eaa8a3da

tech-stack:
  added: []
  patterns:
    - "Sanitized transcription of private measurement receipts into a tracked record"
    - "Dated one-host characterization with no threshold or cross-workload delta"

key-files:
  created:
    - ".planning/workstreams/bios-less-service-path/phases/55-re-profile-jsmolka-libfuturo-and-close-out/55-REPROFILE.md"
  modified:
    - "docs/verification.md"
    - "tests/inventory/diagnostics-arm.txt"
    - "tests/inventory/diagnostics-thumb.txt"
    - "tests/inventory/diagnostics.txt"

key-decisions:
  - "Report the plain core variant as the header rate summary and every measured variant in the body table"
  - "Add the missing diagnostics.native.boot_state row to all three diagnostics inventories as a Rule 3 blocking fix"
  - "Keep the lane characterization-only: no threshold, pass/fail, or cross-workload delta"

patterns-established:
  - "Post-fix re-profile binds rate to fixture, build commit, driver digests, profile, and guest-work counters"
  - "Profile leaves are transcribed per capture with count and percent under the existing 20 percent bar"

requirements-completed: [HLE-27]

coverage:
  - id: D1
    description: "Source-bound post-fix re-profile record with measured rate and guest-work counters"
    requirement: HLE-27
    verification:
      - kind: other
        ref: "python3 -B tests/gates/phase41_measure.py validate --kind measurement --receipt private/phase41-measurement/evidence/run-20261210T205014Z-a464974d/measurement.json --require-files"
        status: pass
    human_judgment: false
  - id: D2
    description: "Dated post-fix characterization and three-capture leaf profile in docs/verification.md"
    requirement: HLE-27
    verification:
      - kind: other
        ref: "Task 2 automated verify: 59.7275, 59.737, no speed threshold, leaf table with percent"
        status: pass
    human_judgment: false

duration: 7min
completed: 2026-12-10
status: complete
---

# Phase 55 Plan 01: Post-fix Re-profile Summary

**Measured the post-fix Arkanoid workload at 20.37–23.86 guest FPS and bound the result to the exact fixture, build, profile, and guest-work counters against the derived 59.7275 Hz cadence, with no threshold.**

## Performance

- **Duration:** 7 min
- **Started:** 2026-12-10T20:47:21Z
- **Completed:** 2026-12-10T20:54:03Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Installed the pinned ARM toolchain and built the Release `diagnostics-arm` measurement and witness drivers.
- Ran the Phase 41 six-pair ABBA measurement (24 launches) and validated the receipt with `--require-files`; all launches agreed on the guest-work counters and the witness cross-check.
- Ran the Phase 43 `sample(1)` capture with three captures at epoch 190 and validated the capture receipt with `--require-files`.
- Wrote `55-REPROFILE.md` binding the measured rate to the fixture SHA-256, build commit, driver digests, `agb/direct-start/none/rom-only` profile, and guest-work counters; reported 59.7275 Hz exact and 59.737 Hz nominal with no threshold.
- Extended `docs/verification.md` with the dated post-fix characterization table and the three-capture leaf profile (count and percent).

## Task Commits

Each task was committed atomically:

1. **Task 1: Measure the post-fix workload and transcribe the source-bound re-profile record** - `d5dda222` (docs)
2. **Task 2: Add the dated post-fix characterization and leaf profile to docs/verification.md** - `cae1416c` (docs)

**Plan metadata:** pending final docs commit

## Files Created/Modified

- `.planning/workstreams/bios-less-service-path/phases/55-re-profile-jsmolka-libfuturo-and-close-out/55-REPROFILE.md` - source-bound re-profile record
- `docs/verification.md` - dated post-fix characterization and leaf profile
- `tests/inventory/diagnostics-arm.txt` - added the missing `diagnostics.native.boot_state` row
- `tests/inventory/diagnostics-thumb.txt` - added the missing `diagnostics.native.boot_state` row
- `tests/inventory/diagnostics.txt` - added the missing `diagnostics.native.boot_state` row

## Decisions Made

- The header rate summary uses the plain `core` variant of the `core-pcm` series; the body table reports every measured variant so no number is hidden.
- The record reports the exact derived cadence (`59.7275 Hz`, `16,777,216 / 280,896`) and names `59.737 Hz` as the nominal GBATEK value, per the phase decision.
- The lane stays characterization-only: no speed threshold, no pass/fail, and no cross-workload delta. The prior Phase 43 `compare` (`improvement-verified`) is cited as prior evidence, not recomputed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Added the missing `diagnostics.native.boot_state` inventory rows**
- **Found during:** Task 1 (diagnostics-arm configure)
- **Issue:** `cmake --preset diagnostics-arm` failed with `inventory: configure-mismatch` because the `boot_state` CPU test group (added in Phase 53) was registered by `tests/diagnostics.cmake` but absent from `tests/inventory/diagnostics-arm.txt`, `diagnostics-thumb.txt`, and `diagnostics.txt`.
- **Fix:** Added `diagnostics.native.boot_state cpu,diagnostics,unit` in sorted position in all three inventories.
- **Files modified:** `tests/inventory/diagnostics-arm.txt`, `tests/inventory/diagnostics-thumb.txt`, `tests/inventory/diagnostics.txt`
- **Verification:** `cmake --preset diagnostics-arm` then configured successfully and the drivers built.
- **Committed in:** `d5dda222` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 blocking)
**Impact on plan:** The fix was required to build the measurement drivers; it changes only inventory text and no runtime behavior.

## Issues Encountered

- None during the planned work. The toolchain install, configure, build, measurement, capture, and both validations succeeded on the first attempt after the inventory fix.
- Out-of-scope observation: `tests/gates/__pycache__/phase49_evidence.cpython-315.pyc` is untracked and not gitignored (pre-existing, from a prior phase). Left untouched and logged in `deferred-items.md`.

## User Setup Required

None - no external service configuration required. The toolchain download used the existing pinned `scripts/fetch-toolchain.sh`.

## Next Phase Readiness

- HLE-27 has a validated, source-bound re-profile record and the tracked documentation section.
- The later Phase 55 evidence gate and milestone audit can bind to `55-REPROFILE.md` and the two run ids.
- No new benchmark, profiler, or package was added; the phase41/43 harnesses were reused unchanged.

---
*Phase: 55-re-profile-jsmolka-libfuturo-and-close-out*
*Completed: 2026-12-10*

## Self-Check: PASSED

- `55-REPROFILE.md` exists.
- `docs/verification.md` exists.
- Task commits `d5dda222` and `cae1416c` are ancestors of HEAD.
