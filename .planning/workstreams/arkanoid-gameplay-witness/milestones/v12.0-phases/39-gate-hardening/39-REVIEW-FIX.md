---
phase: 39-gate-hardening
fixed_at: 2026-12-05T00:00:00Z
review_path: .planning/workstreams/arkanoid-gameplay-witness/phases/39-gate-hardening/39-REVIEW.md
iteration: 1
findings_in_scope: 3
fixed: 3
skipped: 0
status: all_fixed
---

# Phase 39: Code Review Fix Report

**Scope:** Critical and Warning only (WR-01..WR-03). IN-01..IN-03 left untouched.
**Where edited:** main checkout (`workflow.use_worktrees=false`). Verification ran in the main checkout.

## Fixed Issues

### WR-01: compare guard ran after module load
**Files:** `tests/gates/phase37_compare.py`, `tests/gates/test_phase37_compare.py`
**Commit:** 88f63d3
`main()` now enters the `try` first, calls `require_private_evidence(ROOT)` only for commands in `PRIVATE_DEPENDENT_COMMANDS`, and only then calls `modules()`. Import failures now surface as a `phase37: refused` exit 2, not a traceback.
**Tests added (RED first):** `test_main_guard_precedes_module_load`, `test_main_module_load_failure_is_a_refusal_not_a_traceback`.

### WR-02: validate could pass unchecked retained reports
**Files:** `tests/gates/phase37_arm.py`, `tests/gates/test_phase37_receipts.py`
**Commit:** fba0c30 (shared with WR-03, same function)
`collect_retained` now fails `receipt-malformed` for an entry with only one of `path`/`sha256`, and for any non-object value, including lists, strings and null. `validate_receipt` also fails `receipt-malformed` when no retained reports are recorded. For cost receipts, both `before` and `after` must have entries.
**Tests added (RED first):** `test_incomplete_retained_entry_rejected`, `test_malformed_retained_shapes_rejected`, `test_empty_retained_reports_rejected`.
Status: fixed. This is a logic change in the validator, so it is worth a human check of the "empty is never legitimate" assumption. Every passing receipt producer in `phase37_arm.py` records at least the junit, collection and test_log entries when they exist.

### WR-03: nested lane receipt double-read and widened root
**Files:** `tests/gates/phase37_arm.py`, `tests/gates/test_phase37_receipts.py`
**Commit:** fba0c30
- Added `read_regular_bytes` (lstat regular-file check, `MAX_REPORT_BYTES` cap). `sha_file` now uses it.
- `validate_receipt` reads each retained report once. The digest, the size check and the nested lane parse all use that buffer.
- New `root_dir` parameter: the nested lane validation passes the outer receipt dir as its containment root, so it is no longer widened to `candidate.parent`. Relative paths in the nested receipt still resolve against `candidate.parent`.
**Tests added (RED first):** `test_nested_lane_bytes_are_hashed_and_parsed_once` (swaps the file after the digest-checked read), `test_nested_lane_applies_size_and_regular_file_checks`, `test_nested_lane_keeps_the_outer_containment_root`.
Note: the root widening has no externally observable effect, because the lane receipt itself must already lie inside the allowed roots. The containment test therefore asserts the `root_dir` argument passed through the recursion.

## Skipped Issues

None. Info findings IN-01, IN-02 and IN-03 were out of scope for this run.

## Verification

- `cd tests/gates && python3 -B -m unittest test_phase37_receipts test_phase37_fresh_clone test_phase37_arm test_phase37_compare`: 61 tests OK.
- `phase37_arm.py self-test` passed. `phase37_arm.py preflight` ok.
- `cmake --preset ci` and `ctest -R '^gates\.'`: 11/11 passed, which equals the 11 `gates.` rows in `tests/inventory/ci.txt`. No registered test was added, so `ci.txt` and `ci_gates.cmake` are unchanged.
- No mutation-control anchors were touched, so `python_gate_controls.py` is unchanged. No `__pycache__` left behind. Owner-pinned files not edited.

---

_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
