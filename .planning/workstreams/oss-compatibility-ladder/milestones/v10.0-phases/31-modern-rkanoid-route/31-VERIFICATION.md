---
phase: 31-modern-rkanoid-route
verified: 2026-12-02T20:36:36.399Z
status: passed
score: 6/6 must-haves verified
covered_files:
  - .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-01-PLAN.md
  - .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-01-SUMMARY.md
  - .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-REVIEW-FIX.md
  - .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-REVIEW.md
  - .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json
  - .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-SECURITY.md
  - .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-VALIDATION.md
  - CMakeLists.txt
  - CMakePresets.json
  - runner/result.c
  - runner/run.h
  - scripts/check-junit.sh
  - scripts/fetch-toolchain.sh
  - tests/fixtures/manifest.json
  - tests/fixtures/rkanoid-MIT-LICENSE.txt
  - tests/fixtures/rkanoid-fast-boot.patch
  - tests/fixtures/rkanoid-homebrew-NOTICE.md
  - tests/fixtures/rkanoid-modern-source.lock
  - tests/gates/homebrew_rkanoid.cmake
  - tests/gates/json_mutate.cmake
  - tests/gates/rkanoid_admission_case.cmake
  - tests/gates/rkanoid_admission_row.py
  - tests/gates/rkanoid_import.py
  - tests/gates/rkanoid_source_case.py
  - tests/gates/rkanoid_supervise.py
  - tests/gates/rkanoid_supervise_case.py
  - tests/inventory/diagnostics-arm.txt
  - toolchain/arm-none-eabi.lock
covered_digest: "v4:sha256:ffc01ac04ea3ac0b1a1f3ad6e0d8dbe7c3105ccae756866803d522533132cfc4"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 6/6
  gaps_closed:
    - "Final JSON boolean validation requires BOOLEAN for both runner fields; recorded negative controls reject truthy ON strings."
  gaps_remaining: []
  regressions: []
decision_coverage:
  honored: 0
  total: 0
  not_honored: []
---

# Phase 31: Modern rkanoid Route Verification Report

**Phase Goal:** A developer can reproduce and interpret the pinned modern rkanoid route, with admission enforced before recurring CI use and an evidence ceiling supported by the run.
**Verified:** 2026-12-02T20:36:36.399Z
**Status:** passed
**Re-verification:** Final verification after the JSON boolean fix at a0672e548adc47b087c2704e6456da3bb7cec1f2.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | Admission binds the immutable modern source scope, patch/build recipe, locked toolchain, image digest, license/notices, permitted use, BIOS mode, and save/peripheral policy before fixture work. | VERIFIED | CMakeLists passes the canonical manifest to the ARM route. admit_manifest selects one row, checks typed fields against fixed route pins, validates notice and source-lock digests, and runs before toolchain, source, build, or guest commands. The receipt validator confirms the checked-in row and measured source/image identities. Admission controls pass with fail-before-import refusals. |
| 2 | Three fresh, bounded BIOS-none runs report the profile/version, timed logical input, stop reason, valid raw frames and digests, replay equality, and changed-input behavior. | VERIFIED | Final targeted JUnit contains both route/control tests without failure or skip; final full JUnit contains the same cases and matches the receipt digest. The route records three fresh invocations at agb/direct-start/none/rom-only, profile version 16, budget 6,096,200 cycles. Each produced a valid 76,800-byte frame at epoch 21 and the expected sample/completion boundary. Right and repeated-Right frame digests match; no-Right differs. The gate checks runner digest against frame bytes. |
| 3 | A title-menu-to-gameplay result is claimed only with a source-grounded transition and distinguishing control; otherwise the missing witness and evidence ceiling are explicit. | VERIFIED | Receipt reports the witness absent because no source-grounded signal with a distinguishing control exists. It limits the result to patched-input-to-video-replay and marks original startup timing and audio correctness unestablished. No semantic gameplay, broad-compatibility, or hardware-accuracy claim is made. |
| 4 | The existing ARM placement has a distinct recurring failure class and measured cost, with no extra lane. | VERIFIED | Final diagnostics-arm workflow at fixed HEAD a0672e548adc47b087c2704e6456da3bb7cec1f2 passed 553/553 tests with zero failures/skips; inventory post check passed 1/1. Workflow wall time was 114.87 s. Route/control JUnit times were 18.2752/5.406 s; these are per-test times, not marginal workflow attribution. Receipt records the distinct source-build plus timed input/frame/replay failure class and retains only this registration. Hosted cost is unmeasured. |
| 5 | Admission mismatch and a deliberate bypass are detectable before source import, with zero-pass refusal accounting. | VERIFIED | Targeted admission-control JUnit passed. Its output records separate named STRING refusals for ON in fixture.ran and raw_video.emitted, with route_passes=0; it also records identity/policy refusal before fixture commands and a bypass that fails at the source-import sentinel. |
| 6 | Timeouts and cancellation stop owned workers and remove task scratch. | VERIFIED | Targeted control output records worker timeout, SIGTERM, SIGINT, and SIGTERM-after-leader-exit as stopping the process group and removing scratch. The supervisor bounds execution, waits for worker termination, and cleans its task directory. |

**Score:** 6/6 truths verified (0 behavior-unverified).

## Verification Evidence

- Embedded receipt check printed rkanoid receipt OK.
- Final targeted JUnit SHA-256: fb81ca677ef794747d3ac12274fb1726e36c0238b6cbef22bb75b203e0211b0a. It contains the two registered rkanoid tests, both passed without skips. Targeted log SHA-256: 953591a8c1f518dea668d91a5ab491377abfc5ca7feef9aa2b0637b683a394f7.
- Final full-workflow JUnit SHA-256: 91422d706d6242bcc3d33f7c7c40fcddcb77dea93a3b21f355c417180f4d7382. It contains 553 tests and the route/control cases passed. Workflow log SHA-256: 9e491d9b5fdfd4fba27002d30d3e5b427cbc647e94ef2b156ebf60927b60334c.
- Inventory post test: expected/run 553/553, zero skipped; post check 1/1 passed.

The full local run included unrelated pre-existing Libretro identity/evidence-contract worktree edits. The inspected CMake diff changes Libretro identity logic outside diagnostics-arm registration; Phase 31 route sources are committed at the fixed reviewed HEAD. No hosted workflow was measured. Configure and build were not timed separately; their combined 2.51 s is derived from workflow time minus tests/post. CTest test time was 112.31 s and inventory post time 0.05 s. Existing serial diagnostics setup took 53.72 s. These are workflow/test costs, not emulator throughput or commercial-compatibility estimates.

## Required Artifacts

| Artifact | Expected | Status | Details |
|---|---|---|---|
| tests/gates/homebrew_rkanoid.cmake | Admission-first build and bounded guest route | VERIFIED | Validates the row and fixed pins before the toolchain check, source import, patch, build, or guest; then checks actual JSON types, profile/input/stop/frame, digest and comparisons. |
| tests/fixtures/manifest.json | Exact admitted fixture policy | VERIFIED | One rkanoid-fast-smoke row identifies the pinned modern source, recipe/image, MIT notices, public-CI/local use, BIOS-none, ROM-only, no-save and no-peripheral policy. |
| tests/gates/rkanoid_admission_case.cmake | Positive and refusal controls | VERIFIED | Final controls pass, including separate ON string cases for both runner booleans and named zero-pass refusals. |
| tests/fixtures/rkanoid-homebrew-NOTICE.md | Reproduction, source/license scope and claim limits | VERIFIED | Documents modern-only source lock, MIT scope excluding archival ROMs, patch/toolchain, profile, header/logo state and evidence ceiling. |
| tests/fixtures/rkanoid-modern-source.lock and importer | Restricted source intake | VERIFIED | Lock contains 84 files and matches the receipt digest. Importer validates each response before materialization and refuses redirects/overlong data. |
| tests/gates/rkanoid_supervise.py and controls | Bounded ownership and cleanup | VERIFIED | Timeout, signal, exited-leader child and scratch-cleanup cases are exercised by the passing admission-control test. |
| 31-RKANOID-RESULT.json | Exact run and CI decision | VERIFIED | Receipt passes its validator; full/targeted log and JUnit digests match available run evidence. |

## Key Link Verification

| From | To | Via | Status | Details |
|---|---|---|---|---|
| CMakeLists.txt | tests/gates/homebrew_rkanoid.cmake | homebrew.rkanoid.gameplay in diagnostics ARM | WIRED | Registration passes BIN, canonical manifest, and host-locked toolchain root, then sets the route timeout. |
| Route gate | tests/fixtures/manifest.json | MANIFEST argument and strict row comparison | WIRED | CMake supplies the canonical path; the gate passes it to the strict parser and checks route pins before external work. |
| Admission controls | Route gate | Positive and refusal cases through normal entry point | WIRED | Registered control runs the admission-case script, which invokes the route through its normal path with sentinels and mutations. |
| Route gate | runner/result.c | JSON result contract | WIRED | Gate parses fixture/status/claim/time/phase10/raw-video fields; serializer emits typed ran/emitted, profile, timeline and frame observations. |
| Result receipt | CMakePresets.json | Diagnostics ARM workflow and fresh JUnit | WIRED | Preset writes the JUnit file used for test status/timings; receipt digests match that output and the workflow log. |

The GSD literal-reference checker found two direct links; the other three are connected through the MANIFEST parameter, JSON result contract, and workflow/JUnit path. I traced both ends of each link manually; none is broken.

## Data-Flow Trace

Not applicable to rendered dynamic UI. This is a CMake/CTest gate consuming a selected manifest row and runner JSON, checking emitted frame bytes, then recording results in the receipt.

## Behavioral Spot-Checks

| Behavior | Evidence | Result | Status |
|---|---|---|---|
| Reject ON strings for both boolean fields | Final targeted admission-control result/log | Named STRING refusals and zero route passes | PASS |
| Run guest three times and compare | Final targeted gameplay result/log | Valid frames, equal replay, changed-input difference | PASS |
| Full diagnostics ARM workflow and inventory | Timed workflow at fixed HEAD | 553/553 tests, zero skips; post inventory 1/1 | PASS |
| Receipt identity and consistency | Validator embedded in 31-01-PLAN.md | rkanoid receipt OK | PASS |

These are inspected results from final runs; verification did not rerun tests because inputs and source revisions remained unchanged.

## Probe Execution

Not applicable. The phase plan declares no probe-*.sh script and this is not a migration/tooling phase requiring a conventional probe.

## Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|---|---|---|---|---|
| FIX-01 | 31-01 | Immutable source/build/rights/profile admission and fail-before-use refusal | SATISFIED | Typed admission, source lock and named negative controls pass. |
| FIX-02 | 31-01 | Fresh bounded input, guest stop/progress and byte-level output with bounded claims | SATISFIED | Three fresh runs and frame/replay/change-input observations are validated and recorded. |
| HOME-01 | 31-01 | Source-built rkanoid under BIOS-none direct-start ROM-only profile | SATISFIED | Receipt binds source/patch/image, profile, observed route and absent witness. |

No phase-mapped requirements are orphaned.

## Anti-Patterns Found

None. The Phase 31 implementation-file scan found no unresolved TBD/FIXME/XXX or TODO/HACK/PLACEHOLDER markers.

## Human Verification Required

None. The phase's machine-checkable route and CI evidence are automated. It does not assert interactive playability, hardware accuracy, original startup timing, audio correctness, or commercial compatibility.

## Gaps Summary

No blocking gaps. The goal is achieved for the exact pinned patched source build and BIOS-none direct-start route. The semantic witness is explicitly absent and bounds the claim. Hosted timing and marginal workflow attribution remain unmeasured; neither is required to retain the existing route, and no additional CI lane was added.

---

_Verified: 2026-12-02T20:36:36.399Z_  
_Verifier: the agent (gsd-verifier)_
