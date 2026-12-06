---
phase: 44-golden-sun-stop-attribution
plan: 04
subsystem: testing
tags: [g4-options, stop-attribution, mutation-controls, hermetic]
requires: ["44-02", "44-03"]
provides:
  - "OUTCOME_CLASSES, OPTION_TAXONOMY and outcome_class(header) in tests/gates/phase44_trace.py"
  - "render-options, validate-options and check-no-code-change subcommands with stable options-* codes"
  - "OptionsTests and NoCodeChangeTests; make_temp_repo helper in tests/gates/phase44_testutil.py"
affects: [44-12, 44-13]
tech-stack:
  added: []
  patterns: ["whole-note recomputation from a validated record, as Phase 43 validate_decision"]
key-files:
  created:
    - tests/gates/phase44_testutil.py
  modified:
    - tests/gates/phase44_trace.py
    - tests/gates/test_phase44_trace.py
key-decisions:
  - "A blocked record whose rom_sha256 is not-run renders the digest as omitted and selects the omitted-digest boundary sentence; only a 64-hex digest selects the recorded sentence."
  - "A header missing its decision, status or gate line is refused as options-status, not options-malformed."
requirements-completed: []
duration: 35min
completed: 2026-12-06
status: complete
actuals:
  tokens: 36000
  tasks: 3
  commits: 2
plan_head_before: 9484de76755506fdb9b0347a5c9f2ea7ca8c26af
plan_head_after: dc65671
---

# Phase 44 Plan 04: G4 options note mechanism Summary

The G4 options note is now generated from a validated trace record, keyed by a recomputed outcome class, and checked by a validator that refuses any difference, any decision language and any claim that BIOS, HLE or stub code was implemented; a separate command proves no code paths changed.

## What was built
- `outcome_class` maps a record header to one of seven classes (swi-stop, swi-stop-after-backup, bios-exception-stop, core-stop, no-stop-within-budget, loader-refusal, blocked); open failures are blocked, never loader-refusal.
- `OPTION_TAXONOMY` holds option ids per class from the plan (S1-S4, B1-B3, E1-E4, C1-C2, R1-R3, L1-L2, K1-K3), each with needs, a non-empty does-not-establish limit and a gate; every option needing BIOS support, HLE or stub code carries a G4 owner decision gate.
- `render-options` writes a fixed note (header decision owner-pending, status blocking-human, gate G4; Evidence, Options, Other outcome classes, Boundaries) and refuses to overwrite.
- `validate-options` validates the record, recomputes the class and the whole note, and refuses with options-hygiene, options-decision-language, options-bios-claim, options-malformed, options-status, options-class-mismatch, options-does-not-establish, options-boundaries, options-differs.
- `check-no-code-change --base REV` lists changed paths under src, include, runner and adapters through an argument-list git call (hex-validated base); exit 2 with options-code-changed otherwise.

## Commits
- f327d81: taxonomy, renderer, validator and check-no-code-change (tasks 1 and 2 share one commit because both edit the same module region)
- dc65671: OptionsTests (25-case mutation battery, taxonomy invariants, all seven classes, wrong-class pairing, CLI) and NoCodeChangeTests (temporary repository)

## Verification
- Task 1 and Task 2 verify scripts pass (five synthetic kinds render the right class; mutated decision, status, appended recommendation plus HLE claim, and forged class refused with the specified codes).
- test_phase44_trace: 104 tests OK (plan floor 70); phase41 and phase43 modules still pass (295 OK).
- hygiene --tree ok; `check-no-code-change --base 9484de7` prints ok; changed files are only the three listed in files_modified.

## Deviations from Plan
None of Rules 1-4. Notes: tasks 1 and 2 committed together; test-only extras (`test_every_options_code_is_exercised`, CLI and hygiene tests) added beyond the listed behaviors.

## Not done on purpose
TRACE-03 is not marked complete. This plan builds the mechanism; the real options note for the observed outcome is produced in plan 12.

## Known Stubs
None.

## Self-Check: PASSED
