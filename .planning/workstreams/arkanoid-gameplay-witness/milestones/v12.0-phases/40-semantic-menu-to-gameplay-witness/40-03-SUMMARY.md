---
phase: 40-semantic-menu-to-gameplay-witness
plan: 03
subsystem: testing
tags: [witness, rkanoid, controls, replay, negatives, receipt, ctest, arm-lane]
requires: [40-02]
provides:
  - full witness gate: schedule, no-input and wrong-button controls, jitter, fresh replay, six negative controls, local receipt
  - gate-level toolchain and facts controls in homebrew.rkanoid.witness-controls (54 cases)
affects: [40-04]
tech-stack:
  added: []
  patterns: [one driver process per variant, negative controls as stable-reason checks]
key-files:
  created: []
  modified:
    - tests/gates/rkanoid_witness.cmake
    - tests/gates/rkanoid_witness_controls.cmake
key-decisions:
  - "Replay reuses the schedule label: the label is part of the transcript, so a different label made stdout differ (found on the first run)"
  - "Gate pass and fail lines are now witness_passes=1|0 (the Plan 01 failure line said route_passes=0; nothing greps it)"
status: complete
commits: 2
plan_head_before: 4520957c150af7f6adf8a4dec15c3f518c39dfd5
plan_head_after: 1236d850a750e05d37aece9d25c7792039d46ba0
actuals:
  tokens: 14000
  tasks: 2
  commits: 2
requirements-completed: [WIT-02, WIT-03]
---

# Phase 40 Plan 03: Controls, replay, negatives and toolchain failure paths Summary

The witness gate now shows MENU stays MENU without the right input, replays byte-identically in a fresh process, and fails for the named reason on each of six negative controls; a missing toolchain or tool is a proven visible FAIL.

## Task 1: full gate (commit babf6de)

Run values (local, not committed): first IN_GAME epoch 5, first IN_GAME cycle 1601864, bound epoch 8, bound cycle 2444552 (8*280896+197384), 6 stable samples.

- Controls A (no input) and B (mask 1 held for the same 3 frames) read MENU at all 8 samples from epoch 3; same-sampling checks PASS. Two `scenario=control-(a|b) ... menu_at_every_sample=yes verdict=PASS` lines.
- Jitter variant (press and release shifted 3000 cycles) kept: first IN_GAME epoch 5, PASS.
- Replay: fresh process, stdout byte-identical, `witness_compare_replay` PASS, `replay first_in_game_epoch=5 first_in_game_cycle=1601864 equal_to_first=yes`.
- Six negatives, each failed with its own reason: bound-one-frame-short (`first-in-game-after-bound:5`), short-press and wrong-bit (`no-transition-observed`), corrupted-replay-input (`replay-mismatch: events_sha256`), wrong-state-address (`anomalous-sample:5`), corrupted-image (`image-sha-mismatch`, exit 1, empty stdout).
- Receipt: plain text key=value at `build/diagnostics-arm/witness/rkanoid-witness-receipt.txt` (git-ignored, no home path, host=Darwin/arm64); per-variant events and last-frame digests, `replay=identical`. A deliberate departure from the JSON disposition, as the plan states.
- Final line `witness_passes=1 stage=complete checks_not_run=` (empty).

## Task 2: toolchain and facts controls (commit 1236d85)

Added to the controls test (now `cases=54`, 6 more than before): `toolchain-missing`, `tool-missing-nm`, `tool-missing-objdump` (the real gate run with the real BIN, nonzero exit, stable reason, no later-stage output), `facts-address-mismatch`, `facts-key-missing`, and `gate-cases-no-import-activity`. The facts address mutation replaces the whole value so no address is pinned in the test.

## Measured cost

- `homebrew.rkanoid.witness`: 14.9 s to 16.3 s (was 4.5 to 4.7 s), so about +11 s locally for 8 extra driver runs.
- `homebrew.rkanoid.witness-controls`: 0.26 to 0.27 s (was 0.05 to 0.06 s), about +0.2 s (three gate subprocess runs).

## Guard mutations observed

- Control mutation: START added to control-a events in the gate (scratch edit, restored): gate stopped at `controls: control-a: FAIL control-left-menu:5`. The plan's literal wording (make the oracle MENU check accept IN_GAME) cannot fail the gate, because the controls genuinely read MENU; the input mutation is the meaningful live check, so it was used instead.
- nm presence check removed from the gate (in place, restored): `tool-missing-nm` FAILED.
- Receipt-ignore: empty `witness-receipt.txt` in the repo root made `git ls-files --others --exclude-standard -- '*witness-receipt*'` list it (removed afterwards); the real receipt is ignored (`git check-ignore` exit 0).
- Scratch directory check: a created `rkanoid-witness-controls-x` made the count 1 (removed); normally 0.
- A1 guard: `build/toolchains/arm-none-eabi/bin` does not exist (error), whereas the arm64 linux dir lists 2.
- Owner-pinned files unchanged against the merge base.

## A1 evidence

`arm-none-eabi-nm` and `arm-none-eabi-objdump` are present in the bin directories of both locally installed toolchains (darwin-arm64-15.2.1-1.1 and linux-arm64-15.2.1-1.1). The linux-x64 archive layout is assumed from the same xPack packaging and is verified only by the hosted job; a layout difference fails visibly with `locked-toolchain-tool-missing`.

## Deviations from Plan

1. **[Rule 1] Replay label.** First run failed `replay-stdout-differs` because the replay used label `replay`; the label is in the transcript. It now uses the schedule label.
2. **Guard mutation wording** as above (input mutation instead of oracle acceptance).
3. **Failure status line** renamed `route_passes=0` to `witness_passes=0` in the witness gate only.
4. **Receipt host** uses `cmake_host_system_information(OS_PLATFORM)` because `CMAKE_HOST_SYSTEM_PROCESSOR` is empty in script mode.
5. Debug configure inventory compare was not rerun (no registration changes in this plan; verified in Plan 02).

## Requirements

WIT-02 and WIT-03 marked complete: the no-transition control run, wrong-bit and corrupted-replay negatives and the fresh replay are all in the real gate and pass locally.

## State handler notes

Handlers run with `--ws=arkanoid-gameplay-witness`, no exported GSD_WS; `state.advance-plan` and `state.update-progress` known limitations not hand-edited.

## Known Stubs

None.

## Threat Flags

None. T-40-08 and T-40-09 are mitigated and exercised.

## Self-Check: PASSED

Both modified files exist; commits babf6de and 1236d85 are ancestors of HEAD; `sh scripts/hygiene.sh --tree` prints `hygiene: ok`; STATE.md and REQUIREMENTS.md remain symlinks.
