---
phase: 43-in-game-profile-and-bounded-fix
plan: 08
subsystem: core-performance
tags: [prof-03, bzero, time-preview, abba, libretro-session-throughput]
requires:
  - phase: 43-07
    provides: memmove leaf fix kept (24870e5); the tree it left is this plan's baseline
provides:
  - one bounded change for the __bzero leaf (kept, improvement-verified)
affects: [43-09]
key-files:
  created: []
  modified: [src/machine.c, src/cpu.c, src/audio_internal.h]
key-decisions:
  - "Stop zeroing only the ppu_row_captures[] array (28,160 of 34,768 bytes) of the time-preview candidate; every other byte, including the events and input_events tails the commit path copies back in full, is still zeroed"
  - "Applied only where the candidate leaves through gbl_machine_time_preview_assign; sites that publish the whole candidate keep the full zero so no uninitialized byte can escape"
  - "Kept: 6 of 6 paired gains positive, median far above the baseline spread (outcome improvement-verified)"
requirements-completed: [PROF-03]
status: complete
commits: 1
plan_head_before: 584a17969e73c29b6c820a589632d40e644d256e
plan_head_after: d633eff7655e12840987632dd3239e92d7322e37
actuals:
  tokens: 1200
  tasks: 3
  commits: 1
---

# Phase 43 Plan 08: bzero leaf bounded fix Summary

**Outcome: improvement-verified and kept.** PROF-03 triggered for the `__bzero` leaf. One commit, `d633eff` (`perf(43-08):`), stops zero-initializing the ignored row-capture tail of the time-preview candidate. On this fixture the median paired gain was 8.80 s of 16.87 s (52.16 percent) over 6 matched Release ABBA pairs, with guest work identical.

## Task 1: gate (promoted)

`prof03-gate --leaf __bzero` printed `leaf __bzero: promoted` (the record lists `__bzero,_platform_memmove` as promoted, no unexpected leaves). Per 43-DECISION.md the leaf is about 34 percent of samples; its nearest caller is `gbl_machine_time_copy_preview` (about 89 percent of the leaf), the rest being the zero-initialization of `prepared_time` in `gbl_cpu_run_audio`. Confirmed by reading: `gbl_machine_time_preview` is 34,768 bytes, of which `ppu_row_captures[160]` is 28,160, and the whole struct was zeroed once per `prepare` call (several per instruction unit) plus once per unit for `prepared_time`.

## Task 2: the change (commit d633eff)

Baseline is the tree plan 07 left (revision `584a179`, source identical to `24870e5`; its driver digest equals plan 07's candidate driver).

- New `gbl_machine_time_preview_reset` (`src/machine.c`, declared in `src/audio_internal.h`) zeroes every byte except `ppu_row_captures[]`: the head up to the array (6,120 bytes, which includes `events[]`, `input_events[]`, `ppu_clear_video` and `ppu_row_capture_count`) and the trailing memory-write fields (488 bytes).
- `gbl_machine_time_copy_preview` is split: the field-loading body is now `gbl_machine_time_load_preview`; the original function keeps the full whole-struct zero; a new `..._for_assign` variant calls reset plus load. Only `gbl_machine_prepare_operations_audio_internal` uses the new variant. The five other call sites, which publish the whole candidate by struct assignment, keep the full zero.
- `src/cpu.c`: `prepared_time` in `gbl_cpu_run_audio` is no longer `= { 0 }` (a 34 KB zero per unit); it is reset to the same defined head and tail just before `gbl_cpu_build_time_operations` fills it.

Invariants held (audited by reading, T-43-14):
- No uninitialized byte becomes observable. The candidate's only exit is `gbl_machine_time_preview_assign` on the success tail, which copies the head and tail in full (all defined) and only the first `ppu_row_capture_count` captures. Every reader of the array (`gbl_ppu_commit_preview_valid`, `gbl_ppu_materialize_capture_plan`, `gbl_ppu_write_log_valid`, the cpu preview matcher, `tests/state_check.h`) is bounded by the count, and `gbl_ppu_capture_row` zeroes an entry before filling it. The commit path copies `events[16]` and `input_events[256]` back in full; both tails are still zero, so machine state, snapshots and digests see the same bytes as before. The assign fallback for a count above the maximum (full struct copy) cannot be reached on a success path, because capture refuses at the maximum.
- Refusal: all error returns precede the assign, so a refused call leaves the caller's preview and the machine untouched. Existing suites pin this with sentinel fills and `memcmp` over the whole preview (audio_test 0xC3 and 0x69 cases, bus_test 0xA5 cases, determinism_test over `gbl_machine_prepare_operations`), and passed on the change. No test was added: they cover the touched path and would fail if any byte changed.
- No public header, struct layout, status code, ABI or heap change; `cmake/CheckProfile.cmake`, `docs/profile-agb.md`, pinned owner files and CI files untouched; the whole-private-candidate commit-or-refuse architecture is unchanged.
- Not done on purpose: the other `copy_preview` sites and `prepare_time` still zero the whole struct, because they publish the whole candidate (`*preview = candidate`) and would leak the uninitialized tail. They are a possible later change only if a future profile shows them hot.

Suites on the clean committed tree (all pass):
- `cmake --workflow --preset diagnostics-arm`: 557 of 557 plus inventory.
- `cmake --workflow --preset ci`: 1294 of 1294 plus inventory.
- `sh scripts/verify-phase37-fast.sh`: completed in 151.7 s (deadline 1200 s), exit 0.
- asan: `sh scripts/linux-lane.sh asan` (digest-pinned container, clang-21, ASan and UBSan; native asan hangs on this host, see 43-07): 1004 of 1004, 182 s.

## Task 3: measurement

Builds (separate directories made by `build-variant`): baseline revision `584a17969e73c29b6c820a589632d40e644d256e`, driver sha256 `3b1a85015c840b042d33381c6ffb6dd307eeebe841c33f4c654f6dc0a9949d5a`; candidate revision `d633eff7655e12840987632dd3239e92d7322e37`, driver sha256 `e702ce976ab4272642c2dfa07fc6dc933956f21cf4c6a21c2b102868dce38895`.

Equality stage (Phase 41 window epoch 10, long window `core` epoch 190, long window `core-pcm` epoch 190), identical for both builds and equal to the plan 05 reference receipt: epoch 190, final cycles 53,567,627, retired instructions 5,963,298, frame sha256 `3f94b814...`, RAM sha256 `08bea45a...`, events sha256 `a14f141b...`, core-pcm 418,496 bytes sha256 `a17869d3...`; epoch 10 final cycles 3,006,347, retired instructions 335,358. Each build's epoch-10 record equals its own witness cross-check (compare refuses otherwise).

Series (receipt `compare.json` in ignored storage, `improvement-verified`, 6 pairs, unsampled Release, none rejected, no retry):

| pair | order | baseline s | candidate s | gain s |
| --- | --- | --- | --- | --- |
| 0 | ab | 16.878 | 8.314 | +8.564 |
| 1 | ba | 16.779 | 8.395 | +8.384 |
| 2 | ab | 16.859 | 7.955 | +8.904 |
| 3 | ba | 16.974 | 7.947 | +9.027 |
| 4 | ab | 16.832 | 7.973 | +8.859 |
| 5 | ba | 16.913 | 8.176 | +8.737 |

Median gain 8.798 s (min 8.384, max 9.027, all six positive; gain spread 0.643 s). Baseline elapsed: median 16.869 s, min 16.779, max 16.974, spread 0.195 s. Candidate elapsed: median 8.075 s, min 7.947, max 8.395, spread 0.448 s. Relative median gain 52.16 percent. Host load average 4.57 before and 6.44 after on an 18-core host (moderate; far below the load of 43 to 55 that broke Phase 42). Spread is small and no pair order effect is visible (ab and ba gains interleave), so no quieter re-run was needed. The lowest baseline run (16.78 s) is more than twice the highest candidate run (8.39 s).

Cumulative on this fixture: the plan 07 baseline took about 25.3 s (median) and this candidate about 8.1 s for the same 190-epoch window; the plan 07 series and this series were measured separately, on separate builds, with different baseline medians (loaded versus quieter host), so the two figures are not additive evidence. The claim below rests on this series alone.

Claim, scoped: on this fixture (patched fast-boot Arkanoid image, sha256 `b04e9232...a97b48`), Darwin arm64 host class, Release core profile (agb, direct-start, BIOS none, ROM only, no save), one local series dated 2026-12-05, the candidate completes the 190-epoch window in about half the elapsed time (52 percent less) of the plan 07 tree with identical guest work. No real-time, frontend, audio, hardware, hosted or CI speed claim, and no threshold.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Declaration home for the shared helper**
- **Found during:** Task 2
- **Issue:** `src/cpu.c` and `src/machine.c` are separate translation units and the plan lists only those two files.
- **Fix:** declared `gbl_machine_time_preview_reset` in `src/audio_internal.h` (already holds the sibling `gbl_machine_time_preview_assign`); it is not a public header or a pinned file.
- **Files modified:** src/audio_internal.h
- **Commit:** d633eff

**2. Scope narrowing (not a rule deviation).** The plan seam named "at least eight call sites". Only the site whose candidate leaves through `gbl_machine_time_preview_assign` was changed, because the others copy the whole candidate and dropping the zero there would publish uninitialized bytes. The measured gain is from this narrower change.

## Known Stubs

None.

## Threat Flags

None. T-43-14 mitigated as planned (refusal postcondition pinned by existing suites, consumers and tail reads audited, tails that the commit path copies stay zeroed, guest work equal, full suites including ASan/UBSan in the container, kept only on a verified gain).

## Resources

`build/phase43-bzero-baseline` and `build/phase43-bzero-candidate` (ignored build directories created by this plan) are kept so the receipt's drivers can be re-checked; the detached worktrees `build-variant` created were removed by the tool. The Docker lane used its own task-owned naming. The registered worktree `/private/tmp/gamebloke-phase35-20261203` is not mine and was left alone.

## Self-Check: PASSED

- src/machine.c, src/cpu.c, src/audio_internal.h: FOUND, change present in d633eff
- commit d633eff: FOUND on HEAD (`git rev-list --count` from plan_head_before is 1)
- compare receipt bound to this plan by revision and driver digest, 6 pairs, no host path
- no phase43 worktree registered, tree clean before this summary
