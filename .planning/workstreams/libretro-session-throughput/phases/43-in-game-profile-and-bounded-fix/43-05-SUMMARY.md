---
phase: 43-in-game-profile-and-bounded-fix
plan: 05
subsystem: profiling
tags: [in-game-profile, decision-record, sampling, libretro-session-throughput]
requires:
  - phase: 43-04
    provides: decide and validate-decision
provides:
  - 43-DECISION.md with verdict promote
  - TrackedDecisionTests over the real tracked record
affects: [43-06, 43-07, 43-08]
key-files:
  created: [.planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-DECISION.md]
  modified: [tests/gates/test_phase43_profile.py, .planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-04-SUMMARY.md]
key-decisions:
  - "Verdict promote: libsystem _platform_memmove and __bzero each exceed the 20 percent bar in all three captures"
requirements-completed: [PROF-01, PROF-02]
status: complete
commits: 1
plan_head_before: 1dc90c3dd834d15ed44fb4c449e03001fcc0d9e4
plan_head_after: 326d18e
actuals:
  tokens: 9000
  tasks: 2
  commits: 1
---

# Phase 43 Plan 05: Real in-game captures and decision record Summary

Three 190-epoch sampled captures of the unmodified Release driver all show the same picture: two libsystem memory primitives, `_platform_memmove` and `__bzero`, hold about 74 percent of all samples, and the tracked record's verdict is **promote**.

## Host

`uptime` before the captures: load averages 5.26 12.95 16.12. No timeout or refusal occurred; one run, no re-run. Captures were not tuned.

## Captures (receipt `capture.json`, mode 0600, `validate-receipt --require-files` ok)

All three: epoch 190, final_cycles 53567627, retired_instructions 5963298 (equal guest work), meets_three_seconds true. Driver, Mach-O UUID, image and events digests are bound in the receipt and copied into the record.

| capture | total samples | unresolved |
|---|---|---|
| capture-01 | 19450 | 57 |
| capture-02 | 19663 | 63 |
| capture-03 | 19913 | 47 |

## Leaves (percent of total samples, captures 01 / 02 / 03)

| leaf | percent | note |
|---|---|---|
| `_platform_memmove` (libsystem_platform) | 39.8 / 40.1 / 40.6 | PROMOTED; nearest caller `gbl_machine_prepare_operations_audio_internal` (about 82 percent of its samples), then `gbl_cpu_build_time_operations` |
| `__bzero` (libsystem_platform) | 34.1 / 33.7 / 33.2 | PROMOTED; nearest caller `gbl_machine_time_copy_preview` (about 89 percent), then `gbl_cpu_run_audio` |
| `gbl_machine_time_copy_preview` | 8.4 / 8.4 / 8.6 | below bar |
| `gbl_machine_commit_time_checked` | 3.7 / 3.6 / 3.6 | below bar |
| all others | 1.1 to 1.5 | below bar |

The two promoted leaves repeat in every capture with shares stable to under 1.5 percentage points, so the result is repeatable on this host. PROF-03 is triggered: plans 06 to 08 target the callers that drive the memmove and bzero traffic (state copies and zeroing in the time-preview and operations-preparation paths), not the leaves themselves.

## Verdict

promote. Scope: this fixture only (patched fast-boot Arkanoid image), Darwin arm64 host class, Release core profile; the window includes about 3 percent menu epochs and launch. No real-time, frontend, audio, hardware or hosted-runner claim.

## Tasks

| Task | Commit | Result |
|---|---|---|
| 1 captures and receipt | none (evidence in ignored private/) | validate ok |
| 2 decision record and TrackedDecisionTests | 326d18e | 117 module tests OK; CTest gates.phase41/43 100 percent (2 of 2); hygiene ok |

## Deviations from Plan

**1. [Rule 3 - Blocking] Reworded 43-04-SUMMARY.md line 65.** Its prose contained an at-sign joined symbol/image example that the repository email hygiene pattern matched, so `scripts/hygiene.sh --tree` failed. Only prose changed; no harness or validator edit.

**2. Altered-count test chooses a flip row.** The record stores one decimal, so a count change of one only changes the recomputed percent on a row whose rounding flips. The test selects such a row (and fails if none exists) rather than weakening the validator.

## Known Stubs

None.

## Self-Check: PASSED

43-DECISION.md exists; commit 326d18e is on HEAD; record validates; no home path in the record or receipt.
