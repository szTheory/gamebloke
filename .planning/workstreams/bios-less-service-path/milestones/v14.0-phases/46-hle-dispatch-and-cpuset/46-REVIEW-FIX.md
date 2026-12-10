---
phase: 46-hle-dispatch-and-cpuset
fixed_at: 2026-12-09T20:05:00Z
review_path: .planning/workstreams/bios-less-service-path/phases/46-hle-dispatch-and-cpuset/46-REVIEW.md
iteration: 2
findings_in_scope: 4
fixed: 4
skipped: 0
status: all_fixed
---

# Phase 46: Code Review Fix Report

**Fixed at:** 2026-12-09T20:05:00Z
**Source review:** `.planning/workstreams/bios-less-service-path/phases/46-hle-dispatch-and-cpuset/46-REVIEW.md`
**Iteration:** 2

**Summary:**
- Findings in scope: 4
- Fixed: 4
- Skipped: 0

The task focus extended the default `critical_warning` scope to include the
three Info findings (IN-01, IN-02, IN-03) alongside WR-01. All four were
applied.

## Fixed Issues

### WR-01: Redundant DMA-stream clear and a regression test that cannot fail

**Files modified:** `src/cpu.c`, `tests/cpu_test.c`
**Commit:** 7971c125
**Applied fix:** Removed the redundant `machine->dma_stream_valid = false;`
from `gbl_cpu_hle_swi_execute()` and the vacuous assertion (and its setup
line) from `test_hle_cpuset_bus_side_effects`. Documented that the trailing
instruction fetch scheduled by the SWI dispatch owns stream invalidation via
`gbl_bus_read_role`. Updated `CPU_TEST_GROUP("hle", N, ...)` from 87 to 86.
The open-bus latch half of the test is retained and still passes.

### IN-02: `gbl_hle_plan.control` is written but never read

**Files modified:** `src/cpu.c`
**Commit:** d71ad671
**Applied fix:** Removed the dead `control` field from `gbl_hle_plan` and its
only write (`plan->control = control;`). The local `control` value still
derives `count`, `fill`, and `unit_width` at plan time.

### IN-03: Dead `guard_refused` check in `gbl_cpu_hle_swi_execute`

**Files modified:** `src/cpu.c`
**Commit:** bb324b38
**Applied fix:** Removed the `guard_refused` field, its initialisation and
set, and the unreachable `|| plan->guard_refused` executor condition. The
executor now returns early only on `plan->count == 0u`; a comment records the
caller invariant (guard refusal converts the unit to `GBL_CPU_HLE_STOP`, which
the run loop breaks on before execution).
**Status:** fixed: requires human verification (necessity-category fix that
removes code).

### IN-01: Parity gate pins the r3 macro but not the register-effect site

**Files modified:** `tests/gates/test_hle_parity.py`
**Commit:** 63c6e276
**Applied fix:** Added `R3_EFFECT_RE`, which matches
`gbl_cpu_add_literal_register_effect(..., (uint8_t)3u, ..., GBL_HLE_CPUSET_R3_RESULT)`,
and made `check_parity()` fail when the r3 effect site does not use the macro.
Added `test_r3_effect_site_literal_fails`, a negative test that mutates only
the effect call (to a literal `0x171`) and asserts the new finding fires.

## Verification

Verification ran in the main checkout (`workflow.use_worktrees` is `false`), so
the results below are reproducible from this tree.

- `cmake --build build/ci --target cpu_test` — clean build of `src/cpu.c`
  and `tests/cpu_test.c`.
- `./build/ci/cpu_test hle` — 86/86 pass (exit 0).
- `python3 -I tests/gates/test_hle_parity.py` — 11/11 pass, including the new
  effect-site negative test.
- `ctest --test-dir build/ci -R hle` — 25/25 pass.

## Skipped Issues

None.

---

_Fixed: 2026-12-09T20:05:00Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 2_
