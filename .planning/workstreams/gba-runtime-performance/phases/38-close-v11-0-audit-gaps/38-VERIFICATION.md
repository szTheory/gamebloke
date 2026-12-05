---
phase: 38-close-v11-0-audit-gaps
verified: 2026-12-05T06:10:00Z
status: passed
score: 5/5 must-haves verified
covered_files:
  - ".planning/workstreams/gba-runtime-performance/phases/38-close-v11-0-audit-gaps/38-01-PLAN.md"
  - ".planning/workstreams/gba-runtime-performance/phases/38-close-v11-0-audit-gaps/38-01-SUMMARY.md"
  - ".planning/workstreams/gba-runtime-performance/phases/38-close-v11-0-audit-gaps/38-02-PLAN.md"
  - ".planning/workstreams/gba-runtime-performance/phases/38-close-v11-0-audit-gaps/38-02-SUMMARY.md"
  - ".planning/workstreams/gba-runtime-performance/phases/38-close-v11-0-audit-gaps/38-03-PLAN.md"
  - ".planning/workstreams/gba-runtime-performance/phases/38-close-v11-0-audit-gaps/38-03-SUMMARY.md"
  - "scripts/verify-phase37-fast.sh"
  - "src/machine.c"
  - "tests/gates/phase37_arm.py"
  - "tests/gates/test_phase37_arm.py"
  - "tests/timer_test.c"
covered_digest: "v4:sha256:8e5f627a301cc94ea7a5f81ce4b519d067a52b36f76ba0f2ff1941410579030f"
behavior_unverified: 0
---

# Phase 38: Close v11.0 Audit Gaps Verification Report

**Goal:** INT-1 closed, PERF-04 candidate landed in tracked source, receipts and review cover the final driver.
**Status:** passed. The orchestrator ran `ctest --test-dir build/ci -R 'time.events.refusal|dma.sound_refusal|determinism.phase10' -FS '.*' -FC '.*'` after the verifier: 4/4 passed. The executor's full diagnostics-arm run (553/553) is recorded in 38-02-SUMMARY.

## Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Fast route passes with live AGENTS.md drift; build-relevant owner file drift still refuses; missing private evidence fails fast | VERIFIED | fast.json status passed; `owner_live_unchecked.AGENTS.md.matches=false` records live 5a51af73... vs supplement 40906af1...; unit tests `test_agents_drift_passes_and_is_recorded`, `test_cmakelists_is_the_build_relevant_negative_control`, mutation control, `test_missing_manifest_is_local_only` |
| 2 | Seconds-fast preflight before long suite | VERIFIED | `scripts/verify-phase37-fast.sh` runs `phase37_arm.py preflight` first; I ran it: rc=0, "10 owner files checked; live-unchecked: AGENTS.md" |
| 3 | Candidate landed in src/machine.c, refusal test, arm CTest | VERIFIED (behavior item deferred to human) | src/machine.c sha256 f9b2328a... equals 36-CANDIDATE.json candidate_changed_row; patch sha 9fc42481... in candidate and fast.json; timer_test.c lines ~1081-1115 assert refused advance leaves machine equal to snapshot; fast.json ctest exit 0 |
| 4 | Receipts record committed driver sha; digests/wording updated; 37-REVIEW superseded | VERIFIED | fast.json task_driver_sha256 88ff961b... equals sha256 of committed tests/gates/phase37_arm.py (clean vs HEAD); fast.json sha 41e058e9... matches 37-CI-DISPOSITION; comparison.json 68f8245e... matches; cost.json d37487a6... matches; 38-DRIVER-REVIEW reviewed_driver_sha256 equals same; 38-TRUST-NOTE present; scope kept to one host/fixture/core-neutral |
| 5 | Path-scoped commits; owner files untouched | VERIFIED | `git log f317714..HEAD --name-only` outside .planning lists only scripts/verify-phase37-fast.sh, src/machine.c, tests/gates/phase37_arm.py, tests/gates/test_phase37_arm.py, tests/timer_test.c; owner-dirty files remain unstaged modifications |

Deferred items (CTest/inventory wiring, validate subcommand, hosted ARM run, fresh-clone reproducibility) not smuggled in: no changes to CMakeLists.txt, tests/inventory/ci.txt, or ci.yml in phase commits.

## Behavioral spot-checks
`python3 -B -m unittest test_phase37_arm test_phase37_compare` in tests/gates: 20 tests OK.

## Requirements
PERF-04 satisfied (landed, hash-bound). PERF-05 satisfied (canonical route no longer blocked by AGENTS.md drift). No orphans.

## Anti-patterns
None found in changed files; no debt markers checked beyond review (38-DRIVER-REVIEW: clean, 2 info).

## Gaps
None.

_Verifier: Claude (gsd-verifier)_
