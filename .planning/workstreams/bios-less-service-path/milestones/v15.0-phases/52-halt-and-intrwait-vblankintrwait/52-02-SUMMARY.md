---
phase: 52-halt-and-intrwait-vblankintrwait
plan: 02
subsystem: cpu-hle
tags: [gba, arm7tdmi, hle, swi, intrwait, vblankintrwait, flag-word, irq-trampoline, deterministic]

# Dependency graph
requires:
  - phase: 52-halt-and-intrwait-vblankintrwait
    plan: 01
    provides: the per-service planner dispatcher and the shared prepare_hle_wait_machine fixture
  - phase: 51-irq-trampoline
    provides: the boundary sampler, HALTED power state, and guest-handler trampoline the wait reuses
provides:
  - gbl_cpu_state.intrwait_active and intrwait_flags
  - gbl_hle_plan wait fields (wait_flags, flag_word_after, wait_write, wait_immediate)
  - 16-bit flag-word IWRAM read/write helpers preserving the upper halfword
  - IntrWait/VBlankIntrWait planner and executor with a 16-bit IME=1 data slot
  - post-sampler flag-word completion check and the HALT wait serviceability gate
  - hle.wait IntrWait/VBlank/timeout coverage (25 assertions)
affects: [52-03, 52-04, 53, 54]

# Actuals (#2632) — chars/4 over the realized diff (estimate was 52000 tokens)
actuals:
  tokens: 7592
  tasks: 2
  commits: 2
  plan_head_before: c6de5d79ec2d408e8e1eaa448f24dbd3684894c3
  plan_head_after: 5deb53c222532d1c32781e6ecf83073c02ece67d

tech-stack:
  added: []
  patterns:
    - "Guest-owned 16-bit flag word at 0x03007FF8 drives wait completion; the handler, not the HLE service, writes the serviced bits"
    - "Completion check runs after the boundary sampler and before decode, gated on !asynchronous_irq and !irq_trampoline_active"
    - "A pending-but-unserviceable IntrWait falls through the bounded event/horizon advance instead of waking at zero cycles"

key-files:
  created: []
  modified:
    - src/cpu.c
    - src/hle_services.h
    - include/gamebloke/gamebloke.h
    - tests/cpu_test.c

key-decisions:
  - "IME=1 is committed through a 16-bit data slot at 0x04000208, never a direct machine assignment, so the time preview and machine agree"
  - "The completion check sits after the boundary sampler and before decode; placing it earlier starves the handler and running it during the trampoline halts mid-handler"
  - "The wait is bounded by the existing CYCLE_BUDGET/WAIT_TIMEOUT names; no new stop reason or power cause was added"
  - "The serviceability gate also requires a full pipeline because the sampler cannot accept an IRQ with an empty pipeline, which is the post-handler no-ack state"
  - "VBlankIntrWait shares the IntrWait planner with explicit discard=1, flags=1 and never reads r0/r1"

patterns-established:
  - "Wait services complete only on the guest flag word, never on IF, so a handler that acks IF but does not write the flag word times out as hardware does"
  - "HLE memory effects on the flag word use two half-width lane writes so the upper two bytes of the 32-bit IWRAM word survive"

requirements-completed: [HLE-19, HLE-20]

coverage:
  - id: D1
    description: "IntrWait preserves CPSR.I, does not set IE, forces IME=1 through a 16-bit data slot, clears flag_word & r1 before waiting, and enters HALTED"
    requirement: HLE-19
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#test_hle_intrwait_discards_and_waits (build/ci/cpu_test hle.wait)"
        status: pass
    human_judgment: false
  - id: D2
    description: "The r0=0 immediate case clears the already-matched flag bits and returns without entering HALTED or charging wait cycles"
    requirement: HLE-19
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#test_hle_intrwait_immediate_r0_zero (build/ci/cpu_test hle.wait)"
        status: pass
    human_judgment: false
  - id: D3
    description: "The guest handler runs during the wait and the post-sampler completion clears the matched flag bit and wait state before decode"
    requirement: HLE-19
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#test_hle_intrwait_discards_and_waits (build/ci/cpu_test hle.wait)"
        status: pass
    human_judgment: false
  - id: D4
    description: "VBlankIntrWait is IntrWait(1,1): it ignores r0/r1, clears the VBlank bit, waits for the handler, and preserves the upper halfword"
    requirement: HLE-19
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#test_hle_vblankintrwait_is_intrwait_1_1 (build/ci/cpu_test hle.wait)"
        status: pass
    human_judgment: false
  - id: D5
    description: "A CPSR.I=1 wait, a handler that acks IF without writing the flag word, and a handler that does neither all reach CYCLE_BUDGET/WAIT_TIMEOUT instead of spinning"
    requirement: HLE-19
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#test_hle_intrwait_cpsr_i_times_out; test_hle_intrwait_ack_without_flag_times_out; test_hle_intrwait_no_progress_times_out (build/ci/cpu_test hle.wait)"
        status: pass
    human_judgment: false
  - id: D6
    description: "The intrwait and vblankintrwait registry tags dispatch per service and the CpuSet/IRQ/determinism suites stay unchanged"
    requirement: HLE-20
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle; build/ci/cpu_test hle.irq; build/ci/cpu_test hle.determinism"
        status: pass
    human_judgment: false

duration: 4 min
completed: 2026-12-10
status: complete
---

# Phase 52 Plan 02: IntrWait/VBlankIntrWait wait contract Summary

**IntrWait and VBlankIntrWait now preserve CPSR.I, force IME=1 through a data slot, and wait on the guest-owned 16-bit flag word at 0x03007FF8 while the IRQ trampoline runs the guest handler, completing only when the handler writes the flag word and timing out otherwise.**

## Performance

- **Duration:** 4 min
- **Started:** 2026-12-10T12:28:38Z
- **Completed:** 2026-12-10T12:32:45Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- Added `intrwait_active`/`intrwait_flags` to `gbl_cpu_state` and the four wait fields to `gbl_hle_plan`.
- Added `gbl_cpu_hle_flag_word` and `gbl_cpu_hle_write_flag_word`: a 16-bit IWRAM read and two half-width lane writes that preserve the upper two bytes.
- Added `gbl_cpu_hle_plan_intrwait` (shared by VBlankIntrWait as `IntrWait(1,1)`) and `gbl_cpu_hle_swi_execute_intrwait`, with a 16-bit IME=1 data slot and the discard/immediate flag clear.
- Added the post-sampler flag-word completion check before decode and the serviceability gate in `gbl_cpu_wait_halted`.
- Tagged the `intrwait` and `vblankintrwait` registry rows and extended the wait fixture with `ack_if`/`write_flag_word`.
- Added six IntrWait tests; `hle.wait` is now 25 assertions.

## Task Commits

Each task was committed atomically:

1. **Task 1: IntrWait and VBlankIntrWait plan, executor, and dispatch** - `d6a79deb` (feat)
2. **Task 2: Completion check, serviceability gate, and wait tests** - `5deb53c2` (feat)

**Plan metadata:** see final docs commit.

## Files Created/Modified
- `include/gamebloke/gamebloke.h` - `intrwait_active`/`intrwait_flags` state fields.
- `src/cpu.c` - plan fields, flag-word helpers, IntrWait planner/executor, dispatch cases, post-sampler completion, serviceability gate.
- `src/hle_services.h` - `intrwait` and `vblankintrwait` planner tags and updated tag comment.
- `tests/cpu_test.c` - parameterized wait fixture and six IntrWait tests; `hle.wait` count 25.

## Decisions Made
- IME=1 is written through a 16-bit data slot to 0x04000208 so `gbl_cpu_time_preview_matches_machine` stays consistent; a direct assignment would abort with INVALID_CPU_STATE.
- The completion check is gated on `!asynchronous_irq && !irq_trampoline_active`: before the sampler starves the handler, and during the trampoline halts mid-handler.
- The wait timeout reuses the existing `GBL_RUN_TIMEOUT` / `GBL_RUN_REASON_CYCLE_BUDGET` / `GBL_CPU_POWER_CAUSE_WAIT_TIMEOUT` names; no enum churn.
- The serviceability gate includes empty-pipeline detection because the sampler cannot accept an IRQ without both pipeline entries, which is exactly the state after a handler returns without acking or writing the flag word.
- `VBlankIntrWait` never reads r0/r1; the shared planner takes explicit discard/flags values.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Moved the IntrWait planner below the flag-word helpers**
- **Found during:** Task 1 build
- **Issue:** The planner was placed with the other planners before `gbl_cpu_hle_flag_word` was defined, producing implicit-declaration errors.
- **Fix:** Moved `gbl_cpu_hle_plan_intrwait` immediately after `gbl_cpu_hle_write_flag_word`; the helpers still sit directly after `gbl_cpu_hle_handler_word`.
- **Files modified:** `src/cpu.c`
- **Verification:** `cmake --build build/ci --target cpu_test` succeeds with `-Werror`.
- **Committed in:** `d6a79deb` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** Ordering-only fix; no behavioral change and no scope creep.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Ready for plan 52-03 (canonical state coverage and parity mapping) to add the new fields to `tests/state_check.h`, the `CHECK_CPU_FIELD` mutation control, and the parity gate's `PLANNERS` mapping.
- Known sequencing dependency: `tests/state_check.h` coverage for the new wait fields and the parity `PLANNERS` entries are owned by 52-03 by design, so this plan does not touch them.
- The full canonical lane (`cmake --workflow --preset ci`) runs at the phase gate, not per task.

---
*Phase: 52-halt-and-intrwait-vblankintrwait*
*Completed: 2026-12-10*

## Self-Check: PASSED
