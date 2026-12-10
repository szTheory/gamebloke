---
phase: 45-authority-service-identity-and-profile-contract
plan: 04
subsystem: runner-profile-contract
tags: [runner, cli, profile, bios-provider, refusal, ctest, inventory]

# Dependency graph
requires:
  - phase: 45-authority-service-identity-and-profile-contract
    plan: 03
    provides: closed HLE registry and the agb-hle profile that declares hle:cpuset
provides:
  - optional runner --profile PATH CLI surface
  - bounded in-tree profile reader that extracts only top-level bios_provider
  - profile-driven claim.bios_provider emission with a none fallback
  - stable refusals profile-missing, profile-unreadable, and bad-bios-provider
  - runner.profile and runner.profile.refusal CLI controls plus in-process coverage
affects: [phase-46-hle-dispatch, phase-47-installed-consumer, phase-48-local-replay]

actuals:
  tokens: 12062
  tasks: 3
  commits: 3

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "A bounded structural scanner (not a general JSON parser) walks the whole profile, skips every non-provider value, and captures only the depth-1 bios_provider string"
    - "A C grammar mirror of gbl_bios_provider_valid keeps the runner and the CMake oracle from diverging; registry closure stays in CMake"
    - "Profile fixtures with hostile bytes are generated at test time by a runner_test selector, so no bad example is tracked"

key-files:
  created: []
  modified:
    - runner/run.h
    - runner/main.c
    - runner/run.c
    - runner/result.c
    - tests/gates/runner_case.cmake
    - tests/runner_test.c
    - tests/core.cmake
    - tests/inventory/ci.txt
    - tests/inventory/asan.txt

key-decisions:
  - "Treat the profile as hostile input: a single bounded read cap, a depth-aware key scan, and refusal of duplicate/nested keys, escapes, NUL, non-UTF-8, and trailing garbage"
  - "Map read failures to distinct codes: missing -> profile-missing, unreadable/oversized -> profile-unreadable, extraction/grammar failure -> bad-bios-provider, all REFUSED + guest-not-executed"
  - "Keep claim.machine/boot/cart and the nested audio/phase10 observations fixed; only claim.bios_provider is profile-driven"
  - "Generate profile fixtures at test time with a runner_test profile-inputs selector so raw NUL and non-UTF-8 bytes are expressible without tracking bad inputs"

patterns-established:
  - "Profile-driven claim field: extract and validate one string in the runner, emit it through gbl_runner_json_string, and fall back to none on every refusal"
  - "CLI and in-process controls share one generated fixture matrix, so the same strictness cases are proven at both seams"

requirements-completed: [HLE-03]

coverage:
  - id: D1
    description: "The runner accepts an optional --profile PATH and carries profile_path/bios_provider in its options/result structs; no flag keeps the claim byte-identical"
    requirement: "HLE-03"
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^runner\\.unit$' (42/42, includes the no-profile none claim)"
        status: pass
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^runner\\.(result_contract|relocation)$'"
        status: pass
    human_judgment: false
  - id: D2
    description: "A bounded reader extracts only top-level bios_provider, validates it against the grammar mirror, and the claim writer emits it verbatim (or none)"
    requirement: "HLE-03"
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^runner\\.profile$'"
        status: pass
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^result\\.pos\\.bios_provider_forms$'"
        status: pass
    human_judgment: false
  - id: D3
    description: "Unknown/malformed providers refuse with bad-bios-provider; missing refuses profile-missing; unreadable/oversized refuses profile-unreadable; all guest-not-executed, with duplicate/nested/escape/NUL/non-UTF-8/trailing-garbage controls"
    requirement: "HLE-03"
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^runner\\.profile\\.refusal$'"
        status: pass
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^runner\\.unit$' (in-process profile matrix)"
        status: pass
    human_judgment: false

# Metrics
duration: 22min
completed: 2026-12-09
status: complete
plan_head_before: 01bd7951a403fee30863ad872fa7e32fed78d788
plan_head_after: 7a1808ab8350f649afb4be637bd7a8a3ca91bc54
---

# Phase 45 Plan 04: Profile-Driven Bios Provider Summary

**`--profile PATH` with a bounded top-level scanner and a profile-driven `claim.bios_provider`, plus a REFUSED matrix (`bad-bios-provider`, `profile-missing`, `profile-unreadable`) while the no-flag `none` claim stays byte-identical.**

## Performance

- **Duration:** 22 min
- **Started:** 2026-12-09T04:59:05Z
- **Completed:** 2026-12-09T05:21:24Z
- **Tasks:** 3
- **Files modified:** 9

## Accomplishments

- `runner/run.h` gains `profile_path`, a 256-byte `bios_provider` result buffer, and the profile/provider capacity defines. `runner/main.c` parses `--profile PATH`, rejects empty and duplicate values as usage errors, and documents the option in usage and help.
- `runner/run.c` adds a bounded structural scanner that reads at most 1 MiB, finds `bios_provider` only at top-level object depth, skips every other value without interpreting it, and refuses duplicate keys, nested keys, escapes, embedded NUL, non-UTF-8, and trailing garbage. A C mirror of `gbl_bios_provider_valid` keeps the grammar identical to the CMake oracle.
- `runner/result.c` emits `result.bios_provider` through `gbl_runner_json_string` and falls back to `none`, so the no-flag claim prefix is unchanged (`"machine":"agb","boot":"direct-start","bios_provider":"none","cart":...`).
- Refusals are wired before `gbl_runner_read_rom`: missing → `profile-missing`, unreadable/oversized → `profile-unreadable`, extraction/grammar failure → `bad-bios-provider`; each sets the matching `reason`, `refusal.code`, `guest-not-executed`, and `refused-before-run`.
- `tests/gates/runner_case.cmake` adds `runner.profile` (no-flag `none` plus all five grammar-valid forms verbatim) and `runner.profile.refusal` (missing, unreadable, oversize, malformed, duplicate, nested, escape, NUL, non-UTF-8, trailing garbage, empty/duplicate usage). `tests/runner_test.c` adds the same matrix in-process and a `profile-inputs` fixture generator that can emit raw NUL and 0xFF bytes.
- `profiles/agb.json` is byte-identical; no Nintendo BIOS bytes or private content were added.

## Task Commits

Each task was committed atomically:

1. **Task 1: Add the `--profile` CLI surface and the options/result structs** - `821ee78` (feat)
2. **Task 2: Add the bounded profile reader and the profile-driven claim emission** - `af796d4` (feat)
3. **Task 3: Add the `--profile` refusal/positive controls and register them** - `7a1808a` (test)

**Plan metadata:** final `docs(phase-45)` commit (summary, state, roadmap, requirements)

## Files Created/Modified

- `runner/run.h` - `profile_path`, `bios_provider[256]`, `GBL_RUNNER_BIOS_PROVIDER_CAPACITY`, `GBL_RUNNER_MAX_PROFILE_BYTES`
- `runner/main.c` - `--profile PATH` parse branch, duplicate/empty rejection, usage and help text
- `runner/run.c` - profile status enum, grammar mirror, UTF-8 validator, structural scanner, bounded reader, and refusal integration
- `runner/result.c` - profile-driven `claim.bios_provider` emission with the `none` fallback
- `tests/gates/runner_case.cmake` - `profile` and `profile_refusal` CASE blocks with `run_json`/`expect_usage`
- `tests/runner_test.c` - `profile-inputs` fixture generator and the in-process profile matrix (suite count 41 -> 42)
- `tests/core.cmake` - `runner.profile` and `runner.profile.refusal` registration
- `tests/inventory/ci.txt` - the two new runner rows
- `tests/inventory/asan.txt` - the two new runner rows

## Decisions Made

- The reader is a structural scanner, not a general JSON parser: it walks balanced objects/arrays and strings so it can skip the 200 KB `agb-hle` profile, but it interprets only the depth-1 `bios_provider` key. Keys longer than the 32-byte comparison buffer are treated as non-matching rather than as parse errors.
- A missing `bios_provider` key, a non-string value, and any extraction failure all map to `bad-bios-provider`; only file-level failures get `profile-missing`/`profile-unreadable`. This preserves one stable refusal vocabulary for provider problems.
- The provider is copied into the result only after the grammar mirror accepts it; every refusal leaves the buffer empty so the claim writer emits `none` and the result remains valid.
- Fixtures with hostile bytes are generated by `runner_test profile-inputs` because CMake strings cannot carry a raw NUL; this keeps bad examples untracked.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed the key buffer overflow that refused the real profile**
- **Found during:** Task 2 (manual `--profile profiles/agb-hle.json` run)
- **Issue:** The key parser used a 32-byte capture buffer and failed on keys of 32+ characters; `direct_sound_fifo_capacity_bytes` made the real profile refuse with `bad-bios-provider`.
- **Fix:** Added a dedicated key parser that tolerates overflow (marks the key non-matching and keeps scanning) while still rejecting escapes and control bytes.
- **Files modified:** `runner/run.c`
- **Verification:** `--profile profiles/agb-hle.json` now reports `hle:cpuset`; `runner.profile` passes.
- **Committed in:** `af796d4` (Task 2 commit)

**2. [Rule 3 - Blocking] Restored the unreadable fixture with `chmod`, not `file(CHMOD)`**
- **Found during:** Task 3 (`runner.profile.refusal` first run)
- **Issue:** CMake `file(CHMOD)` refuses to operate on a write-only file ("file does not exist"), so the restore step could not run and the test aborted.
- **Fix:** Set the fixture write-only with `file(CHMOD ... PERMISSIONS OWNER_WRITE)` and restore with `execute_process(COMMAND chmod u+rw ...)`.
- **Files modified:** `tests/gates/runner_case.cmake`
- **Verification:** `runner.profile.refusal` passes and the fixture is restored.
- **Committed in:** `7a1808a` (Task 3 commit)

---

**Total deviations:** 2 auto-fixed (1 bug, 1 blocking)
**Impact on plan:** Both were necessary for the reader to accept the real profile and for the unreadable control to run; no scope change. The in-process control uses `chmod(path, 0)` directly rather than the CMake write-only mode, which is equivalent for read refusal.

## Issues Encountered

- The first reader cut stored keys in a 32-byte buffer and failed on the real profile's longer keys; the overflow-tolerant key parser resolved it (see Deviation 1).
- Task 2 carries `tdd="true"`, but the plan places the profile tests in Task 3. The implementation commit (`af796d4`) and the control commit (`7a1808a`) are separate atomic commits; the Task 3 matrix proves the Task 2 behavior at both the in-process and CLI seams.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- `--profile profiles/agb-hle.json` reports `"bios_provider":"hle:cpuset"`; no flag reports `"none"` with the unchanged claim prefix.
- `runner.profile`, `runner.profile.refusal`, `runner.unit`, `runner.result_contract`, `runner.relocation`, and `result.pos.bios_provider_forms` all pass; the full `^runner\.` selector passes 67/67 (one diagnostics test skipped by design).
- The profile/contract/HLE selector passes 64/64 after the change.
- Phase 46 can consume the validated `hle:cpuset` provider; Phase 47 owns copying the profile into the installed-consumer sandbox and invoking the installed binary with `--profile`.
- The closed registry remains `cpuset`-only; no Nintendo BIOS bytes, BIOS file, or private content were added.

## Self-Check: PASSED

- `runner/run.h`, `runner/main.c`, `runner/run.c`, `runner/result.c`, `tests/gates/runner_case.cmake`, `tests/runner_test.c`, `tests/core.cmake`, and both inventory files exist with the expected symbols.
- `git diff --exit-code -- profiles/agb.json` is empty (byte-identical).
- Commits `821ee78`, `af796d4`, and `7a1808a` are ancestors of HEAD.
- `ctest -R '^runner\.'` passes 67/67; `ctest -R '^runner\.profile'` passes; `result.pos.bios_provider_forms` passes.

---
*Phase: 45-authority-service-identity-and-profile-contract*
*Completed: 2026-12-09*
