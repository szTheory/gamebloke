---
phase: 41-in-game-measurement-and-stop-reason-triage
reviewed: 2026-12-05T00:00:00Z
depth: standard
files_reviewed: 7
files_reviewed_list:
  - tests/witness/rkanoid_measure.c
  - tests/gates/phase41_measure.py
  - tests/gates/test_phase41_measure.py
  - tests/diagnostics.cmake
  - tests/ci_gates.cmake
  - tests/inventory/ci.txt
  - docs/verification.md
findings:
  critical: 1
  warning: 5
  info: 4
  total: 10
  necessity: 0
status: issues_found
---

# Phase 41: Code Review Report

**Reviewed:** 2026-12-05
**Depth:** standard
**Files Reviewed:** 7
**Status:** issues_found

## Summary

The driver, recorder, owner-decision path and docs are mostly sound. CPU stop and termination tables match the header, SWI and IRQ stops stay distinct, every stop becomes a recorded entry, and the docs carry no speed verdict. The inventory change is one sorted row, as required. All 76 unit tests pass in about 13 s against the 60 s CTest timeout.

The main defect is that `validate` is much weaker than the docs describe. A receipt can pass `validate --require-files` while carrying almost none of the evidence the docs say is checked (CR-01). Verified by probe: a receipt with a wrong image digest, wrong schedule, wrong last_epoch, empty variants, an extra `verdict` key and a single retained row passed with `--require-files`. Secondary issues are guest-work equality gaps, a refusal path that can lose a recorded stop, and driver conflation of non-guest stops.

## Critical Issues

### CR-01: `validate` accepts hollow or forged receipts; documented checks are not enforced

**File:** `tests/gates/phase41_measure.py:1075-1082, 1085-1110, 1154-1168` (also `docs/verification.md` "How to run")
**Issue:** `check_shape` only requires `retained_reports` to be non-empty. No specific row is required: not `driver`, `fixture`, `oracle`, `facts`, any `record:*`, or `witness_crosscheck`. Nothing compares receipt content to the repository or to the retained evidence:
- `workload.image_sha256` is only checked as 64-hex, not equal to `FIXTURE_SHA256`.
- `workload.schedule`, `last_epoch`, `deadline_cycle` and `schedule_source` are not compared to `derive_schedule(root)` or to the current oracle and facts digests.
- `variants`, `paired_deltas`, `series`, `separation` and `guest_work` are only checked as dicts, apart from `guest_work.equal`.
- Retained record contents are never re-parsed to confirm they back the receipt numbers.
- Unknown top-level or nested keys are accepted, so a claim such as `"verdict": "fast"` is not rejected. Only the `ceiling` object is exact-matched.

A probe built on the test fixtures kept one retained row (`oracle`), set `image_sha256` to zeros, set a bogus `schedule` and `last_epoch`, emptied `variants`, and added a `verdict` key. `validate_receipt(..., require_files=True)` returned success. The docs say `validate` "checks the schema, the ceiling, ... the driver digest and every retained report digest", and `stale-driver` is described as protecting against rebuilds. `task_driver_sha256` is the script digest, not the driver binary digest. Driver staleness is only caught if a `driver` row happens to be present.
**Fix:**
- Require the fixed rows: `driver`, `fixture`, `oracle`, `facts`, `witness_driver`, `witness_crosscheck`, and one `record:<id>` per expected sample id (24 labels from `series.*.sample_ids`).
- Pin `workload.image_sha256 == FIXTURE_SHA256`.
- Pin `schedule_source` digests against the current oracle and facts files, and re-derive `schedule`, `last_epoch` and `deadline_cycle`.
- Pin `retained_reports["driver"].sha256 == driver.sha256`.
- Reject unknown keys, or at least reject any key containing verdict, claim or threshold outside `ceiling`.
- Add negative tests for each rule.
```python
REQUIRED_ROWS = ("driver", "fixture", "oracle", "facts", "witness_driver", "witness_crosscheck")
for row in REQUIRED_ROWS:
    if row not in data["retained_reports"]:
        raise invalid("receipt-malformed", "retained_reports lacks %s" % row)
if data["workload"]["image_sha256"] != FIXTURE_SHA256:
    raise invalid("receipt-ceiling-violated", "workload.image_sha256 is not the pinned image")
```

## Warnings

### WR-01: Guest-work equality does not compare identity fields

**File:** `tests/gates/phase41_measure.py:494-523`, `tests/gates/test_phase41_measure.py:377-401`
**Issue:** `check_guest_work_equal` compares only `final_cycles`, `retired_instructions`, `frame_sha256`, `ram_sha256` and the pcm fields. It does not compare `events_sha256` across all 24 records. It does not check `image_sha256` against the pinned fixture digest either. `parse_record` verifies only `deadline_cycle` and `last_epoch`. A launch fed a different input timeline, or a different image under a fake override, would still pass equality if the four digests happened to match. The unit tests mutate only the compared fields, so this gap is invisible to them.
**Fix:** In `check_guest_work_equal`, compare `events_sha256`, `image_sha256` and `epoch_reached` across records. In `parse_record` or `run_measurement`, require `image_sha256 == fixture_sha256`. Compute the expected `events_sha256` from the canonical events text. Add mutation cases for each.

### WR-02: A refusal after the series can lose a recorded stop or finished measurement

**File:** `tests/gates/phase41_measure.py:460-461, 715-735, 778-808, 903-930`
**Issue:** `file_row`, `rel` and `build_receipt` run only after the series. `--driver` or `--build-dir` may point outside the repo, and `--witness-driver` too. `rel()` then raises `evidence-root-unsafe`, and `main` returns 2. On the owner-decision path `OWNER-DECISION.md` has already been written, but the receipt is never written and the exit code is 2 instead of 3. A BIOS-none stop is then reported as a plain refusal. For a measured run, 24 launches of work are discarded.
**Fix:** In `measure_command`, validate that `driver`, `witness_driver` and `fixture` resolve inside ROOT before launching anything. Alternatively catch the error in `finish_run` and still write a stopped receipt.

### WR-03: Driver reports any non-OK run status or capture-begin failure as `guest-stopped`

**File:** `tests/witness/rkanoid_measure.c:476-483, 495-499`
**Issue:** When `gbl_audio_capture_begin` fails, or `gbl_cpu_run` or `gbl_cpu_run_audio` returns a non-OK status, the driver sets `stopped = true` and prints `"stop":"guest-stopped"`. `last_result` can then be stale (a previous iteration) or zeroed, and `cpu_stopped` is 0. A host or capture refusal is thus labelled as a guest stop. The Python side classifies it as `run-termination` / `core-stop` with `GBL_RUN_PROGRESS`. It is not dropped, but the cause text is misleading. The "stops are measurement, not inference" claim is weakened, and it can mask a harness fault as an emulator stop.
**Fix:** Emit the run status in the JSON, for example `"run_status"`. Use `"stop":"run-refused"` for non-OK status or capture-begin failure, and `"guest-stopped"` only when `termination == GBL_RUN_STOPPED` or `cpu.stopped`. Zero-initialize `last_result` per call, or record that it is stale.

### WR-04: `validate` accepts a receipt whose retained evidence is absent by default

**File:** `tests/gates/phase41_measure.py:1156-1163, 1171-1185`
**Issue:** Without `--require-files`, every retained report may be missing, and `validate` still returns `validate ok ... retained-reports-absent=N` with exit 0. Combined with CR-01, the default invocation verifies only the receipt's own self-consistency. The docs example uses `--require-files`, but nothing makes the weak mode visibly non-passing, and a script that checks only the exit code would treat it as a pass.
**Fix:** Make absent files exit non-zero unless an explicit `--allow-absent` flag is given. Alternatively, print `validate partial` instead of `validate ok`.

### WR-05: CTest unit depends on dozens of real subprocess starts and real sleeps

**File:** `tests/gates/test_phase41_measure.py:43-44, 255, 556` and `tests/ci_gates.cmake:180-186`
**Issue:** The unit runs about 13 s locally against `TIMEOUT 60`. About 250 Python subprocess starts happen across `StubRoot.run`, `finish` and every `ValidateCase.setUp`. Two tests also block on a real 5 s stub sleep until a 1 s timeout kills it. On a loaded or slow hosted runner, interpreter start-up cost is the dominant variable, and the headroom is under 5x. Process-kill timing also depends on the wall clock. This is the one wall-clock and host-dependent flake source in the CI-registered test.
**Fix:** Share one valid receipt across `ValidateCase` tests with `setUpClass` and mutate copies in memory, which cuts about 85 launches. Use `pairs=1` where 6 pairs are not essential. Raise the CTest `TIMEOUT` to 120, or keep it and rely on the reduced launch count.

## Info

### IN-01: Witness cross-check does not compare retired instructions or events digest

**File:** `tests/gates/phase41_measure.py:690-698`
**Issue:** The cross-check compares only `final_cycles`, `frame_sha256` and `ram_sha256`. Retired instructions and the events digest are available in the witness JSON but are not compared. A unit test already asserts "three fields not two", so this is a deliberate choice, but it is a weaker equality than the docs imply by "same schedule".
**Fix:** Compare `events_sha256` at least, or document the three-field scope.

### IN-02: Unused includes and silent return-value ignoring in the driver

**File:** `tests/witness/rkanoid_measure.c:24-25, 553-579`
**Issue:** `<ctype.h>` and `<errno.h>` are not used. `printf` and `fputs` results are never checked, so a closed stdout would exit 0 with a truncated record (the Python side would classify it as malformed). `measure_now_ns` returns 0 on `clock_gettime` failure, which is indistinguishable from a real timestamp. A failure at start or end yields a wrapped `elapsed_ns`. Python rejects it only through the `end - start != elapsed` check.
**Fix:** Drop the two includes. Make `measure_now_ns` return a status. Check `fflush(stdout)` and return 1 on error.

### IN-03: Doc claims slightly exceed the implementation

**File:** `docs/verification.md` ("How to run", "Stops and the owner decision")
**Issue:** The docs say "Every stop, refusal or unsupported-behavior event met by a launch is recorded in the receipt `stops` list". Harness-level refusals (`pair-gap-invalid`, `driver-deadline-mismatch`, `guest-output-mismatch`, `witness-crosscheck-mismatch`) raise and write no receipt. The receipt `error` field is always null and cannot carry them. The docs also say a stale receipt is refused with `stale-driver` after a rebuild. `stale-driver` compares only the script digest, and a rebuilt driver surfaces as `stale-digest` only if the `driver` row is present (see CR-01). No speed verdict or real-time or frontend claim was found, and the numeric table matches its stated arithmetic (277.1 ms is about 20 percent of 1.378 s; 7.76 fps is about 0.13 of real time).
**Fix:** Reword to "a stop met by a launch is recorded; harness refusals abort with an exit-2 code and no receipt", and correct the `stale-driver` description.

### IN-04: Control-stop scratch root can be a top-level `private/` or `build/` directory

**File:** `tests/gates/phase41_measure.py:959-963`
**Issue:** `control-stop --scratch private` or `--scratch build` passes the guard. It only excludes the measurement tree, so it writes `records/` and `OWNER-DECISION.md` directly into those roots. The `OWNER-DECISION.md` text (marked as a control) could then sit where an operator expects a real open decision.
**Fix:** Require the scratch to be at least one level below `build/` or `private/`, and reject scratch directories matching `private/phase41-*`.

---

_Reviewed: 2026-12-05_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
