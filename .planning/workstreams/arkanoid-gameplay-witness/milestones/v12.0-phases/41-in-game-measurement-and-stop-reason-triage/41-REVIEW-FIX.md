---
phase: 41-in-game-measurement-and-stop-reason-triage
fixed_at: 2026-12-05T22:00:00Z
review_path: .planning/workstreams/arkanoid-gameplay-witness/phases/41-in-game-measurement-and-stop-reason-triage/41-REVIEW.md
iteration: 1
findings_in_scope: 10
fixed: 10
skipped: 0
status: all_fixed
---

# Phase 41: Code Review Fix Report

**Fixed at:** 2026-12-05
**Source review:** 41-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 10 (CR-01, WR-01..WR-05, IN-01..IN-04)
- Fixed: 10
- Skipped: 0

Several findings touch the same functions in `tests/gates/phase41_measure.py`
and `tests/gates/test_phase41_measure.py`, so some commits carry more than one
finding id. Nothing owner-pinned was edited (no CMake, inventory, gate or
witness-source change; `tests/inventory/ci.txt` is unchanged).

## Fixed Issues

### CR-01: `validate` accepted hollow or forged receipts

**Files modified:** `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py`, `docs/verification.md`
**Commit:** shared with WR-04 (`fix(41): CR-01 WR-04 ...`); docs in the `docs(41): IN-03 ...` commit
**Applied fix:** `validate` now rejects unknown keys at the top level and in
`workload`, `driver` and `guest_work` (so a `verdict` key fails); pins
`workload.image_sha256`, `guest_work.image_sha256` and the retained fixture row to the
fixture digest; re-derives schedule, press and release cycles, `last_epoch`,
`deadline_cycle`, the events digest and both schedule-source digests from the current
oracle and facts files (`receipt-workload-mismatch`); requires the exact matched-pair
labels, a non-empty `variants` with the four expected variants, and exactly the driver,
fixture, oracle, facts, witness driver, witness cross-check and one record row per
sample; checks the witness cross-check values against `guest_work`; re-parses every
present record file against the receipt numbers (`receipt-record-mismatch`). `stale-driver`
now also binds the driver binary: the retained driver row must equal `driver.path` and
`driver.sha256`, and a built binary on disk must still hash to `driver.sha256`. Each rule
has a passing twin and one single-mutation negative control asserting the exact code and
the field name (`ValidateContentTests`). Mutation sensitivity was spot-checked by
disabling the row, binding and record checks, which fails the new tests.
**Status:** fixed: requires human verification (logic-class change; the checks compare
against repository-derived values, so please confirm the intended strictness).

### WR-01: guest-work equality skipped identity fields

**Files modified:** `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py`
**Commit:** `fix(41): WR-01 IN-01 compare image, events and epoch identity ...`
**Applied fix:** `check_guest_work_equal` compares `image_sha256`, `events_sha256` and
`epoch_reached` across all records and checks image and events against the pinned image
digest and the digest of the canonical events text (new `events_digest`). Single-field
mutation tests cover each, and the stub driver now emits real digests.
**Status:** fixed: requires human verification (equality logic).

### WR-02: refusal after the series could lose a stop or a finished run

**Files modified:** `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py`
**Commit:** `fix(41): WR-02 check receipt paths before the series ...`
**Applied fix:** new `preflight_paths` runs the repository-containment checks for the
driver, witness driver, fixture, schedule sources and records directory in
`measure_command` (before the run directory is made) and at the start of `finish_run`,
before any launch. The receipt write on the two stop branches goes through
`try_write_stop_receipt`, so a failure there prints a note and still returns exit 3 or 4
with the already written `OWNER-DECISION.md` and raw records. Tests: outside driver and
witness driver refuse with no launch and no record; a forced receipt failure keeps exit 3
and 4.
**Status:** fixed: requires human verification (error-path logic).

### WR-03: non-OK run status or capture-begin failure reported as `guest-stopped`

**Files modified:** `tests/witness/rkanoid_measure.c`, `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py`
**Commit:** `fix(41): WR-03 IN-02 report run refusal ...` (driver) and `fix(41): WR-03 WR-05 classify run-refused stops ...` (script and tests)
**Applied fix:** the driver zeroes `last_result` before each call, reports
`"stop":"run-refused"` with new `run_status` and `capture_status` fields for a non-OK run
status or a capture-begin failure, and keeps `guest-stopped` for a real guest stop. The
script records a `run-refused` stop of class `harness-refusal` whose cause names the run
call or the audio capture begin and its status, and `is_clean` also requires both
statuses to be 0. Rebuilt with `touch tests/witness/rkanoid_measure.c && cmake --build
build/diagnostics-arm --target rkanoid_measure` under the project warnings with no
diagnostics. Tests cover both refusal causes and a nonzero status under `window-complete`.
**Status:** fixed

### WR-04: `validate` printed plain ok with retained reports absent

**Files modified:** `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py`, `docs/verification.md`
**Commit:** shared with CR-01 (`fix(41): CR-01 WR-04 ...`)
**Applied fix:** with absent retained files and no `--require-files`, `validate` now prints
`validate partial ... retained-reports-absent=N absent=<names>` and exits 5; only a fully
present set prints `validate ok` and exits 0. `PartialValidationTests` covers ok, partial
and `--require-files`.
**Status:** fixed

### WR-05: CTest unit depended on real sleeps and many subprocess starts

**Files modified:** `tests/gates/test_phase41_measure.py`
**Commit:** `fix(41): WR-03 WR-05 classify run-refused stops; run unit suite on in-process launches`
**Applied fix:** launches are answered in-process by the same record builder the stub
scripts use (`launch_driver` patched), so most tests start no interpreter. One test keeps
the real subprocess path (clean run, kill on a 0.5 s injected timeout against a 30 s stub
sleep, exit, garbage). The two real 5 s sleeps are now simulated or use that 0.5 s kill.
Every negative control is kept. Unit suite on this host: about 9 s before, about 1.1 s now
(93 tests, including the new ones). CTest `TIMEOUT 60` is unchanged and now has large
headroom; `tests/ci_gates.cmake` is untouched.
**Status:** fixed

### IN-01: witness cross-check skipped events digest

**Files modified:** `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py`, `docs/verification.md`
**Commit:** shared with WR-01
**Applied fix:** the cross-check now compares `events_sha256` and `image_sha256` as well as
final cycles, frame and RAM digests. Retired instructions cannot be compared because the
witness output does not report them; the cross-check record states this in a
`not_compared` field and the docs say so.
**Status:** fixed

### IN-02: unused includes and unchecked output and clock results

**Files modified:** `tests/witness/rkanoid_measure.c`
**Commit:** shared with WR-03 (same hunks in the driver)
**Applied fix:** dropped `<ctype.h>` and `<errno.h>`; `measure_now_ns` returns a status and a
failure at either end is the refusal `clock-failed`; `printf`, `fputs`, `fflush` and
`ferror` on the record line are checked and a failure exits 1 with `output-failed`.
**Status:** fixed

### IN-03: docs claimed more than the implementation did

**Files modified:** `docs/verification.md`
**Commit:** `docs(41): IN-03 state exactly what validate checks ...`
**Applied fix:** the section now lists each `validate` check, the exit codes including 5,
that harness refusals exit 2 and write no receipt (so `error` is always null), the exact
`stale-driver` meaning, and which launch events become recorded stops.
**Status:** fixed

### IN-04: control-stop scratch could be a top-level root

**Files modified:** `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py`
**Commit:** `fix(41): IN-04 restrict control-stop scratch ...`
**Applied fix:** `--scratch` must be strictly below `build/` and outside the build tree;
`build`, `private`, `private/*`, the build tree and non-private paths are refused with
`evidence-root-unsafe`. A temp directory outside the repository is not offered, because
the evidence writer only creates directories under the repository root.
**Status:** fixed

## Skipped Issues

None.

## Verification

Run in the main checkout (`workflow.use_worktrees` is not used; no worktree was created),
so the numbers are reproducible from this tree.

- Unit module (`python3 -B -m unittest test_phase41_measure` in `tests/gates`): 93 tests,
  OK, about 1.1 s.
- Real `measure` run after the rebuild: 24 samples, `unique_guest_work=1`,
  `witness_crosscheck=equal`; the new receipt passes `validate --require-files` (exit 0),
  and plain `validate` prints `ok` with 0 absent. `control-stop` observed the real SWI stop.
- `sh scripts/hygiene.sh --tree`: ok. `python3 -B tests/gates/phase37_arm.py preflight`: ok.
- The full ci workflow and lane were not run, since no CMake or `ci.txt` change was made.

---

_Fixed: 2026-12-05_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
