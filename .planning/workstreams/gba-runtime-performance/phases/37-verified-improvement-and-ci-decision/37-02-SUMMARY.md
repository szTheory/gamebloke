---
phase: 37-verified-improvement-and-ci-decision
plan: "02"
subsystem: ci-performance
tags: [GBA, CMake, CTest, ARM-diagnostics, cost-characterization, receipt-validation]
requires:
  - phase: 37-01
    provides: receipt-bound Release comparison driver and validated candidate source
provides:
  - canonical local verify command preserving Phase 12 selectors plus the admitted route
  - ARM lane driver with strict evidence validation and a local before/after cost replay
  - verified PERF-04 comparison and PERF-05 characterization-only CI disposition
affects: [PERF-04, PERF-05, milestone v11.0 completion]
actuals:
  tasks: 2
  commits: 3
key-files:
  created:
    - tests/gates/phase37_arm.py
    - scripts/verify-phase37-fast.sh
    - .planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-CI-DISPOSITION.md
  modified:
    - tests/gates/phase37_compare.py
    - tests/gates/test_phase37_compare.py
    - tests/gates/rkanoid_admission_case.cmake
    - tests/ci/ci_cases.cmake
    - scripts/check-workflow.sh
    - .github/workflows/ci.yml
    - .planning/config.json
    - .planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-COMPARISON.md
key-decisions:
  - Keep the CI speed threshold off. Hosted runner variance and recurring cost are unmeasured.
  - Treat the +1.18 s local lane delta as within run-to-run noise, not a lane-budget proof.
  - Fix the pre-existing rkanoid admission-control defect in its own commit so both cost variants carry it.
requirements-completed: [PERF-04, PERF-05]
coverage:
  - id: D1
    description: Six adjacent matched Release pairs show the candidate faster than the baseline with equal guest work and outputs.
    requirement: PERF-04
    verification:
      - kind: other
        ref: "python3 -B tests/gates/phase37_compare.py validate --receipt private/phase37-verified-improvement/evidence/run-20261205T041647Z-cc5b8e36b6/comparison.json --self-test"
        status: pass
    human_judgment: false
  - id: D2
    description: The ARM lane replays the admitted route and short-work refusal, and its local cost versus the original lane is measured.
    requirement: PERF-05
    verification:
      - kind: other
        ref: "python3 -B tests/gates/phase37_arm.py measure-cost (receipt run-cost-20261205T044343Z)"
        status: pass
      - kind: other
        ref: "python3 -B tests/gates/phase37_arm.py self-test"
        status: pass
    human_judgment: true
    rationale: The hosted ARM job has not run; whether the local characterization is acceptable for that lane is an owner judgment.
duration: multiple sessions
completed: 2026-12-05
status: complete
---

# Phase 37 Plan 02: Canonical Route and CI Cost Disposition Summary

**PERF-04 is verified locally (median +73% FPS, all six pairs favor the
candidate) and PERF-05 is recorded as characterization-only with a measured
local lane delta of +1.18 s; the CI speed threshold stays off.**

## What was built

- `scripts/verify-phase37-fast.sh` and `phase37_arm.py` give the configured local
  test command: the inherited Phase 12 selectors plus the admitted source-built
  rkanoid route and the real `invalid-guest-work` refusal.
- `phase37_arm.py lane` replaces the opaque ARM workflow call with the same four
  preset steps under a timed driver that validates the JUnit, collection and
  route witness, and prints per-stage costs without a speed floor.
  `measure-cost` replays the original and updated lanes serially on one host.
- Routing controls in `ci_cases.cmake`/`check-workflow.sh` require the exact ARM
  command; a bypass mutation fails the control.

## Results

- **PERF-04** (see `37-COMPARISON.md`): baseline median 4.307 FPS, candidate
  7.457 FPS, +3.150 FPS (+73.1%); every paired delta positive (2.95–3.35 FPS);
  within-variant spreads 0.29 and 0.36 FPS. Guest work and outputs equal in all
  six pairs; right/right-repeat/no-right frame hashes and the short-work control
  match in both builds. Scope: one host, core/neutral, one fixture.
- **PERF-05** (see `37-CI-DISPOSITION.md`): original lane 161.77 s, updated lane
  162.95 s locally (+1.18 s, +0.7%), inside the ~14 s baseline CTest spread.
  Hosted cost, runner image, variance margin and a slowed-run control are
  unmeasured, so no threshold is enabled.

## Deviations from plan

The first measurement attempts were refused. Each exposed a real defect, all
fixed here (details in `37-COMPARISON.md` and `37-CI-DISPOSITION.md`):

1. **Comparison harness built only 3 test targets** while the CTest selector
   expands to a 31-test fixture closure; it now does the full CI lane build, and
   the JUnit check accepts exactly the previewed closure with no failed or
   skipped case.
2. **Host identity mismatch**: the comparison recorded `Darwin`; the Phase 35
   receipt records the full platform string. Both now use `platform.platform()`.
3. **`homebrew.rkanoid.admission-controls` failed in the full ARM CTest run** (a
   Phase 35 benchmark stage was added to the gate but the Phase 31 control was
   not updated). Fixed in `rkanoid_admission_case.cmake`, committed separately.
   This would also have failed the hosted ARM job.
4. **`diagnostics-arm-post` overwrote `LastTest.log`** before the route witness
   read it (lane and baseline replay). The log is now snapshotted after the main
   CTest step, with a self-test.
5. **Lane timing line crashed** on a missing `selection.elapsed_seconds`; fixed.

The prior `staging_failed` stop was a Codex-harness permission limit, not a
property of this session; Git writes work under Claude.

## Verification

- `phase37_compare.py validate --self-test` on the PERF-04 receipt: valid, and
  all four tamper controls refused.
- 8 comparator unit tests, `phase37_arm.py self-test`, `ci_cases.cmake` needs
  cases (17 ok) and `check-workflow.sh` passed.
- Full `diagnostics-arm` CTest (500 tests) passed in both lane variants.

## Open items

- The hosted ARM job (`ci.yml` now calls the lane driver) has never run; the
  first hosted run after merge is the real check that the Linux/runner path
  works. It was deliberately not triggered here.
- Code review (`37-REVIEW.md`) predates the fixes above. A fresh review of
  `phase37_compare.py` and `phase37_arm.py` before ship is advisable.
- Owner-edited files outside this plan (`AGENTS.md`, `CMakeLists.txt`, Libretro
  adapter, contract and docs files) were left uncommitted and untouched.
