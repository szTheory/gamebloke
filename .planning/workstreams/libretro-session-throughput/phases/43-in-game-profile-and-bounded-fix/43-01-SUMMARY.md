---
phase: 43-in-game-profile-and-bounded-fix
plan: 01
subsystem: profiling
tags: [sample, macos, libretro-session-throughput, rkanoid, characterization]
requires:
  - phase: 41
    provides: phase41_measure.py helpers and the rkanoid_measure driver
provides:
  - driver epoch cap 255 (additive)
  - tests/gates/phase43_profile.py capture subcommand, report parser, private receipt
affects: [43-02, 43-03, 43-04, 43-05]
tech-stack:
  added: []
  patterns: [import-not-copy of Phase 41 helpers, conserved exclusive-count parser]
key-files:
  created: [tests/gates/phase43_profile.py]
  modified: [tests/witness/rkanoid_measure.c]
key-decisions:
  - "Capture receipt is new (gamebloke.phase43-capture/1) and binds a retained driver copy; the Phase 41 measurement.json binds the pre-edit driver"
  - "Verdict stays out of the exit code; capture exits 0 on success"
patterns-established:
  - "Each Bash seam for plan 02: SAMPLE_TOOL, DWARFDUMP_TOOL, PS_TOOL, run_sampler, process_identity, mach_uuid, spawn_driver"
requirements-completed: [PROF-01]
status: complete
duration: 40min
completed: 2026-12-05
commits: 2
plan_head_before: 365b0d77d8327b657f502c8fa5750c72d7b897f7
plan_head_after: 4ad417652259b356a31c26f06eea107a57bea276
actuals:
  tokens: 9000
  tasks: 2
  commits: 2
---

# Phase 43 Plan 01: Tracer capture under sample(1) Summary

One real path from the Phase 40 schedule through the Release driver and macOS sample(1) to a conserved leaf table and a bound private 0600 receipt, at 53567627 guest cycles (3.19 s total, at least 3.0 s after the bound IN_GAME epoch).

## Tasks

| Task | Commit | Result |
|------|--------|--------|
| 1 tracer: epoch cap 31 -> 255 plus `capture` | 3156867 | cap 255 accepted, 256 refused (`arguments-invalid: --last-epoch`); Phase 41 window unchanged (3006347 cycles, 335358 instructions); 190-epoch capture prints leaf table |
| 2 binding, equality, receipt | 4ad4176 | retained driver copy, sha256 before/after, dwarfdump UUID vs report Binary Images row, pid command and start identity, record digests, guest-work equality, `capture.json` |

## Verification

- Task 1 and Task 2 automated blocks both exit 0 on this host (macOS arm64, Release `-O3 -DNDEBUG`).
- Two captures at last epoch 190: epoch_reached 190, final_cycles 53567627, retired_instructions 5963298, meets_three_seconds true, guest work equal.
- Leaf shares (exclusive, one host, load average about 15-19): `_platform_memmove` 41.0 and 40.6 percent, `__bzero` 33.3 and 33.6 percent, `gbl_machine_time_copy_preview` 8.0 and 8.4 percent of 19159 and 19295 samples; unresolved 62 and 60. These are local capture observations, not the decision record.
- Receipt: mode 0600, no home-directory paths, repository-relative paths only; phase35, phase36 and phase41 files unchanged; no OWNER_FILES entry or CI file touched.

## Deviations from Plan

None - plan executed as written. Implementation notes:
- Build step builds only the `rkanoid_measure` target (not the witness target as Phase 41 does), per the plan.
- sample(1) returns at target exit; the call-graph parser needed no change against real reports (rows such as `<deduplicated_symbol>` are counted as unresolved).

## Notes for plan 02

- Seams to patch: `SAMPLE_TOOL`, `DWARFDUMP_TOOL`, `PS_TOOL`, `run_sampler`, `process_identity`, `mach_uuid`, `spawn_driver`; logic takes `root` explicitly (`long_schedule`, `run_capture`); the lstat helpers use `measure.ROOT`, so tests patch it.
- Public functions: `parse_sample_report`, `leaf_table`, `bind_capture`, `capture_entry`, `build_receipt`, `retain_driver`, `ceiling_object`, `meets_three_seconds`. Receipt keys: schema, created_utc, ceiling, workload, host, driver, guest_work, capture_count, captures, retained_reports (rows driver, fixture, oracle, facts, `sample:capture-NN`, `record:capture-NN`).
- Refusal codes in use: private-evidence-missing, build-not-release, driver-missing, capture-timeout, sampler-failed, sample-report-absent, sample-report-too-large, capture-not-clean, malformed-sample-report, malformed-sample-counts, unresolved-symbols, pid-identity-mismatch, sample-identity-mismatch, uuid-mismatch, guest-output-mismatch, profile-binary-changed.
- Rebuilding the driver makes the old Phase 41 receipt report stale-driver (expected).
- Python 3.8 compatibility: the file uses `typing` generics and one `from __future__ import annotations`; copy the CompatTests class for it.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model (T-43-01 to T-43-04 mitigated as specified).

## Self-Check: PASSED
