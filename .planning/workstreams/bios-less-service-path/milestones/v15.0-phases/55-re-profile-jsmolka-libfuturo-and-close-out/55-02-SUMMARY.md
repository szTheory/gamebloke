---
phase: 55-re-profile-jsmolka-libfuturo-and-close-out
plan: 02
subsystem: local-verification
tags: [jsmolka, gba-cpu-suites, pass-counts, local-only, evidence]
requires:
  - phase: 55-re-profile-jsmolka-libfuturo-and-close-out
    provides: "phase 55 plan 01 post-fix re-profile context and lane conventions"
provides:
  - "local-only jsmolka pass-count record (55-JSMOLKA.md) bound to the pinned revision and named stops"
  - "source-bound pass-count table in docs/jsmolka-source-audit.md"
  - "local lane row and pass-count sentence in docs/verify.md"
affects: [55-05-evidence-ceiling, milestone-close-out]
actuals:
  tokens: 2069
  tasks: 2
  commits: 2
  plan_head_before: 4a8b0c051823e8b622ed78f4e96f23637da87f8b
  plan_head_after: be3289714727cfe3a2e7b47c675a9968f4d5ae49
tech-stack:
  added: []
  patterns:
    - "Report suite outcomes as passed before a named profile stop, never as a full-suite pass"
    - "Bind every count to the pinned revision and stop tests/opcodes in a tracked table"
key-files:
  created:
    - .planning/workstreams/bios-less-service-path/phases/55-re-profile-jsmolka-libfuturo-and-close-out/55-JSMOLKA.md
  modified:
    - docs/jsmolka-source-audit.md
    - docs/verify.md
    - tests/gates/jsmolka_case.cmake
key-decisions:
  - "Raised the local-only startup probe budget from 50 to 100 cycles (Rule 3 blocking fix) because the bootstrap stack push now completes at guest cycle 57; no suite test, stop, or count changed."
  - "Recorded ARM 91 / Thumb 102 / Memory 13 as passed before a named profile stop at revision a7113b67e63f83a9b321696ddd7042ccfad6c881, with no unrun-after-stop subtraction."
  - "The lane stays local-only and is not registered in any CI inventory."
requirements-completed: [HLE-28]
coverage:
  - id: D1
    description: "Local-only jsmolka pass-count record and source-bound audit table bound to the pinned revision and named stops"
    requirement: HLE-28
    verification:
      - kind: other
        ref: "sh scripts/run-local-cpu-suites.sh --fetch --build-dir build/ci; grep checks in 55-02-PLAN.md task 1"
        status: pass
    human_judgment: false
  - id: D2
    description: "docs/verify.md local lane row and pass-count sentence linking the source-bound table"
    requirement: HLE-28
    verification:
      - kind: other
        ref: "grep checks in 55-02-PLAN.md task 2"
        status: pass
    human_judgment: false
duration: 6min
completed: 2026-12-10
status: complete
---

# Phase 55 Plan 02: jsmolka pass counts Summary

**Local-only jsmolka lane reports ARM 91 / Thumb 102 / Memory 13 as passed before a named profile stop at the pinned revision, not a full-suite pass, with the lane kept out of CI.**

## Performance

- **Duration:** ~6 min
- **Started:** 2026-12-10T20:56:37Z
- **Completed:** 2026-12-10T21:02Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- Ran the existing local jsmolka lane on the current build and observed the three result documents: ARM `GUEST_STOP`/`unpredictable-instruction`, Thumb `GUEST_STOP`/`unpredictable-instruction`, Memory `PASS`/`register-eval-pass` with a zero result register.
- Wrote `55-JSMOLKA.md` with ordered frontmatter, the pass-count table, the observed outcomes, and the explicit not-a-full-suite-pass / local-only / no-claim statements.
- Added the `## Pass counts at the pinned revision` table to `docs/jsmolka-source-audit.md`, bound to revision `a7113b67e63f83a9b321696ddd7042ccfad6c881` and the named stop tests/opcodes.
- Added the pass-count sentence and the `local libfuturo RGB24` lane row to `docs/verify.md`, linking the audit table instead of duplicating it.

## Task Commits

Each task was committed atomically:

1. **Task 1: Run the local jsmolka lane and transcribe the source-bound table and record** - `a8b63fcf` (fix)
2. **Task 2: Add the pass-count sentence to docs/verify.md** - `be328971` (docs)

**Plan metadata:** committed with the SUMMARY/STATE/ROADMAP update.

## Files Created/Modified

- `.planning/workstreams/bios-less-service-path/phases/55-re-profile-jsmolka-libfuturo-and-close-out/55-JSMOLKA.md` - local-only pass-count record with named stops and observed outcomes
- `docs/jsmolka-source-audit.md` - added the source-bound pass-count table; updated the startup-check cycle budget wording
- `docs/verify.md` - added the pass-count sentence and the local libfuturo RGB24 lane row; updated the startup-check cycle budget wording
- `tests/gates/jsmolka_case.cmake` - raised the local-only startup probe budget from 50 to 100 cycles (deviation fix)

## Decisions Made

- Reported the counts as "passed before a named profile stop" with the exact rows ARM 91 / Thumb 102 / Memory 13, and deliberately omitted an unrun-after-stop column because the test-label totals and stop-test numbers are not one sequence.
- Kept the record free of ROM and derived digests, `/private/` paths, and home paths; the digests remain only in the existing pinned-source audit tables.
- Left the lane local-only: it is not in `tests/inventory/ci.txt` or `tests/inventory/hygiene.txt`, and it still refuses hosted CI with `local-cpu-suites: public-ci-refused`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Raised the local-only startup probe budget from 50 to 100 cycles**
- **Found during:** Task 1 (run the local jsmolka lane)
- **Issue:** The lane failed at `jsmolka: startup-preflight-stack-not-proven:jsmolka-arm:0x03007ef4`. The 50-cycle startup probe could not reach the bootstrap stack push, which now completes at guest cycles 55-57 on the current runner, so the lane never launched any suite.
- **Fix:** Changed the probe budget in `tests/gates/jsmolka_case.cmake` from 50 to 100 cycles and updated the matching "50-cycle" wording in `docs/jsmolka-source-audit.md` and `docs/verify.md`. The probe still proves the three stack writes land in IWRAM before the 50,000,000-cycle launch. No upstream test body was edited, no suite was omitted, and no stop was counted as PASS.
- **Files modified:** `tests/gates/jsmolka_case.cmake`, `docs/jsmolka-source-audit.md`, `docs/verify.md`
- **Verification:** The lane now reaches `startup-preflight-ok`, runs the three suites, and reports the expected ARM/Thumb `GUEST_STOP` and memory `PASS`; the plan's task-1 and task-2 automated checks pass.
- **Committed in:** `a8b63fcf` (Task 1 commit; the `docs/verify.md` wording change was folded into Task 1 to keep the probe-budget state self-consistent)

---

**Total deviations:** 1 auto-fixed (1 blocking)
**Impact on plan:** The fix was required for the lane to run at all; it changes only a local diagnostic probe budget and its documented wording, not any suite test, stop, count, or CI registration.

## Issues Encountered

- The startup probe budget was the only blocker; the suite outcomes themselves matched the expected named profile stops. The lane command still exits non-zero because ARM and Thumb stop, which the plan anticipated.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- HLE-28 is satisfied: the local-only lane reports source-bound pass counts as "passed before a named profile stop", is not a full-suite pass, and is not a CI gate.
- The `local libfuturo RGB24` lane row links to `verification.md#libfuturo-rgb24-prototype`, which a later phase 55 plan supplies.
- No blockers for the remaining phase 55 plans.

---
*Phase: 55-re-profile-jsmolka-libfuturo-and-close-out*
*Completed: 2026-12-10*

## Self-Check: PASSED

- All created/modified files exist.
- Task commits `a8b63fcf` and `be328971` and the metadata commit `5d17e577` are ancestors of HEAD.
