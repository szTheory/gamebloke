---
phase: 43-in-game-profile-and-bounded-fix
plan: 02
subsystem: profiling
tags: [sample, macos, libretro-session-throughput, rkanoid, negative-controls, validate-receipt]
requires:
  - phase: 43-01
    provides: capture subcommand, parser, binding and private receipt
provides:
  - tests/gates/test_phase43_profile.py (72 hermetic tests)
  - validate-receipt subcommand (private-free, partial exit 5)
  - kill_group closes child pipes of a killed driver
affects: [43-03, 43-04, 43-05]
tech-stack:
  added: []
  patterns: [module-wide missing-tool-path fixture, stub driver and stub sampler scripts, sha_file wrapper for the pinned stub fixture]
key-files:
  created: [tests/gates/test_phase43_profile.py]
  modified: [tests/gates/phase43_profile.py]
key-decisions:
  - "validate-receipt reuses phase41_measure need, contained_path, mismatch, invalid, parse_record and is_clean; only the key vocabulary and checks are new"
  - "A receipt with driver.override true validates (stub receipts need it); override false additionally requires build_type Release"
patterns-established:
  - "StubRoot.patched(): patch measure.ROOT, sha_file in both modules, process_identity, mach_uuid, spawn_driver, run_sampler or SAMPLE_TOOL"
requirements-completed: [PROF-01]
status: complete
duration: 45min
completed: 2026-12-05
commits: 3
plan_head_before: 36dc36cd271937100db2f0f5ab1ce9a8a4f265ac
plan_head_after: 06668cd6aacec26e1be186bc595d1014fc303acc
actuals:
  tokens: 32000
  tasks: 3
  commits: 3
---

# Phase 43 Plan 02: Capture controls and validate-receipt Summary

Every refusal of the PROF-01 capture path now has a named hermetic control with a stable code, and a retained capture receipt can be re-checked on a clone without private evidence (`validate-receipt`, exit 5 when retained files are absent).

## Tasks

| Task | Commit | Result |
|------|--------|--------|
| 1 parser and binding controls | 4c1c1f8 | ParserTests (16) and BindingTests (13) over synthetic reports; no home-path literal in the test source |
| 2 capture orchestration controls | b3b0765 | CaptureControlTests (16) with stub driver and stub sampler, one real run_bounded run, fresh-clone refusal; `kill_group` now closes pipes |
| 3 validate-receipt | 06668cd | subcommand plus ReceiptValidateTests (26 incl. classification and no-verdict checks) |

## Verification

- Full module: 72 tests OK in about 2.8 s (`python3 -B -m unittest test_phase43_profile`), also clean under `-W error::ResourceWarning`.
- `validate-receipt --receipt build/phase43-no-such-receipt.json` exits 2 (report-malformed).
- `scripts/hygiene.sh --tree` ok. Only `tests/gates/phase43_profile.py` and `tests/gates/test_phase43_profile.py` changed in this plan; phase36, phase41 and every OWNER_FILES entry untouched.
- Python 3.8 syntax was not run (no 3.8 interpreter on this host); the code uses only 3.8-safe constructs (`from __future__ import annotations`, typing generics, no 3.9+ APIs).

## Deviations from Plan

**1. [Rule 3 - Blocking] check_report_identity extraction not needed.** Plan 01 already exposes `bind_capture(sched, capture, identity, driver_uuid)`; the binding tests call it directly. No refactor.

**2. [Rule 1 - Bug] `kill_group` leaked the child's stdout and stderr pipes** on every refused capture (ResourceWarning). It now closes both after reaping. Commit b3b0765.

**3. Conservation control is a property test, not a mutation.** `exclusive counts == thread total` holds by construction in the parser (telescoping sum over parent links), so no one-fault report can trip that branch; ParserTests asserts the property on a deep unbalanced tree and the child-sum-above-parent mutation covers the reachable refusal. The `sample-report-too-large` control lives in CaptureControlTests because that check is in capture_one, not the parser.

**4. Receipt vocabulary choices** (not fixed by the plan): `receipt-record-mismatch` for capture rows or retained records and reports that disagree with the receipt; `receipt-malformed` for shape, count and label errors; a symlinked retained row is `receipt-path-escape`.

## Notes for plan 03 and later

- Test seams used by the module: StubRoot patches `measure.ROOT`, `profile.sha_file`, `measure.sha_file`, `process_identity`, `mach_uuid`, `spawn_driver`, `run_sampler` (or `SAMPLE_TOOL` for the real-subprocess run) and `SAMPLER_SLACK_SECONDS`. The module fixture points SAMPLE_TOOL, DWARFDUMP_TOOL and PS_TOOL at a missing path.
- Registration (plan 03): copy `test_command_classification_matches_the_parser` and the Python 3.8 CompatTests idea from Phase 41; the new module needs a sibling `test_phase43_profile` row and Pitfall 4 `ROW_AFTER` coupling. Runtime is about 3 s, all stdlib, no macOS dependency (verified on this host only).
- `validate_receipt(raw, root, require_files)` returns `{sha256, absent, captures}`; a decision validator (plan 04) can call it, then recompute shares from `captures[i].leaves`. A real receipt has `driver.override` false and `host.build_type` Release.
- Exit codes: validate ok 0, refused 2, partial 5 (`PARTIAL_EXIT`).

## Known Stubs

None.

## Threat Flags

None. T-43-05 mitigated: each binding, parsing, orchestration and receipt refusal has a failing control with a stable code, and the module fixture fails closed on an unpatched host tool call.

## Self-Check: PASSED
