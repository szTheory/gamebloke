---
phase: 38-close-v11-0-audit-gaps
plan: "01"
subsystem: verification-gates
tags: [phase37-arm, owner-overlay, preflight, INT-1]
requires: []
provides:
  - "LIVE_UNCHECKED owner-overlay narrowing (AGENTS.md only) with receipt field candidate_identity.owner_live_unchecked"
  - "phase37_arm.py preflight subcommand, run first by scripts/verify-phase37-fast.sh"
  - "tests/gates/test_phase37_arm.py pure-Python negative controls"
affects: [tests/gates/phase37_arm.py, scripts/verify-phase37-fast.sh]
key-files:
  created: [tests/gates/test_phase37_arm.py]
  modified: [tests/gates/phase37_arm.py, scripts/verify-phase37-fast.sh]
decisions:
  - "Narrow, do not re-pin: only AGENTS.md is unchecked live; every other owner file still refuses owner-overlay-mismatch."
  - "measure-cost needs no change (audit below)."
requirements-completed: [PERF-05]
status: complete
commits: 2
plan_head_before: f317714
plan_head_after: 8ceee9eb2423ca301e5b38932d2476e2ce817018
actuals:
  tokens: 9000
  tasks: 3
  commits: 2
---

# Phase 38 Plan 01: Owner-overlay narrowing and preflight Summary

Live AGENTS.md drift no longer refuses the canonical PERF-05 route (recorded in the receipt as owner_live_unchecked), build-relevant owner files still refuse, and a seconds-fast preflight runs ahead of the long suite.

## Tasks

| Task | Commit | Files |
|------|--------|-------|
| 1 Narrow check, receipt field, preflight, script wiring | f80faf9 | tests/gates/phase37_arm.py, scripts/verify-phase37-fast.sh |
| 2 Negative-control tests | 8ceee9e | tests/gates/test_phase37_arm.py |
| 3 measure-cost audit and clean-clone evidence | none (no code change) | - |

## Verification

- `python3 -B tests/gates/phase37_arm.py preflight` on the dirty tree: exit 0 in 0.05 s, `preflight ok; 10 owner files checked; live-unchecked: AGENTS.md live differs`.
- `phase37_arm.py self-test` passes; `python3 -B -m unittest test_phase37_arm test_phase37_compare` runs 20 tests OK in under 1 s (includes a mutation control that widening LIVE_UNCHECKED makes the CMakeLists.txt refusal disappear).
- Script order check (preflight line before `fast`) passes.

## Task 3: D-02 audit of measure-cost (no change needed)

`measure_cost` (phase37_arm.py ~1265-1268) copies LIVE owner files into both clones via `copy_overlay`, and the only owner comparison is before-versus-after equality of the two copies (both from the same live tree, so identical). `prepare_cost_candidate` (~1130-1190) compares only the `src/machine.c` row and the `tests/gates/phase35_benchmark.py` helper row against Phase 35 receipt rows; no AGENTS.md row is compared against Phase 35. Live AGENTS.md drift therefore cannot refuse measure-cost. Code unchanged; no D-02 commit.

## Clean-clone preflight evidence (ROADMAP Phase 38 SC1-2)

Clone of committed HEAD (git clone --shared), no build:

- (a) without private/: exit 2 in under 1 s; stderr `phase37-arm: refused preflight: private-evidence-missing: private evidence missing: <path>/phase35-release-receipt.json (private/ is gitignored, so this route is local-only and cannot run from a fresh clone)`; stdout empty (no Phase 12 selector output).
- (b) with private/ symlinked in: exit 2 in about 1 s; stderr `refused preflight: owner-file-drifted: owner build file CMakeLists.txt drifted from the Phase 35 supplement (live 0e7f982e != supplement 70b85342); restore the file or deliberately re-pin`.

Per the checker amendment, SC1 was reworded to "clean clone without private/", so this matches the wording; no gap flagged.

## Deviations from Plan

None - plan executed as written. The per-plan commit ledger file was not created before the first commit; commits measured from f317714 (plan start HEAD), 2 commits.

## Notes

- Real-route confirmation on the dirty tree (~150 s) is deferred to Plan 38-03 Task 2 as planned.
- Owner files untouched and unstaged; no CTest/ci.txt wiring (recorded debt per D-04).

## Known Stubs

None.

## Self-Check: PASSED

Files tests/gates/test_phase37_arm.py, phase37_arm.py, verify-phase37-fast.sh exist; commits f80faf9 and 8ceee9e are ancestors of HEAD.
