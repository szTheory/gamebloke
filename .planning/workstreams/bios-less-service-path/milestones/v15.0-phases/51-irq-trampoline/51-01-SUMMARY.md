---
phase: 51-irq-trampoline
plan: 01
subsystem: cpu-core / hle
tags: [hle, irq, trampoline, cpu, arm7tdmi, sentinel, unit-tests]

requires:
  - phase: 50-hle-registry-boot-state
    provides: "GBL_HLE_SERVICE_IRQ mask bit, the irq registry row, and SP_irq=0x03007FA0 boot state"
provides:
  - "GBL_CPU_UNIT_HLE_IRQ and GBL_CPU_UNIT_HLE_IRQ_RETURN asynchronous unit kinds"
  - "gbl_cpu_state.irq_trampoline_active and GBL_HLE_IRQ_RETURN_SENTINEL (0x03007FF4)"
  - "gbl_cpu_plan_hle_irq_entry, gbl_cpu_hle_irq_execute_entry, gbl_cpu_plan_hle_irq_return"
  - "top-of-loop sentinel gate that intercepts sentinel and sentinel - 4"
  - "hle.irq selector with a full entry/handler/epilogue round trip and mask controls"
affects: [51-02, 51-03, 51-04, 52-wait-services]

actuals:
  tokens: 7897
  tasks: 2
  commits: 2
  plan_head_before: 3b347d86bc4cd988ca776aea94cdcd15908d9fe4
  plan_head_after: df987eaf38edc8a28195422c3938e248ba3720a0

tech-stack:
  added: []
  patterns:
    - "Asynchronous HLE machine action planned at the boundary sampler, executed through the normal time/data-slot/fetch pipeline"
    - "Top-of-loop sentinel gate for a non-instruction trap address, gated on an active bit and the HLE mask"
    - "One status effect per unit: the IRQ mode switch is committed imperatively, the epilogue restores CPSR through the single status effect"

key-files:
  created: []
  modified:
    - src/cpu.c
    - include/gamebloke/gamebloke.h
    - tests/cpu_test.c
    - tests/state_check.h
    - tests/core.cmake
    - tests/inventory/ci.txt
    - contracts/hle-evidence.json

key-decisions:
  - "Sentinel is 0x03007FF4 in the BIOS-reserved IWRAM tail; sentinel - 4 (0x03007FF0) is also readable and accepted"
  - "The entry charges exactly one internal cycle through unit.internal_cycles; the six frame writes and six epilogue reads are normal bus data slots"
  - "The entry cost covers the direct IWRAM handler-pointer read; the pointer is not a timed bus transaction"
  - "Register effects in the epilogue pin GBL_CPU_MODE_IRQ literally, because SUBS PC, LR, #4 restores CPSR from SPSR_irq before the sentinel gate fires"
  - "The trampoline never acknowledges IF; the test clears IF before the resume run to simulate the guest handler's ack"

patterns-established:
  - "Sentinel interception: compare execution_address at the top of the run loop, clear the pipeline, and skip decode"
  - "Nested-entry prevention groundwork: the sampler is guarded by !asynchronous_irq and the pipeline is invalidated in the gate"

requirements-completed: [HLE-14]

coverage:
  - id: D1
    description: "An accepted boundary IRQ with the IRQ HLE bit enters IRQ mode, pushes the six-word {r0-r3,r12,lr} frame, runs the guest BX LR handler, and returns to the interrupted instruction"
    requirement: HLE-14
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle.irq"
        status: pass
    human_judgment: false
  - id: D2
    description: "Mask 0 and a mask without the IRQ bit keep the exact no-bios-irq stop with unchanged cycles, instructions, last_exception, and irq_observation"
    requirement: HLE-14
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle.irq"
        status: pass
    human_judgment: false
  - id: D3
    description: "irq_trampoline_active is part of the canonical CPU comparison, the direct-start predicate, and the HLE evidence manifest"
    requirement: HLE-14
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle.irq"
        status: pass
      - kind: integration
        ref: "ctest --test-dir build/ci -R gates\\.hle\\.evidence\\.unit"
        status: pass
    human_judgment: false

duration: 11min
completed: 2026-12-10
status: complete
---

# Phase 51 Plan 01: IRQ Trampoline Entry and Sentinel Return Summary

**Asynchronous HLE IRQ trampoline: the 24-byte BIOS frame is pushed to the IRQ stack, the guest ARM handler runs, and BX LR returns through the 0x03007FF4 sentinel to the interrupted instruction without retiring a trampoline unit.**

## Performance

- **Duration:** 11 min
- **Started:** 2026-12-10T09:17:57Z
- **Completed:** 2026-12-10T09:29:07Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- Added `GBL_CPU_UNIT_HLE_IRQ` and `GBL_CPU_UNIT_HLE_IRQ_RETURN`, both asynchronous, plus the single `irq_trampoline_active` state bit.
- The boundary sampler now branches on the IRQ HLE bit: the HLE path plans the entry, while mask-0 and IRQ-bit-clear runs keep the original exception block.
- The entry pushes exactly `{r0-r3, r12, lr}` (lr = next + 4) through normal bus write slots, switches to IRQ mode imperatively (`SPSR_irq <- CPSR`, `CPSR = IRQ|I|T0`, `SP_irq = SP - 24`, `LR_irq = sentinel`), and refills at the handler.
- The top-of-loop sentinel gate intercepts `sentinel` and `sentinel - 4`, pops the frame with six bus reads, restores CPSR from `SPSR_irq`, restores `SP_irq`/`LR_irq`, and resumes at `popped LR - 4` without retiring an instruction.
- `hle.irq` (12 assertions) covers the full round trip, the mask-0/IRQ-bit-clear controls, the direct-start predicate, and the post-round-trip inactive flag; registered in `tests/core.cmake`, `tests/inventory/ci.txt`, and `contracts/hle-evidence.json`.

## Task Commits

Each task was committed atomically:

1. **Task 1: End-to-end IRQ entry and BX LR sentinel return** - `72bc6ee8` (feat)
2. **Task 2: State-equality coverage and evidence registration** - `df987eaf` (test)

**Plan metadata:** see the plan-completion commit that follows this SUMMARY.

## Files Created/Modified

- `src/cpu.c` - unit kinds, entry/epilogue planners, entry execute step, sentinel gate, sampler branch, preflight exemption, advance branches, stop-result mapping
- `include/gamebloke/gamebloke.h` - `irq_trampoline_active`, `GBL_HLE_IRQ_RETURN_SENTINEL`, two stop reasons
- `tests/cpu_test.c` - `hle.irq` fixture and tests
- `tests/state_check.h` - active-flag coverage in `gbl_test_cpu_equal` and `gbl_test_cpu_is_direct_start`
- `tests/core.cmake` - `cpu.hle.irq` CTest registration
- `tests/inventory/ci.txt` - `cpu.hle.irq` inventory row
- `contracts/hle-evidence.json` - `cpu.hle.irq` evidence check id

## Decisions Made

- Sentinel `0x03007FF4`: readable IWRAM, does not collide with the sound-buffer pointer (0x03007FF0), flag word (0x03007FF8), or handler pointer (0x03007FFC).
- Entry cost is one internal cycle charged once via `unit.internal_cycles`; frame writes and epilogue reads are bus data slots so `run_result_components_match` holds.
- The epilogue's register effects use literal `GBL_CPU_MODE_IRQ` because the mode is not IRQ at plan time for the `SUBS PC, LR, #4` form.
- The trampoline does not acknowledge IF; the test clears IF between the return and the resume run so the resume path is not immediately re-entered.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Guarded the handler + 4 refill address overflow**
- **Found during:** Task 1 (entry planner)
- **Issue:** A guest handler word of 0xFFFFFFFC..0xFFFFFFFF (after clearing bit 0) would wrap `handler + 4` to 0 and schedule a fetch pair at the BIOS base instead of stopping.
- **Fix:** `gbl_cpu_address_add` checks the addend; on overflow the planner takes the named `GBL_CPU_STOP_HLE_IRQ_HANDLER_ZERO` stop with no fetch. Plan 02 replaces this inline validation with the full region/alignment/extent class table.
- **Files modified:** `src/cpu.c`
- **Verification:** `build/ci/cpu_test hle.irq` passes; plan 02 owns the pointer-class matrix.
- **Committed in:** `72bc6ee8`

---

**Total deviations:** 1 auto-fixed (1 missing critical)
**Impact on plan:** The guard closes a wrap-to-0 path without changing the planned valid-handler behavior or the mask-0 path.

## Issues Encountered

- The first test run used the wrong little-endian bytes for the handler pointer (0x00020000 instead of 0x02000000). Fixed by writing the pointer with `write_word`; no production change.
- `ctest -R "^cpu\."` initially reported `mutation: reuse-identity-mismatch` because building only the `cpu_test` target skips the `gbl_mutation_objects ALL` preparation. Re-running `cmake --build build/ci --target gbl_mutation_objects` restored the prepared identity; all `cpu.*` tests then passed. This is a partial-target build artifact, not a source regression.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 51-02 can build on `gbl_cpu_plan_hle_irq_entry` for the handler-pointer class table and the nested refusal; the entry planner already returns named stops before any effect.
- Plan 51-03's other return forms (`POP {pc}`, `LDMFD sp!, {...,pc}`, `SUBS PC, LR, #4`) are accepted by the sentinel gate (`sentinel` and `sentinel - 4`).
- Plan 51-04 owns the registry planner tag switch to `irq` and the parity/profile text; this plan leaves the `irq` row at `none`.
- Runner stop-name cases for the two new stop reasons are intentionally deferred to plan 02 (its build target compiles the runner switch).

## Self-Check: PASSED

- `build/ci/cpu_test hle.irq` exits 0 with 12/12 assertions.
- `build/ci/cpu_test irq.boundary` exits 0 with 4/4 assertions.
- `ctest --test-dir build/ci -R "gates\\.hle\\.evidence\\.unit"` passes.
- All `ctest -R "^cpu\\."` selectors pass after refreshing the mutation objects.
- Both task commits exist on `gsd/phase-51-irq-trampoline` (`72bc6ee8`, `df987eaf`).
