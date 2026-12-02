---
phase: 28-drill-dozer-startup-diagnosis
plan: "03"
subsystem: testing
tags: [rights-preflight, metadata-only, retroarch, startup-disposition]

requires:
  - phase: 28-drill-dozer-startup-diagnosis
    provides: "Generated-runner observations, Libretro callback markers, and host activation gates"
provides:
  - "Sanitized blocked-before-launch disposition with six independent missing observation layers"
affects: [phase-28, phase-29, phase-30]

actuals:
  tokens: 1800
  tasks: 1
  commits: 1

tech-stack:
  added: []
  patterns: [metadata-only refusal disposition, explicit observation gaps]

key-files:
  created:
    - .planning/phases/28-drill-dozer-startup-diagnosis/28-STARTUP-DISPOSITION.md
    - .planning/phases/28-drill-dozer-startup-diagnosis/28-03-SUMMARY.md
  modified: []

key-decisions:
  - "Close the metadata-only branch at the first authority blocker; keep the six route observations missing and do not treat synthetic evidence as a commercial result."
  - "Do not start replay or checkpoint work without a confirmed machine boundary and the exact content, rights, host, and save-denial authority."

patterns-established:
  - "A refusal receipt proves only the refusal path and its missing evidence; it does not prove a game startup result or live host confinement."

requirements-completed: []

coverage:
  - id: D1
    description: "A sanitized disposition records the first pre-launch blocker and gives an individual reason for each missing startup layer."
    verification:
      - kind: unit
        ref: "tests/drill_dozer_startup_local_test.py#test_missing_authority_writes_validated_six_layer_refusal_before_any_candidate_or_route_access"
        status: pass
      - kind: other
        ref: "metadata-only validate-report: status=VALID, reason=content-permission-missing"
        status: pass
    human_judgment: false

duration: 10min
completed: 2026-12-01
status: complete
---

# Phase 28 Plan 03: Startup disposition

**The metadata-only refusal is now documented with its authority blocker and all six unobserved startup layers.**

## Performance

- **Duration:** about 10 min
- **Started:** 2026-12-01 19:48 EDT
- **Completed:** 2026-12-01 19:58 EDT
- **Tasks:** 1 completed; the gated live-attempt and diagnosis tasks were inapplicable because prerequisites were absent
- **Files modified:** 2

## Accomplishments

- Recorded the missing content permission as the first blocker, with rights-use and attempt-specific host authority also missing or invalid.
- Listed loader, guest, frame, Libretro callback, RetroArch presentation, and input-response observations separately as missing.
- Kept the BIOS-none, ROM-only baseline and save-denial limitations explicit without accessing protected content or launching RetroArch.
- Validated the ignored refusal receipt and confirmed the local Python checks pass (15/15).

## Task Commits

Task 28-03-01 and its sanitized disposition are included in the plan close-out commit; no separate code commit was needed.

## Files Created/Modified

- `.planning/phases/28-drill-dozer-startup-diagnosis/28-STARTUP-DISPOSITION.md` — Records the refusal boundary and the six unobserved route layers.
- `.planning/phases/28-drill-dozer-startup-diagnosis/28-03-SUMMARY.md` — Captures the completed metadata-only branch and remaining gates.

## Decisions Made

- The missing prerequisite branch is closed as planned. The blocking-human live decision and separate execution task were not reached.
- DRILL-01 through DRILL-05 remain pending: no exact commercial attempt or route observation occurred.

## Deviations from Plan

Tasks 28-03-02 and 28-03-03 were inapplicable under the plan's explicit missing-prerequisite branch. No owner acknowledgment was requested, and no authority search was repeated.

## Evidence and Limits

- `tests/drill_dozer_startup_local_test.py` passed all 15 checks after running with bytecode generation disabled.
- The ignored metadata-only refusal receipt validated as `VALID` with reason `content-permission-missing`; both private artifacts remained mode `0600` and ignored by Git.
- The host's default-deny sandbox policy could not be applied, so OS-enforced save denial is unproven. No commercial bytes, BIOS, save file, or RetroArch process were accessed.
- Phase 28 has no confirmed guest or presentation boundary. The v9.0 checkpoint is not qualified, and Phases 29 and 30 remain blocked.

## User Setup Required

None for the completed metadata-only disposition. To resume the commercial route, the owner must provide the exact local content permission and rights-use basis, the selected host's attempt-specific grant, and a host that can prove OS-level save denial. A later bounded attempt still requires its own explicit decision.

## Next Phase Readiness

The safe metadata-only branch is closed. Work stops at the owner authority and host-confinement gate. No confirmed machine blocker exists for Phase 29 to replay, and Phase 30 has no route evidence. The owner acts next only if they choose to provide the missing authority and eligible host evidence.

---
*Phase: 28-drill-dozer-startup-diagnosis*
*Completed: 2026-12-01*
