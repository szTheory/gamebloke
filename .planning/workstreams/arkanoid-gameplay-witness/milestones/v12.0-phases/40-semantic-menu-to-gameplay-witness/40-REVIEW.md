---
phase: 40-semantic-menu-to-gameplay-witness
reviewed: 2026-12-05T00:00:00Z
depth: standard
files_reviewed: 8
files_reviewed_list:
  - tests/witness/rkanoid_witness.c
  - tests/witness/rkanoid-witness-facts.txt
  - tests/gates/rkanoid_witness.cmake
  - tests/gates/rkanoid_witness_oracle.cmake
  - tests/gates/rkanoid_witness_controls.cmake
  - tests/diagnostics.cmake
  - tests/inventory/diagnostics-arm.txt
  - docs/verification.md
findings:
  critical: 0
  warning: 3
  info: 4
  total: 7
  necessity: 0
status: issues_found
---

# Phase 40: Code Review Report

**Reviewed:** 2026-12-05
**Depth:** standard
**Files Reviewed:** 8
**Status:** issues_found

## Summary

No blockers. The C driver's argument validation, buffer bounds (events list,
canonical text, blocks and stack windows, epoch count), allocation and error paths
and JSON output are sound. All free-form values reaching the output are validated
(label charset, digits-only events text, lowercase hex), and nothing run-derived
(clock, pointer, path) is printed. The gate fails closed on every path I traced.
That covers a nonzero driver exit, an unparsable transcript, a missing nm or
objdump row, and a facts mismatch. Each negative control matches an anchored
reason regex, so none passes by an unrelated failure. Docs hold the claim ceiling
and contain no home paths. The findings below are weaknesses in what the checks can
detect, not wrong behavior today.

This review was static; I did not run the gate or the controls.

## Warnings

### WR-01: Sample deadlines and cycles are never checked against the oracle's own constants

**File:** `tests/gates/rkanoid_witness_oracle.cmake:19` (also `tests/witness/rkanoid_witness.c:34-37`, `tests/gates/rkanoid_witness.cmake:488`)
**Issue:** The sampling point is defined twice. The driver uses 197120 + 264 and
`GBL_PPU_FRAME_CYCLES`. The oracle uses `WITNESS_SAMPLE_OFFSET` 197384 and
`WITNESS_FRAME_CYCLES` 280896. A comment says they "must equal" each other, but
nothing enforces it. `witness_evaluate_transition` never reads `deadline` and
never bounds `cycle - deadline`. The driver can therefore drift, for example if
the PPU constant changes or the margin is edited. Every run, controls and
replay included, would then sample at a different point, and the gate would stay
green. Only the printed `bound_cycle` and the synthetic controls would use the
stale values. `witness_check_same_sampling` compares variants to each other, so a
uniform drift is invisible. A sample whose `cycle` is far past its deadline also
passes.
**Fix:** In `witness_evaluate_transition` and `witness_evaluate_control`, require
`deadline == epoch * WITNESS_FRAME_CYCLES + WITNESS_SAMPLE_OFFSET` and
`0 <= cycle - deadline <= WITNESS_SAMPLE_CYCLE_TOLERANCE` for every sample. Failing
that returns `FAIL anomalous-sample`. Add a synthetic control for it in
`rkanoid_witness_controls.cmake`.

### WR-02: The "no import activity" assertion in the controls test cannot fail

**File:** `tests/gates/rkanoid_witness_controls.cmake:413-418`
**Issue:** The comment says no source directory exists afterwards and the gate's
scratch is gone. The code checks only `${WORK}/source` and `${fake_root}/source`.
The gate never writes there. Its scratch is created by `rkanoid_supervise.py`
under `${BIN}/homebrew-rkanoid-*`. The check is true by construction, and
`ctl_ok(gate-cases-no-import-activity)` reports a case that tested nothing. The
real guarantee is the stage-name match in `ctl_gate`. That match is weaker than
the comment implies, because it relies on a negative regex over `source|patch_sha256|image_sha256`.
The header also calls the test offline, yet `ctl_gate` runs the real gate, which
needs python3 and the supervisor and writes under the real `BIN`.
**Fix:** Either drop the case, or make it real: snapshot
`file(GLOB ... "${BIN}/homebrew-rkanoid-*")` before and after the `ctl_gate` calls
and require equality. Correct the "offline" wording to say the toolchain-stage
cases run the real gate.

### WR-03: Child timeouts can exceed the supervised worker budget, which weakens the "visible FAIL" guarantee

**File:** `tests/gates/rkanoid_witness.cmake:154` (also `:277`, `:283`, `:291`, `:437`)
**Issue:** The worker timeout is 100 s. In the worst case the worker spends up to
60 + 90 + 90 s in make, 60 s in import and 30 s per driver run, across about 14
driver runs. A slow hosted runner would hit the supervisor kill instead of a
stage-named `witness_fail`. That is still a failure, since `rkanoid_supervise.py`
returns a nonzero status, but the reason would be the generic "supervised worker
failed", with no stage and no `checks_not_run` line. This is a diagnosability gap,
not a vacuous pass. The CTest limit of 120 s leaves 20 s of headroom.
**Fix:** Have the worker track elapsed time and emit a stage-named failure when a
stage budget is blown. Alternatively, raise the CTest and worker limits together
and document the measured Linux x64 runtime once the hosted job has run.

## Info

### IN-01: A stale receipt from an earlier passing run survives a failing run

**File:** `tests/gates/rkanoid_witness.cmake:631-657`
**Issue:** The receipt is written only at the end, and nothing deletes the old
file at the start of the gate. After one pass followed by a failing run, the
ignored `build/.../witness/rkanoid-witness-receipt.txt` still reads `replay=identical`.
It is local only, but a person or script that reads it will see a pass. The
`EXISTS` check after `file(WRITE)` is also redundant, because `file(WRITE)`
already fails fatally.
**Fix:** `file(REMOVE "${receipt_file}")` at the start of the `receipt` setup, or
better at the top of the worker. Drop the redundant `EXISTS` check.

### IN-02: Driver ignores stdout write failure and treats EINTR as a read failure

**File:** `tests/witness/rkanoid_witness.c:331-340, 526-550`
**Issue:** `read()` returning -1 with `EINTR` is reported as `rom-shape-refused`.
Output errors from `printf` and `fflush` are never checked, so a full pipe could
produce truncated JSON with exit 0. The gate still catches that, because
`string(JSON)` on the truncated text fails and the transcript is rejected. This is
only a robustness note for the driver as a standalone tool.
**Fix:** Retry on `EINTR`. After the final `printf`, return 1 if `fflush(stdout)`
or `ferror(stdout)` reports an error.

### IN-03: The `wrong-state-address` negative control is coupled to the image layout

**File:** `tests/gates/rkanoid_witness.cmake:591-596`
**Issue:** The shifted address is `gBlocks + 0x2000`. If a future image places
gBlocks high enough that this plus the size leaves IWRAM, the driver refuses the
arguments (exit 2). `witness_run_driver` then reports `driver-refused`, so the
gate fails closed but gives a misleading reason. It does not pass for the wrong
reason. The current facts make it fit.
**Fix:** Pick the shift as `-0x2000` when the sum would leave IWRAM, or assert the
range in the gate and name it (`negative-control-address-out-of-range`).

### IN-04: Unwrapped long lines and duplicated rule text

**File:** `docs/verification.md` (Stability rule paragraph) and `tests/gates/rkanoid_witness_oracle.cmake:47`
**Issue:** The WITNESS_MIN_STABLE rule is one 200-plus-character line. The
oracle comment and the docs state the same rule and the same bound arithmetic
twice. Edits will drift apart.
**Fix:** Wrap the line and keep one source of truth. The docs can link to the
oracle file's comment.

---

_Reviewed: 2026-12-05_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
