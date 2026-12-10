---
phase: 46-hle-dispatch-and-cpuset
reviewed: 2026-12-09T19:15:48Z
depth: standard
files_reviewed: 21
files_reviewed_list:
  - src/hle_services.h
  - include/gamebloke/gamebloke.h
  - src/machine.c
  - src/bus.c
  - src/cpu.c
  - runner/run.c
  - runner/run.h
  - tests/cpu_test.c
  - tests/core.cmake
  - tests/gates/core_mutation.cmake
  - tests/gates/mutation_objects.cmake
  - tests/gates/test_hle_parity.py
  - tests/gates/hle_determinism.cmake
  - tests/ci_gates.cmake
  - tests/determinism.cmake
  - tests/inventory/ci.txt
  - tests/inventory/asan.txt
  - tests/inventory/hygiene.txt
  - contracts/hle-services.json
  - docs/profile-agb-hle.md
  - docs/evidence-contract.md
findings:
  critical: 0
  warning: 1
  info: 3
  total: 4
  necessity: 1
status: issues_found
---

# Phase 46: Code Review Report (Iteration 2)

**Reviewed:** 2026-12-09T19:15:48Z
**Depth:** standard
**Files Reviewed:** 21
**Status:** issues_found

## Summary

Re-review after the iteration-1 fixes (CR-01, WR-01, WR-02, WR-03). All four fixes are present and behave as claimed:

- **CR-01 (IO destination no-op)** — `gbl_bus_project_write_lane()` (`src/bus.c:895-914`) now returns the region outcome without calling the mutating lane writer for BIOS/IO/unmapped/COUNT. The prior DISPCNT/preview mismatch cannot occur. Verified by `test_hle_cpuset_io_destination_noop`.
- **WR-01 (open-bus + DMA stream)** — `gbl_cpu_hle_swi_execute()` publishes the chained open-bus latch (`src/cpu.c:5082`) and clears `dma_stream_valid` (`:5083`). The open-bus behavior is genuinely exercised by `test_hle_cpuset_bus_side_effects` (the trailing ROM-tail fetch deliberately does not overwrite the latch). The DMA-stream clear, however, is redundant and its assertion is vacuous — see WR-01 below.
- **WR-02 (charge-point sampling)** — `gbl_cpu_build_time_operations()` captures the preview immediately after the HLE fixed-cycle internal op (`src/cpu.c:4383-4387`) and the run loop passes it to the executor (`:5682-5683`). Sampling now happens at the intended charge point, not end-of-unit. Verified by `test_hle_cpuset_source_samples_charge_point`.
- **WR-03 (return contract + parity)** — `contracts/hle-services.json` records `r3 = 0x170` and the r0/r1 rule; `tests/gates/test_hle_parity.py` parses `GBL_HLE_CPUSET_R3_RESULT` and cross-checks it. See IN-01 for a residual gap in the gate's coverage.

No critical defects and no regression in the runtime HLE path were found. Empirical evidence in this worktree: `cpu_test hle` 87/87, `hle.determinism` and `hle.determinism.mutated` agree on trace/cycles/instructions/mailbox and differ on the destination digest, `test_hle_parity.py` 10/10, and `ctest -R hle` 25/25 pass.

## Warnings

### WR-01: Redundant DMA-stream clear and a regression test that cannot fail

**File:** `src/cpu.c:5083`, `tests/cpu_test.c:18190-18200`
**Issue:** The `machine->dma_stream_valid = false;` line in `gbl_cpu_hle_swi_execute()` is already guaranteed: every successful HLE unit schedules a trailing instruction fetch (`gbl_cpu_schedule_sequential_fetch` in `gbl_cpu_dispatch_swi`, `src/cpu.c:2650`), and the run loop always performs it (`src/cpu.c:5729`). That fetch goes through `gbl_bus_read_fetch` → `gbl_bus_read_role`, which clears `dma_stream_valid` unconditionally (`src/bus.c:975`) even on a ROM-tail fallback. Consequently, `test_hle_cpuset_bus_side_effects` sets `machine.dma_stream_valid = true` and then asserts `!machine.dma_stream_valid` after one unit (`tests/cpu_test.c:18199`), but the assertion still passes if the HLE clear at `src/cpu.c:5083` is removed. The test therefore provides no regression protection for the "invalidate DMA stream" half of the WR-01 fix (the open-bus half is genuinely covered).
**Fix:** Either (a) drop the redundant clear and the vacuous assertion, documenting that the trailing fetch owns stream invalidation, or (b) keep the clear but make the test observable — e.g. invoke `gbl_cpu_hle_swi_execute()` directly with no trailing fetch, or assert the stream is invalidated at a point before the fetch. Do not present the current assertion as coverage it does not provide.

## Info

### IN-01: Parity gate pins the r3 macro but not the register-effect site

**File:** `tests/gates/test_hle_parity.py:145-163`
**Issue:** The new check greps the *definition* of `GBL_HLE_CPUSET_R3_RESULT` in `src/cpu.c` and requires its value to appear in the contract `return` text. It never verifies that this macro is the value actually written to r3 at the effect site (`gbl_cpu_add_literal_register_effect(..., 3u, ..., GBL_HLE_CPUSET_R3_RESULT)`, `src/cpu.c:2609-2610`). A change to the effect (for example a literal `0x171` or `GBL_HLE_CPUSET_R3_RESULT + 1`) while leaving the macro untouched would pass the gate, so the "fails closed on this drift class" claim is narrower than the fix report states. This is a gate-strength gap, not a current behavior defect.
**Fix:** Also assert the macro identifier appears as the r3 argument in the effect call (e.g. regex for `add_literal_register_effect\(\s*unit,\s*\(uint8_t\)3u,[^;]*GBL_HLE_CPUSET_R3_RESULT`), or add a negative test that mutates only the effect site.

### IN-02: `gbl_hle_plan.control` is written but never read

**File:** `src/cpu.c:2567` (field declared at `:145`)
**Issue:** `plan->control = control;` is the only reference to `gbl_hle_plan::control`; the executor uses `count`, `fill`, `unit_width`, and the addresses, but never `control`. The stored word is dead state.
**Fix:** Remove the `control` field and its assignment, or use it where the derived bits are recomputed if that improves clarity.

### IN-03: Dead `guard_refused` check in `gbl_cpu_hle_swi_execute`

**File:** `src/cpu.c:5023`
**Category:** necessity
**Issue:** `gbl_cpu_hle_swi_execute()` is only called when `unit.kind == GBL_CPU_UNIT_HLE_SWI` (`src/cpu.c:5682`). Plan-time guard refusal sets `unit->kind = GBL_CPU_UNIT_HLE_STOP` (`src/cpu.c:2592-2593`), and the run loop breaks on `HLE_STOP` before execution (`src/cpu.c:5425-5444`). Therefore `plan->guard_refused` is always false whenever the executor runs, and the `|| plan->guard_refused` branch at `:5023` defends a state that cannot reach this function.
**Fix:** Reduce the guard to `if (plan->count == 0u) { return true; }` and rely on the kind-based stop, or add a comment stating the caller invariant if the check is retained for defense.

---

_Reviewed: 2026-12-09T19:15:48Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
