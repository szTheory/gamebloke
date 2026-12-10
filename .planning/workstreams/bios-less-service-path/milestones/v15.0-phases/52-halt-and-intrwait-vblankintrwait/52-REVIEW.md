---
phase: 52-halt-and-intrwait-vblankintrwait
reviewed: 2026-12-10T13:21:16Z
depth: standard
files_reviewed: 11
files_reviewed_list:
  - contracts/hle-evidence.json
  - contracts/hle-services.json
  - docs/profile-agb-hle.md
  - include/gamebloke/gamebloke.h
  - src/cpu.c
  - src/hle_services.h
  - tests/core.cmake
  - tests/cpu_test.c
  - tests/gates/test_hle_parity.py
  - tests/inventory/ci.txt
  - tests/state_check.h
findings:
  critical: 1
  warning: 1
  info: 5
  total: 7
  necessity: 1
status: issues_found
---

# Phase 52: Code Review Report

**Reviewed:** 2026-12-10T13:21:16Z
**Depth:** standard
**Files Reviewed:** 11
**Status:** issues_found

## Summary

Reviewed the Phase 52 Halt / IntrWait / VBlankIntrWait implementation, the
per-service planner dispatch, the flag-word wait state machine, the serviceability
timeout, and the registry/profile/test changes.

What was independently verified:

- Built `cpu_test`, `timer_test`, and the ci lane in a scratch build tree with no
  compiler warnings (`-Wall -Wextra -Wpedantic -Wconversion -Wshadow`).
- `cpu_test hle.wait` passes all 27 assertions; `cpu_test hle`,
  `hle.irq`, `hle.determinism`, `hle.determinism.mutated`, `boot_state`,
  `power.boundary`, `lifecycle` pass; `timer_test time.halt.boundary`,
  `time.halt.refusal`, `time.events.order` pass.
- `gates.hle.parity.unit` (31 tests), `gates.hle.evidence.unit` (15 tests),
  `hle.lint` (6 entries), and `profile.lint.agb-hle` all pass.
- The ci lane configures cleanly (inventory parity holds for `ci.txt`).
- The asan lane does **not** configure (see CR-01).

The wait logic matches the authored contract in `contracts/hle-services.json`
and `docs/profile-agb-hle.md`: Halt enters HALTED on `(IF & IE) == 0` and wakes
independent of IME/CPSR.I; IntrWait preserves CPSR.I and IE, forces IME=1
through a data slot, keeps the upper halfword of 0x03007FF8, and the completion
clears only the matched bits; VBlankIntrWait is IntrWait(1,1); a masked or
unserviceable wait advances to the bounded timeout instead of spinning. The
`intrwait_blocked` gate (CPSR.I / IME / empty pipeline) is what prevents the
zero-cycle spin after a handler returns without writing the flag word.

The main defect is a CI-breaking inventory gap in the asan lane. The rest are an
edge case in bounded-run wait completion, one vacuous guard with a stale comment,
and coverage/duplication/documentation nits.

## Critical Issues

### CR-01: asan lane inventory is not updated for the new `cpu.hle.wait` test

**File:** `tests/core.cmake:435`
**Classification:** BLOCKER

**Issue:** Adding `hle.wait` to the `cpu_test` selector `foreach` registers
`cpu.hle.wait` in every lane that includes `tests/core.cmake` (the ci **and**
asan lanes, per `CMakeLists.txt:711`). The phase updates
`tests/inventory/ci.txt:129` but not `tests/inventory/asan.txt`. The asan lane
compares its registered test list exactly against that file, so
`cmake --workflow --preset asan` (the `asan` CI job) fails at configure time.
Reproduced directly:

```
cmake -S . -B /tmp/gbl-asan-cfg -DGBL_LANE=asan -DCMAKE_C_COMPILER=cc ...
CMake Error at cmake/InventoryCompare.cmake:57 (message):
  inventory: configure-mismatch (tests/inventory/asan.txt)
    registered but not listed: cpu.boot_state core,cpu,unit
    registered but not listed: cpu.hle.irq core,cpu,unit
    registered but not listed: cpu.hle.wait core,cpu,unit
```

`cpu.boot_state` (Phase 50) and `cpu.hle.irq` (Phase 51) are pre-existing gaps on
this workstream branch, but `cpu.hle.wait` is introduced by this phase and the
phase's own validation only runs the ci preset (`52-VALIDATION.md:23`), so the
regression is invisible to the phase's canonical lane. Under the project's
green-CI merge policy the asan job blocks the phase.

**Fix:** add the missing sorted rows to `tests/inventory/asan.txt`:

```
cpu.boot_state core,cpu,unit        # after cpu.arm_transfer
cpu.hle.irq core,cpu,unit           # after cpu.hle.determinism
cpu.hle.wait core,cpu,unit          # after cpu.hle.irq
```

Then configure/run `cmake --workflow --preset asan` to confirm parity.

## Warnings

### WR-01: IntrWait completion is preempted by the unit-limit/budget gates

**File:** `src/cpu.c:5765-5770` (gates), `src/cpu.c:6031-6053` (completion)
**Classification:** WARNING

**Issue:** The IntrWait/VBlankIntrWait completion check sits at the top of the
run loop, *after* the `unit_limit` and `cycle_budget` breaks. When a bounded run
stops on the unit limit immediately after the IRQ epilogue has committed (the
guest handler has returned), the matched flag-word bits are not cleared and
`machine->cpu.intrwait_active` stays `true` until the next `gbl_cpu_run` call.
The authored contract says the matched bits are cleared "on return"; a host that
inspects or serializes the canonical machine at a run boundary (the project
supports `unit_limit` stepping, and the canonical digest includes
`intrwait_active`/`intrwait_flags`) observes a wait that has already returned.
Guest instruction execution is not affected because the completion runs before
decode on the next call, which is why the new tests do not catch it: they need
exactly 16 units (IRQ entry + 13 handler instructions + epilogue + resume
refill); a limit of 15 leaves the wait active.

**Fix:** run the completion pass as part of the HLE IRQ return commit (immediately
after `gbl_cpu_commit_effects` / trampoline clear at `src/cpu.c:6415-6424`), or
restructure the loop so the unit-limit/budget gates cannot preempt the
completion while preserving the "completion after the boundary sampler" ordering.

## Info

### IN-01: Impossible-state guard — vacuous `HLE_SWI` kind check on the new dispatch cases

**File:** `src/cpu.c:3107-3142`
**Category:** necessity
**Classification:** INFO

**Issue:** `gbl_cpu_hle_plan_halt` (`src/cpu.c:2682-2690`) and
`gbl_cpu_hle_plan_intrwait` (`src/cpu.c:2736-2774`) never assign `unit->kind`;
`gbl_cpu_dispatch_swi` sets `GBL_CPU_UNIT_HLE_SWI` before calling them
(`src/cpu.c:3102`, `3116`, `3130`). Therefore the
`unit->kind == GBL_CPU_UNIT_HLE_SWI` conjunct in the Halt/IntrWait/VBlank cases
is always true and guards nothing. This is unlike the CpuSet case, where the
source guard legitimately flips the kind to `GBL_CPU_UNIT_HLE_STOP`. The copied
comment "A tripped guard is planned as a terminal HLE stop with no fetch" is
false for these three services; the only remaining failure is
`gbl_cpu_schedule_sequential_fetch`.

**Fix:** drop the `unit->kind == GBL_CPU_UNIT_HLE_SWI &&` conjunct for the three
new cases (or factor the shared tail), and remove the stale guard comment.

### IN-02: `wait_write == false` (IntrWait r0=0, flag not yet set) path is untested

**File:** `tests/cpu_test.c:19174-19249`
**Classification:** INFO

**Issue:** Every new wait test uses `r0=1` (discard) or the `r0=0` immediate-match
case, so `plan->wait_write` is always true. The most common IntrWait form —
`r0=0`, no matching flag at entry — is the only path that enters HALTED without
writing the flag word at entry (`src/cpu.c:2763-2765`, `5641-5648`) and is never
exercised. A regression that skipped entering the wait or cleared the flag word
on this path would not be caught.

**Fix:** add a test with `r0=0`, `r1=1`, flag word 0, then set IF/IE and have the
handler write bit 0; assert no entry clear, HALTED, one handler run, completion
clears the matched bit. Update the `hle.wait` assertion count
(`tests/cpu_test.c:20815`).

### IN-03: No Thumb-encoding coverage for the new wait services

**File:** `tests/cpu_test.c:20741-20752`
**Classification:** INFO

**Issue:** All new wait tests use ARM SWI encodings (`0xEF020000`, `0xEF040000`,
`0xEF050000`). The profile narrative claims ARM and Thumb SWI dispatch, and the
new dispatch cases pass `thumb` into `gbl_cpu_schedule_sequential_fetch`; a
Thumb `DF02`/`DF04`/`DF05` test would exercise the halfword fetch/refill path
for the wait units.

**Fix:** add a Thumb wait (or at least a Thumb Halt dispatch) test and update the
group assertion count.

### IN-04: Duplicated dispatch tail across four SWI cases

**File:** `src/cpu.c:3101-3142`
**Classification:** INFO

**Issue:** The Halt, IntrWait, and VBlank cases repeat the same
`set kind -> plan -> schedule fetch or mark unsupported` block, on top of the
CpuSet copy. The duplication is what let the stale CpuSet guard/comment
(IN-01) spread into the three new cases.

**Fix:** factor a helper that sets `GBL_CPU_UNIT_HLE_SWI`, invokes the planner,
and schedules the sequential fetch or maps failure to
`GBL_CPU_UNIT_UNSUPPORTED`.

### IN-05: `intrwait_active` header comment attributes the state to the planner

**File:** `include/gamebloke/gamebloke.h:774-779`
**Classification:** INFO

**Issue:** The comment says the fields are "Set by an IntrWait or VBlankIntrWait
plan that entered the wait state", but they are written by the commit-time
executor `gbl_cpu_hle_swi_execute_intrwait` (`src/cpu.c:5644-5647`); the planner
only computes `wait_flags`/`wait_write`/`wait_immediate`.

**Fix:** say "Set by the IntrWait/VBlankIntrWait commit when the wait is
entered".

---

_Reviewed: 2026-12-10T13:21:16Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
