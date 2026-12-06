---
phase: 43-in-game-profile-and-bounded-fix
fixed_at: 2026-12-06T00:00:00Z
review_path: .planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-REVIEW.md
iteration: 1
findings_in_scope: 6
fixed: 6
skipped: 0
status: all_fixed
---

# Phase 43: Code Review Fix Report

**Scope:** Warning findings WR-01..WR-06 (Info skipped).
**Verification environment:** main checkout (`workflow.use_worktrees` is false), so the
numbers are reproducible from the tree.

## Fixed Issues

### WR-01: public prepare contract (fixed: requires human verification)
**Files:** `include/gamebloke/gamebloke.h` | **Commit:** 06938fa
Documented on `gbl_machine_prepare_time` and `gbl_machine_prepare_operations` that
`ppu_row_captures` at or beyond `ppu_row_capture_count` are unspecified and previews are
compared only through the count-bounded rows. No codegen change (comment only).

### WR-02: field-order pins (fixed)
**Files:** `src/machine.c` | **Commit:** 99e7a19
Three `_Static_assert`s (count before array; `ppu_memory_write_count` at or after the array end;
nothing but alignment padding between them) in front of `reset`. Compile-time only, so the
measured behavior of 24870e5 and d633eff is unchanged.

### WR-03: omitted leaf detectable from the record (fixed: requires human verification)
**Files:** `tests/gates/phase43_profile.py`, `docs/verification.md`, tests | **Commit:** cdf632b
Minimum row rule enforced by `validate-decision` (and so `prof03-gate`): in at least one capture
`total - unresolved - listed` must stay below the bar, because a promotable hidden leaf needs at
least the bar in every capture. Refusal code `decision-leaves-incomplete`. `decide` lists leaves
beyond the top eight until the rule holds. The tracked 43-DECISION.md already satisfies the rule
(remainders 1627, 1702, 1700 against bars 3890, 3933, 3983), so it was not regenerated.
Limit: this closes the hidden-promotable-leaf case from the record alone. A record with a very
long flat tail is listed in full by `decide`.

### WR-04: Release and revision binding (fixed: requires human verification)
**Files:** `tests/gates/phase43_profile.py`, tests, docs | **Commit:** c6158bc
`decide` refuses `driver.override` or non-Release receipts (`decision-driver-override`).
`compare` requires each revision to resolve to a commit (`revision-unresolved`), checks a
`variant.json` sidecar written by `build-variant` (revision, driver and witness digests;
`variant-identity-mismatch`, `variant-identity-invalid`), and records
`baseline_rev_binding` and `candidate_rev_binding` (`variant-sidecar` or `unbound`).
Drivers built without `build-variant` remain allowed but are labeled `unbound`.

### WR-05: build-variant cleanup (fixed)
**Files:** `tests/gates/phase43_profile.py`, tests | **Commit:** c6158bc
Failed builds (including a failed `worktree add` and a non-Release cache) remove `out_dir` and
`src_dir` and prune; worktree removal never raises while an error is propagating; a failed
removal after a good build is still reported. Docs state the directory is one-shot.
Note: WR-04 and WR-05 share one commit because both touch the same functions and tests.

### WR-06: decision locator and prose (fixed)
**Files:** `tests/gates/test_phase43_profile.py` | **Commit:** c903c3e
`locate_tracked_decision` uses the phase directory path first, then a single or identical
archived copy, and rejects differing copies. The no-cheap-win prose no longer claims "no code
change was made", and the promote branch rejects "no code change" or "not triggered" text.

## Verification

- `python3 -B -m unittest` in `tests/gates`: `test_phase43_profile`, `test_phase41_measure`
  (295 tests) pass.
- `sh scripts/hygiene.sh --tree`: ok.
- `build/ci`: rebuilt; `ctest -R 'gates[.]phase(37|41|43)'` 6 of 6 pass.
- `build/diagnostics-arm`: rebuilt. `ctest -R 'audio|bus|determinism|rkanoid'` passes except the
  three `homebrew.rkanoid.*` tests, which fail in the pinned-source import
  (`level10.level: raw-read-failed`) before reaching the core. That is an environment or fixture
  fetch issue unrelated to these comment and `_Static_assert` changes.

---

_Fixed: 2026-12-06_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
