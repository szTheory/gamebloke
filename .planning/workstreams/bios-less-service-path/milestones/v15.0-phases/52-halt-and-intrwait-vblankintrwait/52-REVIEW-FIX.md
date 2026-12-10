---
phase: 52-halt-and-intrwait-vblankintrwait
fixed_at: 2026-12-10T13:30:24Z
review_path: .planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-REVIEW.md
iteration: 1
findings_in_scope: 2
fixed: 2
skipped: 0
status: all_fixed
---

# Phase 52: Code Review Fix Report

**Fixed at:** 2026-12-10T13:30:24Z
**Source review:** `.planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-REVIEW.md`
**Iteration:** 1

**Summary:**
- Findings in scope: 2 (critical + warning; `fix_scope: critical_warning`)
- Fixed: 2
- Skipped: 0

Out of scope: IN-01 (necessity), IN-02, IN-03, IN-04, IN-05 remain in
`52-REVIEW.md` for the next pass.

## Fixed Issues

### CR-01: asan lane inventory is not updated for the new `cpu.hle.wait` test

**Files modified:** `tests/inventory/asan.txt`
**Commit:** af24fa8d
**Applied fix:** Added the three sorted rows to the asan lane inventory
snapshot — `cpu.boot_state core,cpu,unit` (after `cpu.arm_transfer`),
`cpu.hle.irq core,cpu,unit`, and `cpu.hle.wait core,cpu,unit` (both after
`cpu.hle.determinism`). `cpu.boot_state` and `cpu.hle.irq` were pre-existing
gaps on this branch; `cpu.hle.wait` is the row this phase introduced.
Verified `sort -c` on the file body and confirmed the asan lane now configures
with no `configure-mismatch` (see Verification).

### WR-01: IntrWait completion is preempted by the unit-limit/budget gates

**Files modified:** `src/cpu.c`, `tests/cpu_test.c`
**Commit:** 12fd875c
**Applied fix:** Extracted the matched-bit completion into
`gbl_cpu_hle_intrwait_complete` and now invoke it as part of the
`GBL_CPU_UNIT_HLE_IRQ_RETURN` commit (immediately after
`gbl_cpu_commit_effects` and the trampoline clear), in addition to the
existing post-sampler top-of-loop check (which now calls the same helper).
A bounded run that stops on the unit limit right after the IRQ epilogue now
observes the matched flag-word bits cleared and `intrwait_active` false at the
run boundary. When the handler did not satisfy the wait, the return commit
re-enters `HALTED` so the next iteration takes the wait path. The completion
still charges no cycles and emits no trace record, and the post-sampler
ordering is preserved. Added
`test_hle_intrwait_completion_at_unit_limit` (15-unit limit) and raised the
`hle.wait` group assertion count from 27 to 30.

**Status:** fixed: requires human verification — this is a logic/state-ordering
change; Tier 1/2 checks confirm syntax and the new regression test, but the
reviewer/developer should confirm the "complete on return" semantics are what
the contract intends.

## Skipped Issues

None.

---

## Verification

Fixes were applied in the main checkout (`workflow.use_worktrees: false`), so
all results below are reproducible from this tree.

- `cmake --build build/ci --target cpu_test` — clean build, no warnings under
  the ci lane's `-Werror` warning set.
- `./build/ci/cpu_test hle.wait` — 30/30 pass, including the new
  `a bounded run that stops on the unit limit right after the IRQ epilogue
  still clears the matched bits and the wait state`.
- Negative control: temporarily removing the epilogue completion makes the new
  test fail (`not ok 28`); restoring it makes it pass — the test is a true
  regression guard.
- `./build/ci/cpu_test hle` / `hle.irq` / `hle.determinism` /
  `hle.determinism.mutated` / `boot_state` — pass.
- `ctest --test-dir build/ci -R "gates\.hle\.(parity|evidence)\.unit|hle\.lint|profile\.lint\.agb-hle"` —
  4/4 pass.
- Canonical lane `cmake --workflow --preset ci` — configure + build + test +
  ci-post all pass (ci-post ran, which only happens after the main ci test
  stage succeeded; `inventory.junit` 1330 expected / 604 ran / 726 skipped,
  allowed 726).
- asan configure check: `cmake -S . -B /tmp/gbl-asan-cfg -G Ninja -DGBL_LANE=asan
  ... -DCMAKE_C_COMPILER=cc` configures cleanly (no `inventory:
  configure-mismatch`). The `asan` preset pins `clang-21`, which is not
  installed on this host, so the configure check used `cc` (AppleClang 21.0.0)
  as the reviewer did; the asan binary was not built or run.

---

_Fixed: 2026-12-10T13:30:24Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
