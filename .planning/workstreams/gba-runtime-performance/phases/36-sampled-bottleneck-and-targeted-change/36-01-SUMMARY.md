---
phase: 36-sampled-bottleneck-and-targeted-change
plan: "01"
subsystem: performance
tags: [native-sampling, ctest, source-manifest, deterministic-replay]
requires:
  - phase: 35-matched-release-baseline
    provides: Passed Release receipt, locked fixture authority, exact workload/replay inputs, and source reconstruction.
provides:
  - Receipt-bound repeated native attribution for the selected core/neutral workload.
  - One isolated preview-copy candidate, exact patch, source fingerprints, replay evidence, and focused refusal checks for Phase 37.
affects: [phase-37-matched-performance-comparison, performance]
actuals:
  tokens: 57360
  tasks: 2
  commits: 2
  plan_head_before: 7b204f687ed86d5ceb5358d523a729de57daa443
  plan_head_after: ff6b6d573c5a2c28db589309e60b792f466c6ec5
tech-stack:
  added: []
  patterns:
    - Native samples are bound to the exact child image, argv, build identity, and measured monotonic interval.
    - Caller-owned preview candidates preserve refusal atomicity while eliminating one helper-local copy.
key-files:
  created:
    - tests/gates/phase36_profile.py
    - .planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-PROFILE.json
    - .planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-CANDIDATE.json
  modified:
    - .planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-VALIDATION.md
key-decisions:
  - "Keep _platform_memmove as an external leaf and attribute it through its named Gamebloke callers; do not count it as Gamebloke self work."
  - "Remove only gbl_preview_advance_to's helper-local preview copy; each caller continues to own and discard its private candidate on refusal."
  - "Use the admitted timed gameplay route as the changed-frame witness; the receipt's untimed core RIGHT/no-RIGHT checkpoint rows intentionally share a frame hash."
patterns-established:
  - "Compact tracked profiles retain ranked self/inclusive paths, external caller breakdowns, denominators, and excluded/unresolved counts; raw call trees remain in ignored evidence."
  - "Candidate source identity is reconstructed by applying and reverse-applying the private patch against the receipt-bound manifest."
requirements-completed: [PERF-03]
coverage:
  - id: D1
    description: "Repeated, receipt-bound native sampling identifies the dominant named external leaf and its Gamebloke caller paths."
    requirement: PERF-03
    verification:
      - kind: other
        ref: "tests/gates/phase35_benchmark.py validate --receipt private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json"
        status: pass
      - kind: other
        ref: "tests/gates/phase36_profile.py attribution --self-test"
        status: pass
    human_judgment: false
  - id: D2
    description: "A single-file candidate patch reproduces the tested source and passes focused refusal, replay, and admitted route checks."
    requirement: PERF-03
    verification:
      - kind: unit
        ref: "CTest time.events.refusal, dma.sound_refusal, and determinism.phase10 on base and candidate"
        status: pass
      - kind: integration
        ref: "CTest homebrew.rkanoid.gameplay and phase36_profile.py candidate --self-test"
        status: pass
    human_judgment: false
duration: 141min
completed: 2026-12-04
status: complete
---

# Phase 36 Plan 01: Sampled Bottleneck and Targeted Change Summary

**Repeated samples of the Phase 35 workload identified the external copy leaf and supported a bounded preview candidate with refusal and replay evidence.**

## Performance

- **Duration:** about 141 minutes
- **Started:** 2026-12-04T18:50:03Z
- **Completed:** 2026-12-04T21:11:00Z
- **Tasks:** 2
- **Files modified:** 4 plan artifacts

## Accomplishments

- Validated the strict Phase 35 receipt and reproduced two independent symbolized native captures of its fixed core/neutral workload. The leading external leaf was `_platform_memmove`, with 4,495 and 4,553 active-thread samples; its leading source-backed Gamebloke caller was `gbl_preview_advance_to` in `src/machine.c`, with 2,500 and 2,510 observations. External leaves remain separate from Gamebloke self counts.
- Replaced the helper-local transaction copy in the isolated candidate source. The candidate changes only `src/machine.c`; all three callers still own private preview candidates and discard them on refusal.
- Passed the base and candidate focused tests, receipt-matched neutral and untimed RIGHT/no-RIGHT replays, and the exact admitted `homebrew.rkanoid.gameplay` route. The timed gameplay route retained equal right/repeat frames and a distinct no-right frame; its real one-frame short-work control was refused.
- Retained the candidate patch and exact baseline/candidate manifest fingerprints. Independent patch application reproduced the candidate fingerprint, and reverse application restored the baseline fingerprint.
- Reduced the tracked profile to a compact attribution summary while preserving complete raw call trees and captures in ignored local evidence.

## Task Commits

1. **Task 1: Attribute the receipt-selected workload** — `b31c838` (`perf(36-01): attribute receipt-selected workload`)
2. **Task 2: Verify the bounded candidate and replay** — `ff6b6d5` (`perf(36-01): verify bounded candidate and replay`)

The executor's first metadata staging attempt was denied by the sandbox. The parent workflow completed the scoped planning metadata commit as `837203d` using the approved elevated GSD helper; no owner-edited files were included.

## Files Created or Modified

- `tests/gates/phase36_profile.py` — receipt, capture, attribution, and candidate consistency gates with negative controls.
- `36-PROFILE.json` — sanitized summary bound to the receipt, symbolized build, sampler windows, and raw capture evidence.
- `36-CANDIDATE.json` — candidate identity, patch digest, focused tests, replay records, and ARM route evidence.
- `36-VALIDATION.md` — completed validation matrix and sign-off.
- `36-REVIEW.md` — final clean code review.
- `36-VERIFICATION.md` — final 6/6 goal-backward verification.
- `36-SECURITY.md` — ASVS L1 threat register with no blocking threats open.
- `private/phase36-sampled-bottleneck/evidence/candidate/candidate.patch` — ignored, reviewable one-file source patch retained for Phase 37.

## Verification

- Phase 35 strict receipt validation passed. Phase 36 preflight, process/path controls, capture-window checks, attribution parsing, and attribution negative controls passed.
- Base and candidate CTest selections each contained exactly `time.events.refusal`, `dma.sound_refusal`, and `determinism.phase10`; both JUnit results passed all three rows without skips.
- Two fresh candidate neutral replays matched the Phase 35 neutral record. Candidate RIGHT and no-RIGHT replays matched their exact Phase 35 controls, including the same operation-15 frame hash and distinct input traces.
- The candidate ARM JUnit contained exactly one passing `homebrew.rkanoid.gameplay` row. The retained route log proved matching right/repeat frame hashes, a distinct no-right frame, and the expected short-work refusal.
- Candidate self-tests refused tampered patch data, stale source identity, changed guest output, wrong mode, empty results, skipped results, and an unselected test result.
- Post-execution hardening fixed the completed-requirement parser, bounded output and report reads, process-group cleanup, lexical path checks, compiler allowlisting, capture output recording, and candidate/CTest output containment. The focused current-source controls passed; final code review is clean and security verification reports `threats_open: 0`.
- The final candidate CLI was not rerun after its disposable source/build snapshots were removed. The verifier independently checked the retained patch, JUnit and replay digests and results, and reran the receipt-bound attribution and current gate controls.
- No throughput comparison was made; Phase 35's unprofiled Release receipt remains the measurement authority, and the paired candidate comparison belongs to Phase 37.

## Decisions Made

- The most frequent `_platform_memmove` leaf is an external platform function. The report attributes it through exact Gamebloke stack callers and does not relabel it as Gamebloke self work.
- The candidate removes only `gbl_preview_advance_to`'s local struct copy. The public caller transaction candidates and their refusal postconditions remain intact.
- Phase 35's untimed core RIGHT/no-RIGHT correctness rows intentionally share a checkpoint frame hash. They remain matched input controls; the timed admitted gameplay route provides the changed-frame witness.

## Deviations from Plan

1. **Evidence clarification:** The first replay gate assumption that the untimed Phase 35 RIGHT/no-RIGHT core frame hashes should differ was contradicted by the exact receipt. The rows have different input masks but the same operation-15 hash. The final checker keeps them as matched controls and requires the admitted timed gameplay route to show the changed-frame distinction.
2. **Focused boundary coverage:** Three existing focused tests were run instead of one because the helper is reached through time preparation, sound DMA, and determinism paths. This covers refusal atomicity at each affected caller boundary without adding a redundant test.
3. **Candidate build location:** The first ARM test invocation used a build directory outside the candidate source snapshot and the route validator rejected it. The exact Release recipe was rebuilt inside the candidate snapshot; the resulting executable digest matched the earlier build, and the in-snapshot ARM route passed.
4. **Process preflight environment:** The default sandbox denied `/bin/ps`. The bounded process-control preflight was rerun with elevated execution and passed, including owned-group cleanup and unrelated-process survival controls.
5. **Tracked profile size:** The parent requested the tracked report retain only the required attribution summary. The report was compacted from about 2 MB to about 51 KB; both captures were revalidated against the unchanged full raw reports in ignored evidence, so no resampling was needed.

**Total deviations:** 5 evidence, tooling, and verification clarifications. No candidate scope expansion.

## Issues Encountered

The build-location and sandbox process-inspection issues were resolved as described above. The executor's initial metadata staging attempt was denied by the sandbox; the parent workflow later completed the scoped metadata commit. No validation or security blocker remains.

## User Setup Required

None. No external service or owner UAT is required for this plan.

## Next Phase Readiness

Phase 37 can reconstruct the Phase 35 effective source from its receipt-bound manifest, apply `private/phase36-sampled-bottleneck/evidence/candidate/candidate.patch`, verify the candidate fingerprint recorded in `36-CANDIDATE.json`, and run the paired unprofiled Release comparison on the same workload. The temporary build/source scratch was removed; retained evidence remains under the ignored `private/phase36-sampled-bottleneck/evidence/` directory.

---
*Phase: 36-sampled-bottleneck-and-targeted-change*
*Completed: 2026-12-04*

## Self-Check: PASSED

- Summary, profile, candidate, validation, and gate files exist.
- Task commits `b31c838` and `ff6b6d5` are ancestors of the current plan HEAD.
