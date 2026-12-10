---
phase: 53-cpufastset-and-runner-result-evidence-integration
fixed_at: 2026-12-10T15:13:24Z
review_path: .planning/workstreams/bios-less-service-path/phases/53-cpufastset-and-runner-result-evidence-integration/53-REVIEW.md
iteration: 1
findings_in_scope: 5
fixed: 5
skipped: 0
status: all_fixed
---

# Phase 53: Code Review Fix Report

**Fixed at:** 2026-12-10T15:13:24Z
**Source review:** `53-REVIEW.md`
**Iteration:** 1

**Summary:**
- Findings in scope: 5 (4 Critical, 1 Warning)
- Fixed: 5
- Skipped: 0

Scope was `critical_warning`: Info findings IN-01 through IN-06 (including the
necessity-marked IN-02) were left in `53-REVIEW.md` for a later pass.

## Fixed Issues

### CR-01: `asan` lane configure fails — new tests missing from `tests/inventory/asan.txt`

**Files modified:** `tests/inventory/asan.txt`
**Commit:** `7da06093`
**Applied fix:** Added `cpu.hle.cpufastset core,cpu,unit` after `cpu.hle` and
`hle.runner.cpufastset gate,hle,integration,runner` before `hle.runner.cpuset`,
preserving the file's sorted order. Verified with the asan configure check.

### CR-02: `gates.phase41.measure.unit` fails — stop-reason table not extended

**Files modified:** `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py`
**Commit:** `ac065d59`
**Applied fix:** Added `27: "GBL_CPU_STOP_HLE_CPUFASTSET_GUARD"` to `CPU_STOP` and
raised the expected header enum member count in `test_cpu_stop_table_equals_header`
from 27 to 28. Ran `test_phase41_measure`: 94 tests passed.

### CR-03: `timer0.guest.cli` fails — new control row breaks the legacy-index comparison

**Files modified:** `tests/gates/timer0_guest.cmake`
**Commit:** `3fbb5ceb`
**Applied fix:** Added
`-DGBL_CONTROL_HLE_CPUFASTSET_IMAGE=${fixtures}/owned-hle-cpufastset.gba` next to
the existing CpuSet image argument in `run_fixture_index`, so the legacy index
builds the same control rows as the main fixture-index command. Ran
`timer0.guest.cli`: passed (5.94 s).

### CR-04: `hygiene.tree` fails on the phase's own research document

**Files modified:** `53-RESEARCH.md`, `53-REVIEW.md`
**Commit:** `054eaa44`
**Applied fix:** Reworded the research document's absolute home-directory path to
name the project's `.claude/CLAUDE.md` relatively, and reworded the stop-reason
line so it no longer matches the credential-assignment heuristic. The committed
review report quoted both offending strings verbatim, so the same two lines in
`53-REVIEW.md` were reworded identically to leave the tree green. Ran
`sh scripts/hygiene.sh --tree`: `hygiene: ok (1201 files)`.

### WR-01: New stop-reason token missing from the direct runner classifier matrix

**Files modified:** `tests/runner_test.c`
**Commit:** `51922a1b`
**Applied fix:** Added the
`GBL_CPU_STOP_HLE_CPUFASTSET_GUARD` / `hle-cpufastset-guard` direct-stop row to
`gbl_test_guest_stop_json_matrix`, mirroring the existing CpuSet guard row. Ran
`runner.unit`: 45 checks passed, exit 0.

## Verification

All gates ran in the main checkout (`workflow.use_worktrees` is `false` for this
project, so no isolated worktree was created).

| Check | Command | Result |
|-------|---------|--------|
| Focused tests | `ctest --test-dir build/ci -R '<focused set>'` | 18/18 passed |
| asan configure | `cmake --preset asan -DCMAKE_C_COMPILER=/usr/bin/clang` | exit 0 (inventory compare clean) |
| timer0 gate | `ctest --test-dir build/local-timer0 -R '^timer0[.]guest[.]cli$'` | 1/1 passed |
| hygiene | `sh scripts/hygiene.sh --tree` | ok (1201 files) |
| canonical lane | `cmake --workflow --preset ci` | exit 0, 1332/1332 tests passed |

Notes: the asan preset pins `clang-21`, which is not installed on this host, so
the configure check was run with a command-line `CMAKE_C_COMPILER=/usr/bin/clang`
override (AppleClang 21). This exercises the same configure-time inventory
compare that CR-01 fixed.

Constraints held: no BIOS bytes, no save access, owned synthetic content only;
`agb` v16 pins and the mask-0 path are unchanged; CpuSet output is byte-identical.

---

_Fixed: 2026-12-10T15:13:24Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
