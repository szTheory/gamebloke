---
phase: 42-libretro-session-instrumentation
plan: 06
subsystem: libretro-session-docs
tags: [docs, claim-ceiling, slow-core, libretro, session-report]
requires: ["42-05"]
provides:
  - "docs/verification.md: Libretro session report and When the core runs slower than real time sections"
  - "docs/verify.md: Libretro session gates subsection"
  - "doc_claim_check cases (17 added, 61 total) in the offline controls twin"
key-files:
  created: []
  modified:
    - docs/verification.md
    - docs/verify.md
    - tests/gates/libretro_session_controls.cmake
    - .planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-RESEARCH.md
key-decisions:
  - "Slow-core text lives in docs/verification.md (owner decision [O]); docs/retroarch-first-use.md is untouched"
  - "Measured numbers quoted only as one-local-run characterization from plans 01, 02, 04, 05 summaries"
requirements-completed: [SESS-04]
status: complete
commits: 3
plan_head_before: 41e7b0bb618b33524fdee8c42c806c7c6f212adc
plan_head_after: 79ebd79
actuals:
  tokens: 9000
  tasks: 2
  commits: 3
---

# Phase 42 Plan 06: Session docs and docs claim check Summary

Documented the session report, its gates and the core's behavior when slower than real time (from adapter source), and made the absence of playability, audible-output and frontend-qualification claims a CTest-run check.

## What was built

- **Task 1 (8decf3d):** `## Libretro session report` and `## When the core runs slower than real time` in docs/verification.md; `### Libretro session gates` in docs/verify.md. Each carries the ceiling sentence; video_frame_ok is stated to observe frame delivery only, with per-run capture completeness not observed.
- **Task 2 (d8c482e):** `doc_claim_check` in `tests/gates/libretro_session_controls.cmake` with synthetic negative controls (heading, fragment, ceiling, case-insensitive overclaim, each of the 9 forbidden phrases) and three real-doc cases; twin now `cases=61 all-ok`.
- **Deviation commit (79ebd79):** removed absolute home paths from 42-RESEARCH.md.

## Verification

- Plan grep gates and `git diff --quiet main -- docs/retroarch-first-use.md`: pass.
- Twin standalone: `cases=61 all-ok`; under CTest `homebrew.rkanoid.libretro-session-controls` Passed (0.18 s).
- `hygiene.tree` Passed after the fix below (the `hygiene` workflow failed on it before).
- The full session gate was NOT re-run to a pass in this plan: the host was at load average 43-55 (unrelated VM/Docker work) and two attempts hit the consumer timeout (`consumer-refused: pass Process terminated due to timeout`) after 52 s and 94 s. This plan does not change the gate or adapter; the docs quote plan 01/02/04/05 passing-run measurements instead.

## Deviations from Plan

**1. [Rule 3 - Blocking] Absolute home paths in 42-RESEARCH.md failed hygiene.tree**
- **Found during:** hygiene workflow
- **Issue:** `.planning/.../42-RESEARCH.md` (tracked, from the planning commit) held absolute home-directory paths on lines 249 and 370-375, failing `hygiene.tree`.
- **Fix:** made them repo-relative / generic text. **Commit:** 79ebd79

Also: verify.md labels sentence corrected to the real labels before commit.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- Files and commits 8decf3d, d8c482e, 79ebd79 exist; only the files above changed since 41e7b0b.
