---
phase: 40-semantic-menu-to-gameplay-witness
plan: 02
subsystem: testing
tags: [witness, rkanoid, oracle, controls, facts, ctest, arm-lane]
requires: [40-01]
provides:
  - facts file binding symbols, addresses and masks to the image digest, enforced by the gate
  - comparator functions (control, replay, binding, same-sampling) in the oracle include
  - homebrew.rkanoid.witness-controls offline controls test (48 cases)
affects: [40-03, 40-04]
tech-stack:
  added: []
  patterns: [self-supervised -P worker with outer cleanup, synthetic-transcript controls]
key-files:
  created:
    - tests/witness/rkanoid-witness-facts.txt
    - tests/gates/rkanoid_witness_controls.cmake
  modified:
    - tests/gates/rkanoid_witness_oracle.cmake
    - tests/gates/rkanoid_witness.cmake
    - tests/diagnostics.cmake
    - tests/inventory/diagnostics-arm.txt
key-decisions:
  - "Epoch-bearing reasons use reason:EPOCH (no space), matching Plan 01; name-bearing reasons use 'reason: NAME' (replay-mismatch, witness-facts-*)"
  - "Controls take driver argument values from the facts file so addresses are stated once"
status: complete
commits: 2
plan_head_before: 9df8f8fcf8675531af09d0a954dc9555d73bc725
plan_head_after: 2176da7dc31f56f80ca5b4f7e5a2c6275bde5d37
actuals:
  tokens: 28000
  tasks: 2
  commits: 2
requirements-completed: [WIT-01]
---

# Phase 40 Plan 02: Facts binding and offline comparator controls Summary

Derived facts are bound to the image digest and enforced in the gate; the comparator is proven by a 48-case offline controls test registered as `homebrew.rkanoid.witness-controls`.

## Task 1: facts (commit 7b0502c)

- `tests/witness/rkanoid-witness-facts.txt`: exactly 18 key=value facts. Values were taken from the gate's derivation output (blocks_address 0x030003a8, blocks_size 6480 decimal, ret_menu 0x0800018c, ret_game 0x080001a8), matching the Plan 01 spike. No frame digest, cycle or run output.
- `witness_check_facts` in the oracle include; the gate calls it after derivation (image, patch, commit, blocks address, decimal blocks size, block size, bonusX offset, both return addresses, stack window, start mask) and prints `rkanoid-witness: facts=bound image_sha256=...`.
- Liveness proved with a one-off script on a scratch copy (one hex digit of blocks_address changed): `FAIL witness-facts-mismatch: blocks_address`; the unmodified file passed. Scratch deleted.

## Task 2: controls (commit 2176da7)

- RED output name: `Unknown CMake command "witness_evaluate_control"` (all Test 1 to 3 transition cases passed first, so the RED is the intended one).
- Added `witness_evaluate_control`, `witness_compare_replay`, `witness_check_binding`, `witness_check_same_sampling` (plus an internal `witness_check_shape`). Same-sampling: deadlines exact, actual cycles within `WITNESS_SAMPLE_CYCLE_TOLERANCE` (64); the case at exactly the tolerance passes, tolerance plus one fails.
- Bound arithmetic proven: transition at epoch 8 passes, epoch 9 fails `first-in-game-after-bound:9` (bound 8) and `in-game-not-stable` (bound 10); bound 5 passes, bound 4 fails.
- 48 cases, `cases=48`. Driver refusals use the real built driver and no image.
- Registered in the arm block (TIMEOUT 60), DISABLED in non-admitted or non-Release arm configs (verified with a Debug configure: both witness tests listed as Disabled, no inventory mismatch). Inventory row follows `homebrew.rkanoid.witness`; `LC_ALL=C sort -c` exits 0.

## Measured cost

- `homebrew.rkanoid.witness`: 4.48 s to 4.73 s (three runs).
- `homebrew.rkanoid.witness-controls`: 0.05 to 0.06 s.

## Guard mutations observed

- Swapped witness and witness-controls rows in a scratch inventory copy: `sort -c` exits 1 (original exits 0).
- Inverted the bound comparison in a scratch oracle copy: controls fail (`transition-nominal FAILED`).
- Widened the same-sampling tolerance in a scratch oracle copy: `sampling-cycle-over-tolerance FAILED`.
- Owner-pinned files unchanged against the merge base (diff exits 0). No stray `rkanoid-witness-controls-*` directories remain.

## Deviations from Plan

1. **[Rule 1 - plan/driver mismatch] Driver refusal strings.** The plan names `arguments-invalid: events` and `arguments-invalid: blocks-address`; the Plan 01 driver prints `arguments-invalid: --events` and, for an out-of-IWRAM blocks address, `arguments-invalid: --blocks-size` (the span check names the size flag). The controls assert the driver's actual stable strings; the driver was not edited (not in this plan's file list).
2. **Reason separator convention.** Epoch-bearing reasons are `reason:EPOCH` (no space), following the Plan 01 transition reasons; the plan text wrote them with a space. Plan 03 should match the stored convention.
3. **Gate status line.** `checks_not_run` in the final line no longer lists `facts` (now run); stage list and `checks_remaining` names unchanged.
4. `witness_evaluate_control` takes an optional third argument (expected block count) like the transition function, so the controls classify IN_GAME with the same total as the gate.
5. The controls use a self-supervising outer/inner `-P` pattern (as the admission controls do) so scratch is removed even when the worker errors, including the RED run.

## Requirements note

`requirements.mark-complete WIT-01 WIT-03` marked WIT-03 complete; that mark was reverted because only the comparator half of WIT-03 exists here (the no-transition control run lands in Plan 03). WIT-01 was already complete from Plan 01 and stays so (this plan adds the digest-bound facts).

## State handler notes

`state.advance-plan` returned `plan_position_unreadable` and `state.update-progress` skipped (known). `GSD_WS` in the environment made the handlers replace the root `.planning/STATE.md` and `REQUIREMENTS.md` symlinks with regular files; this was caught before any commit and restored with `git checkout`. The handlers were re-run with `--ws=arkanoid-gameplay-witness`.

## Authentication gates

None.

## Known Stubs

None.

## Threat Flags

None. No new network endpoint or trust boundary beyond the plan's register (T-40-06, T-40-07 mitigated).

## Self-Check: PASSED

Created files exist (facts file, controls script); commits 7b0502c and 2176da7 are ancestors of HEAD; `sh scripts/hygiene.sh --tree` prints `hygiene: ok (881 files)`.
