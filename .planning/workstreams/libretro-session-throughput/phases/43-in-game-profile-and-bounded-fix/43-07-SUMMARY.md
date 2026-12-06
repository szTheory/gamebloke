---
phase: 43-in-game-profile-and-bounded-fix
plan: 07
subsystem: core-performance
tags: [prof-03, memmove, time-preview, abba, libretro-session-throughput]
requires:
  - phase: 43-06
    provides: prof03-gate, compare and build-variant instruments
provides:
  - one bounded change for the _platform_memmove leaf (kept, improvement-verified)
affects: [43-08]
key-files:
  created: []
  modified: [src/machine.c, src/cpu.c, src/audio_internal.h]
key-decisions:
  - "Copy only the live ppu_row_captures prefix when publishing a prepared time preview; every other field is copied exactly as before"
  - "Kept: 6 of 6 paired gains positive, median above the baseline spread (outcome improvement-verified)"
requirements-completed: [PROF-03]
status: complete
commits: 1
plan_head_before: bca78f79ff509c7ba43537f655b2b07d9adb36f9
plan_head_after: 24870e51b1c1a2a428b71eb8671448be3ee0b422
actuals:
  tokens: 9000
  tasks: 3
  commits: 1
---

# Phase 43 Plan 07: memmove leaf bounded fix Summary

**Outcome: improvement-verified and kept.** PROF-03 triggered for the `_platform_memmove` leaf. One commit, `24870e5` (`perf(43-07):`), makes the final copy of a prepared time preview copy only the live row captures. On this fixture the median paired gain was 8.38 s of 25.34 s (33.07 percent) over 6 matched Release ABBA pairs, with guest work identical.

## Task 1: gate (promoted)

`prof03-gate --leaf _platform_memmove` printed `leaf _platform_memmove: promoted`. Per-capture shares (capture 01 / 02 / 03): 39.8 / 40.1 / 40.6 percent. Nearest callers (counts per capture): `gbl_machine_prepare_operations_audio_internal` 6378 / 6443 / 6592 (about 82 percent of the leaf), `gbl_cpu_build_time_operations` 1363 / 1439 / 1489 (about 18 percent), `gbl_ppu_project_composed_row` 1 each.

## Task 2: the change (commit 24870e5)

Seam, confirmed by reading: `gbl_machine_prepare_operations_audio_internal` builds a local `gbl_machine_time_preview` candidate and ends with `*preview = candidate`; `gbl_cpu_build_time_operations` ends with `*prepared_time = candidate`. The struct is 34,768 bytes on this host and `ppu_row_captures[160]` is the bulk; the cpu builder calls prepare once per time-operation prefix, so the whole-struct copy ran many times per instruction.

Change: new `gbl_machine_time_preview_assign(dst, src)` in `src/machine.c` (declared in `src/audio_internal.h`, used at the two sites). It copies the head up to `ppu_row_captures`, the first `ppu_row_capture_count` captures, and the small trailing fields (memory-write count and array). Counts above the maximum fall back to the full copy. The events and input-event arrays, timers, DMA state and everything else are still copied in full, so the commit path that copies the full events and input-event arrays back into the machine sees the same bytes as before.

Invariants held (audited by reading):
- Refusal: the helper runs only at the success tail; every error return happens earlier, so a refused call leaves the caller's preview and the machine untouched. Existing suites already pin this with a sentinel fill and `memcmp` (bus_test refusal cases with 0xA5, audio_test 0xC3 and 0x69 cases, determinism_test sequence-exhausted case over `gbl_machine_prepare_operations`). They ran green before and after; no test was added, because no existing test asserts anything the change could break that they do not already cover. The cpu builder is `static`; its refusal paths return before the assignment, same as before, and are exercised through the cpu suites.
- Tail: the unpublished row-capture entries are never read. Every reader (`src/machine.c`, `src/cpu.c`, `tests/state_check.h`) bounds the array by `ppu_row_capture_count`, and `gbl_ppu_capture_row` zeroes an entry before filling it.
- No public header, struct layout, status code, ABI or heap change. `gbl_machine_time_copy_preview` (the zero-initialization, the `__bzero` leaf) is unchanged and is left to plan 08. `cmake/CheckProfile.cmake` and `docs/profile-agb.md` are not touched; the whole-private-candidate commit-or-refuse architecture stays. No pinned owner file or CI file changed.

Suites on the clean committed tree (all pass):
- `cmake --workflow --preset diagnostics-arm`: 557 of 557 plus inventory.
- `cmake --workflow --preset ci`: 1294 of 1294 plus inventory.
- `sh scripts/verify-phase37-fast.sh`: completed in 137.9 s (deadline 1200 s), exit 0.
- asan: see Deviations. The Linux container lane `sh scripts/linux-lane.sh asan` (clang-21, ASan and UBSan) passed, 1004 of 1004 expected tests, 202 s.

## Task 3: measurement

Builds (separate directories, driver digests): baseline revision `bca78f79ff509c7ba43537f655b2b07d9adb36f9`, driver sha256 `187f05c9c0af71bd3fc688e0258981a75592e8f3ad5a74a7bcf78ff349dbaf76` (equals the Phase 43 decision record's driver, so the baseline is the profiled build); candidate revision `24870e51b1c1a2a428b71eb8671448be3ee0b422`, driver sha256 `3b1a85015c840b042d33381c6ffb6dd307eeebe841c33f4c654f6dc0a9949d5a`.

Equality stage (Phase 41 window epoch 10, long window `core` epoch 190, long window `core-pcm` epoch 190), identical for both builds and equal to the plan 05 reference receipt: epoch 190, final cycles 53,567,627, retired instructions 5,963,298, frame sha256 `3f94b814...a398`, RAM sha256 `08bea45a...3e46`, events sha256 `a14f141b...5a35`, core-pcm 418,496 bytes sha256 `a17869d3...0d99`. Each build's epoch-10 record equals its own witness cross-check.

Series (receipt `compare.json` in ignored storage, `improvement-verified`, 6 pairs, unsampled Release, no pair rejected, no retry):

| pair | order | baseline s | candidate s | gain s |
| --- | --- | --- | --- | --- |
| 0 | ab | 31.478 | 17.483 | +13.995 |
| 1 | ba | 25.164 | 16.785 | +8.378 |
| 2 | ab | 29.435 | 17.596 | +11.839 |
| 3 | ba | 25.510 | 17.131 | +8.379 |
| 4 | ab | 24.499 | 16.935 | +7.564 |
| 5 | ba | 24.585 | 17.063 | +7.521 |

Median gain 8.379 s (min 7.521, max 13.995, all six positive). Baseline elapsed: median 25.337 s, min 24.499, max 31.478, spread 6.979 s. Candidate elapsed: median 17.097 s, min 16.785, max 17.596, spread 0.811 s. Relative median gain 33.07 percent. Host load average 6.86 before and 5.79 after on an 18-core host (moderate). The baseline spread is inflated by the first and third pairs (31.5 s and 29.4 s; the host load average fell from 6.86 to 5.79 across the series); the smallest gain (7.52 s) still exceeds the candidate spread and the lowest baseline run (24.50 s) still exceeds the highest candidate run (17.60 s), so the conclusion does not depend on the noisy pairs. No re-run was needed.

Claim, scoped: on this fixture (patched fast-boot Arkanoid image, sha256 `b04e9232...a97b48`), Darwin arm64 host class, Release core profile (agb, direct-start, BIOS none, ROM only, no save), one local series dated 2026-12-05, the candidate completes the 190-epoch window about a third faster than the baseline with identical guest work. No real-time, frontend, audio, hardware, hosted or CI speed claim, and no threshold.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Declaration home for the shared helper**
- **Found during:** Task 2
- **Issue:** `src/cpu.c` and `src/machine.c` are separate translation units, and the plan lists only those two files.
- **Fix:** declared the helper in `src/audio_internal.h`, which already holds the sibling internal `gbl_machine_commit_time_checked` and is included by both. It is not a public header or a pinned file.
- **Files modified:** src/audio_internal.h
- **Commit:** 24870e5

**2. [Rule 3 - Blocking] asan lane run through the container**
- **Found during:** Task 2
- **Issue:** `build/asan-clang21` exists on this host, but it is a stale November AppleClang configuration. The `asan` preset needs `clang-21` on PATH and its binary directory is `build/asan`. With Homebrew `llvm@21` on PATH the native build hung for over 20 minutes in the sanitizer runtime's malloc initialization (`gbl_instruction_image` stuck in `wrap_malloc_default_zone`, host runtime problem, not the change). I stopped it and removed the `build/asan` directory it created.
- **Fix:** ran the documented Linux lane, `sh scripts/linux-lane.sh asan` (digest-pinned container, clang-21). It passed.
- **Files modified:** none

## Known Stubs

None.

## Threat Flags

None. T-43-13 mitigated as planned (refusal postcondition pinned by existing suites, consumers and tail reads audited, guest work equal, full suites, kept only on a verified gain).

## Self-Check: PASSED

- src/machine.c, src/cpu.c, src/audio_internal.h: FOUND, change present in 24870e5
- commit 24870e5: FOUND on HEAD; `git diff` against the pre-change tree touches only those three files
- compare receipt bound to this plan by revision and driver digest, 6 pairs, no host path
- no phase43 worktree registered, tree clean before this summary
