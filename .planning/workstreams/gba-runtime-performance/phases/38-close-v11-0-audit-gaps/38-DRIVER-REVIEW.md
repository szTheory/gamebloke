---
phase: 38-close-v11-0-audit-gaps
reviewed: 2026-12-05T05:40:47Z
depth: standard
files_reviewed: 5
files_reviewed_list:
  - tests/gates/phase37_arm.py
  - tests/gates/phase37_compare.py
  - tests/gates/test_phase37_arm.py
  - scripts/verify-phase37-fast.sh
  - scripts/check-workflow.sh
findings:
  critical: 0
  warning: 0
  info: 2
  total: 2
status: clean
resolution_status: no_fixes_required
reviewed_driver_sha256: 88ff961b1593f2d888bf84f48b0e9949ec95daf8f8c72af558eb7a0f837efd7e
---

# Phase 38: Focused Driver Review

Supersedes `37-REVIEW.md` for the final `tests/gates/phase37_arm.py`.

**Reviewed:** 2026-12-05T05:40:47Z (reviewed at HEAD dd7457c)
**Method:** direct review (no external reviewer agent). Full read of the Plan 38-01
additions, plus a diff of every reviewed file since commit 4206a67, the last commit the
37-REVIEW.md pass could not have seen.

## Scope

- `git diff 4206a67..HEAD` over `tests/gates` and `scripts`: only `phase37_arm.py`
  (+80/-6), `verify-phase37-fast.sh` (+1) and `test_phase37_arm.py` (new, 140 lines)
  changed. `phase37_compare.py` and `scripts/check-workflow.sh` are unchanged since
  before the 37-REVIEW timestamp and are included in the freeze check only.
- Focus areas: `verify_owner_overlays`, `owner_preflight`, `run_preflight`, the
  `run_admitted` call site, the `main` dispatch, and the unit tests.

## Checklist results

- Result masking / zero exit with missing evidence: the preflight refuses with
  `ArmError`, and `main` maps it to exit 2 on stderr. `preflight` runs before `fast`
  under `set -eu`, so a refusal stops the script. No new path returns success on missing
  evidence.
- D-01 narrowness: `LIVE_UNCHECKED` is exactly `{"AGENTS.md"}` and a unit test guards
  widening. Every other owner file still refuses `owner-overlay-mismatch`. A mutation
  control proves the tests discriminate (a widened set accepts CMakeLists.txt).
- Receipt truthfulness: `owner_overlay_hashes` keeps all ten keys with live hashes.
  `owner_live_unchecked` records live and supplement hashes and a `matches` flag, so
  drift is visible rather than silently absorbed.
- Path and symlink safety: `sha_file` uses `lstat` and rejects symlinks, non-regular
  files and oversize files for both live and supplement paths. A missing live owner file
  surfaces as `OSError`, which `main` reports as `refused io-error` with exit 2.
- Preflight: checks the receipt, manifest, supplement directory and candidate patch
  exist, checks each supplement file against its manifest digest (`owner-supplement-corrupt`),
  then checks live owner files (`owner-file-drifted` with short hashes). Messages state
  that the route is local-only. Exit status 2 on refusal, 0 with a one-line summary.
- Cleanup and error paths: the new code creates no scratch directories or processes, so
  there is nothing new in `finally` blocks.
- Scope: no change to `measure_cost` (D-02 audit in 38-01 found none needed), CTest,
  ci.txt or the CI lane.

## Findings

### IN-01: preflight does not re-derive the supplement against candidate rows

`owner_preflight` validates the supplement against its own manifest, not against
`candidate_rows_sha256`. That binding is enforced later by reconstruction in
`run_admitted`, which is where AGENTS.md is still covered. Preflight is intentionally a
cheap early check, so this is by design.
Disposition: accepted, no change.

### IN-02: preflight and `fast` both run the owner comparison

A file edited between the preflight and `fast` is caught by the second comparison and by
the owner-state check at the end of the run. The duplication is intentional defense in
depth.
Disposition: accepted, no change.

## Verification at review time

- `python3 -B tests/gates/phase37_arm.py self-test`: passed.
- `python3 -B tests/gates/phase37_arm.py preflight`: ok, 10 owner files checked,
  AGENTS.md live differs from the supplement and is recorded.
- `cd tests/gates && python3 -B -m unittest test_phase37_arm test_phase37_compare`: 20 tests OK.
- `git diff --quiet HEAD -- tests/gates/phase37_arm.py tests/gates/phase37_compare.py
  scripts/verify-phase37-fast.sh tests/gates/test_phase37_arm.py`: exit 0 (frozen).

## Reviewed driver digest

`sha256(tests/gates/phase37_arm.py) = 88ff961b1593f2d888bf84f48b0e9949ec95daf8f8c72af558eb7a0f837efd7e`

No review fix commits were needed. The receipt regenerated in Task 2 must carry this
digest.
