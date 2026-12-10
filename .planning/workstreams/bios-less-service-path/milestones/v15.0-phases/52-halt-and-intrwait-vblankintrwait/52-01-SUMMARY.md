---
phase: 52-halt-and-intrwait-vblankintrwait
plan: 01
subsystem: cpu-hle
tags: [gba, arm7tdmi, hle, swi, halt, planner-dispatch, power-state, deterministic]

# Dependency graph
requires:
  - phase: 51-irq-trampoline
    provides: the boundary sampler, HALTED power state, and IRQ trampoline the Halt wake reuses
  - phase: 50-contract-registry-profile
    provides: the closed HLE service registry and per-service planner tag seam
provides:
  - gbl_hle_planner HALT/INTRWAIT/VBLANKINTRWAIT tags and gbl_hle_plan.planner discriminator
  - gbl_cpu_hle_swi_execute per-service dispatcher around the byte-identical CpuSet executor
  - Halt SWI 0x02 plan/executor mapping to the existing HALTED power state
  - hle.wait selector with Halt round-trip, immediate-pending, and mask-zero controls
affects: [52-02, 52-03, 52-04, 53, 54]

# Actuals (#2632) — chars/4 over the realized diff (estimate was 50000 tokens)
actuals:
  tokens: 4579
  tasks: 2
  commits: 2
  plan_head_before: 546ffd7fa93d67276d99d657cb2c1462c34452b9
  plan_head_after: 3b7dfefbeac69041fa9fcf518ea0d290ab5bd537

tech-stack:
  added: []
  patterns:
    - "Per-service plan/executor dispatch keyed on a planner tag stored in gbl_hle_plan"
    - "Halt reuses the existing HALTED power state and its (IF & IE) != 0 wake path"

key-files:
  created: []
  modified:
    - src/cpu.c
    - src/hle_services.h
    - tests/cpu_test.c
    - tests/core.cmake
    - tests/inventory/ci.txt
    - contracts/hle-evidence.json

key-decisions:
  - "The Halt executor skips HALTED when an interrupt is already pending (true immediate return) rather than entering HALTED and waking pending"
  - "The Halt wake authority remains gbl_cpu_wait_halted, so IME and CPSR.I are proven irrelevant without a second wait loop"
  - "The CpuSet executor body stays byte-identical behind the dispatcher; only the planner tag assignment is added"
  - "The parity gate PLANNERS mapping is intentionally left to plan 52-03, which owns the gate update and its negative controls"

patterns-established:
  - "Every registered SWI plans through its own planner tag; an unplanned or async tag is refused, never mis-executed as CpuSet"

requirements-completed: [HLE-18, HLE-20]

coverage:
  - id: D1
    description: "Halt enters the existing HALTED state when no interrupt is pending and retires exactly one instruction at 0x08000004"
    requirement: HLE-18
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#test_hle_halt_round_trip (build/ci/cpu_test hle.wait)"
        status: pass
    human_judgment: false
  - id: D2
    description: "A HALTED machine wakes on (IE & IF) != 0 with IME=0 and CPSR.I=1, leaving IF unchanged"
    requirement: HLE-18
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#test_hle_halt_round_trip (build/ci/cpu_test hle.wait)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Halt returns immediately when an interrupt is already pending and does not clear IF"
    requirement: HLE-18
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#test_hle_halt_immediate_pending (build/ci/cpu_test hle.wait)"
        status: pass
    human_judgment: false
  - id: D4
    description: "SWI 0x02 with mask 0 keeps the exact no-BIOS SVC stop, so the HLE mask gate is unchanged"
    requirement: HLE-20
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#test_hle_halt_mask_zero_control (build/ci/cpu_test hle.wait)"
        status: pass
    human_judgment: false
  - id: D5
    description: "Per-service dispatch leaves the CpuSet planner/executor byte-identical (cpu.hle 95, cpu.hle.irq 52, cpu.hle.determinism 1)"
    requirement: HLE-20
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle; build/ci/cpu_test hle.irq; build/ci/cpu_test hle.determinism"
        status: pass
    human_judgment: false
  - id: D6
    description: "The hle.wait selector is registered in core.cmake, ci.txt inventory, and the HLE evidence manifest"
    requirement: HLE-20
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R gates.hle.evidence.unit"
        status: pass
    human_judgment: false

duration: 5 min
completed: 2026-12-10
status: complete
---

# Phase 52 Plan 01: Halt through per-service planner dispatch Summary

**Halt SWI 0x02 now dispatches through a per-service planner tag that maps to the existing HALTED power state and its (IE & IF) wake path, while the CpuSet planner and executor stay byte-identical behind a new dispatcher.**

## Performance

- **Duration:** 5 min
- **Started:** 2026-12-10T12:19:03Z
- **Completed:** 2026-12-10T12:24:18Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments
- Moved the `gbl_hle_planner` enum above `gbl_hle_plan`, added `HALT`/`INTRWAIT`/`VBLANKINTRWAIT` tags and lowercase aliases, and added a `planner` discriminator to the plan struct.
- Split the old `gbl_cpu_hle_swi_execute` into a byte-identical `gbl_cpu_hle_swi_execute_cpuset` plus a per-service `gbl_cpu_hle_swi_execute` dispatcher.
- Added `gbl_cpu_hle_plan_halt` and `gbl_cpu_hle_swi_execute_halt`: enter HALTED only when `(IF & IE) & 0x3FFF == 0`, otherwise return immediately; never touch IF, IE, IME, or CPSR.
- Tagged the `halt` registry row `halt` and added an end-to-end `hle.wait` selector with round-trip, immediate-pending, and mask-zero controls.
- Registered the selector in `tests/core.cmake`, `tests/inventory/ci.txt`, and `contracts/hle-evidence.json`.

## Task Commits

Each task was committed atomically:

1. **Task 1: End-to-end Halt through per-service planner dispatch** - `d96e32c8` (feat)
2. **Task 2: Halt controls and evidence registration** - `3b7dfefb` (test)

**Plan metadata:** see final docs commit.

## Files Created/Modified
- `src/cpu.c` - planner enum move, plan discriminator, Halt plan/executor, CpuSet rename, dispatcher, dispatch case.
- `src/hle_services.h` - `halt` planner tag and updated tag comment.
- `tests/cpu_test.c` - `prepare_hle_wait_machine`, three Halt tests, `hle_wait_functions`, `hle.wait` group (8 assertions).
- `tests/core.cmake` - `hle.wait` selector in the cpu_test foreach.
- `tests/inventory/ci.txt` - `cpu.hle.wait core,cpu,unit` row.
- `contracts/hle-evidence.json` - `cpu.hle.wait` check id.

## Decisions Made
- Halt skips HALTED when an interrupt is already pending (true immediate return) instead of a transient HALTED + `WAKE_PENDING`; the existing `gbl_cpu_wait_halted` pending branch remains the wake authority for an externally HALTED machine.
- The CpuSet planner change is limited to `plan->planner = GBL_HLE_PLANNER_CPUSET`; the rest of the body is unchanged, proven by `cpu.hle` (95), `cpu.hle.irq` (52), and `cpu.hle.determinism` (1) all passing.
- The synthetic handler encodings use the corrected MOV immediates from the plan (`0xE3A01403` for 0x03000000, `0xE3A03301` for 0x04000000), each verified against ARM data-processing immediate rotation.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Ready for plan 52-02 (IntrWait/VBlankIntrWait wait state) to build on the dispatch seam and the shared `prepare_hle_wait_machine` fixture.
- Known sequencing dependency: `gates.hle.parity.unit` reports one expected finding — `table: halt planner tag is 'halt', expected 'none'` — because the parity gate's `PLANNERS` mapping is owned by plan 52-03. This plan's file scope excludes that gate by design; 52-03 adds the mapping and the wrong-tag negative controls. It is not a behavioral regression: every Halt/CpuSet selector and the evidence gate pass.

---
*Phase: 52-halt-and-intrwait-vblankintrwait*
*Completed: 2026-12-10*

## Self-Check: PASSED
