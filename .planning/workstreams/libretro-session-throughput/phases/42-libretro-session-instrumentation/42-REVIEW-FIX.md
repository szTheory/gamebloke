---
phase: 42-libretro-session-instrumentation
fixed_at: 2026-12-05T00:00:00Z
review_path: .planning/workstreams/libretro-session-throughput/phases/42-libretro-session-instrumentation/42-REVIEW.md
iteration: 1
findings_in_scope: 2
fixed: 2
skipped: 0
status: all_fixed
---

# Phase 42: Code Review Fix Report

**Summary:** 2 in scope (Info excluded), 2 fixed, 0 skipped. Edits and commits were made in the main checkout (`workflow.use_worktrees=false`).

## Fixed Issues

### WR-01: "Everything else NULL/0" is asserted but not proven

**Files modified:** `tests/libretro_session.c`
**Commit:** 307e3c0
**Applied fix:** After load, every id in {SAVE_RAM, RTC, VIDEO_RAM, 4-7, 0xFFFF} must be NULL/0; after `unload_game`, SYSTEM_RAM must be NULL/0. Both refuse with `system-ram-unexpected`. No report or schema change. Status: fixed, requires human verification (logic condition).

### WR-02: Doc-claim check is document-wide

**Files modified:** `tests/gates/libretro_session_controls.cmake`
**Commit:** d235da8
**Applied fix:** Fragment, ceiling and forbidden-phrase scans run on the section body (heading to next heading of equal or higher level). Added four controls (gutted section fragment, gutted section ceiling, overclaim outside the section passes, overclaim in a subsection fails). Controls: 61 -> 65 cases, all ok.

## Verification

Run in the main checkout: offline twin (65 cases ok); `cd build/diagnostics-arm && cmake --build . && ctest -R homebrew.rkanoid.libretro-session` passed 2/2.

_Fixer: Claude (gsd-code-fixer)_
