---
phase: 38-close-v11-0-audit-gaps
plan: "02"
subsystem: core-timing
tags: [PERF-04, gbl_preview_advance_to, candidate-landing, refusal-postcondition]
requires: ["38-01"]
provides:
  - "Phase 36 candidate (patch sha256 9fc42481...) landed in tracked src/machine.c; file sha256 f9b2328a... equals the receipt-bound candidate row"
  - "time.events.refusal asserts refused mid-span advances leave live machine and caller output unchanged"
affects: [src/machine.c, tests/timer_test.c]
key-files:
  modified: [src/machine.c, tests/timer_test.c]
decisions:
  - "Landed the digest-pinned patch unchanged via git apply; extended the existing time.events.refusal selector rather than adding a selector."
requirements-completed: [PERF-04]
status: complete
commits: 2
plan_head_before: 258d8b8efb67ce1bd91e362a8892362d009379a1
plan_head_after: 1126793
actuals:
  tokens: 9000
  tasks: 3
  commits: 2
---

# Phase 38 Plan 02: Land PERF-04 candidate Summary

The digest-pinned Phase 36 candidate now lives in tracked src/machine.c, and a refusal-postcondition test proves a refused mid-span advance leaves the live machine and the caller's preview unchanged.

## Tasks

| Task | Commit | Files |
|------|--------|-------|
| 1 Checks, apply, live reconstruct proof, oracle tests | none (applied in tree, committed in Task 3) | src/machine.c |
| 2 Refusal-postcondition test and controls | 587243b | tests/timer_test.c |
| 3 Land patch, diagnostics-arm workflow | 1126793 | src/machine.c |

## Verification

- Patch: `git apply --check` exit 0; sha256 9fc424812be4...6348 as expected. `git diff --quiet 98cc582 HEAD -- src/machine.c` exit 0; Phase 35 receipt src/machine.c row sha256 fd89efa0...3a2 equals `git show 98cc582:src/machine.c`.
- Landed src/machine.c sha256 f9b2328a43637850fe838c417d7699035cb9bbf0471074eeb21a43347fb33703 (equals candidate row); both grep acceptance counts equal 1.
- Live reconstruct_pair (run on patched uncommitted tree, per checker amendment, ~2.5 s): `{'reverse_check': 'passed', 'candidate_rows_sha256': '96d8ae57db368c40dd5852a350417888e0036d1eb8f685d4e762f69c94155f97', 'patch_sha256': '9fc424812be460c96c78389bc02e6e60a1c376d4a45703b59378648f61ea6348'}`.
- Oracle tests (build/ci, patched): time.events.refusal, dma.sound_refusal, determinism.phase10: 100% passed out of 3.
- Controls in scratch clone (removed afterwards): A pre-patch source with new test: exit 0; B patched source: exit 0; C leak mutation (`*preview = candidate;` before the status check in gbl_machine_prepare_time): exit 1 (failed at timer_test.c lines 994, 1124, 1132, preview_equal).
- `CHECK(` count in tests/timer_test.c: 353 before, 371 after.
- diagnostics-arm workflow: configure exit 0 (2 s); build exit 0 (9 s); `ctest --preset diagnostics-arm` exit 0, 100% passed out of 553 (137 s); `ctest --preset diagnostics-arm-post` exit 0, 100% passed out of 1 (under 1 s). No failures or skips reported.

## Deviations from Plan

None in scope. Minor: the first reconstruct_pair driver passed a str instead of a pathlib.Path (driver bug, fixed in scratch script; no repo change). First diagnostics-arm launch used a zsh word-splitting bug (exit 127, nothing ran) and was rerun via a bash script. The new test compares machine states with `time_matches_snapshot(fresh, &refused_snapshot)` instead of `time_snapshot_equal`, which is defined later in the file.

## Notes for Plan 38-03

- Landing commit: 1126793 (src/machine.c). Test commit: 587243b.
- Receipts are not regenerated here; no verify-phase37-fast / measure-cost run.
- Owner-dirty files untouched and unstaged; ci.txt not wired.

## Known Stubs

None.

## Self-Check: PASSED

src/machine.c and tests/timer_test.c carry the changes; commits 587243b and 1126793 are ancestors of HEAD.
