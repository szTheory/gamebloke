---
phase: 41-in-game-measurement-and-stop-reason-triage
plan: 02
subsystem: testing
tags: [measurement, stop-reason, owner-decision, witness-crosscheck, python-gate]

requires:
  - phase: 41-in-game-measurement-and-stop-reason-triage
    provides: rkanoid_measure driver and the phase41_measure.py measure series (plan 01)
  - phase: 40-semantic-menu-to-gameplay-witness
    provides: rkanoid_witness driver, oracle constants and facts file
provides:
  - classify_sample stop recorder with name tables pinned to include/gamebloke/gamebloke.h
  - exit 4 (stopped) and exit 3 (owner-decision) receipts plus OWNER-DECISION.md writer
  - witness_crosscheck bound into measure (final cycles, frame digest, RAM digest)
  - control-stop subcommand proven live against the generated SWI diagnostic
affects: [41-03]

actuals:
  tokens: 14000
  tasks: 3
  commits: 3
plan_head_before: a7a67e5f144730fe39c6a86f0b81fa26dec6c0fa
plan_head_after: 8b1f461e4adf9428cce1145b67745a2454ba2eb1
commits: 3

tech-stack:
  added: []
  patterns:
    - "every non-clean sample is classified into a stops entry; a record is returned only for the clean pair"
    - "enum name tables are compared against a regex parse of the C header as an independent oracle"

key-files:
  created: []
  modified:
    - tests/gates/phase41_measure.py
    - tests/gates/test_phase41_measure.py

key-decisions:
  - "WIT-04 is marked complete: recording (exit 4, stops table) and owner-decision (exit 3, OWNER-DECISION.md) paths exist with tests, and the recorder was seen live against a real SWI stop. The validate side lands in plan 03."
  - "MEAS-01 is not marked complete here: the documented characterization lands in plan 03."
  - "finish_run was split out of measure_command so the exit-code and receipt paths are testable against stub drivers without a build."

patterns-established:
  - "Not-measured receipts (stopped, owner-decision) carry stops, the recorded statement, guest_work null and empty variants, paired_deltas and separation; series lists only the samples collected."

requirements-completed: [WIT-04]

status: complete
---

# Phase 41 Plan 02: Stop Recorder, Owner Decision and Witness Cross-Check Summary

Every stop, refusal or unsupported-behavior event met by a launch is now recorded with its cause, a BIOS-none stop (cpu stop reasons 4 to 11) ends the series with exit 3 and a self-contained OWNER-DECISION.md, and `measure` refuses unless a Phase 40 witness run on the same derived schedule reports the same final cycles, frame digest and RAM digest.

## Tasks

| Task | Name | Commit |
| ---- | ---- | ------ |
| 1 | Stop recorder: header-pinned tables, classify_sample, stops table, exit 4 | 1389b8d |
| 2 | Owner decision: exit 3, OWNER-DECISION.md, no workaround | 453d9bc |
| 3 | Witness cross-check inside measure and control-stop against the real SWI diagnostic | 8b1f461 |

## Live evidence (2026-12-05, this host)

Real control-stop on the generated SWI diagnostic:

```
phase41-measure: control-stop ok cpu_stop=GBL_CPU_STOP_SWI_NO_BIOS class=bios-none owner_decision_written=yes
```

The raw record (build/phase41-control/records/control-stop.json, ignored) shows cpu_stopped 1, cpu_stop_reason 6, last_termination 2 (GBL_RUN_STOPPED), last_reason 8 (GBL_RUN_REASON_GUEST_STOP), 29 cycles, 2 retired instructions, epoch 0. The generated build/phase41-control/OWNER-DECISION.md names GBL_CPU_STOP_SWI_NO_BIOS and carries a note that it is a recorder control, not an open owner decision.

The same subcommand on the non-stopping owned-arm-loop.gba refused: `control-stop-not-observed: no stop observed (cpu_stop_reason 0, termination 1, reason 2)`, exit 2.

Real one-pair measure (after deleting build/diagnostics-arm/rkanoid_witness, which the script's own two-target build regenerated):

```
phase41-measure: measured receipt=build/phase41-scratch/run-<id>/measurement.json samples=4 unique_guest_work=1 witness_crosscheck=equal
```

The receipt's workload.witness_crosscheck records performed true, equal true, final_cycles 3006347 and the frame and RAM digests; stops is empty with the statement `no stop met; ended at cycle budget`. The RAM digest equals the plan 01 cross-run value (08bea45a...3e46). Witness agreement is on the three guest fields only; retired instructions are not reported by the witness.

No stop was met on the real measured path, so no real OWNER-DECISION.md exists under private/phase41-measurement (count 0).

## Guard mutations observed (scratch copies only)

- Header oracle: swapped CPU_STOP values 5 and 6; HeaderTableTests failed (1 failure).
- No silent skip: classify_sample forced to return the record for a stopped sample; UnexpectedStopTests failed (11 subtest failures across 7 tests).
- Escalation: removed 6 from BIOS_NONE; OwnerDecisionTests failed on the SWI value (3 failures) and HeaderTableTests failed on the table.
- Cross-check: compared only final_cycles and frame_sha256; two WitnessCrosscheckTests failed (the ram_sha256 subcase and the three-field unit test).
- Owner-pinned files: `git diff` against the merge base over the owner-pinned list exits 0.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] Control OWNER-DECISION.md could be mistaken for a real decision**
- **Found during:** Task 3 live control-stop
- **Issue:** the file written by control-stop used the production template, naming the diagnostic's digest as the rkanoid-fast-smoke image and showing the Status OPEN line with no marker that it is a control.
- **Fix:** write_owner_decision takes workload["control"]; a control file adds a Note line, names the image as a generated diagnostic and uses variant core. The production file is unchanged. Status line and headings are the same.
- **Files modified:** tests/gates/phase41_measure.py
- **Commit:** 8b1f461

**2. [Rule 3 - Blocking] write_owner_decision and finish_run needed a root for repository-relative paths**
- **Issue:** the interface fixed three positional arguments for write_owner_decision, but tests run in temporary roots outside the repository.
- **Fix:** added an optional keyword root (default repository root, with a safe fallback that never prints an absolute path). The three-argument call still works.

### Notes

- STOPS_NONE of plan 01 was renamed to STOPS_EMPTY_STATEMENT (same text) to match the plan 02 vocabulary; no other module used the old name.
- `measure` also refuses early with witness-driver-missing when a witness binary path is known and absent, in addition to the check inside witness_crosscheck, so a 40 s series is not spent before an obvious refusal.
- The witness raw line is retained as records/witness-crosscheck.json; retained_reports gains witness_driver and witness_crosscheck entries.
- No HLE, BIOS bytes, retry, schedule widening or profile change was added anywhere. On a bios-none stop the code writes the decision file, prints the exit 3 line and returns 3; a test also asserts the script text names no workaround.

## Skipped or unavailable checks

- `python3.8` is not installed on this host; only `ast` parsing with `feature_version=(3, 8)` and the CompatTests pattern scan were possible. The unit tests ran under Python 3.15.2.
- The `planted-home-path-in-scratch-file` and `owner-pinned-edit` hygiene guard mutations were not executed. `sh scripts/hygiene.sh --tree` reports `hygiene: ok (897 files)`.
- The real measure runs for this plan used one pair (`--pairs 1`, 4 launches); no full 24-launch run was needed and none is claimed here.

## Known Stubs

None.

## Threat Flags

None. T-41-05 (workaround bypass), T-41-06 (silent stop drop) and T-41-07 (name drift) are covered by OwnerDecisionTests, UnexpectedStopTests/StopTableTests and HeaderTableTests.

## Verification at close

- `cd tests/gates && python3 -B -m unittest test_phase41_measure`: 53 tests OK.
- Owner-pinned files unchanged versus the merge base; only the two plan files changed.
- Workstream .planning/STATE.md, ROADMAP.md and REQUIREMENTS.md remain symlinks.

## Self-Check: PASSED
