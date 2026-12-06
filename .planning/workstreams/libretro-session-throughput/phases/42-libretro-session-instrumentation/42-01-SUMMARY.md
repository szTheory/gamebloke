---
phase: 42-libretro-session-instrumentation
plan: 01
subsystem: libretro-adapter-and-session-consumer
tags: [libretro, instrumentation, system-ram, session-report, tracer]
requires: []
provides:
  - "Read-only RETRO_MEMORY_SYSTEM_RAM (IWRAM, 32768 bytes) export from the Libretro adapter"
  - "tests/libretro_session.c headless dlopen consumer and libretro_session executable target"
  - "Report schema gamebloke.libretro-session/1 printed on stdout as one JSON line"
affects: [42-02, 42-03, 42-04, 42-05, 42-06]
tech-stack:
  added: []
  patterns: ["dlopen consumer with no gamebloke headers", "facts file parsed as data", "deterministic and observation sections kept apart"]
key-files:
  created: [tests/libretro_session.c]
  modified: [adapters/libretro/gamebloke_libretro.c, tests/diagnostics.cmake]
key-decisions:
  - "Followed CONTEXT over RESEARCH Pattern 2: produced_derived = guest_cycles_derived / 512, computed from the frame count alone"
  - "video_frame_ok observes frame delivery only, not capture completeness"
requirements-completed: [SESS-01, SESS-02]
status: complete
commits: 2
plan_head_before: 8b2f5157a81f26bdb2cf9ed5652ac2d8fcbed870
plan_head_after: d875622e084dbeeff7680f1fae55b89b2663691b
actuals:
  tokens: 21000
  tasks: 2
  commits: 2
---

# Phase 42 Plan 01: Tracer slice Summary

The built gamebloke_libretro module, loaded by a new headless consumer, now prints one schema-v1 JSON session report for the pinned patched Arkanoid image, with IWRAM facts read through a new read-only SYSTEM_RAM export.

## What was built

- **Task 1 (d1eba68):** Adapter returns the 32768-byte `iwram` array for `RETRO_MEMORY_SYSTEM_RAM` only while a game is loaded; every other id (SAVE_RAM included) and every unloaded state returns NULL/0. `tests/libretro_session.c` front end: strict CLI, facts grammar parsed as data with range checks, ROM admission (O_NOFOLLOW, regular, 0xC0..0x02000000, even, SHA-256 equal to the facts digest before the core sees bytes), dlopen ABI, environment/log callbacks, memory assertions, `--probe` mode. `libretro_session` target added to the admitted Release block of `tests/diagnostics.cmake` (no CTest registration).
- **Task 2 (d875622):** Run loop with START schedule via input_state, per-run IWRAM sampling (pointer re-fetched, spans range-checked), video hash/duplicate/NULL counters, audio offered/consumed/queued_end/derived-produced and consumer-defined overrun/underrun counters, wall/core-run timing, JSON report plus one human stderr line.

## Verification (local, Apple Silicon macOS, build/diagnostics-arm, Release)

- Task 1 verify command: exit 0 (probe-ok on the real image, empty stdout; facts file passed as ROM refused rom-shape-refused, exit 1, empty stdout).
- Task 2 verify command: exit 0.
- Build: incremental build about 2 s; warnings-as-errors clean.
- Real pass run (11 runs, press at run 5): frames 11, NULL callbacks 0, video_hash_duplicates 6, offered_total 5871 = consumed = produced_derived 5871, overrun_runs 0, underrun_runs 0, all video_frame_ok 1; run 4 shows menu_ret_count 1, game_ret_count 0, bonusx 0; run 5 onward game_ret_count 1 with 162/162 block words set. Stalled run (press-run 0) stays in the menu at run 11.
- Observed (not gated): ratio_ppm about 102696 on the pass run (about 0.10x real time on this host in this build, core_duty_permille 999, wall about 1.74 s for 11 runs, about 158 ms per frame). This is a single local observation; the stalled run measured 94021.
- Per-run audio offered: run 1 = 385, then 548 or 549.
- No absolute path, ROM byte or hostname in the report (grep clean); module is named by basename.

## Deviations from Plan

None - plan executed as written. The plan's local image copy was found at the ignored `private/phase35-matched-release-baseline/evidence/fixture/rkanoid-fast-smoke.bin` (digest matched); it was referenced only through the environment variable GBL_LOCAL_RKANOID_IMAGE in a shell and no tracked file names it.

Known expected side effect (as the plan states): `python3 -B tests/gates/phase37_arm.py preflight` now refuses `owner-file-drifted` for `adapters/libretro/gamebloke_libretro.c` until plan 03 narrows the pin.

## Notes for next plans

- Run k maps to oracle epoch k-1. With press at run 5 the game facts appear at run 5 already (START is sampled during run 5), so the judged window runs 4..11 includes one MENU run (4) and gameplay from run 5.
- Local timings: the 11-run session takes about 1.7 s of wall time; builds are seconds.
- Underrun never fired on the real pass (offered 548/549 after run 1), so the 548 bound in plan 04 sits right at the nominal minimum.
- `video_hash_duplicates` was 6 of 11 on the pass run (static menu), reported only.

## Known Stubs

None.

## Threat Flags

None. The new adapter export is the planned, read-only IWRAM window (T-42-01).

## Self-Check: PASSED

- tests/libretro_session.c, adapters/libretro/gamebloke_libretro.c, tests/diagnostics.cmake present; commits d1eba68 and d875622 are ancestors of HEAD.
