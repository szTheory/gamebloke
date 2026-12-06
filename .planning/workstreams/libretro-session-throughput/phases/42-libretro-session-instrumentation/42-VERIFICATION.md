---
phase: 42-libretro-session-instrumentation
verified: 2026-12-05T12:00:00Z
status: passed
score: 4/4 must-haves verified
covered_files:
  - ".planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-01-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-01-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-02-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-02-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-03-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-03-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-04-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-04-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-05-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-05-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-06-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-06-SUMMARY.md"
  - "adapters/libretro/gamebloke_libretro.c"
  - "docs/verification.md"
  - "docs/verify.md"
  - "tests/diagnostics.cmake"
  - "tests/gates/libretro_session.cmake"
  - "tests/gates/libretro_session_controls.cmake"
  - "tests/gates/libretro_session_oracle.cmake"
  - "tests/gates/libretro_session_validate.cmake"
  - "tests/libretro_session.c"
covered_digest: "v4:sha256:c515f64f5f05bbea616d8e80e99fd75edd14a2142fd01935477b885b7dbea067"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 42: Libretro Session Instrumentation Verification Report

**Phase Goal:** A machine-checkable Libretro session report says how fast the built core runs the Arkanoid fixture against real time, and what it does when it cannot keep up, without claiming playability or audible output.
**Status:** passed
**Re-verification:** Yes - after code-review fixes 307e3c0 (memory-id probe in tests/libretro_session.c) and d235da8 (doc-claim scoping in the controls twin); no gaps previously. Rebuilt (no work to do), #557 and #558 re-run and passed on the current tree.

## Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Consumer prints JSON with real-time ratio, frames delivered, duplicates | VERIFIED | `tests/libretro_session.c` emits `ratio_ppm`, `frames_delivered`, `video_null_callbacks`, `video_hash_duplicates`; CTest run logged frames_delivered=11, ratio_ppm=106520 |
| 2 | JSON reports audio produced vs consumed, underrun and overrun counters | VERIFIED | audio object has `offered_total`, `consumed`, `queued_end`, `produced_derived` (flagged derived), `overrun_runs`, `underrun_runs`; run logged consumed=5871 produced_derived=5871 |
| 3 | Validator passes real run (IN_GAME at run 5), fails stalled and throttled controls, both in CTest | VERIFIED | `homebrew.rkanoid.libretro-session` (#557) and `-controls` (#558) both passed in this session; stalled -> no-transition-observed, throttled -> core-duty-low, sink-starved -> audio-queue-overrun, corrupted image -> image-sha-mismatch; oracle has distinct FAIL reasons; the offline twin exercises 12+ mutation cases |
| 4 | Docs state slow-core behavior; no playability/audible/frontend claim | VERIFIED | `docs/verification.md` "When the core runs slower than real time" section plus pinned ceiling sentence; controls test machine-checks ceiling and forbidden phrases; grep found no overclaims |

## Other checks

- Adapter change (`adapters/libretro/gamebloke_libretro.c`) is read-only: returns `iwram` only for `RETRO_MEMORY_SYSTEM_RAM` when loaded; every other id (including SAVE_RAM) and unloaded state returns NULL/0.
- `docs/retroarch-first-use.md`, `.github`, and CI budget files are not in the diff against main.
- No absolute home paths in tracked non-planning changes; no ROM/bin/sav files tracked.
- Both tests registered in `tests/diagnostics.cmake` and `tests/inventory/diagnostics-arm.txt`, with a DISABLED branch.
- Ratio is characterization only (ratio-not-thresholded controls); no speed gate added.

## Anti-patterns

None blocking. No human verification required; the phase is fully automated.

_Verifier: Claude (gsd-verifier)_
