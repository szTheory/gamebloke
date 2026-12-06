---
phase: 44-golden-sun-stop-attribution
plan: 02
subsystem: testing
tags: [trace-record, validator, mutation-controls, python]
requires: ["44-01"]
provides:
  - "tests/gates/phase44_trace.py: render-record, validate-record, synthetic-observation, CONTROL_IDS, CONTROL_EXPECT, CONTROL_REASON, BLOCKED_REASONS, observation_rows, validate_record"
  - "tests/gates/test_phase44_trace.py: RenderTests and RecordTests (73 tests total)"
affects: [44-03, 44-07, 44-11]
tech-stack:
  added: []
  patterns: ["generator plus recomputing validator (Phase 43 split)", "one-fault mutation battery with stable codes"]
key-files:
  created: []
  modified:
    - tests/gates/phase44_trace.py
    - tests/gates/test_phase44_trace.py
key-decisions:
  - "render-record validates its own output before writing, so a record that would not validate is never written"
  - "Observations table is a pure function of the header (observation_rows), reused by renderer and validator"
  - "Limitations bullet 2 says the game lacks a save device only as a negation of what is established, avoiding the banned phrase 'no save device'"
  - "backup_scope grammar is enforced by record-backup (header grammar only fixes the character set), so an invented scope yields the backup code"
  - "A missing claim line reports record-claim-changed rather than record-malformed"
requirements-completed: [TRACE-01, TRACE-02]
duration: 40min
completed: 2026-12-06
status: complete
actuals:
  tokens: 32000
  tasks: 3
  commits: 3
plan_head_before: 2a42d87e2dfae78bece3d05e81be00724a47dc02
plan_head_after: a52e0161422d0c13141fa6498b5468bea1d8a7ba
---

# Phase 44 Plan 02: Tracked record format, renderer and validator Summary

The 44-TRACE.md record shape is now machine-defined: an observation object renders into a fixed 33-key header plus Observations, Controls, Attempts and Limitations, and a hermetic validator recomputes every derived field and refuses forbidden claims, each proven by a one-fault mutation.

## Accomplishments
- Task 1: observation schema `gamebloke.phase44-observation/1`, `render_record`, `render-record` (exclusive create, mode 0644), `synthetic-observation` with 14 kinds (6 executed, 8 blocked). Presentation is always `not-observed`; blocked records hold only `not-run` observation values.
- Task 2: `validate_record` with 14 stable codes (hygiene, claim-overreach, backup-overclaim, malformed, header-value, claim-changed, blocked-inconsistent, controls, swi-mismatch, attempts, backup, observations, cleanup, plus write-failed on the CLI). SWI isa and comment are recomputed from the opcode with the plan 01 decode rule; the Observations table is recomputed from the header.
- Task 3: RenderTests (render, determinism, blocked values, refusals, CLI) and RecordTests (51 mutation cases, every record-* code exercised, hermeticity). 73 tests total.

## Verification
- Task 1 and 2 automated verify scripts: exit 0 (14 synthetic records validate; SWI comment, presentation and blocked-admission mutations refused with their codes).
- Task 3 automated verify: 73 tests OK; `sh scripts/hygiene.sh --tree` ok (979 files).
- `git diff --name-only` for the plan lists only the two files in files_modified; phase43_profile.py, phase41_measure.py and phase35_benchmark.py unedited. No src/, include/, runner/, adapters/, CI workflow, inventory or pinned owner file touched. No owner ROM or private/ path was read or written.

## Task Commits
1. Task 1 (renderer, synthetic observations): 0318ba8
2. Task 2 (validator): 14dda46
3. Task 3 (tests): a52e016

## Deviations from Plan
- [Rule 1 - Bug] `validate-record` first printed "validate-record ok" before validating, so a refused record also printed ok. Fixed in task 3 commit (summary computed first) and covered by a test asserting no ok on refusal.
- Plan wording choices recorded as decisions above (Limitations bullet 2 rephrased to satisfy the banned-phrase rule; backup_scope grammar split between header-value and record-backup so the specified code fires).

## Known Stubs
None.

## Threat Flags
None.

## Self-Check: PASSED
