---
phase: 42-libretro-session-instrumentation
plan: 02
subsystem: libretro-session-validator-and-gate
tags: [libretro, validator, oracle-reuse, supervised-gate, replay]
requires: ["42-01"]
provides:
  - "session_evaluate_report: run-index judge over the Phase 40 classifier with stable FAIL reasons and a marked extension point for plan 04"
  - "libretro_session_validate.cmake standalone entry point (-DREPORT -DFACTS)"
  - "libretro_session.cmake supervised gate: pinned rebuild, facts binding, pass run, replay determinism, local receipt"
affects: [42-03, 42-04, 42-05, 42-06]
tech-stack:
  added: []
  patterns: ["include-only oracle reusing Phase 40 constants and classifier", "sibling gate copies the rkanoid build stanza instead of sharing it", "report read only through string(JSON ... ERROR_VARIABLE)"]
key-files:
  created:
    - tests/gates/libretro_session_oracle.cmake
    - tests/gates/libretro_session_validate.cmake
    - tests/gates/libretro_session.cmake
  modified: []
key-decisions:
  - "video_frame_ok maps to oracle capture_state 2 or 0 and is documented as frame delivery, not capture completeness"
  - "Per-run rules are evaluated in one ascending scan so the lowest failing run reports first"
requirements-completed: [SESS-01, SESS-03]
status: complete
commits: 2
plan_head_before: e1f6cfe847f845cc03843b3e8e6357f5124a5c53
plan_head_after: ac6c68b50a952dfa957aa5b95b57d10a48550547
actuals:
  tokens: 9800
  tasks: 2
  commits: 2
---

# Phase 42 Plan 02: Validator and supervised session gate Summary

A CMake validator that reuses the Phase 40 sample classifier judges the plan 01 report, and a supervised gate rebuilds the pinned patched Arkanoid image, runs the consumer on the built module, judges PASS and proves two fresh-process runs share a byte-identical deterministic object.

## What was built

- **Task 1 (780e973):** `libretro_session_oracle.cmake` (include-only) defines SESSION_SCHEMA, SESSION_FIRST_RUN 4, SESSION_JUDGED_RUNS 8, SESSION_BOUND_RUN 9, SESSION_MIN_RUNS 11, SESSION_WORKER_BUDGET 150 and `session_evaluate_report`, with three explicit stages (shape; binding/profile/schedule; transition) and a marked extension point between stages 2 and 3 where plan 04 inserts the duty, frame and audio rules. `libretro_session_validate.cmake` is the `-DREPORT -DFACTS` entry point; the expected block count is derived from the facts file as data.
- **Task 2 (ac6c68b):** `libretro_session.cmake` copies the rkanoid witness build stanza (admission, supervisor relaunch, toolchain, pinned import, patch, build, ELF derivation, facts binding), replaces the driver checks with consumer/module regular-file, no-symlink and inside-BIN checks, and adds the session, replay and receipt stages. Python is invoked with `-B -I`; supervisor worker timeout is 160 s. Receipt goes to `build/diagnostics-arm/session/libretro-session-receipt.txt` (basename-only module, no absolute path).

## Verification (local, Apple Silicon macOS, build/diagnostics-arm, Release)

- Task 1 verify: exit 0. Real press-5 report: `verdict=PASS first_in_game_run=5 stable=7`; stalled report: `verdict=FAIL no-transition-observed`. Extra spot checks: truncated JSON gives `report-malformed:root`; the pass report with press_run forced to 0 gives `in-game-before-input:5`.
- Task 2 verify: exit 0, final line `session_passes=1 stage=complete checks_not_run=`; receipt written. Rebuilt image digest equals b04e9232...; facts bound to ELF-derived values; replay deterministic object identical (sha256 9aba1c37...); first IN_GAME run 5 both times. A bad MODULE path fails with `session_passes=0 stage=toolchain ... module-missing`. Scratch directories (`homebrew-rkanoid-*`) are gone after both runs.
- Characterization output (not gated): frames 11, video NULL callbacks 0, duplicates 6, guest_cycles_derived 3006080, audio offered/consumed/produced 5871/5871/5871, overrun/underrun runs 0/0, ratio_ppm 98559, core_duty_permille 999.
- Local timings: whole gate about 10.1 s wall (rebuild plus two 11-run consumer runs, each about 1.7 s); the validator runs in well under a second.
- No tracked file mentions a local or private path (grep clean). `git diff --name-only e1f6cfe..HEAD` lists only the three planned files before the docs commit.

## Deviations from Plan

None - plan executed as written.

Gate-copy notes: `witness_timeout`/`witness_fail` were renamed `session_timeout`/`session_fail`; `witness_check_facts`, `witness_clamp_timeout`, `witness_hex_pad` and the WITNESS_* constants are reused from the Phase 40 oracle by name. The required-variable check for MODULE runs inside the supervisor-relaunch branch (names the variable) and again in the worker.

## Notes for next plans

- Plan 04 inserts rules at the `extension point` comment in `session_evaluate_report`, before the transition stage; stage 1 already type-checks every observation and audio field, so new rules can read them without further shape checks.
- The gate has no CTest registration yet; plan 05 registers it. It needs `MODULE` (the gamebloke_libretro dylib/so path inside BIN) in addition to BIN, MANIFEST and TOOLCHAIN_ROOT. A 160 s worker timeout implies the registered TIMEOUT must exceed it (plan 05 owns budgets; none were edited here).
- `session_run` accepts extra consumer arguments through ARGN for plan 04's control variants.
- The deterministic object excludes the wall-clock `observation` section, so replay equality holds across differing ratio_ppm (98559 here versus 102696 in plan 01).
- Preflight still refuses `owner-file-drifted` until plan 03.

## Known Stubs

None.

## Threat Flags

None. The gate only reads a consumer report through typed string(JSON) access and runs the admitted MIT homebrew rebuilt from the pinned lock and patch.

## Self-Check: PASSED

- tests/gates/libretro_session_oracle.cmake, libretro_session_validate.cmake and libretro_session.cmake present; commits 780e973 and ac6c68b are ancestors of HEAD.
