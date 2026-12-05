---
phase: 40-semantic-menu-to-gameplay-witness
plan: 01
subsystem: testing
tags: [witness, rkanoid, oracle, iwram, ctest, arm-lane]
requires: []
provides:
  - headless witness driver reporting raw IWRAM and frame facts per frame-completion sample
  - include-only oracle (constants, sample classifier, transition verdict)
  - homebrew.rkanoid.witness gate registered in the arm group
affects: [40-02, 40-03, 40-04]
tech-stack:
  added: []
  patterns: [derive oracle addresses from the sha-checked ELF, two independent IWRAM witnesses]
key-files:
  created:
    - tests/witness/rkanoid_witness.c
    - tests/gates/rkanoid_witness_oracle.cmake
    - tests/gates/rkanoid_witness.cmake
  modified:
    - tests/diagnostics.cmake
    - tests/inventory/diagnostics-arm.txt
key-decisions:
  - "Direct state oracle from gBlocks bonusX words plus the C_Entry return-address word; no inspection API added"
  - "WITNESS_SAMPLE_CYCLE_TOLERANCE 64 (recorded maximum cross-run difference 3)"
status: complete
commits: 2
plan_head_before: 57cdc180a4e9e6f70030115422fbcb0d85d03e9c
plan_head_after: 0e0f2cce44e38a814fc8fba8e920af9a1fffac10
actuals:
  tokens: 30000
  tasks: 2
  commits: 2
requirements-completed: [WIT-01, WIT-02]
---

# Phase 40 Plan 01: Menu-to-game witness tracer Summary

Source-grounded direct state oracle: the timed START schedule moves the pinned, patched Arkanoid image from MENU to IN_GAME, judged from two IWRAM witnesses whose addresses are derived from the built ELF, registered as `homebrew.rkanoid.witness`.

## Spike numbers (Task 1)

The pinned image rebuilt in `build/diagnostics-arm/witness-spike` with sha256 `b04e9232...97b48` (equal to the pin). Every number matched the research; none differed.

- `gBlocks`: address 0x030003a8, size 0x1950 (162 blocks of 40 bytes), `bonusX` is the u16 at offset 34. `gActiveTileMap` 0x03000260, size 0x144 (not used).
- C_Entry return addresses: 0x0800018c after `bl RunMainMenu` (call at 0x08000188), 0x080001a8 after `bl RunGame` (call at 0x080001a4).
- User stack top 0x03007F00 (`Cpu_Stack_USR` in `start_gnu.s`); window 0x03007E00, 256 bytes.
- Menu START: edge (new-press) test on mask 8 (`hit & J_START`), `optionIndex` starts at 1, polled once per frame.

## Sample-cycle evidence (first epoch 3, 8 samples)

Cycle minus deadline per epoch 3 to 10:

| Run | Epoch 3..10 |
|---|---|
| schedule | 6, 0, 0, 0, 0, 0, 3, 3 |
| control A (no input) | 6, 0, 0, 0, 3, 3, 0, 3 |
| control B (mask 1 at 1100000) | 6, 0, 0, 0, 3, 3, 0, 3 |

Maximum absolute cycle difference between any two of the three runs at the same epoch: 3. Tolerance chosen: `WITNESS_SAMPLE_CYCLE_TOLERANCE` 64 (smallest of 64, 128, 256 with a factor-two margin).

Other observations:
- Run from epoch 0 (11 samples): epochs 0 to 2 read BOOT (no return address, blocks zero), epoch 3 is the first MENU, epoch 4 MENU, epoch 5 first IN_GAME. Both controls read MENU at all 8 samples.
- First IN_GAME epoch in the schedule: 5 (cycle 1601864). Stable IN_GAME samples counted from epoch 5: 6.
- Two schedule runs with identical arguments printed byte-identical stdout.
- Every sample frame was VALID (capture_state 2).

## Arm-test listing audit (Task 1)

`git grep` outside `.planning` and `docs` names `homebrew.rkanoid.gameplay` in `CMakeLists.txt` (registration), `tests/diagnostics.cmake`, `tests/gates/phase35_benchmark.py` (JUnit single-testcase check), `phase36_profile.py`, `phase37_arm.py` and `phase37_compare.py` (exact-name, anchored selections). None counts arm tests or needs a matching edit for the new row; no owner-pinned edit is required.

## What was built

- `tests/witness/rkanoid_witness.c`: validated long-option driver (links `gamebloke_core` and `runner/sha256.c`); reports raw facts only (epoch, deadline, actual cycle, capture state, return-address counts, block counts, RAM and frame digests); never classifies.
- `tests/gates/rkanoid_witness_oracle.cmake`: constants with rationale, `witness_classify_sample`, `witness_evaluate_transition` (ordered reasons, `<out>_FIRST_EPOCH/_FIRST_CYCLE/_STABLE` on PASS). The stability sentence is stated once there.
- `tests/gates/rkanoid_witness.cmake`: admission, supervised scratch (worker timeout 100), toolchain check including an nm/objdump presence guard, import, patch, build, digest check, symbol derivation, schedule run, verdict. Prints `label=direct state oracle`, `first_in_game_epoch=5 first_in_game_cycle=1601864` and the ceiling text.
- Registration in `tests/diagnostics.cmake` (arm block; executable only in admitted Release; test DISABLED otherwise), one inventory row. A Debug arm configure passes the inventory compare.

## Measured cost

`ctest -R '^homebrew\.rkanoid\.witness$'`: 4.39 s (second run 4.4 s total). Well under the 30 s guard.

## Deviations from Plan

1. **[Rule 1 - Bug] Optional expected-block argument index.** The oracle function has six named parameters, so the optional block-count argument is the seventh (ARGV6), not the sixth. The first gate run reported `anomalous-sample:5` for this reason; fixed before the Task 2 commit. The comment says "seventh".
2. **Driver zero-cycle handling.** The plan says to break out when a `gbl_cpu_run` call consumes zero cycles. The driver instead widens the budget by one cycle at a time (up to 512, as the phase 35 driver does) so the sample cycle is never below the requested deadline; the verify command requires `cycle >= deadline`. Exhausting the slack refuses with `run-failed`.
3. The acceptance check "leave-scratch-dir" counts `homebrew-rkanoid-*` scratch directories; zsh printed "no matches" (none exist) and the count is 0.

## Authentication gates

None.

## A1 note

`nm` and `objdump` were verified only on darwin-arm64. The gate now fails with `locked-toolchain-tool-missing: nm` (or objdump) if the linux-x64 layout lacks them; the layout remains assumed.

## Guard mutations

- Swapping two adjacent rows in a scratch copy of the inventory makes `LC_ALL=C sort -c` exit 1 (original exits 0).
- Appending a `WILL_FAIL` line to a copy of `tests/diagnostics.cmake` makes the masking grep print 1 (original prints 0).
- Owner-pinned files (CMakeLists.txt, contract_case.cmake, phase35_benchmark.py, phase36_profile.py, homebrew_rkanoid.cmake) are unchanged against the merge base.

## Known Stubs

None.

## Threat Flags

None. No new network endpoint; the gate fetches only through the existing pinned importer.

## Self-Check: PASSED

All created files exist; commits cc09619 and 0e0f2cc are ancestors of HEAD; the spike scratch is removed.
