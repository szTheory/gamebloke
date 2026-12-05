---
phase: 37-verified-improvement-and-ci-decision
plan: "01"
subsystem: performance-testing
tags: [GBA, CMake, CTest, Release, benchmark, receipt-validation]
requires:
  - phase: 35-matched-release-baseline
    provides: receipt-bound source, host, toolchain, fixture, and historical measurements
  - phase: 36-sampled-bottleneck-and-targeted-change
    provides: validated candidate patch and source fingerprints
provides:
  - bounded Phase 37 comparison driver with exact refusal validation
  - retained smoke and CI dependency-closure evidence
  - comparison report keeping PERF-04 pending
affects: [37-02, PERF-04]
actuals:
  tokens: 42127
  tasks: 2
  commits: 4
plan_head_before: f18cd47bdf7917d0d4004316552f91461d51a1ee
plan_head_after: e068d85b7a8bd0a08f892ef3532e27f28cc7b141

tech-stack:
  added: []
  patterns: [receipt-bound source reconstruction, exact CTest selector file, fail-closed comparison evidence]
key-files:
  created:
    - .planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-COMPARISON.md
  modified:
    - tests/gates/phase37_compare.py
    - tests/gates/test_phase37_compare.py
    - .planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-CONTEXT.md
    - .planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-DISCUSSION-LOG.md
    - .planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-01-PLAN.md
key-decisions:
  - Allow only the Phase 36 validated build-fingerprint macro value to differ; compare every other command token exactly.
  - Preserve PERF-04 as pending because CTest's exact selector expanded to a failing 31-case dependency closure before guest sampling.
patterns-established:
  - Retain the selector file, full registry inventory, CTest argv, and fresh JUnit separately.
  - Stop the comparison before timing when a required correctness gate fails.
requirements-completed: []
coverage:
  - id: D1
    description: The comparison retains and validates an explicit refusal when its required CI gate fails before timing.
    requirement: PERF-04
    verification:
      - kind: other
        ref: "python3 -B tests/gates/phase37_compare.py validate --receipt <retained-refusal> --self-test"
        status: pass
    human_judgment: false
duration: 112min
completed: 2026-12-05
status: complete
---

# Phase 37 Plan 01: Verified Improvement Comparison Summary

Receipt-bound Release comparison is implemented, but CTest expanded the
three-name CI selector to 31 cases and failed before any timed guest sample, so
PERF-04 remains pending.

## Performance

- **Duration:** about 112 minutes
- **Started:** 2026-12-04T23:35:52Z
- **Completed:** 2026-12-05T01:27:44Z
- **Tasks:** 2
- **Files changed for this plan:** 7

## Accomplishments

- Reconstructed and validated the Phase 35 baseline and Phase 36 candidate;
  one smoke pair passed guest-work and output equivalence checks.
- Added a separate Release CI test build and retained its exact three-name
  selector file, command evidence, fixture closure, and JUnit.
- Preserved an auditable refusal when CTest selected 31 dependency cases and
  exited 8. No six-pair timing run started; PERF-04 stays pending.

## Task Commits

1. **Task 1: Reconstruct the two revisions and verify one real Release pair** —
   `464a490`.
2. **Task 2: Collect six matched pairs and preserve a PERF-04 verdict** —
   TDD commits `6f0a15c`, `b037246`, then implementation/report commit
   `e068d85`.

**Plan metadata:** recorded after summary and state updates.

## Verification

- Phase 35 receipt validation and Phase 37 preflight/tampering self-tests
  passed; four focused unit tests passed before the final collection.
- The smoke receipt recorded one equal-work, equal-output pair. It is excluded
  from performance statistics.
- The production validator returned the expected refusal for the final
  receipt: baseline CI CTest exit 8. Its JUnit contained 10 passed, 7 failed,
  and 14 skipped cases; the full details and digests are in
  [37-COMPARISON.md](37-COMPARISON.md).
- Task scratch was removed. The post-check confirms the owner files, owner
  index entries, staged and unstaged owner diffs, and index fingerprint did
  not change. No owner ROM, BIOS, or save file was accessed.

## Decisions Made

Only the validated `GBL_LIBRETRO_BUILD_VERSION` value may differ between the
matched builds. The explicit CI selector remains exactly three names; CTest's
actual dependency closure must pass the seven expected JUnit cases without
skips. This run did not meet that gate, so PERF-04 was not marked complete.

## Deviations from Plan

- Phase 36's validator-supported build-fingerprint macro substitution was
  documented and constrained to its value; all other command fields remain
  exact.
- The plan added a separate `GBL_LANE=ci` test-only Release build because the
  receipt-selected diagnostics lane does not register the three named tests.
- The pinned CTest JSON preview is recorded as a registry inventory. The
  retained exact selector file is used for execution, and JUnit provides the
  selection proof. CTest expanded the selector to 31 dependencies and failed;
  no retry was made.

## Issues Encountered

An early CI version probe unpacked the bounded-command return tuple
incorrectly. It was corrected and covered by focused unit tests before the
final collection. The final baseline CI route then exposed the wider CTest
dependency closure, missing `bus_test` outputs, and four
`clean-twin-wrong-command` selection-control failures. Those results were
retained; no additional build or collection was authorized.

## Self-Check: PASSED

- The comparison report and final refusal receipt exist at the recorded paths.
- Plan commits `464a490`, `6f0a15c`, `b037246`, and `e068d85` are present in
  the current branch history.
