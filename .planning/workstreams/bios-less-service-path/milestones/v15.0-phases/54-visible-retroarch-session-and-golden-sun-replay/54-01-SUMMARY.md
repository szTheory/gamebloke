---
phase: 54-visible-retroarch-session-and-golden-sun-replay
plan: 01
subsystem: machine/ppu
tags: [ppu, capture-epoch, determinism, state-digest, mutation-test]

# Dependency graph
requires:
  - phase: 53-cpu-fast-set-hle
    provides: deterministic HLE CPU subset and existing phase10/phase13 PPU state tests
provides:
  - "uint64_t capture_epoch in gbl_ppu_timing_state (published complete 160-row capture count)"
  - "one-increment-per-publish transition in gbl_ppu_publish_if_complete"
  - "capture_epoch coverage in gbl_test_ppu_equal and both state digest helpers"
  - "phase10-preview-publish-epoch-accepted mutation and reset/frame-end capture_epoch assertions"
affects: [54-02-libretro-option-and-marker, 54-03-hle-session-consumer, 54-04-owner-session]

actuals:
  tokens: 1227
  tasks: 2
  commits: 2

tech-stack:
  added: []
  patterns:
    - "Additive deterministic state field: one publish-count increment at the VALID transition"
    - "Equality + digest + preview-mutation triple proves a new state field is not ignored"

key-files:
  created: []
  modified:
    - include/gamebloke/gamebloke.h
    - src/machine.c
    - tests/state_check.h
    - tests/determinism_test.c

key-decisions:
  - "capture_epoch increments only when the prior capture_state is not VALID, so a re-publish while already VALID does not advance the count"
  - "capture_epoch is placed immediately after frame_epoch and zeroed by the existing PPU struct reset, so fresh state and reset both start at 0"
  - "frame_epoch frame-index semantics and the frame-boundary reset are untouched"

patterns-established:
  - "Freshness seam: capture_epoch counts published complete captures, distinct from frame_epoch's frame index"
  - "Sensitivity proof: add the field to equality and both digests, then add a preview mutation that must fail if ignored"

requirements-completed: [HLE-24]

coverage:
  - id: D1
    description: "capture_epoch exists on gbl_ppu_timing_state and increments exactly once per INCOMPLETE/INVALID -> VALID complete 160-row publish"
    requirement: HLE-24
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^(determinism\\.phase10|determinism\\.phase10\\.controls|cpu\\.hle\\.determinism)$'"
        status: pass
    human_judgment: false
  - id: D2
    description: "capture_epoch participates in equality and both digests; a preview mutation and reset/frame-end assertions detect an ignored field"
    requirement: HLE-24
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^(determinism\\.phase10|determinism\\.phase10\\.controls|determinism\\.phase13|determinism\\.phase13\\.controls|cpu\\.hle\\.determinism)$'"
        status: pass
    human_judgment: false

metrics:
  duration: 3min
  started: "2026-12-10T17:17:37Z"
  completed: "2026-12-10T17:20:44Z"
  tasks: 2
  files: 4

status: complete
---

# Phase 54 Plan 01: Capture Epoch Summary

**Additive `capture_epoch` publish counter on the PPU, wired through equality and both state digests and proven sensitive by a preview mutation and reset/frame-end assertions**

## Performance

- **Duration:** 3 min
- **Started:** 2026-12-10T17:17:37Z
- **Completed:** 2026-12-10T17:20:44Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- Added `uint64_t capture_epoch` to `gbl_ppu_timing_state`, documented as the published complete 160-row capture count and distinct from the `frame_epoch` frame index.
- `gbl_ppu_publish_if_complete` now increments `capture_epoch` once per INCOMPLETE/INVALID -> `GBL_VIDEO_CAPTURE_VALID` transition; a re-publish while already VALID does not increment.
- `gbl_test_ppu_equal`, `gbl_test_time_state_digest_at`, and `gbl_test_time_preview_ppu_digest` all include the field, so twin machines with different publish counts differ.
- Proved sensitivity with `phase10-preview-publish-epoch-accepted`; pinned `capture_epoch == 1` at phase10 and phase13 frame end and `== 0` immediately after `gbl_machine_reset`.

## Task Commits

1. **Task 1: Add capture_epoch through publish, equality, and digests** - `272912a4` (feat)
2. **Task 2: Prove capture_epoch sensitivity with a preview mutation and fresh-state assertions** - `121793d1` (test)

**Plan metadata:** committed after SUMMARY creation (docs)

## Files Created/Modified

- `include/gamebloke/gamebloke.h` - new `capture_epoch` field in `gbl_ppu_timing_state` after `frame_epoch`
- `src/machine.c` - guarded increment in `gbl_ppu_publish_if_complete`
- `tests/state_check.h` - `capture_epoch` in `gbl_test_ppu_equal` and both digest helpers
- `tests/determinism_test.c` - preview mutation, phase10/phase13 frame-end and reset assertions

## Decisions Made

- Increment is gated on the prior state not being `GBL_VIDEO_CAPTURE_VALID`, matching the plan's "one increment per publish transition" requirement.
- No changes to `frame_epoch` semantics or the frame-boundary reset; the new field is strictly additive and relies on the existing PPU struct zeroing at reset.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Threat Flags

None - no new network, auth, file-access, or trust-boundary surface. T-54-03 and T-54-09 mitigations (transition-gated increment plus equality/digest/mutation coverage) are implemented as planned.

## Known Stubs

None.

## Next Phase Readiness

- `capture_epoch` is available for the Libretro adapter's per-run `frame-observation` marker in plan 54-02.
- `frame_epoch` semantics, `determinism.phase10`, `determinism.phase10.controls`, `determinism.phase13`, `determinism.phase13.controls`, and `cpu.hle.determinism` all stay green.

---
*Phase: 54-visible-retroarch-session-and-golden-sun-replay*
*Completed: 2026-12-10*

## Self-Check: PASSED

- All four modified files and this SUMMARY exist on disk.
- Task commits `272912a4` and `121793d1` are ancestors of HEAD.
