---
phase: 35-matched-release-baseline
verified: 2026-12-04T18:18:28Z
status: passed
score: 5/5 must-haves verified
covered_files:
  - .planning/workstreams/gba-runtime-performance/phases/35-matched-release-baseline/35-01-PLAN.md
  - .planning/workstreams/gba-runtime-performance/phases/35-matched-release-baseline/35-01-SUMMARY.md
  - .planning/workstreams/gba-runtime-performance/phases/35-matched-release-baseline/35-REVIEW-DISPOSITION.md
  - .planning/workstreams/gba-runtime-performance/phases/35-matched-release-baseline/35-REVIEW.md
  - .planning/workstreams/gba-runtime-performance/phases/35-matched-release-baseline/35-SECURITY.md
  - .planning/workstreams/gba-runtime-performance/phases/35-matched-release-baseline/35-UI-REVIEW.md
  - .planning/workstreams/gba-runtime-performance/phases/35-matched-release-baseline/35-VALIDATION.md
  - tests/benchmarks/phase35_libretro.c
  - tests/benchmarks/phase35_rkanoid.c
  - tests/diagnostics.cmake
  - tests/gates/homebrew_rkanoid.cmake
  - tests/gates/phase35_benchmark.py
covered_digest: "v4:sha256:30f1522acd3bb78208674fd5f8adaf0053e597c5b7bdffc40dd3b721ae6237b0"
behavior_unverified: 0
overrides_applied: 0
decision_coverage:
  honored: 0
  total: 0
  not_honored: []
---

# Phase 35: Matched Release Baseline Verification Report

**Phase Goal:** A developer can reproduce the exact headless workload and tell which execution and output costs each measurement includes.
**Verified:** 2026-12-04T18:18:28Z
**Status:** Passed
**Re-verification:** No

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---:|---|---|---|
| 1 | The canonical Release command admits the source-built fixture and preserves a receipt bound to source, build, host, fixture, profile, input, workload and mode. | VERIFIED | Current receipt `private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json` has SHA-256 `870724701c424d4c7cf2dd7072103a0b3187025acc0179861814454e6ddf5b5b`; direct `shasum -a 256` matches. `validate --self-test` passed against committed code and verifies the source/build/toolchain identities, fixture admission, and handoff paths. Its new positive and tamper controls also verify that recorded compile and effective Ninja command arrays equal the hash-checked build evidence. |
| 2 | Each compared mode has five fresh-process Release samples with fixed neutral input, 24 warm-up frames and 120 measured guest frames; guest work, frame validity, elapsed time, throughput and callbacks remain separate. | VERIFIED | The final receipt contains 25 passing samples, five in each named mode. The validator checks per-sample frame/cycle/instruction observations, monotonic interval, valid raw frame, and the expected callback/audio boundary. The summary reports medians and spreads per mode. |
| 3 | The receipt describes the work included by each comparison and avoids attributing the combined Libretro audio path to audio synthesis alone. | VERIFIED | The receipt's mode descriptions and comparison fields distinguish native core work, PCM capture, Libretro video handling and callback delivery. `retro-audio` is identified as the combined capture/staging/queue/delivery path; the report does not claim isolated synthesis cost. |
| 4 | The admitted ARM diagnostics route runs one positive characterization and rejects deliberately incomplete or invalid observations through the same correctness gate, with missing/skipped results visible. | VERIFIED | The final canonical run passed the exact `homebrew.rkanoid.gameplay` CTest row and wrote a one-row JUnit result; `validate-arm` reports one pass and no skip. The real one-frame `short-work` child is rejected as `invalid-guest-work`. The permanent callback-bearing receipt self-test starts with the actual `retro-audio` sample (120 video and 120 audio callbacks), mutates only `measured_frames` to 1, and verifies refusal as `invalid-guest-work`. The malformed-frame self-test refuses `invalid-frame`. |
| 5 | Phase 36 can reconstruct and replay the exact selected core workload or attach to its measurement window, while owner edits and staged content are preserved. | VERIFIED | The receipt selects `core/neutral`, records unprofiled replay argv, source locator/manifests, executable/build identity, fixture reconstruction and `--window-markers` invocation. I reran the receipt-bound replay successfully: 24 warm-up and 120 measured frames, neutral input, valid 76,800-byte raw frame. Phase 35 implementation commits touch only the five plan-declared benchmark/gate files; the current index is empty, and existing owner edits remain unstaged. |

**Score:** 5/5 truths verified.

## Required Artifacts

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `tests/benchmarks/phase35_rkanoid.c` | Native fixed-work driver with guest and window observations | VERIFIED | Substantive driver is built by the admitted ARM Release target and used by the receipt-bound harness. |
| `tests/gates/phase35_benchmark.py` | Bounded canonical command, receipt checks, negative controls and replay | VERIFIED | Receipt validation and all self-tests pass, including tamper controls for stored compiler and Ninja command arrays; process-group and deadline controls are also included. |
| `tests/benchmarks/phase35_libretro.c` | Benchmark-only build of the production adapter | VERIFIED | Included in the admitted target and feeds the named Libretro measurement modes. |
| `tests/gates/homebrew_rkanoid.cmake` | Fixture admission and bounded ARM characterization | VERIFIED | Runs the existing correctness route before the Phase 35 positive and short-work checks. |

`verify.artifacts` passed 4/4. The automated key-link query could not resolve two CMake-mediated references by literal target name. Manual tracing verified all links: `CMakeLists.txt` registers `homebrew.rkanoid.gameplay` and includes `tests/diagnostics.cmake`; the admitted ARM Release branch builds `phase35_rkanoid` and wires the environment to the registered test; `homebrew_rkanoid.cmake` invokes `phase35_benchmark.py`; and that harness launches the built driver.

## Supporting Audits

- Final code review is clean with zero findings. Review disposition records the build-command-array integrity warning as fixed in commit `b7f7d3d`.
- Security review is SECURED with zero open high findings; it verifies command-array comparisons and the retained receipt.
- UI review marks the phase not applicable: the phase has no UI surface, UI contract, or human interaction flow.
- Validation audit records zero gaps; all machine-checkable acceptance criteria remain automated.

## Behavioral Spot-Checks

| Behavior | Command or evidence | Result | Status |
|---|---|---|---|
| Receipt identity, build-command binding and negative controls | `python3 -B tests/gates/phase35_benchmark.py validate --receipt private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json --self-test` | Exit 0, `phase35: release receipt ok`; command-array tampering is refused as `wrong-build-identity` | PASS |
| Required ARM JUnit row | `python3 -B tests/gates/phase35_benchmark.py validate-arm --junit private/phase35-matched-release-baseline/evidence/phase35-arm-single.xml` | Exit 0, one `homebrew.rkanoid.gameplay` pass | PASS |
| Selected unprofiled replay | `python3 -B tests/gates/phase35_benchmark.py replay --receipt private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json --mode core --scenario neutral --untimed --timeout 120` | Exit 0; neutral input, 24 warm-up and 120 measured frames, valid 76,800-byte raw frame. A separate 10s diagnostic cap was too short; the harness-bounded replay completed successfully. | PASS |
| Incomplete work despite positive callbacks | `validate --self-test`; permanent callback-bearing control mutates only `measured_frames` in the receipt's `retro-audio` sample | Exit 0; intended refusal `invalid-guest-work`, with 120 video and 120 audio callbacks retained | PASS |

The final canonical run also reran configure/build and the bounded ARM CTest gate while reusing the original 25-sample matrix. It recorded 1.813 seconds for configure, 0.278 seconds for build, 58.161 seconds for CTest, and 1,089.997 seconds for the retained matrix collection. The outer matrix-worker duration remains explicitly unavailable and is not inferred.

## Requirements Coverage

| Requirement | Description | Status | Evidence |
|---|---|---|---|
| PERF-01 | Admitted source-built fixture, fixed work/input, fresh samples and source/build-bound receipt | SATISFIED | Final 25-sample receipt, validator self-tests, ARM characterization and JUnit row. |
| PERF-02 | Separate guest execution, audio/video capture and callback costs; keep setup outside guest timing | SATISFIED | Receipt's per-mode work declarations and the separate configure/build/CTest timing fields. |

## Test Quality Audit

| Test File | Linked Req | Active | Skipped | Circular | Assertion Level | Verdict |
|---|---|---:|---:|---|---|---|
| `tests/gates/phase35_benchmark.py` | PERF-01, PERF-02 | Yes | 0 in the selected run | No golden output is claimed | Behavioral and value-level receipt checks | PASS |
| `tests/gates/homebrew_rkanoid.cmake` | PERF-01, PERF-02 | Yes | 0 in the selected run | No | Behavioral fixture, replay and short-work checks | PASS |

The required CTest row is disabled only in non-admitted or non-Release ARM configurations; the selected admitted Release JUnit contains exactly one executed pass and no skipped result. The measured frame hashes establish repeatability and frame validity, not hardware accuracy or broad game compatibility.

## Anti-Patterns Found

None. The five Phase 35 implementation files contain no unresolved TODO, FIXME, XXX, placeholder, or empty-implementation markers.

## Probe Execution

No probe scripts are declared by this phase.

## Human Verification

N/A — this is a benchmark/tooling phase with no user-facing interaction. The acceptance criteria are objectively machine-checkable; no owner UAT is needed.

## Decision Coverage

No Phase 35 `CONTEXT.md` exists, so there are no recorded decisions to audit. The GSD decision-coverage query skipped cleanly with reason `CONTEXT.md missing`.

## Gaps Summary

No blocking gaps remain. Phase 35 establishes a bounded, reproducible baseline for the exact admitted `agb` v16, direct-start, BIOS-none, ROM-only, no-save and no-peripheral fixture workload. It does not establish broad compatibility or hardware accuracy. The code review is clean and the security review reports zero open high findings. Workstream state now records Phase 35 complete and Phase 36 ready to execute; no Phase 36 profiling was run during this verification.

---

_Verified: 2026-12-04T18:18:28Z_
_Verifier: the agent (gsd-verifier)_
