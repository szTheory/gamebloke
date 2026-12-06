---
phase: 42-libretro-session-instrumentation
plan: 04
subsystem: libretro-session-negative-controls
tags: [libretro, validator, negative-controls, audio-identity, duty]
requires: ["42-02"]
provides:
  - "session_evaluate_report duty, frames and cycle-anchored audio rules (stable reasons core-duty-low, frames-delivered-mismatch, video-null-callbacks, audio-counters-inconsistent, audio-queue-overrun, audio-queue-underrun)"
  - "tests/gates/libretro_session_controls.cmake: offline twin, 44 cases, -DSRC only"
  - "libretro_session consumer flags --sink-accept all|none and --throttle-k 0..16"
  - "negatives stage in libretro_session.cmake: stalled, early-press, throttled, sink-starved, corrupted-image"
affects: [42-05, 42-06]
tech-stack:
  added: []
  patterns: ["audio identity recomputed by the validator from frames_delivered", "self-relative duty rule; ratio_ppm never read by any rule", "gate negative helper fails on PASS or wrong reason"]
key-files:
  created:
    - tests/gates/libretro_session_controls.cmake
  modified:
    - tests/gates/libretro_session_oracle.cmake
    - tests/libretro_session.c
    - tests/gates/libretro_session.cmake
key-decisions:
  - "offered_total counts frames offered for the first time (batch length minus the backlog carried from the previous call), because the adapter re-offers its whole queue on every batch call; queued_end = offered_total - consumed is then the real backlog. Passing runs are unchanged (backlog stays 0; deterministic sha 9aba1c37... identical to plan 02)."
requirements-completed: [SESS-02]
status: complete
commits: 2
plan_head_before: 296c4cb378b84aea99821701fdcd06f8291c1d47
plan_head_after: 375b04e4b85d5f75ece1739cd5ba2cb648127b6c
actuals:
  tokens: 14000
  tasks: 2
  commits: 2
---

# Phase 42 Plan 04: Negative controls for the session validator Summary

The session validator now fails a stalled, early-press, throttled and sink-starved run on the real patched Arkanoid image for four distinct stable reasons, a one-byte-corrupted image is refused, and an offline twin proves every rule can fail on a one-field mutation.

## What was built

- **Task 1 (4ba4ddc):** `session_evaluate_report` gained, in the documented order (shape, binding, profile/schedule, duty, frames, audio, transition): `core_duty_permille >= 500` (self-relative; `ratio_ppm` is read by no rule), frames_delivered equals runs, zero NULL video callbacks, and the audio identity. The validator recomputes guest_cycles and produced = floor((197120 + (frames-1) x 280896) / 512) from the frame count, requires the reported values to match, then judges `expected_produced - (consumed + queued_end)`: below -2 is audio-counters-inconsistent, above +2 is audio-queue-overrun, then overrun counters and underrun counters. The offline twin has 44 cases (all behavior-list cases, both sides of the 2-frame boundary, duty 499/500, ratio 1 and 5000000 both PASS, ordering cases, duplicates 0 and 140 both PASS) and prints `cases=44 all-ok`.
- **Task 2 (375b04e):** consumer flags `--sink-accept` and `--throttle-k` (echoed in `schedule`; passing run never sleeps; sleep counts in wall time only) and the `negatives` stage, which also adds one `negative_control_<name>=<reason>` line per variant to the local receipt.

## Local timings (Apple Silicon macOS, build/diagnostics-arm, Release, one run)

| Control | Runs | Verdict | Notes |
| ------- | ---- | ------- | ----- |
| offline twin | n/a | 44 cases all-ok | well under 1 s |
| pass (unchanged) | 11 | PASS, first IN_GAME run 5, stable 7 | about 1.7 s per consumer launch; passes the new identity (5871/5871/0), core_duty 999 |
| replay | 11 | identical deterministic object | sha 9aba1c37f6abe787... |
| stalled (`--press-run 0`) | 11 | FAIL no-transition-observed | as expected |
| early-press (`--press-run 4`) | 11 | FAIL no-transition-observed | the recorded probe held: no IN_GAME through run 11; expectation not edited |
| throttled (`--throttle-k 3`) | 6 | FAIL core-duty-low | observed core_duty_permille 248 (rule limit 500, passing about 999) |
| sink-starved (`--sink-accept none`) | 18 | FAIL audio-queue-overrun | consumed 0, queued_end 8192, identity delta 1519, overrun_runs 3, overrun_warning_seen ON, first run with audio_offered 8192 is run 16 |
| corrupted image | n/a | refused, exit 1, image-sha-mismatch, empty stdout | |

Whole gate: about 27 s wall (about 10 s before the negatives stage), far inside the 150 s worker budget. The sink-starved verdict comes from the identity alone (delta 1519 is above 2) before the overrun counters are consulted.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] offered_total double-counted a starved backlog**
- **Found during:** Task 2 (designing the sink-starved control)
- **Issue:** the adapter offers its entire queue on every batch call, so summing batch lengths counts an unaccepted frame once per run; with `--sink-accept none` that would make `queued_end` (offered_total - consumed) grow far past the 8192-frame queue and misclassify the starved run as audio-counters-inconsistent instead of audio-queue-overrun.
- **Fix:** offered_total counts only frames newly offered (batch length minus the carried backlog); per-run `audio_offered` stays the raw batch length. With sink_accept all the backlog is always 0, so passing reports are byte-identical to before (replay sha unchanged).
- **Files modified:** tests/libretro_session.c
- **Commit:** 375b04e

**2. [Plan text vs. validator paths]** The plan's shape-case wording uses short names (`report-malformed:audio`); the stage-1 validator from plan 02 reports the first failing dotted path, so the twin asserts those (for example `report-malformed:deterministic.audio.offered_total`, `report-malformed:observation.core_duty_permille`). No rule or reason was loosened.

## Notes for plan 05

- SESS-03 is intentionally NOT marked complete: the throttled and stalled controls fail and the passing run reaches IN_GAME in the same gate, but CTest registration of `libretro_session.cmake` and the controls twin is still pending for plan 05, so the requirement stays open. SESS-02 is marked complete.
- The gate needs `MODULE` in addition to BIN, MANIFEST and TOOLCHAIN_ROOT; the registered TIMEOUT must exceed the 160 s supervisor limit (no budgets, timeouts or CI files were touched here).
- The twin needs only `-DSRC` and runs offline.

## Known Stubs

None.

## Threat Flags

None. No network, package or new trust-boundary surface; control flags only change sleep and sink acceptance in the test consumer.

## Self-Check: PASSED

- tests/gates/libretro_session_controls.cmake present; commits 4ba4ddc and 375b04e are ancestors of HEAD; twin prints `cases=44 all-ok`; full gate prints `session_passes=1` with all five negative_control lines.
