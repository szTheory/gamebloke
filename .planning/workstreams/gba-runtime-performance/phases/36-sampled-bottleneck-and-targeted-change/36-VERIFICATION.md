---
phase: 36-sampled-bottleneck-and-targeted-change
verified: 2026-12-04T22:45:32Z
status: passed
score: 6/6 must-haves verified
covered_files:
  - .planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-01-PLAN.md
  - .planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-01-SUMMARY.md
  - .planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-CANDIDATE.json
  - .planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-PROFILE.json
  - .planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-REVIEW.md
  - .planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-SECURITY.md
  - .planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-VALIDATION.md
  - private/phase35-matched-release-baseline/evidence/effective-source-manifest.json
  - private/phase35-matched-release-baseline/evidence/fixture/rkanoid-fast-smoke.bin
  - private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json
  - private/phase36-sampled-bottleneck/evidence/candidate/arm-selection.json
  - private/phase36-sampled-bottleneck/evidence/candidate/candidate-arm-collection.json
  - private/phase36-sampled-bottleneck/evidence/candidate/candidate-arm-lasttest.log
  - private/phase36-sampled-bottleneck/evidence/candidate/candidate-arm.json
  - private/phase36-sampled-bottleneck/evidence/candidate/candidate-arm.xml
  - private/phase36-sampled-bottleneck/evidence/candidate/candidate-build-identity.json
  - private/phase36-sampled-bottleneck/evidence/candidate/candidate-replays.json
  - private/phase36-sampled-bottleneck/evidence/candidate/candidate.patch
  - private/phase36-sampled-bottleneck/evidence/candidate/focused-base-selection.json
  - private/phase36-sampled-bottleneck/evidence/candidate/focused-base.xml
  - private/phase36-sampled-bottleneck/evidence/candidate/focused-candidate-selection.json
  - private/phase36-sampled-bottleneck/evidence/candidate/focused-candidate.xml
  - private/phase36-sampled-bottleneck/evidence/candidate/replay-neutral-1.json
  - private/phase36-sampled-bottleneck/evidence/candidate/replay-neutral-2.json
  - private/phase36-sampled-bottleneck/evidence/candidate/replay-no-right-1.json
  - private/phase36-sampled-bottleneck/evidence/candidate/replay-right-1.json
  - private/phase36-sampled-bottleneck/evidence/captures-bound/capture-01.guest.json
  - private/phase36-sampled-bottleneck/evidence/captures-bound/capture-01.launch.json
  - private/phase36-sampled-bottleneck/evidence/captures-bound/capture-01.sample.txt
  - private/phase36-sampled-bottleneck/evidence/captures-bound/capture-02.guest.json
  - private/phase36-sampled-bottleneck/evidence/captures-bound/capture-02.launch.json
  - private/phase36-sampled-bottleneck/evidence/captures-bound/capture-02.sample.txt
  - private/phase36-sampled-bottleneck/evidence/profile-build-identity.json
  - private/phase36-sampled-bottleneck/evidence/profile-build/phase35_rkanoid
  - tests/diagnostics.cmake
  - tests/gates/homebrew_rkanoid.cmake
  - tests/gates/phase35_benchmark.py
  - tests/gates/phase36_profile.py
covered_digest: "v4:sha256:a9f51324e8b6e5bca4c0f02eb4a6ef5eb095e18e2e9f3974f33105e5aaaeb263"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 6/6
  gaps_closed: []
  gaps_remaining: []
  regressions: []
decision_coverage:
  honored: 0
  total: 0
  not_honored: []
human_verification: []
---

# Phase 36: Sampled Bottleneck and Targeted Change Verification Report

**Phase Goal:** A developer can identify the dominant measured cost and inspect a bounded candidate change aimed at that cost.
**Verified:** 2026-12-04T22:45:32Z
**Status:** Passed
**Re-verification:** Yes — after final summary edits and security audit commit `06c3d0e`

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---:|---|---|---|
| 1 | The completed Phase 35 receipt admits the exact core/neutral workload, source snapshot, fixture, and guest/output observations used by Phase 36. | VERIFIED | `python3 -B tests/gates/phase35_benchmark.py validate --receipt private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json --self-test` passed. The receipt digest is `870724701c424d4c7cf2dd7072103a0b3187025acc0179861814454e6ddf5b5b`; Phase 35 verification is passed. |
| 2 | Repeated captures support the same named dominant path and retain sample denominators and relative weights. | VERIFIED | `36-PROFILE.json` and both bound raw captures report `_platform_memmove` as the external leaf (4,495 and 4,553 observations); `gbl_preview_advance_to` is the leading source-backed caller (2,500/6,847 and 2,510/6,872, about 36.5%). External leaf counts are kept separate from Gamebloke self counts. |
| 3 | Attribution is tied to an identified optimized symbolized build, compiler/flags, exact workload and measured interval; throughput authority remains the unprofiled Release receipt. | VERIFIED | The retained profile identifies Apple clang 21, optimized flags `-O3 -DNDEBUG`, debug symbols and dSYM/Mach-O identities, sampler `/usr/bin/sample`, core/neutral, and `CLOCK_MONOTONIC` window bounds. It records only `-g` and isolated path substitutions as differences and names the Phase 35 Release receipt as throughput source. A checkbox-tolerant in-process validation of the complete profile passed against the retained capture, build, receipt and raw-file digests. |
| 4 | The profile maps the completed PERF-03 text and both Phase 36 roadmap criteria to evidence, and its gate accepts the completed requirement state. | VERIFIED | The exact prior failing command now exits 0 with `phase36: attribution ok`. It revalidates the receipt, build identity, both raw captures, guest records, measured windows, sampler identity, source attribution, candidate evidence binding, and the completed PERF-03/roadmap mapping. |
| 5 | One bounded candidate targets the corroborated source path and retains passing focused behavior and replay evidence. | VERIFIED | `36-CANDIDATE.json` scopes the edit to `src/machine.c:gbl_preview_advance_to`, binds the single-file patch digest, and defers throughput comparison to Phase 37. This re-verification checked the patch digest, all focused and ARM JUnit digests/outcomes, and all replay-record digests and exit statuses. The base and candidate JUnits each retain the exact three passing rows with no skips; ARM retains one passing `homebrew.rkanoid.gameplay` row. The candidate CLI was not rerun because its task-owned `/private/tmp` build scratch was intentionally removed; the prior patch reconstruction and candidate run evidence remain retained. |
| 6 | Phase 37 can recover the source candidate while pre-existing owner edits and staged state remain preserved. | VERIFIED | The patch and effective-source manifest remain under ignored local evidence. The prior verification independently applied the patch and matched the recorded candidate source row; the current worktree still shows the pre-existing owner-edited files and no staged changes. |

**Score:** 6/6 truths verified.

## Required Artifacts

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `tests/gates/phase36_profile.py` | Receipt, profile and candidate consistency checks with meaningful negative controls | VERIFIED | The completed-checkbox attribution regression is fixed; the exact previously failing command and self-tests pass. |
| `36-PROFILE.json` | Receipt-bound optimized symbolized profile with repeated named attribution | VERIFIED | Receipt, build, raw capture, guest record and sampler evidence identities were checked. |
| `36-CANDIDATE.json` | Bounded candidate, patch identity, replay and focused test evidence | VERIFIED | Candidate path and patch identity match; retained replay/JUnit records pass their digest and semantic checks. |
| `36-REVIEW.md` | Final source review after the last source commit | VERIFIED | Reviewed after `76ecc73`; zero critical, warning, or informational findings. The reviewed source file has not changed since. |
| `36-SECURITY.md` | Threat register and audit for Phase 36's receipt, paths, processes, and candidate evidence | VERIFIED | Status is `verified`; all seven threats are closed or accepted, with `threats_open: 0`. It records the current path/compiler/process controls and retained evidence. |

`verify.artifacts` passed 3/3. The GSD key-link query found one literal link; the other two are data-driven. Manual tracing confirmed the checker’s profile path and candidate digest binding, and the candidate CTest selection/JUnit/log evidence reaches the admitted `homebrew.rkanoid.gameplay` route. The prior operational block is closed.

## Behavioral Spot-Checks

| Behavior | Command or evidence | Result | Status |
|---|---|---|---|
| Phase 35 receipt integrity and negative controls | `phase35_benchmark.py validate ... --self-test` | Exit 0, `phase35: release receipt ok` | PASS |
| Phase 36 profile/capture evidence and PERF-03 completion | `python3 -B tests/gates/phase36_profile.py attribution --receipt private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json --profile .planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-PROFILE.json --capture-dir private/phase36-sampled-bottleneck/evidence/captures-bound --self-test` | Exit 0, `phase36: attribution ok` | PASS |
| Preflight compiler, traversal, and owned-process controls | `phase36_profile.self_test_preflight()` under bounded elevated execution | PASS; allowlisted compiler and refusal controls pass, owned group is cleaned, unrelated process survives | PASS |
| CTest executable containment | `phase36_profile.self_test_ctest_containment()` | Traversal and symlink escapes refused | PASS |
| Candidate output-path controls | `phase36_profile.self_test_candidate_output_path()` | Arbitrary host output, traversal, and symlink paths refused | PASS |
| Capture-group cleanup after leader exit | Focused Python subprocess check calling `terminate_and_reap_group()` | Descendant-held pipe reached EOF after owned-group cleanup | PASS |
| Candidate patch and retained evidence | SHA-256 and XML/JSON checks against `36-CANDIDATE.json` | Patch and selection/JUnit/log/replay digests match; six focused tests and one ARM route pass with zero skips | PASS |
| Final phase summary | `gsd-tools verify-summary .../36-01-SUMMARY.md --ws gba-runtime-performance` | `passed: true`; summary files, referenced commits, and self-check pass | PASS |
| Security audit artifact | `36-SECURITY.md` frontmatter, threat register, and audit trail | `status: verified`, 7 closed/accepted, 0 open | PASS |
| Candidate CLI rerun | Candidate task scratch under `/private/tmp` was removed | Not rerun; rebuilding or reconstructing the candidate was outside this re-verification. Retained candidate evidence was checked above. | SKIP |

The final summary edits correct closeout history and record the already-completed audits; they add no implementation scope or new blocker. The summary self-check passes. The security artifact reports all threats resolved or accepted with none open. The full candidate CLI depends on the deleted task-owned build and executable paths. The retained candidate patch, build identity, selections, JUnit reports, route log, and replay records remain present and digest-bound; no profile capture, build, or process preflight was repeated.

## Requirements Coverage

| Requirement | Source Plan | Status | Evidence |
|---|---|---|---|
| PERF-03 | 36-01 | SATISFIED | The receipt-bound attribution, candidate, focused tests, replay and the completed-requirement checker pass. |

No additional Phase 36 requirements are mapped to the phase.

## Test Quality Audit

| Test File | Linked Req | Active | Skipped | Circular | Assertion Level | Verdict |
|---|---|---:|---:|---|---|---|
| `tests/gates/phase36_profile.py` | PERF-03 | Yes | 0 disabled markers in source | No | Value, digest, refusal and behavioral evidence checks | PASS |
| Focused base/candidate CTest JUnits | PERF-03 | 6 rows total | 0 | No | Named behavior outcomes | PASS |
| Candidate ARM JUnit and route log | PERF-03 | 1 route row | 0 | No | Guest/frame and refusal outcomes | PASS |

No circular expected-output generation was found in the linked gate. No conventional `scripts/*/tests/probe-*.sh` files or phase-declared probes were found. The default sandbox denied `/bin/ps` during the first preflight attempt; the bounded preflight self-test was rerun with the required process-query access and passed on the current source.

## Anti-Patterns Found

None. The carried-forward checkbox parsing defect is fixed and the exact regression command passes.

No unresolved TODO, FIXME, XXX, or placeholder markers were found in the phase gate.

## Human Verification Required

None. This tooling and measurement phase has machine-checkable acceptance criteria, and no subjective or external gate remains.

## Decision Coverage

No trackable decisions were found in `36-CONTEXT.md` (0/0); GSD decision coverage skipped cleanly.

## Advisory (New Scope, Unevidenced)

None. The source review is clean, and no new-scope anti-pattern findings were raised during re-verification.

## Gaps Summary

No gaps remain. The completed PERF-03 attribution command and the current lexical-path, compiler, output-containment, CTest-containment, and process-cleanup controls pass, as previously verified on the unchanged source. The final review is clean with zero findings, and the security audit has no open threats. The final summary verifier passes. Retained candidate, replay, and fixture evidence passed digest and semantic checks. The candidate CLI was not repeated because its scratch build was intentionally removed; no profiling, build, or process preflight rerun was needed.

---
_Verified: 2026-12-04T22:45:32Z_
_Verifier: the agent (gsd-verifier)_
