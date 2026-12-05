---
phase: 39-gate-hardening
plan: 03
subsystem: gates
tags: [receipt-validation, python-unittest, stale-digest, containment]
requires: [39-02]
provides:
  - "phase37_arm.py validate --kind {fast,lane,cost} subcommand (validate_receipt, validate_receipt_file)"
  - "tests/gates/test_phase37_receipts.py (18 tests)"
affects: [39-04]
key-files:
  created: [tests/gates/test_phase37_receipts.py]
  modified: [tests/gates/phase37_arm.py]
decisions:
  - "Containment of every retained path is checked before any retained file is hashed"
  - "Status is checked before the remaining required keys so a refused receipt reports receipt-not-passing"
metrics:
  tasks: 2
status: complete
actuals:
  tokens: 40000
  tasks: 2
  commits: 4
plan_head_before: f627e91ec766e6cd21ffd21be6034561d538e3b0
plan_head_after: b0b9f4a9fae7f888e07cceed985102aca17cba02
requirements-completed: [GATE-02]
---

# Phase 39 Plan 03: Receipt validate subcommand Summary

`phase37_arm.py validate --kind fast|lane|cost --receipt PATH [--expect-sha256 HEX] [--require-files]` now accepts well-formed passing receipts and refuses malformed, wrong-schema, stale-digest, not-passing, ceiling-violating and out-of-tree ones with stable reason codes. It is read-only, hermetic (no git, subprocess, modules(), or private/ reads) and classified as private-free.

## Commits

- 8e6ec2d: Task 1 RED (core contract tests)
- f59989c: Task 1 GREEN (strict parse, schema, keys, status, digest-shape checks)
- 0d039ec: Task 2 RED (evidence-bound tests)
- b0b9f4a: Task 2 GREEN (digests, containment, ceilings, recursion, CLI)

## Evidence

- RED by name, Task 1: test_positive_each_kind_accepted and test_wrong_schema_each_kind_pair_rejected (plus malformed, unknown schema, missing key/type, not-passing) ERROR because validate_receipt_file did not exist.
- RED by name, Task 2: test_stale_retained_report_bytes_rejected, test_path_escape_rejected_before_hashing, test_containment_resolves_both_sides_tmp_alias, test_cli_exit_codes failed before the production edit (23 failures, 1 error).
- GREEN: `python3 -B -m unittest test_phase37_receipts test_phase37_fresh_clone test_phase37_arm test_phase37_compare` ran 53 tests, OK. `phase37_arm.py self-test` passes. `validate --kind fast --receipt build/none.json` exits 2 with `phase37-arm: refused validate: missing-report`.
- Anchors: `if doc.get("schema") != RECEIPT_SCHEMAS[kind]:`, `if actual_sha != recorded_sha:` and `if actual_size != recorded_size:` each appear exactly once.
- Same-length byte flip in a retained report is caught by the sha comparison; the size check is a separate statement.
- Containment resolves the receipt directory, ROOT/build, ROOT/private and each candidate before comparing (parents-membership); the macOS /var vs /private/var alias passes with real files, sibling, other-tempdir and symlink-out cases are refused.
- Real-receipt cross-check, cost: newest measured receipt `run-cost-20261205T044343Z/cost.json` -> exit 0, 3 retained reports absent (after.lane_receipt scratch collection, junit, test_log), reported as `retained-report-absent`.
- Real-receipt cross-check, fast: newest passed receipt `run-phase38-fast-20261205T054109Z/fast.json` -> exit 2 `stale-driver`, the intended outcome since the driver changed after it was written.
- phase35_benchmark.py, phase36_profile.py, CMakeLists.txt, contract_case.cmake untouched.

## Skipped checks

- Neither cross-check was skipped: both ran against real local receipts (outcomes above).
- CTest registration of test_phase37_receipts and the two validate mutation controls (broken_validate_schema, broken_validate_stale) are Plan 04 by design; the full ctest lane and hosted CI were not run here.

## Deviations from Plan

**1. [Rule 1 - Bug] Containment must precede all hashing**
- **Found during:** Task 2 GREEN
- **Issue:** Checking and hashing entry by entry hashed valid entries before an escaping entry was reached, so test_path_escape_rejected_before_hashing failed.
- **Fix:** Two passes: resolve and contain every retained path first, then hash.
- **Commit:** b0b9f4a

**2. Status checked before remaining required keys.** A real refused receipt may carry fewer keys; checking status first reports receipt-not-passing instead of receipt-malformed. A missing or non-string status is still receipt-malformed.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

tests/gates/test_phase37_receipts.py exists; commits 8e6ec2d, f59989c, 0d039ec, b0b9f4a are on the branch.
