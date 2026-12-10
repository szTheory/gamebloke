---
phase: 51-irq-trampoline
plan: 03
subsystem: cpu-core / hle
tags: [hle, irq, trampoline, return-contract, must-not, trace-stability, mask-control, unit-tests]

requires:
  - phase: 51-irq-trampoline
    plan: 01
    provides: "the HLE IRQ entry/return units, the sentinel gate, and the IRQ HLE mask branch"
  - phase: 51-irq-trampoline
    plan: 02
    provides: "handler-pointer validation, nested refusal, and the hle.irq fixture"
provides:
  - "four return-form tests (BX LR, SUBS PC LR #4, POP {pc}, LDMFD {...,pc}) with real ARM encodings"
  - "must-not negative control: IF, flag word, IME, IE, and handler pointer unchanged; no REG_IE/REG_IF/REG_IME bus record"
  - "trace/instruction-count invariant: async units retire nothing and emit no instruction record"
  - "trace-identical mask 0 vs IRQ-bit-clear no-bios-irq control"
affects: [51-04, 52-wait-services]

actuals:
  tokens: 4932
  tasks: 2
  commits: 2
  plan_head_before: eee2db6fdd25479807c95e83943e70843f3410eb
  plan_head_after: a97349a9ac5f56d048ec004b67e52d10e4b8d610

tech-stack:
  added: []
  patterns:
    - "Per-case exact unit limit drives each return form to the epilogue as the last unit, so a still-pending IF cannot re-enter the trampoline"
    - "The flag-word no-write proof is a nonzero before/after capture, not a trace-address assertion, because the sentinel refill reads 0x03007FF8 and a trace record carries no direction"
    - "Trace stability is asserted as instruction-record count == result.instructions == retired delta, with the sentinel excluded from instruction records by construction"

key-files:
  created: []
  modified:
    - tests/cpu_test.c

key-decisions:
  - "No src/cpu.c change was needed: the plan-01 sentinel gate and epilogue advance already handle all four return forms, so the tests are pure evidence"
  - "BX LR and SUBS PC,LR,#4 use a 3-unit run; POP {pc} and LDMFD use 4 units, stopping exactly after the epilogue"
  - "The resumed-instruction trace check clears IF only after the round trip, so the interrupted instruction retires normally without a second entry"
  - "HLE-17 is shared with plan 51-04; the requirement stays open until that plan's SUMMARY exists"

patterns-established:
  - "Return-form table: one row per documented handler return with its two handler words, unit count, and resume expectation"
  - "Must-not matrix: before/after capture of every guest-visible interrupt control word plus a forbidden-address trace scan"

requirements-completed: [HLE-15, HLE-17]

coverage:
  - id: D1
    description: "BX LR, SUBS PC LR #4, POP {pc}, and LDMFD {...,pc} all reach the sentinel (or sentinel - 4) and resume the interrupted instruction with the frame, banks, CPSR, and active flag restored"
    requirement: HLE-17
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle.irq#return-forms"
        status: pass
    human_judgment: false
  - id: D2
    description: "A no-op handler round trip leaves IF, 0x03007FF8, IME, IE, and the handler pointer unchanged and touches no REG_IE/REG_IF/REG_IME bus address"
    requirement: HLE-15
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle.irq#must-not-effects"
        status: pass
    human_judgment: false
  - id: D3
    description: "Asynchronous entry/return units retire no instruction and emit no instruction record; the instruction trace count equals the retired count and the sentinel is never an instruction record"
    requirement: HLE-17
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle.irq#trace-count-stability"
        status: pass
    human_judgment: false
  - id: D4
    description: "Mask 0 and IRQ-bit-clear runs are byte-identical no-bios-irq stops with identical trace records"
    requirement: HLE-14
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle.irq#mask-irq-bit-clear"
        status: pass
    human_judgment: false

duration: 8min
completed: 2026-12-10
status: complete
---

# Phase 51 Plan 03: IRQ Return Contract, Must-Nots, and Trace Stability Summary

**All four documented IRQ handler return forms resume at the interrupted instruction, and a traced no-op round trip proves the trampoline leaves IF, the flag word, IME, IE, and the handler pointer untouched while trace and instruction counts stay stable and mask 0 matches the IRQ-bit-clear stop record-for-record.**

## Performance

- **Duration:** 8 min
- **Started:** 2026-12-10T09:48:56Z
- **Completed:** 2026-12-10T09:56:34Z
- **Tasks:** 2
- **Files modified:** 1

## Accomplishments

- Added `test_hle_irq_return_forms`: `BX LR` (0xE12FFF1E), `SUBS PC, LR, #4` (0xE25EF004), `POP {pc}` (0xE52DE004 / 0xE8BD8000), and `LDMFD sp!, {r0-r3,r12,pc}` (0xE92D500F / 0xE8BD900F). Each case asserts the sentinel gate intercepted, r0-r3/r12/CPSR/SP_irq/LR_irq restored, resume at `0x08000000`, the active flag cleared, and the 24-byte frame intact below the handler's own stack use.
- Added `test_hle_irq_must_not_effects`: a traced no-op round trip leaves IF, a nonzero flag word at 0x03007FF8, IME, IE, and the handler pointer word unchanged, and no bus trace record addresses REG_IE (0x04000200), REG_IF (0x04000202), or REG_IME (0x04000208).
- Added `test_hle_irq_trace_count_stability`: an entry-only async unit retires nothing and emits no instruction record; a full round trip's instruction-record count equals `result.instructions` and the retired delta; the sentinel and sentinel - 4 never appear as instruction records; the resumed interrupted instruction retires once and appears.
- Added `test_hle_irq_mask_irq_bit_clear_control`: mask 0 and `GBL_HLE_SERVICE_CPUSET` produce identical `no-bios-irq` stops, including every trace record and every `irq_observation` field.
- `hle.irq` grew from 29 to 44 assertions; no `src/cpu.c` correction was required.

## Task Commits

Each task was committed atomically:

1. **Task 1: Four return-form matrix** - `db799949` (test)
2. **Task 2: Must-not effects, trace stability, and IRQ-bit-clear control** - `a97349a9` (test)

**Plan metadata:** see the plan-completion commit that follows this SUMMARY.

## Files Created/Modified

- `tests/cpu_test.c` - four new `hle.irq` test functions and the registry count (29 -> 44); no production change

## Decisions Made

- The plan-01 sentinel gate and epilogue advance already satisfy the return contract for every documented form, so this plan is evidence-only and touches no production code.
- Each return form runs a per-case exact unit limit (3 for `BX LR`/`SUBS PC`, 4 for `POP {pc}`/`LDMFD`) so the epilogue is the final unit and the still-pending IF cannot trigger a second entry.
- The must-not flag-word proof uses a nonzero before/after capture rather than a trace-address assertion at 0x03007FF8: the `BX LR` sentinel refill legitimately reads that word and a `gbl_trace_record` carries no read/write direction.
- The resume-trace check clears IF only after the round trip, letting the interrupted instruction retire normally while avoiding a re-entry.
- HLE-17 is shared with plan 51-04; the SUMMARY copies both plan requirement IDs, and the shared-ID gate leaves HLE-17 open until 51-04 finishes.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- None. The full canonical lane was green on the first run after both tasks: `cmake --workflow --preset ci` reports 1329 tests with 0 failures and 726 arm-toolchain skips (603 executed, 726 skipped).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 51-04 can rely on all four return forms resuming at the interrupted instruction, on the must-nots being proven negatives, and on the mask gate being trace-identical.
- The IRQ trampoline's guest-visible surface (IF, flag word, IME, IE, handler pointer) is now covered by explicit before/after and trace assertions.
- Phase 52 wait services can build on a trampoline that dispatches the guest handler without servicing the interrupt.

## Self-Check: PASSED

- `build/ci/cpu_test hle.irq` exits 0 with 44/44 assertions.
- `build/ci/cpu_test irq.boundary` exits 0.
- `cmake --workflow --preset ci` is green: 1329 tests, 0 failures, 726 skips.
- Task commits exist on `gsd/phase-51-irq-trampoline`: `db799949`, `a97349a9`.
