---
phase: 42-libretro-session-instrumentation
plan: 03
subsystem: owner-pin-guard
tags: [gate-policy, owner-pin, live-unchecked, mutation-control]
requires: ["42-01"]
provides:
  - "LIVE_UNCHECKED narrowed by exactly one file: adapters/libretro/gamebloke_libretro.c"
  - "Widening guard, adapter drift cases and broken_arm mutation anchor updated in step"
affects: [42-04, 42-05, 42-06]
tech-stack:
  added: []
  patterns: ["narrow by exact file, never glob or directory (38-CONTEXT D-01, 39-01-PLAN precedent)"]
key-files:
  created: []
  modified:
    - tests/gates/phase37_arm.py
    - tests/gates/test_phase37_arm.py
    - tests/gates/python_gate_controls.py
key-decisions:
  - "Owner decision [O] (42-CONTEXT, 2026-12-05): narrow the owner pin for the adapter only; docs/retroarch-first-use.md stays pinned and untouched"
requirements-completed: []
status: complete
commits: 1
plan_head_before: 9a031f8
plan_head_after: e3b5da0
actuals:
  tokens: 6000
  tasks: 1
  commits: 1
---

# Phase 42 Plan 03: Narrow the owner pin for the adapter Summary

This plan narrows an owner-pin guard for one file. `LIVE_UNCHECKED` in `tests/gates/phase37_arm.py` is now `{AGENTS.md, tests/inventory/ci.txt, adapters/libretro/gamebloke_libretro.c}`. Live drift of the adapter is recorded (`matches: false`), not refused. The local fast route (`scripts/verify-phase37-fast.sh`, the project test_command) therefore no longer attests that one file against the Phase 35 supplement. This was the accepted cost of the owner decision.

## Owner decision and precedent

- Decision [O], 42-CONTEXT (2026-12-05, AskUserQuestion): narrow for exactly `adapters/libretro/gamebloke_libretro.c`; `docs/retroarch-first-use.md` stays pinned and this phase does not touch it.
- Precedents for narrowing instead of re-pinning: 38-CONTEXT D-01 (AGENTS.md) and 39-01-PLAN (tests/inventory/ci.txt). Re-pinning the private supplement would break the Phase 35/36 candidate-identity checks.
- Undo: revert commit e3b5da0 (or remove the adapter from `LIVE_UNCHECKED`, the comment block, the three test additions and the extended `ARM_ANCHOR`/replacement in `python_gate_controls.py`), then restore the adapter to the supplement bytes or re-pin deliberately.

## Step 1 read-only proof (all claims held; no stop condition triggered)

Line references are to `tests/gates/phase37_arm.py` before the edit.

- (a) `run_admitted` reconstructs the measured source into `source_root` (candidate-rows checks at lines ~620-631) and only then calls `verify_owner_overlays(root, source_root)` at line 632, which compares live hashes against that reconstruction (def at 1518). Measured bytes come from the supplement, so a live adapter edit cannot change them in preflight, admitted or fast.
- (b) `measure_cost` does not call `verify_owner_overlays`. It copies live `OWNER_FILES` into both clones (lines 1275-1276) and requires the two overlays be equal (1277). `prepare_cost_candidate` (1138) checks only the `src/machine.c` base/candidate rows, the helper row, a before/after changed-set of exactly `src/machine.c`, and `allow_candidate_collection_overlay`, whose expected rows are derived from the same clone (`rows_candidate`); none of these name the adapter or compare it to the supplement. Both clones carry the identical live adapter, so no row-identity check can refuse because of it. AGENTS.md and ci.txt already flow through this same path while live-drifted. Status: measure-cost is expected to accept a live adapter; I did not run it (it is not part of test_command and needs private evidence plus a long build), so the D-02 gap (38-CONTEXT: measure-cost copying live owner files) is not newly engaged by this change, and no scope was expanded to fix it.
- (c) `run_lane` (line 868) never calls `verify_owner_overlays`; the only call sites are lines 632 and 1576 (`owner_preflight`). A hosted clean-checkout CI lane cannot trip on adapter drift.
- (d) Nothing in preflight, admitted or fast builds from the live adapter.

## What was done

- `tests/gates/phase37_arm.py`: `LIVE_UNCHECKED` extended with the adapter plus a rationale comment (reconstruction takes it from the supplement where candidate_rows_sha256 still covers it; local test_command must survive an intentional owner-approved edit; Phase 42 change is a read-only SYSTEM_RAM export outside retro_run). `OWNER_FILES`, `TASK_FILES`, pinned hashes, the supplement and `private/` are untouched.
- `tests/gates/test_phase37_arm.py`: widening guard and identical-tree case expect the three-file set; new cases: adapter drift passes and is recorded (overlay and preflight), `docs/retroarch-first-use.md` drift still refuses (overlay and preflight), combined adapter plus CMakeLists.txt names CMakeLists.txt. Existing CMakeLists.txt cases unchanged.
- `tests/gates/python_gate_controls.py`: `ARM_ANCHOR` and the `broken_arm` replacement updated to the new two-line text (replacement adds `CMakeLists.txt`).

## Verification

- `phase37_arm.py preflight`: ok, 10 owner files, live-unchecked: AGENTS.md, adapter and ci.txt each `live differs`.
- Unit tests `test_phase37_arm test_phase37_compare test_phase37_fresh_clone test_phase37_receipts`: 66 tests OK.
- `python_gate_controls.py --case clean_copy`: ok. `--case broken_arm`: ok, mutation caught by test_widening_guard, test_cmakelists_is_the_build_relevant_negative_control, test_build_file_drift_refuses and others.
- `sh scripts/verify-phase37-fast.sh`: exit 0 in about 220 s; preflight ok with the adapter live-unchecked, admitted route passed (local receipt written under the ignored private/ tree, not tracked).
- Scratch dir `build/gamebloke-pin-controls` removed afterwards.

## Deviations from Plan

None - plan executed as written (the new tests were added in the same commit as the code rather than as a separate red commit).

## Threat flags

None. T-42-07 mitigations held: exact-file narrowing, CMakeLists.txt and docs/retroarch-first-use.md still refuse, set pinned by tests and mutation control, live drift stays visible in the preflight line.

## STATE handling

`state advance-plan` fails with plan_position_unreadable in this workstream, so STATE.md was edited by hand (see commit). SESS-03 is deliberately not marked complete; plans 04 and 05 own it.

## Self-Check: PASSED
