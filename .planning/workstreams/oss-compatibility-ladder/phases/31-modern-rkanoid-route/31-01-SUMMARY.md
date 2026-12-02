---
phase: 31-modern-rkanoid-route
plan: "01"
subsystem: testing
tags: [homebrew, fixture-admission, gba, headless, diagnostics-arm]
requires: []
provides:
  - Guarded pinned modern rkanoid route in the existing ARM diagnostics lane
  - Measured exact fixture observations and CI disposition for Phase 32
affects: [32-genre-distinct-homebrew, 33-targeted-external-test-decision, 34-ladder-value-assessment]
actuals:
  tokens: 16332
  tasks: 3
  commits: 4
commits: 4
plan_head_before: 301eb45ed40bb001f7a4c020768cc1489a77cb0b
plan_head_after: e6adc170fe95b064583bedfd3e4163e8397b92fe
tech-stack:
  added: []
  patterns: [strict single-row admission, offline command sentinels, separately observed guest and frame evidence]
key-files:
  created:
    - tests/gates/homebrew_rkanoid.cmake
    - tests/gates/rkanoid_admission_row.py
    - tests/gates/rkanoid_admission_case.cmake
    - tests/fixtures/rkanoid-homebrew-NOTICE.md
    - tests/fixtures/rkanoid-MIT-LICENSE.txt
    - tests/fixtures/rkanoid-fast-boot.patch
    - 31-RKANOID-RESULT.json
  modified:
    - tests/fixtures/manifest.json
    - CMakeLists.txt
    - tests/inventory/diagnostics-arm.txt
key-decisions:
  - Retain the existing ARM lane route and fast admission controls after measured local verification.
  - Limit the observed claim to the exact patched image's headless logical-input-to-raw-video response and replay.
  - Hold HEAD fixed throughout revision-bound diagnostics runs and commit evidence after the post check.
patterns-established:
  - Compare the reviewed manifest row to the actual route pins before starting fixture subprocesses or creating scratch.
  - Record independent guest, frame, and cost observations without converting evidence gaps into passes.
requirements-completed: [FIX-01, FIX-02, HOME-01]
coverage:
  - id: D1
    description: Fixture admission rejects identity and policy changes before fixture work.
    requirement: FIX-01
    verification:
      - kind: integration
        ref: tests/gates/rkanoid_admission_case.cmake#homebrew.rkanoid.admission-controls
        status: pass
    human_judgment: false
  - id: D2
    description: The exact patched image produced reproducible valid raw frames under timed input and a different frame without Right.
    requirement: HOME-01
    verification:
      - kind: integration
        ref: tests/gates/homebrew_rkanoid.cmake#homebrew.rkanoid.gameplay
        status: pass
    human_judgment: false
  - id: D3
    description: A measured receipt identifies exact scope, route observations, evidence limits and existing ARM placement.
    requirement: FIX-02
    verification:
      - kind: integration
        ref: cmake --workflow --preset diagnostics-arm
        status: pass
      - kind: other
        ref: 31-01-PLAN.md#task-31-01-03 receipt validator
        status: pass
    human_judgment: false
duration: 13min
completed: 2026-12-02
status: complete
---

# Phase 31 Plan 01 Summary

**The existing ARM diagnostics lane now verifies that the pinned modern rkanoid build produces a valid raw frame that responds to the scripted Right input and replays consistently.**

## Accomplishments

- The normal gate selects one fixture row with a strict JSON parser and binds its source, recipe, rights, host toolchain policy, image, and profile before fixture use. Offline controls show that a valid row reaches the Git sentinel and that mismatches reach no fixture commands. A disposable gate that bypassed admission failed on the intended sentinel assertion, and OpenGSD accepted its JUnit as red evidence.
- Three independently started BIOS-free runs reached their budget stops. Both Right runs produced matching valid, non-black raw bytes. The same sequence without Right produced a different valid frame. The title-menu-to-gameplay witness is absent. Original startup timing, audio correctness, and commercial compatibility remain unestablished.
- The full local ARM preset and inventory post check passed. The certified fixture route took 26.73 seconds and the controls took 2.76 seconds in a 161.88-second workflow. The existing serial diagnostics setup used 73.43 seconds. The receipt distinguishes this two-job local measurement from an incremental wall time estimate or a hosted timing result. The pinned checkout/build and input-to-frame/replay evidence justify retaining the existing registration without adding a lane.

See [the measured receipt](31-RKANOID-RESULT.json) for build identity, per-case frame and input details, stage timings, and the rationale for retention.

## Task commits

| Task | Commit | Result |
|---|---|---|
| 31-01-01 | `fbc8ec6` | Admission-first source build and three-case smoke route |
| 31-01-02 | `03a01ea`, `c228509` | Sentinel control with an observed bypass failure, then ARM registration and inventory |
| 31-01-03 | `e6adc17` | Validated local evidence and CI disposition |

## Verification and review

- The targeted fixture CTest passed in 27.31 seconds. The registered admission controls passed in 2.57 seconds on their targeted run. The fixed-revision ARM workflow passed all 553 tests and its inventory post check, and the plan receipt validator printed `rkanoid receipt OK`.
- The implementation review checked the gate's ordering against the sentinel logs, command inputs against fixed code pins, the profile and image checks against the runner's JSON contract, and the assertions against the exact bytes and two comparison results in the receipt. No separate semantic, startup timing, or audio claim is made. The outer CTest deadline remains a process-level guard and may terminate before a route-level message on a hung test.
- The first workflow stopped on a stale reviewed HEAD because phase commits landed during existing diagnostics setup. It reached neither rkanoid test. The full rerun held HEAD fixed and passed. Keep the reviewed revision stable from configure through the post check on future local runs.
- The fixture patch contains required single-space unified-diff context prefixes. The committed bytes match the approved patch digest. Whitespace verification treated those context prefixes as patch syntax and checked all other staged files normally.
- CTest's JUnit separated case result and time, but truncated passing stdout at 1,024 bytes. The receipt combines fresh JUnit status/timing with the matching untruncated console observations from the same run.

## Cleanup

The external fixture's checkout, image and captures and the offline control copies were removed. The final console log, timing record and matching JUnit remain in task scratch for independent review. The obsolete logs and bypass reports were removed after recording their results. The pre-existing ARM build tree and locked toolchain cache were preserved. The work used no owner files or GUI.

## Next phase readiness

Phase 32 can reuse the admission and evidence contract. Its second source-built route needs a source-grounded semantic checkpoint with a distinguishing control if it qualifies. Hosted qualification, an independent original startup witness, and audio correctness remain outside Phase 31's result.

## Self-Check: PASSED

The summary and receipt exist, all four task commits are ancestors of the current HEAD, and OpenGSD found one completed plan in the workstream.
