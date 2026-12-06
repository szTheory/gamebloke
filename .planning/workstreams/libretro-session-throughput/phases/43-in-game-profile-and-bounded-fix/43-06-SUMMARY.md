---
phase: 43-in-game-profile-and-bounded-fix
plan: 06
subsystem: profiling
tags: [prof03-gate, compare, build-variant, abba, libretro-session-throughput]
requires:
  - phase: 43-05
    provides: 43-DECISION.md with verdict promote
provides:
  - prof03-gate subcommand reading the validated decision record
  - compare subcommand (equality stage, matched ABBA series, spread)
  - build-variant subcommand (one committed revision per build directory)
affects: [43-07, 43-08]
key-files:
  created: []
  modified: [tests/gates/phase43_profile.py, tests/gates/test_phase43_profile.py]
key-decisions:
  - "PROF-03 triggered with only the two planned leaves (_platform_memmove, __bzero); unexpected-leaves: none"
  - "compare result is data (exit 0) under a local rule: median paired gain positive and above the baseline spread, else pending or regression; no CI constant"
  - "build-variant accepts only 7 to 40 lowercase hex revisions and resolves them with git rev-parse --verify before creating a worktree"
requirements-completed: []
status: complete
commits: 3
plan_head_before: c679f54550d1ea4703342653d6d1ac01cdfb9515
plan_head_after: c6c6e2ccc7fc9c0b27004cdfeb7d880c4250d2a5
actuals:
  tokens: 30000
  tasks: 3
  commits: 3
---

# Phase 43 Plan 06: PROF-03 gate, compare and build-variant Summary

The tracked decision record gates PROF-03 as **triggered**, and the two instruments the bounded fixes need (`compare`, `build-variant`) are in `tests/gates/phase43_profile.py` with hermetic tests. No file under `src/` or `include/` changed.

## Task 1: prof03-gate (commit 327e577)

`prof03-gate --decision PATH [--leaf SYMBOL]` validates the record exactly as `validate-decision` does, then prints the status. On the tracked 43-DECISION.md:

```
phase43-profile: prof03: triggered
phase43-profile: promoted: __bzero,_platform_memmove
phase43-profile: unexpected-leaves: none
```

Per-capture shares of the promoted leaves (percent of sampled time, captures 01 / 02 / 03): `_platform_memmove` 39.8 / 40.1 / 40.6; `__bzero` 34.1 / 33.7 / 33.2. Both are in the expected set, so Tasks 2 and 3 ran. Seven GateTests cover both leaves, one leaf, no-cheap-win, an unknown promoted leaf, an invalid record (exit 2), a missing record and the classification (private-free).

## Task 2: compare (commit 141068d)

`compare` is private-dependent. It takes both drivers and witnesses, the plan 05 receipt as reference, both full 40-hex revisions, `--pairs` 6 to 12 (default 6), `--last-epoch`, `--timeout` and `--evidence-root`.

- Preflight: shared directory, identical digest, non-regular or symlink file, missing fixture.
- Equality stage (unsampled, fresh processes) on the Phase 41 window, the long window `core` and the long window `core-pcm`: image, events, epoch, cycles, retired instructions, frame, RAM and, for pcm, `pcm_bytes` and `pcm_sha256` must agree (`guest-output-mismatch` names the field). The long-window values must equal the reference receipt `guest_work`. Each side's epoch-10 record must equal its own witness cross-check.
- Series: matched ABBA pairs of plain `core`, each launch clean and guest-work equal, `pair-gap-invalid` over the Phase 41 gap limit, no retry.
- Reported: every paired gain with sign, median, min, max, baseline elapsed min/median/max/spread, candidate spread, relative median gain, load average before and after, and the result string. Exit 0 in every result.
- Receipt `compare.json` (0600, once, in the run directory): required top-level keys plus flat `baseline_rev`, `baseline_driver_sha256`, `baseline_macho_uuid` and the candidate equivalents; repository-relative paths only. Each side runs from retained copies in its own subdirectory.

No option, constant or message contains the words threshold or speedup; no CTest was registered and no CI file changed.

## Task 3: build-variant (commit c6c6e2c)

`build-variant --rev REV --name NAME` (private-free): NAME must match `^[a-z0-9-]{1,40}$`; REV must be 7 to 40 lowercase hex digits and is resolved to a full commit by `git rev-parse --verify REV^{commit}`. It refuses `variant-exists` when `build/phase43-NAME` or `build/phase43-NAME-src` exists, adds a detached worktree, configures with the `diagnostics-arm` preset (`-B build/phase43-NAME`, `-DGBL_TOOLCHAIN_ROOT` pointing at the main tree's `build/toolchains`), requires a Release cache, builds only `rkanoid_measure` and `rkanoid_witness`, removes the worktree in a `finally` path, and prints `phase43-profile: build-variant ok name=N rev=R driver=REL sha256=H witness=REL sha256=H`. Argv lists only, run through `run_bounded`. Ten hermetic tests assert the exact command sequence, removal after a configure or build failure, no removal after a failed add, bad names and revisions, existing directories and a Debug cache.

## Verification

- `python3 -B -m unittest -v test_phase43_profile`: 163 tests, OK (124 at the start of this plan).
- `scripts/hygiene.sh --tree`: ok (953 files). `git worktree list` shows no phase43 worktree.
- `git diff --name-only $(git merge-base HEAD main) -- src include`: empty.
- `verify-phase37-fast.sh` was not run in this plan; no tracked file was edited while a verify ran.

## Deviations from Plan

### Auto-fixed Issues

None required. Judgement calls, not deviations:

- Task 2 and Task 3 share one file pair, so each commit was staged from a scripted intermediate (Task 3 pieces withheld, intermediate tested at 153 tests, then restored). Both commits pass the module on their own.
- `build-variant` runs `git rev-parse --verify` as an extra first command, so a valid call issues five commands, not four. The test asserts the full list.
- `--rev` is limited to hex commit ids (not branch names) to keep the revision from reaching git as an option or a ref expression.
- PROF-03 is not marked complete in REQUIREMENTS.md: this plan only gates it and builds the instruments; the bounded fixes land in plans 07 and 08.

## Known Stubs

None.

## Threat Flags

None. `compare` and `build-variant` launch only repository-local binaries and fixed git or cmake argv lists (T-43-11, T-43-12 mitigations in place and tested).

## Self-Check: PASSED

- tests/gates/phase43_profile.py, tests/gates/test_phase43_profile.py: FOUND
- commits 327e577, 141068d, c6c6e2c: FOUND on HEAD
