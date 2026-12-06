---
phase: 44-golden-sun-stop-attribution
plan: 01
subsystem: testing
tags: [gamebloke-run, swi-decode, backup-scan, stop-attribution, python]
requires: []
provides:
  - "tests/gates/phase44_trace.py: observe and write-control-roms, decode_swi, scan_backup, check_attempts, needs_driver"
  - "tests/gates/test_phase44_trace.py: 47 hermetic tests"
affects: [44-02, 44-03, 44-04, 44-05]
tech-stack:
  added: []
  patterns: ["strict JSON via phase35 helpers (imported, not copied)", "value fields dropped at parse time"]
key-files:
  created:
    - tests/gates/phase44_trace.py
    - tests/gates/test_phase44_trace.py
  modified: []
key-decisions:
  - "Trace records keep only non-value fields at parse time, so no fetched ROM word can reach any output"
  - "check_attempts and needs_driver accept either flat attempt dicts or observe objects; needs_driver order is baseline, exception (mask 4), bus (mask 14)"
requirements-completed: [TRACE-01, TRACE-02]
duration: 25min
completed: 2026-12-06
status: complete
actuals:
  tokens: 14000
  tasks: 2
  commits: 2
plan_head_before: e49df84588e676fe7fba06405acc8a771a301a18
plan_head_after: c99bb49
---

# Phase 44 Plan 01: Stop-attribution tracer helper Summary

phase44_trace.py parses a real gamebloke-run result and optional trace into a separated observation (admission, stop, frame validity, first exception with ISA, opcode, comment and address, and a backup-region scan) with no ROM word in its output.

## Accomplishments
- Tracer proven against the real host runner (build/ci/gamebloke-run) on synthetic ARM and Thumb SWI ROMs, plus a 16-byte refused ROM and a missing file. ARM comment 0x0b0000 at pc 0x08000000, Thumb comment 0x0b at pc 0x08000008, both stop no-bios-swi.
- Real refused/missing results (phase10.frame null, ran false) parse; null frame with ran true is refused.
- A looping ROM with a small trace capacity confirmed trace-output-full keeps count equal to the written lines and complete false.
- 47 hermetic unit tests (DecodeTests, ObserveParseTests, BackupScanTests, AttemptConsistencyTests, NeedsDriverTests, ControlRomTests) with one-fault mutations.

## Verification
- Task 1 automated verify: exit 0.
- Task 2 automated verify: 47 tests OK; `scripts/hygiene.sh --tree` ok (978 files).
- Only the two planned files changed; no src/, include/, runner/, adapter, CI or pinned owner file touched.

## Task Commits
1. Task 1 (tracer): b479013
2. Task 2 (tests): c99bb49

## Deviations from Plan
None - plan executed as written. Python 3.15 is the local interpreter; the module avoids removeprefix and runtime builtin generics for 3.8.

## Known Stubs
None.

## Threat Flags
None.

## Self-Check: PASSED
