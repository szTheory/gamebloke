---
phase: 54-visible-retroarch-session-and-golden-sun-replay
plan: 05
subsystem: evidence-records
tags: [golden-sun, replay, hle, hermetic-gate, python, sanitized-record]

# Dependency graph
requires:
  - phase: 54-01
    provides: capture_epoch and the phase 54 machine observations
provides:
  - "gamebloke.phase54-replay/1 sanitized tracked record"
  - "tests/gates/phase54_replay.py hermetic ordered-frontmatter gate"
  - "gates.phase54.replay.unit registered in ci+hygiene and both inventories"
affects: [54-06, verify-work, phase-54-audit]

actuals:
  tokens: 31127
  tasks: 2
  commits: 2
  plan_head_before: 47079c7b60b469d770d7343a9d06fdba565e5336
  plan_head_after: 1bb0d927982bb3554fcbabb87fabb37a493b8fb7

tech-stack:
  added: []
  patterns:
    - "Ordered-frontmatter hermetic record gate with redacted findings"
    - "Table-driven mutation coverage proving every gate rule can fail"
    - "Observed values pinned only after a measured local replay"

key-files:
  created:
    - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-REPLAY.md
    - tests/gates/phase54_replay.py
    - tests/gates/test_phase54_replay.py
  modified:
    - tests/ci_gates.cmake
    - tests/inventory/ci.txt
    - tests/inventory/hygiene.txt

key-decisions:
  - "Record the measured HARNESS_FAIL / cpu-time-refused outcome verbatim; do not infer a guest next stop that was not observed"
  - "Pin all fixed and observed values from the run; never relax a check to match an observation"
  - "Keep raw result JSON and trace in ignored local evidence; the tracked record omits the ROM and input digests"

patterns-established:
  - "Replay records pin observed terminal outcomes after measurement, not predicted stops"
  - "Mutation tests name the field each case must fail for, so an unrelated rule cannot mask a regression"

requirements-completed: [HLE-26]

coverage:
  - id: D1
    description: "Sanitized gamebloke.phase54-replay/1 record with ordered keys, fixed values, observed termination, and no private content"
    requirement: HLE-26
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^gates.phase54.replay.unit$'"
        status: pass
    human_judgment: false
  - id: D2
    description: "Hermetic gate requiring ordered keys, fixed values, pinned observed values, required phrases, and forbidden-pattern rejection"
    requirement: HLE-26
    verification:
      - kind: unit
        ref: "tests/gates/test_phase54_replay.py"
        status: pass
    human_judgment: false
  - id: D3
    description: "Mutation coverage proving every fixed and observed field can fail for its own reason, with stable ordering and redaction"
    requirement: HLE-26
    verification:
      - kind: unit
        ref: "tests/gates/test_phase54_replay.py"
        status: pass
    human_judgment: false

duration: 9min
completed: 2026-12-10
status: complete
---

# Phase 54 Plan 05: Golden Sun v2 Replay Record Summary

**Sanitized Golden Sun `agb-hle` v2 replay record (harness-terminated at 759,909 cycles) with a hermetic 25-key gate and full mutation coverage**

## Performance

- **Duration:** 9 min
- **Started:** 2026-12-10T17:22:58Z
- **Completed:** 2026-12-10
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments

- Ran the local/private Golden Sun replay under the full `agb-hle` v2 provider list; raw `result.json` and `trace.jsonl` stay in ignored local evidence.
- Wrote the tracked `54-REPLAY.md` with the ordered `gamebloke.phase54-replay/1` frontmatter, fixed values, and the measured observed values.
- Added the hermetic `phase54_replay.py` gate and 36 unit tests covering every fixed/observed field, digest evasion, private/home paths, key order, trailing newline, and redaction.
- Registered `gates.phase54.replay.unit` in the ci+hygiene block and both inventories; it passes in both lanes.

## Task Commits

1. **Task 1: Run the local replay and land the sanitized record with its hermetic gate** - `a8aba0f9` (feat)
2. **Task 2: Harden the replay gate with complete mutation coverage** - `1bb0d927` (test)

## Files Created/Modified

- `.planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-REPLAY.md` - Sanitized replay record.
- `tests/gates/phase54_replay.py` - Hermetic ordered-frontmatter record gate.
- `tests/gates/test_phase54_replay.py` - Gate unit tests and per-field mutations.
- `tests/ci_gates.cmake` - Registers `gates.phase54.replay.unit` in the ci+hygiene block.
- `tests/inventory/ci.txt` - Sorted gate row.
- `tests/inventory/hygiene.txt` - Sorted gate row.

## Decisions Made

- Recorded the measured outcome verbatim: `status: HARNESS_FAIL`, `stop_reason: cpu-time-refused`, `termination: harness-failure`, `next_stop_cycles: 759909`, frame `valid`/`none`/epoch `2`, `next_stop_pc: not-recorded` (the trace emitted no exception record).
- Pinned every fixed and observed value in the gate after observation, as the plan requires; no value was guessed and no check was relaxed.
- Kept the raw result JSON and trace in the ignored `private/phase54-golden-sun/` directory; the tracked record omits the ROM SHA-256 and input digest.

## Deviations from Plan

None auto-fixed. The plan anticipated a possible named guest stop under the full provider list; the measured run instead terminated with a harness-level `cpu-time-refused` (see Issues Encountered). This was recorded as the observed value per the plan's instruction to transcribe the measured outcome and not infer one. The gate pins the measured values; it was not weakened.

## Issues Encountered

- **Harness termination instead of a guest stop.** The replay terminated at 759,909 cycles with `HARNESS_FAIL` / `cpu-time-refused` / `harness-failure`. Temporary local instrumentation (reverted, no tracked change) traced the refusal to `GBL_DMA_STATUS_UNIT_REFUSAL` at the DMA transfer guard: the guest requested a DMA from IWRAM `0x03001ad0` to I/O destination `0x04000010`, which is outside the modeled DMA destination set (EWRAM/IWRAM/PRAM/VRAM/OAM). This is a pre-existing modeled limitation, not caused by this plan's changes. A second fresh-state replay from the same build/host reproduced the identical termination and cycle count. The record states this honestly and makes no compatibility, accuracy, playability, or presentation claim.
- **Trace file reuse.** A second run into an existing evidence directory failed with `trace-write-failed`; recreating the directory per the plan's command produced the reproducible result. No tracked file was affected.

## Known Stubs

None.

## Threat Flags

None. The record gate adds no network, auth, file-access, or trust-boundary surface beyond reading one tracked Markdown file.

## Next Phase Readiness

- HLE-26 has a sanitized tracked record and a gate that can fail for every rule it enforces.
- The phase's evidence ceiling is explicit: the v2 replay reached loader admission and a valid frame but terminated in the harness at an unmodeled DMA destination; it does not establish a guest next stop, compatibility, or playability.
- No rights-bearing content or private evidence entered the repository.

---
*Phase: 54-visible-retroarch-session-and-golden-sun-replay*
*Completed: 2026-12-10*

## Self-Check: PASSED

- Files exist: `54-REPLAY.md`, `54-05-SUMMARY.md`, `tests/gates/phase54_replay.py`, `tests/gates/test_phase54_replay.py`.
- Commits exist: `a8aba0f9`, `1bb0d927`.
