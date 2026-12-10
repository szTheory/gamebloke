---
phase: 51-irq-trampoline
plan: 02
subsystem: cpu-core / hle
tags: [hle, irq, trampoline, pointer-validation, nested-refusal, unit-tests]

requires:
  - phase: 51-irq-trampoline
    plan: 01
    provides: "gbl_cpu_plan_hle_irq_entry, irq_trampoline_active, the sentinel gate, and the IRQ HLE mask branch"
  - phase: 50-hle-registry-boot-state
    provides: "GBL_HLE_SERVICE_IRQ mask bit, GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS, and SP_irq=0x03007FA0 boot state"
provides:
  - "gbl_cpu_hle_validate_handler with zero/BIOS/IO/unaligned/unmapped/ROM-extent classification"
  - "GBL_CPU_STOP_HLE_IRQ_HANDLER_BIOS/IO/UNALIGNED/UNMAPPED/NESTED (values 22-26)"
  - "nested-entry refusal checked before the pointer read or stack touch"
  - "runner names and runner_test rows for all seven HLE IRQ stop reasons (20-26)"
  - "hle.irq pointer-class, nested, and stack-invalid unit matrix (29 assertions)"
affects: [51-03, 51-04, 52-wait-services]

actuals:
  tokens: 5569
  tasks: 2
  commits: 3
  plan_head_before: a14214911498c1fadf7401e74ad119fa150868e5
  plan_head_after: 4a93683b81b78dde26ab64676b0474f715759134

tech-stack:
  added: []
  patterns:
    - "One validation helper classifies a guest-controlled pointer into a validated ARM address or a distinct named terminal stop before any fetch or write"
    - "Nested-entry refusal is ordered before every other entry effect: no pointer read, no stack touch, no scheduled slot"
    - "Refusals reuse the HLE_STOP unit path, so they cost zero cycles and write nothing by construction"

key-files:
  created: []
  modified:
    - include/gamebloke/gamebloke.h
    - src/cpu.c
    - runner/run.c
    - tests/runner_test.c
    - tests/cpu_test.c
    - tests/gates/phase41_measure.py
    - tests/gates/test_phase41_measure.py

key-decisions:
  - "A zero handler word is a distinct HANDLER_ZERO stop; every other non-fetchable word is classified by region before any fetch"
  - "Bit 0 is cleared to force ARM and never selects Thumb; bit 1 set is an unaligned refusal"
  - "ROM pointers are accepted only when handler + 8 stays inside 0x08000000 + rom_length, computed in 64-bit to avoid overflow"
  - "The nested check runs first in the entry planner so SPSR_irq, LR_irq, and the frame are provably untouched"
  - "The phase41 measurement table is the canonical duplicate of the stop-reason enum and must be updated with every enum append"

patterns-established:
  - "Pointer-class table: one row per hostile word, each asserting the exact named stop with zero cycles, zero instructions, and no memory effect"
  - "Refusal tests compare SP_irq, SPSR_irq, LR_irq, and the frame before/after to prove no partial effect"

requirements-completed: [HLE-16]

coverage:
  - id: D1
    description: "Zero, BIOS, I/O, unaligned, unmapped, and ROM-tail handler pointers each stop with a distinct named reason at zero cycles and with no memory effect; bit-0-set, EWRAM, and IWRAM pointers are accepted"
    requirement: HLE-16
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle.irq"
        status: pass
    human_judgment: false
  - id: D2
    description: "A second accepted boundary IRQ while the trampoline is active stops with hle-irq-nested and leaves SPSR_irq, LR_irq, and the frame untouched"
    requirement: HLE-16
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle.irq"
        status: pass
    human_judgment: false
  - id: D3
    description: "A zero SP_irq (boot state absent) stops with hle-irq-stack-invalid, schedules zero bus work, and writes no IWRAM bytes"
    requirement: HLE-16
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle.irq"
        status: pass
    human_judgment: false
  - id: D4
    description: "All seven HLE IRQ stop reasons (two from plan 01 plus five here) have stable runner names and runner_test table rows"
    requirement: HLE-16
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R runner\\.unit"
        status: pass
    human_judgment: false

duration: 10min
completed: 2026-12-10
status: complete
---

# Phase 51 Plan 02: IRQ Handler Validation, Stack Guard, and Nested Refusal Summary

**A hostile IRQ handler word now resolves to a validated ARM address or a distinct named terminal stop before any fetch or write, and a re-entrant entry is refused with hle-irq-nested while the trampoline frame and banks stay intact.**

## Performance

- **Duration:** 10 min
- **Started:** 2026-12-10T09:33:53Z
- **Completed:** 2026-12-10T09:44:03Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- Added `gbl_cpu_hle_validate_handler`, which clears bit 0 to force ARM, refuses a set bit 1 as unaligned, and classifies the handler and its +4 refill word through `gbl_bus_region_for_address`: zero, BIOS, I/O, unaligned, unmapped, and ROM-tail words each become a distinct named stop; EWRAM, IWRAM, and in-image ROM are accepted.
- Appended five stop reasons (22-26) to the enum and the `gbl_cpu_stop_result` GUEST_STOP group, and mapped all seven HLE IRQ reasons (including plan 01's two) to stable hyphenated runner names and `runner_test` rows.
- Moved the nested check to the top of `gbl_cpu_plan_hle_irq_entry`: an active trampoline stops with `GBL_CPU_STOP_HLE_IRQ_NESTED` before the pointer read, the stack guard, or any data slot.
- Kept the plan-01 stack guard semantics and added `hle.irq` coverage for zero SP_irq: `hle-irq-stack-invalid` with zero bus work and no IWRAM write.
- Added the table-driven pointer-class matrix plus nested and stack-invalid tests; `hle.irq` now runs 29 assertions.

## Task Commits

Each task was committed atomically:

1. **Task 1: Handler-pointer validation, stack guard, and nested refusal** - `cfb167d3` (feat)
2. **Task 2: Pointer-class, nested, and stack-invalid unit matrix** - `4fdf8d68` (test)
3. **Gate sync: phase41 stop-reason table** - `4a93683b` (fix)

**Plan metadata:** see the plan-completion commit that follows this SUMMARY.

## Files Created/Modified

- `include/gamebloke/gamebloke.h` - five append-only HLE IRQ stop reasons (22-26)
- `src/cpu.c` - `gbl_cpu_hle_validate_handler`, fetch-region helper, nested-first entry planning, GUEST_STOP mapping
- `runner/run.c` - seven stop-name cases (plan-01 and plan-02 reasons)
- `tests/runner_test.c` - seven guest-stop JSON matrix rows with exact strings
- `tests/cpu_test.c` - pointer-class, nested-refusal, and stack-invalid tests; `hle.irq` count 12 -> 29
- `tests/gates/phase41_measure.py` - stop-reason table extended through 26
- `tests/gates/test_phase41_measure.py` - header-parity member count 20 -> 27

## Decisions Made

- The validator returns a validated ARM address (never zero) or 0 with an out stop reason; `GBL_CPU_STOP_NONE` marks success. This keeps the entry planner's mapping to `HLE_STOP` trivial.
- Region precedence is BIOS, then I/O, then fetchable-region, then ROM extent; both the handler and its +4 refill word must be fetchable. A ROM pointer is accepted only when `handler + 8 <= 0x08000000 + rom_length` in 64-bit arithmetic.
- Nested refusal is the first branch in the planner so it cannot read guest memory or mutate the stack even if the handler word is hostile.
- The stack guard remains the plan-01 word-alignment / SP>=24 / first-and-last-word-in-EWRAM-or-IWRAM check; the boot-state-absent test exercises it with SP_irq=0.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Synced the phase41 measurement stop-reason table**
- **Found during:** overall canonical CI (`cmake --workflow --preset ci`)
- **Issue:** `tests/gates/test_phase41_measure.py::test_cpu_stop_table_equals_header` pins `phase41_measure.CPU_STOP` to the `gbl_cpu_stop_reason` enum. Plan 01 had already added values 20-21 without updating it, so the gate was stale at 20 members before this plan; appending 22-26 widened the gap to 27.
- **Fix:** Added values 20-26 to `phase41_measure.CPU_STOP` and updated the expected member count to 27. This mirrors the same fix documented for value 19 in Phase 50.
- **Files modified:** `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py`
- **Verification:** `ctest --test-dir build/ci -R "gates.phase41.measure.unit"` passes; full `cmake --workflow --preset ci` reports 100% (1329/1329).
- **Committed in:** `4a93683b`

---

**Total deviations:** 1 auto-fixed (1 missing critical)
**Impact on plan:** The fix restores an enum/table parity gate that was already stale from plan 01; no behavior or scope change to the trampoline.

## Issues Encountered

- The first canonical CI run failed only on the phase41 measure parity gate (27 != 20). After the table sync, the full workflow passed with no other failures. The remaining 726 skipped tests are the arm-toolchain-absent diagnostics cases, unchanged by this plan.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 51-03 can rely on every invalid handler word and every re-entrant entry producing a distinct named stop before any effect.
- Plan 51-04 owns the registry planner tag (`none` -> `irq`), the contract/evidence prose, and the parity/evidence gate updates; this plan leaves those untouched.
- The seven HLE IRQ stop reasons now have enum values, GUEST_STOP mapping, runner names, and runner_test rows, so later plans can assert them at the runner boundary.

## Self-Check: PASSED

- `build/ci/cpu_test hle.irq` exits 0 with 29/29 assertions.
- `ctest --test-dir build/ci -R "runner\\.unit"` passes.
- `ctest --test-dir build/ci -R "gates.phase41.measure.unit"` passes.
- `cmake --workflow --preset ci` exits 0 with 1329/1329 tests passing (726 arm-toolchain skips).
- Task commits exist on `gsd/phase-51-irq-trampoline`: `cfb167d3`, `4fdf8d68`, `4a93683b`.
