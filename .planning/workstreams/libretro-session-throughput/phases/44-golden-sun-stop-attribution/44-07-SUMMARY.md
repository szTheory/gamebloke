---
phase: 44-golden-sun-stop-attribution
plan: 07
subsystem: testing
tags: [rom-guard, prelaunch-gate, blocked-outcomes, three-attempts, observation-assembly, hermetic]
requires: ["44-06"]
provides:
  - "tests/gates/phase44_container.py: validate_rom_path, stat_rom, binary_inputs_changed, run_gate, run_attempts, assemble_observation, finalize_cleanup, run, needs-driver and check-observation subcommands"
  - "tests/gates/phase44_trace.py: validator accepts an inspect-mismatch blocked record whose binary digest and toolchain were never read"
affects: [44-08, 44-09, 44-13]
tech-stack:
  added: []
  patterns: ["exact-name lstat guard with no listing or open", "gate-only receipt reused by a full run", "blocked outcome as a recorded result, never a crash"]
key-files:
  created: []
  modified:
    - tests/gates/phase44_container.py
    - tests/gates/test_phase44_container.py
    - tests/gates/test_phase44_trace.py
    - tests/gates/phase44_trace.py
key-decisions:
  - "validate_rom_path admits only the exact text private/owner-roms/gameplay-test/Golden Sun (USA, Europe).gba; every other spelling is refused as rom-not-authorized with no file system call, and the path components are lstat-ed by exact name (symlink or non-regular is refused). A missing file is allowed here and decided as rom-missing only after the twelve controls pass."
  - "Mode contract: --gate-only creates controls-prelaunch.json exclusively (0600, also for a blocked result, which additionally writes the blocked observation); a full run reuses it after re-running the gate and compares outcome, reason, container user, task image id and ROM size, mode and mtime_ns (prelaunch-mismatch otherwise), and writes it exclusively only when absent."
  - "Inspect-mismatch identity decision: a controls container that fails inspect is never started, so its binary digest and toolchain stay not-run. The plan 02 validator was relaxed for exactly that case (reason inspect-mismatch with inspect-config as the first failing row); the other identity fields stay required. A real-file container whose inspect check fails after all twelve controls passed is also a valid inspect-mismatch record (no failing control, controls pass)."
  - "image-stale is the one stale-image behavior in both modes: a harness refusal (exit 2), no observation, no blocked record."
  - "The post-run ROM integrity check (size and mtime_ns, lstat only) runs before any observation is written, for executed and blocked results alike; a change is RomModifiedError (rom-modified, exit 3)."
  - "Every observation is written with cleanup pending; finalize_cleanup (used by check-observation and the tests) substitutes image-removed when identity.task_image_id is set, else nothing-created."
requirements-completed: [TRACE-01, TRACE-02]
duration: 75min
completed: 2026-12-06
status: complete
actuals:
  tokens: 80000
  tasks: 2
  commits: 2
plan_head_before: dbb6365038bc0a5309e612abcef9d73999477aa1
plan_head_after: 70cdd92d3072dc944a3871036f04bf7695a9a040
---

# Phase 44 Plan 07: ROM guard, pre-launch gate and three attempts Summary

The one command that will touch the owner's file in plan 09 now exists and is proven offline against the stub docker and synthetic stand-ins in temporary directories. No owner ROM, BIOS or save file was touched, listed, hashed or opened, no real Docker container was created, and no CI, src/, include/, runner/ or adapters/ file changed.

## What was built
- **ROM guard**: `validate_rom_path` (exact text, lstat of each component, never lists or opens; the patch-to-raise test covers listdir, scandir, walk, glob, iterdir, open and read helpers) and `stat_rom` (lstat size, mode, mtime_ns and a size-plausibility flag; a wrong size is left to the loader's own refusal).
- **Gate** (`run_gate`): ROM lstat, docker availability, build receipt (missing or blocked gives image-build-failed or its recorded reason), image id equal to the receipt, `binary_inputs_changed` (git diff of the listed paths between the receipt commit and HEAD, refusal image-stale), then plan 06 `run_controls` with a decoy mode mirroring the ROM (0600 when absent), and last the rom-missing decision. Every failure is a blocked observation validated through render-record and validate-record in tests; the stub log shows no create whose mount source is the real path.
- **run** options as specified, with `--gate-only`, prelaunch reuse and exclusive writes; it prints only `gate-outcome: ...` or `run-outcome: ...` lines.
- **Attempts** (`run_attempts`): three containers from the identical argument list as the controls (name and mount only differ; commands: baseline, mask 4 capacity 64, mask 14 capacity 65536, all 120 frames), inspect before start, 300 s bound with kill and guarded removal (run-timeout), evidence under the private root (exclusive 0600, directory 0700), loader refusal ends after one attempt, an open failure of attempt 1 becomes blocked rom-missing or rom-unreadable-in-container (an unmapped one is the harness refusal attempt-open-failure).
- **Assembly and checks**: `assemble_observation` (parsed objects, output digests, rom_sha256_policy omit or record), `check_attempts` refusals reuse their own codes (attempt-mismatch, attempt-profile-mismatch), `needs_driver` printed in the summary line, `needs-driver` and `check-observation` private-free subcommands.
- **Tests**: RunGateTests and PrelaunchReuseTests (33), RunAttemptsTests (25), InspectMismatchIdentityTests (5), SubprocessEntryTests entry test for exit 3. Mutation spot checks (inspect gate removed, integrity check removed, prelaunch comparison removed) each fail the suite.

## Verification
- Task 1 verify: 33 tests OK; task 2 verify: 31 tests (RunAttemptsTests plus SubprocessEntryTests) OK; `test_phase44_trace` (310 tests, includes the container module) OK; the listing grep over the helper prints 0; `scripts/hygiene.sh --tree` ok, `scripts/check-traps.sh` ok; phase41 and phase43 modules OK (295 tests).
- No real Docker call was made; no private path other than synthetic temp files was read.

## Deviations from Plan
- [Rule 2 - Missing critical] `tests/gates/phase44_trace.py` was edited although the plan lists only the container files: (a) the validator relaxation for inspect-mismatch described above (the plan requires every blocked observation to validate, and plan 06 flagged the gap as owned by plan 07), and (b) `needs-driver` and `check-observation` were added to `PRIVATE_FREE_COMMANDS`. Tests for (a) are in test_phase44_trace.py.
- [Rule 3 - Blocking] `_write_private` gained an `exists_code` parameter and `_Session.remove` now returns whether docker removed the container (plan 06 internals, behavior unchanged for their callers).
- The evidence directory is refused if it exists at all (stricter than "exists with content") because the helper may not list directories; attempt-1.trace.jsonl is written empty for the baseline.
- When `--record-rom-digest` is given but the baseline reports no digest (loader refusal), the policy falls back to omit rather than failing at render time.

## Notes for later plans
- Plan 08/09: run `build`, `controls`/`run --gate-only`, then `run`; remove the observation's `cleanup: pending` through the cleanup step before render-record (or use check-observation, which substitutes it in memory).
- The gate-only blocked case writes a blocked receipt; a later full run in the same root after fixing the cause needs a fresh private root or removal of the receipt (prelaunch-mismatch otherwise).

## Known Stubs
None.

## Threat Flags
None beyond the plan's threat model (T-44-14 to T-44-17, T-44-SC mitigations implemented and tested).

## Self-Check: PASSED
- tests/gates/phase44_container.py, test_phase44_container.py, test_phase44_trace.py and phase44_trace.py exist and carry the work.
- Commits ccdbfdf and 70cdd92 are ancestors of HEAD.
