---
phase: 37-verified-improvement-and-ci-decision
plan: "02"
status: measured-local-only
requirements: [PERF-05]
---

# Phase 37 CI and cost disposition

**Disposition: characterization only. No speed threshold is enabled.** The
canonical local command passes the bounded correctness route. The recurring ARM
lane cost was measured locally on one host: the updated lane costs about 1.2 s
(0.7%) more than the original four-step lane, which is inside observed
run-to-run variation. Hosted recurring cost is unmeasured.

## Canonical local route

- Receipt: `private/phase37-verified-improvement/evidence/run-canonical-4da34e745a/fast.json`
- Receipt SHA-256: `4646305537643dfa1178d289dcd5667dc68db1c59d37e1677e813a0ee0f0e8c6`
- Status: passed; one exact, passing `homebrew.rkanoid.gameplay` JUnit row.
- The source-built positive sample and the real short-work control both passed
  their required checks. Positive guest interval 15.499 s at 7.743 FPS; the
  control was refused as `invalid-guest-work`.
- Wall time 148.021 s: inherited Phase 12 selectors 59.085 s and admitted route
  88.935 s.
- It used the Phase 36 candidate (machine row
  `f9b2328a43637850fe838c417d7699035cb9bbf0471074eeb21a43347fb33703`, patch
  `9fc424812be460c96c78389bc02e6e60a1c376d4a45703b59378648f61ea6348`).

## Local recurring-lane cost (PERF-05)

Receipt: `private/phase37-verified-improvement/evidence/run-cost-20261205T044343Z/cost.json`
(SHA-256 `d37487a6c6b77e2620d4f002cb8779465b5c1e990170e31525f3d9c18e1b4b3b`),
status `measured`, `local_only: true`, `hosted_cost_proven: false`.

- Baseline: commit `a96f7ed` (the committed state before the Phase 37 routing
  edits plus the control fix below), original four preset steps
  (`configure`, `build`, `ctest`, `post`) with the previously present post tests,
  no new validator cost.
- After: the updated `lane` driver, which runs the same four steps and adds
  selection check, report validation and the witness checks.
- Same host (macOS arm64, Apple M5 Pro, AppleClang 21), serial, clean build
  trees, same Phase 36 candidate and patch, same owner overlays, identical
  production source rows. Toolchain: existing locked install by hardlinked
  cache, setup validation only; **no cold fetch was measured**.

| Stage | Before (s) | After (s) |
|---|---:|---:|
| configure | 2.022 | 2.018 |
| build | 41.466 | 41.244 |
| ctest (`diagnostics-arm`, 500 tests) | 118.174 | 119.290 |
| post | 0.065 | 0.077 |
| selection check | 0.063 (reported separately) | 0.046 |
| report postprocessing | 0.033 (validation after the measured steps) | 0.083 |
| **Critical path total** | **161.770** | **162.950** |

Critical-path delta **+1.180 s (+0.7%)**, almost all in CTest.

**Reading the number.** This is one before/after pair. Baseline CTest alone
measured 116.3 s, 129.9 s and 118.2 s in three otherwise identical clean
baseline replays during this phase (all with the control fix; the first two
replays were later refused by since-fixed harness defects, after their CTest
stage had completed), a spread of about 14 s. A 1.2 s delta is therefore not
distinguishable from run-to-run noise; the defensible statement is that the
added validation costs well under a second of its own (postprocess 0.083 s plus
selection 0.046 s) and that no measurable lane slowdown was observed. It is not
a lane-budget proof.

## Defects found and fixed while measuring

All three were real defects, not measurement artifacts; two would also have
failed the hosted ARM job.

1. `homebrew.rkanoid.admission-controls` failed in the full `diagnostics-arm`
   CTest run. Phase 35 added a benchmark stage to `homebrew_rkanoid.cmake` that
   needs the real `phase35_rkanoid` driver, but the Phase 31 control's synthetic
   `matching-frame` run never got one. The control now ends its disposable gate
   copy at that stage (the benchmark has its own gate). Committed separately as
   `a96f7ed` so both cost variants carry it. This explains the earlier
   `Errors while running CTest` after 148 s; the other 499 tests passed.
2. `diagnostics-arm-post` is a second `ctest` run in the same build tree and
   overwrites `Testing/Temporary/LastTest.log`. The route witness read the log
   after `post`, so it saw only post output. The lane and the baseline replay now
   snapshot the log right after the main CTest step; a self-test covers it.
3. The lane's final timing line read `stages['selection']['elapsed_seconds']`,
   which was never recorded. It is now.

## What this does not establish

- Hosted recurring cost, the intended runner and image, repeated matched
  samples, variance margin and lane-budget headroom are unmeasured. Neither the
  two historical single ARM rows nor this local data qualify a hosted claim, and
  local times are not used to infer hosted durations.
- PERF-04's speed result (see `37-COMPARISON.md`) is a local, one-host,
  one-fixture, core/neutral claim and is not a CI speed threshold.

## Decision

Keep characterization only. Any future speed-threshold decision requires: a
single named intended runner; its recorded image, CPU, compiler and mode;
repeated matched unprofiled pairs with a stated count and a margin beyond that
runner's fresh variance; measured recurring stage costs with headroom inside
that lane's budget; a deliberately slowed run that fails the proposed gate; and
fail-closed behavior for absent results. The real short-work refusal
(`invalid-guest-work`) remains required regardless.

## Execution notes

- Git writes work in this (Claude) session. The earlier `.git/index.lock`
  `staging_failed` was a Codex-harness permission issue and no longer applies.
- No hosted workflow, publication, ROM, BIOS or save input was used. The cost
  receipt records unchanged owner-file and Git-index fingerprints, and its
  scratch clones were removed.
