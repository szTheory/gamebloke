---
phase: 41-in-game-measurement-and-stop-reason-triage
plan: 01
subsystem: testing
tags: [measurement, matched-pair, rkanoid, c-driver, python-gate, characterization]

requires:
  - phase: 40-semantic-menu-to-gameplay-witness
    provides: witness schedule constants, facts file and rkanoid_witness driver
provides:
  - rkanoid_measure headless driver (variants core, core-pcm, core-video-hash) with an in-process monotonic timed window
  - phase41_measure.py measure subcommand (guard, schedule derivation, build, 24-launch ABBA series, equality, statistics, receipt)
  - hermetic unit tests with a stub driver and negative controls
affects: [41-02, 41-03]

actuals:
  tokens: 18200
  tasks: 3
  commits: 3
plan_head_before: 6a2515b4f6ad1852fa1fe1d1b5e1fb94af362a7b
plan_head_after: 2b1896bfad7aef9de77e4b37db44c5dae829998f
commits: 3

tech-stack:
  added: []
  patterns:
    - "schedule derived from the witness oracle and facts files, never copied"
    - "guard first, then build, then series; every launch-level failure is a recorded stop"

key-files:
  created:
    - tests/witness/rkanoid_measure.c
    - tests/gates/phase41_measure.py
    - tests/gates/test_phase41_measure.py
  modified:
    - tests/diagnostics.cmake

key-decisions:
  - "MEAS-01 is not marked complete by this plan: the witness cross-check (Plan 02) and the documented characterization table (Plan 03) are part of delivering it end to end."
  - "The unit-test clock jump is an independent 11 s literal and the 10 s limit is asserted, so raising PAIR_GAP_MAX_NS makes PairTests fail."

patterns-established:
  - "Receipt carries speed_verdict null and no verdict wording; the two capture series are never pooled."

requirements-completed: []

status: complete
---

# Phase 41 Plan 01: In-Game Measurement Driver and Matched-Pair Series Summary

A new headless driver times the exact Phase 40 schedule (fresh state to the epoch-10 deadline) with a monotonic clock, and `phase41_measure.py measure` runs two six-pair ABBA series (24 fresh-process launches) against the retained digest-pinned fixture, refuses unequal guest work, and writes a receipt with spread, paired deltas and capture separation and no speed verdict.

## Tasks

| Task | Name | Commit |
| ---- | ---- | ------ |
| 1 | Tracer: driver, CMake target, measure with one real core launch behind the guard | aa2e2a0 |
| 2 | Full matched-pair series, equality, spread, paired deltas, separation, receipt | e06606c |
| 3 | Hermetic unit tests (24 tests) | 2b1896b |

The tracer gate passed: the one-launch run wrote a receipt in the ignored `build/phase41-scratch` before expansion.

## Cross-run: driver versus witness (Task 1, by hand)

Same fixture and schedule (events `0:0,1100000:8,1942688:0`, epoch 10, deadline 3006344):

| Field | rkanoid_measure (core, core-pcm, core-video-hash) | rkanoid_witness (epoch 10) |
| ----- | ------------------------------------------------ | -------------------------- |
| final_cycles | 3006347 (all three variants) | 3006347 |
| ram_sha256 | 08bea45a2f33a073f8bc572633b71edd90879db144c7dd93c81cc00512513e46 | same |

Cycles and RAM digest agree. The scripted cross-check lands in Plan 02. Retired instructions (335358) are not reported by the witness, so there is no cross-run for that field.

## Dated characterization (2026-12-05, one default 24-launch run, this workload on this host only)

Dated characterization of the patched fast-boot build, Darwin arm64, Release (`-O3 -DNDEBUG`), headless, BIOS-none, ROM-only. Nothing here is pinned, none of it is a speed verdict, and no real-time claim is made. Receipt (ignored): `private/phase41-measurement/evidence/run-20261205T211114Z-19e1ec4f/measurement.json`; total 39.0 s; unique guest work 1 (cycles 3006347, retired instructions 335358, equal across all 24 samples; pcm 23484 bytes equal across core-pcm samples; 11 video hashes per core-video-hash sample).

| Series / variant | median elapsed | spread (max-min) | median guest FPS |
| ---------------- | -------------- | ---------------- | ---------------- |
| core-pcm / core | 1442.0 ms | 34.8 ms | 7.42 |
| core-pcm / core-pcm | 1743.3 ms | 50.3 ms | 6.14 |
| core-video-hash / core | 1548.8 ms | 472.9 ms | 6.93 |
| core-video-hash / core-video-hash | 1479.7 ms | 182.1 ms | 7.23 |

Paired B-minus-A elapsed deltas (six pairs each):

- core-pcm: signs `+ + + + + +`, median +294.6 ms (all pairs same sign).
- core-video-hash: signs `- - - - - -`, median -63.9 ms (all pairs same sign).

Reading these honestly: the core-video-hash series shows the hash variant faster than its paired core, which cannot be a real cost reduction. Its core arm had a 473 ms spread, so host noise (cause not investigated) most likely dominates that series and the sign list there is not evidence of anything. The core-pcm series is tighter (spread 35 to 50 ms) and shows the capture arm consistently slower. The two series are never pooled.

## Guard mutations observed (scratch copies only)

- Guard: removed `require_private_evidence` from `measure`; `FreshCloneTests` failed (1 failure of 4).
- Equality: compared only `frame_sha256`; `EqualityTests` failed (2 failures of 3).
- Pair gap: raised `PAIR_GAP_MAX_NS` to a huge value; the first attempt did NOT fail `PairTests` because the fake clock jump was derived from the same constant. Fixed in the test (independent 11 s literal plus a 10 s constant assertion); the rerun then failed `PairTests` (2 failures of 4).
- Python 3.8 guard grep over both new files: count 0 (unchanged).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Pair-gap mutation was not detected**
- **Found during:** Task 3 guard mutation run
- **Issue:** the test's fake clock jump was `PAIR_GAP_MAX_NS + 1`, so a mutated constant moved the jump with it.
- **Fix:** jump is now the literal 11 s and a test asserts the constant equals 10 s.
- **Files modified:** tests/gates/test_phase41_measure.py
- **Commit:** 2b1896b

**2. [Rule 3 - Blocking] Python 3.8 guard grep would match the test file's own pattern**
- **Found during:** Task 3 design
- **Issue:** the compat test needs the forbidden-API pattern, which the plan's grep would then flag in the test file.
- **Fix:** the pattern is built from string fragments at runtime so neither file contains a forbidden token.
- **Commit:** 2b1896b

### Notes

- `validate` and `control-stop` exist as parser entries only and exit 2 `arguments-invalid`, as the plan specifies.
- The driver reports `deadline_cycle` as the last-epoch deadline even on a guest stop so the script's binding check stays uniform.
- MEAS-01 left unchecked in REQUIREMENTS.md (see key-decisions).

## Skipped or unavailable checks

- `python3.8` is not installed on this host: only `ast` parsing with `feature_version=(3, 8)` and the guard grep were possible for both new Python files. The unit tests ran under Python 3.15.2.
- No guard-mutation for `planted-home-path-in-scratch-file` was executed; `sh scripts/hygiene.sh --tree` reports `hygiene: ok (896 files)`.
- Windows ledger (`.planning/WINDOWS.md`) not appended: no stubs, skipped tests or unrun verifies other than the python3.8 note above.

## Known Stubs

None.

## Threat Flags

None. The new surface (driver argv parsing, local-only evidence directories) is covered by T-41-01 to T-41-03 in the plan.

## Verification at close

- `cd tests/gates && python3 -B -m unittest test_phase41_measure`: 24 tests OK.
- `cmake --build build/diagnostics-arm --target rkanoid_measure` after `touch`: clean under warnings-as-errors; no inventory file changed.
- Owner-pinned files and Phase 35, 36, 37 scripts unchanged versus the merge base.
- Real driver one-pair and two-pair runs pass (`samples=4`, `samples=8`, `unique_guest_work=1`); `--pairs 13` is refused with `arguments-invalid`.

## Self-Check: PASSED
