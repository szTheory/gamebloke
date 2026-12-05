---
phase: "33-targeted-external-test-decision"
plan: "01"
subsystem: evidence
tags: [gba, compatibility, oss, fixtures]
dependency-graph:
  requires: ["Phase 31 rkanoid result", "Phase 32 homebrew deferral", "agb v16 profile"]
  provides: ["OSS-01 no-case decision receipt"]
  affects: ["fixture admission", "existing ARM CI accounting"]
tech-stack:
  added: []
  patterns: ["source-pinned case disposition", "explicit zero-pass evidence accounting"]
key-files:
  created:
    - .planning/workstreams/oss-compatibility-ladder/phases/33-targeted-external-test-decision/33-EXTERNAL-TEST-DECISION.json
    - .planning/workstreams/oss-compatibility-ladder/phases/33-targeted-external-test-decision/33-VALIDATION.md
    - .planning/workstreams/oss-compatibility-ladder/phases/33-targeted-external-test-decision/33-01-SUMMARY.md
    - .planning/workstreams/oss-compatibility-ladder/phases/33-targeted-external-test-decision/33-VERIFICATION.md
  modified: []
key-decisions:
  - "No exact external test case clears the current agb v16 BIOS-none, save-none, peripheral-none evidence and admission gates."
  - "Retain bus/128kb-boundary as a prospective ARM LDM plus Timer0 gap; do not materialize or run it before its pinned build, profile, rights, expected-result, and semantic-control evidence exists."
  - "Keep fixture passes and new recurring CI cases at zero, preserve Phase 31's patched-input-to-video-replay ceiling, and carry Phase 32 deferrals forward without retesting."
patterns-established:
  - "A source hypothesis remains separate from an observed guest result, hardware provenance, and fixture pass."
  - "Unmeasured candidate costs stay null and are not estimated from the existing ARM workflow."
requirements-completed: [OSS-01]
coverage:
  - id: D1
    description: "OSS-01 has a source-pinned no-case decision with explicit candidate blockers and reopening evidence."
    requirement: OSS-01
    verification:
      - kind: other
        ref: "Task 1 receipt and fabricated-pass validator in 33-01-PLAN.md"
        status: pass
      - kind: other
        ref: "Independent Phase 33 source and evidence review"
        status: pass
    human_judgment: false
# Metrics
duration: 11min
completed: 2026-12-03
status: complete
actuals:
  tokens: 9472.0
  tasks: 2
  commits: 0
plan_head_before: 5b1e180f2b53db8001cc7aad4841f83d9105c640
plan_head_after: 5b1e180f2b53db8001cc7aad4841f83d9105c640
---

# Phase 33 Plan 01: Targeted External Test Decision Summary

**No external case qualifies for promotion under the unchanged BIOS-none `agb` v16 profile; the LDM/Timer0 boundary lead remains deferred with zero fixture passes and no CI registration.**

## Performance

- **Duration:** 11 minutes
- **Started:** 2026-12-03T01:16:00Z
- **Completed:** 2026-12-03T01:27:56Z
- **Tasks:** 2
- **Files created:** 3

## Accomplishments

- Recorded the three pinned NBA cases, existing local evidence, profile and package blockers, expected-result limits, excluded checks, and exact reopening evidence in the [decision receipt](33-EXTERNAL-TEST-DECISION.json).
- Preserved `agb` / direct-start / BIOS-none / ROM-only v16 with save and peripherals disabled. Candidate guest/input/video/audio/presentation observations and setup/build/route/workflow timings are null; fixture passes and new recurring cases are both zero.
- Compared the possible ARM LDM plus Timer0 signal with the existing bus component, synthetic DMA boundary, and CPU block-transfer evidence. The source expectation is not treated as independent hardware evidence.
- Linked the Phase 31 evidence ceiling and local ARM timing provenance, summarized the jsmolka, mGBA, and GBA Eval alternatives, and carried Phase 32's Solar Guard and Ghost Capture deferrals forward without retesting.
- Added a validation record for the receipt negative control and protected-scope checks; the independent verification passed the no-case decision and evidence review. No candidate was materialized, built, or run; no emulator build/test, CI job, ROM/BIOS/save access, or GUI interaction occurred.

## Files Created

- `33-EXTERNAL-TEST-DECISION.json` — Source-pinned no-case result, exact profile, zero-pass accounting, candidate evidence and reopening conditions.
- `33-VALIDATION.md` — Documentary checks, scope fingerprints, and negative-control meaning.
- [33-VERIFICATION.md](33-VERIFICATION.md) — Independent review of the no-case decision, evidence and Phase 34 handoff.
- `33-01-SUMMARY.md` — This plan summary.

## Decisions Made

- Defer `bus/128kb-boundary` at admission and result because the potential distinct LDM/Timer0 signal lacks a pinned dependency/startup path, full exact-profile proof, separately reviewed package/output rights, expected-value provenance, machine-readable result, and meaningful guest control.
- Exclude `ppu/dispcnt-latch` under BIOS-none because it uses `VBlankIntrWait` / `SystemCall(5)`; adjacent local PPU latch coverage does not qualify its interrupt-driven guest path.
- Exclude `dma/latch` because it overlaps `dma.latch` and its per-channel expectation remains part of an open dispute with unknown hardware provenance.
- Do not promote secondary suites or retry the two Phase 32 candidates. No candidate clears the distinct-evidence and admission gates today.

## Validation

- Task 1's final receipt and linked-evidence validator passed. Its in-memory negative control rejected a fabricated `fixture_passes: 1` value.
- The protected fixture-manifest and ARM-inventory comparison, scoped planning whitespace check, and task-artifact content checks passed.
- The protected-scope fingerprint matched the orchestrator's preflight baseline before and after the documentary edits.
- No runtime regression suite was run; this handoff is documentary, and the requested scope excludes emulator builds/tests, candidate execution, CI, and GUI interaction.

## Task Commits

No task commits were made by this executor. After the independent verifier passed, the orchestrator committed the Phase 33 closeout as `eb8a9cc` (`docs(33): close external test decision`).

## Deviations from Plan

None in the decision content or verification scope. The executor left staging and phase closeout to the orchestrator after independent verification.

## Issues Encountered

The first receipt check required each comparator identifier as an exact list entry. The receipt initially contained those identifiers only within explanatory sentences; exact entries were added, then the full receipt and fabricated-pass check passed.

## Next Phase Readiness

The independent [Phase 33 verification](33-VERIFICATION.md) passed, and the orchestrator completed the OSS-01 and Phase 33 roadmap/state handoff. Phase 34 consumed the receipts and deferrals in its [ladder assessment](../34-ladder-value-assessment/34-LADDER-ASSESSMENT.md), which was independently passed; the v10.0 workstream now has all four phases complete. No candidate execution is implied by this documentation update.

## Self-Check: PASSED

The decision receipt, validation record, summary and passed independent verification exist and are linked. The receipt and fabricated-pass checks, protected fixture/inventory comparison, scoped planning whitespace check, task-artifact check, and final protected-scope fingerprint all passed. The orchestrator committed the closeout after the independent verdict.

---
*Phase: 33-targeted-external-test-decision*
*Completed: 2026-12-03*
