---
phase: 37-verified-improvement-and-ci-decision
verified: 2026-12-05T06:00:00Z
status: passed
score: 4/4 must-haves verified
covered_files:
  - ".github/workflows/ci.yml"
  - ".planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-01-PLAN.md"
  - ".planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-01-SUMMARY.md"
  - ".planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-02-PLAN.md"
  - ".planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-02-SUMMARY.md"
  - ".planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-CI-DISPOSITION.md"
  - ".planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-COMPARISON.md"
  - "scripts/verify-phase37-fast.sh"
  - "tests/gates/phase37_arm.py"
  - "tests/gates/phase37_compare.py"
  - "tests/gates/test_phase37_compare.py"
covered_digest: "v4:sha256:8c08c0aa005b0e8c67611ae6693b4a91791df98e7445a5b036bdcf18b929d470"
behavior_unverified: 0
---

# Phase 37: Verified Improvement and CI Decision Verification Report

**Phase Goal:** A developer can verify the improvement for the exact Release workload and see whether the existing CI lane warrants a speed threshold.
**Status:** passed. **Re-verification:** Fingerprint refreshed 2026-12-05 after Phase 38 intentionally changed 37-CI-DISPOSITION.md, 37-COMPARISON.md, verify-phase37-fast.sh and phase37_arm.py; the changes were verified by `38-VERIFICATION.md` (receipt digests, driver sha, owner-overlay narrowing). Original truths unchanged.

## Observable Truths

| # | Truth (ROADMAP SC) | Status | Evidence |
|---|---|---|---|
| 1 | Same-host fresh unprofiled before/after receipt; median gain exceeds baseline spread | VERIFIED | Receipt `private/.../run-20261205T041647Z-cc5b8e36b6/comparison.json` exists and its SHA-256 matches the one in 37-COMPARISON.md. I re-ran `phase37_compare.py validate --self-test` and it accepted the receipt. It contains 6 baseline and 6 candidate samples. Median 4.307 vs 7.457 FPS, a gain of 3.150. The baseline spread is 0.292 and the candidate spread is 0.357. All 6 paired deltas are positive (2.95 to 3.35). The scope is core/neutral, `rkanoid-fast-smoke`, 120 frames, 24 warm-up frames, one host. |
| 2 | Both revisions pass the same correctness checks; changed-input control still distinguishes | VERIFIED | The receipt records `routes` for both variants with changed_input_differs, replay_equal and short_work_refused all true. The CI-closure JUnit has 31 passing cases and none skipped. The validator self-test refused changed work with plausible timing, a missing or skipped focused route, and a missing CI fixture prerequisite. |
| 3 | Canonical local command and ARM CI lane exercise the admitted benchmark and reject the invalid case; setup is separated from throughput; critical-path delta is reported | VERIFIED | `fast.json` exists and its hash matches. It has status passed, one exact `homebrew.rkanoid.gameplay` row, and the short-work control was refused as `invalid-guest-work`. `ci.yml` runs `phase37_arm.py lane` for the arm group, and `scripts/check-workflow.sh` pins that line and passes. `cost.json` exists and its hash matches; it has status measured and `local_only` true. Stage times are separated, and the critical-path delta is +1.18 s (+0.7%), reported as within noise. The `test_phase37_compare` unit tests pass (8 tests). |
| 4 | Threshold enabled only with intended-runner evidence; otherwise characterization with correctness gating kept, and missing, skipped or malformed results visible | VERIFIED | 37-CI-DISPOSITION.md chooses characterization only. No speed threshold exists in `ci.yml` or `phase37_arm.py`; the deterministic `invalid-guest-work` refusal is still required. The disposition rests on measured facts. Hosted runner variance and cost are unmeasured, local baseline CTest varied by about 14 s against a 1.2 s delta, and no slowed-run gate was demonstrated. The listed prerequisites for a future threshold are explicit. That is the roadmap's required fallback, so it is evidence-backed. |

**Score:** 4/4.

## Requirements Coverage

| Requirement | Source Plan | Status | Evidence |
|---|---|---|---|
| PERF-04 | 37-01-PLAN | SATISFIED | SC1 and SC2 evidence above. The claim is scoped to local, one host, core/neutral and one fixture. |
| PERF-05 | 37-02-PLAN | SATISFIED | SC3 and SC4 evidence above. REQUIREMENTS.md marks both complete and maps them to Phase 37. No orphaned IDs. |

## Anti-Patterns and Notes

- 37-REVIEW.md reports clean and 37-REVIEW-FIX.md records its fixes. No blocker markers were found in the covered files.
- Evidence receipts live in the git-ignored `private/` directory. I verified their hashes locally, but they are not reproducible from a fresh clone. This is informational.
- The working tree has unrelated uncommitted changes (AGENTS.md, CMakeLists.txt, adapters/libretro, contracts, docs, and others). I did not attribute them to this phase and did not touch them.
- PERF-04 is a local, one-host claim. It does not cover hosted runners, adapter or audio paths, or other games, and 37-COMPARISON.md says so.

## Human Verification Required

None.

_Verifier: Claude (gsd-verifier)_
