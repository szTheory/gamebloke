---
phase: 50-contract-registry-profile-and-hle-boot-state
plan: 03
subsystem: hle-runner
tags: [hle, runner, provider-list, refusal, mask-zero, differential]

# Dependency graph
requires:
  - phase: 50-contract-registry-profile-and-hle-boot-state
    plan: 02
    provides: six-service closed registry, per-service mask bits, and the named not-implemented stop
provides:
  - status-returning bounded provider-list parser mapping names to mask bits
  - unknown/malformed/too-many provider refusal before guest execution
  - runner-observable hle-service-not-implemented stop for cpufastset
  - multi-token, duplicate-token, and boundary-refusal integration controls
  - no-profile versus bios_provider none byte-identity differential
affects: [50-04, 50-05, 50-06, 51, 52, 53, 54]

actuals:
  tokens: 7159
  tasks: 3
  commits: 3

tech-stack:
  added: []
  patterns:
    - two-pass bounded parser: validate token shape/count, then resolve names in the closed table
    - status enum plus mask_out for host-test seams instead of a bare return value

key-files:
  created: []
  modified:
    - runner/run.c
    - runner/run.h
    - tests/runner_test.c
    - tests/gates/hle_runner.cmake
    - tests/gates/runner_case.cmake

key-decisions:
  - "The parser validates the comma list's shape and token count in a first pass, then resolves names in a second pass, so an over-six-token list is TOO_MANY even when a name is unknown."
  - "TOO_MANY shares the unknown-hle-service refusal code with UNKNOWN; MALFORMED uses malformed-hle-provider."
  - "Duplicate tokens are accepted idempotently by OR-ing the same mask bit, matching the profile grammar and closure."
  - "NULL/empty/non-hle: providers return OK with mask 0; a NULL mask_out is MALFORMED; on any non-OK status the mask stays 0."
  - "The old hle:unknown mask-0 dispatch and instruction-stop controls were replaced with none because an unknown token now refuses."
  - "The mask-0 differential compares trace bytes by SHA-256 over distinct per-run trace files."

patterns-established:
  - "A parser seam returns a status enum and writes the mask through an out-parameter; non-OK leaves the out-parameter at its zero value."
  - "A mask-0 differential runs the same fixture with no profile and with bios_provider none and compares status, reason, cycles, instructions, and trace bytes exactly."

requirements-completed: [HLE-12]

coverage:
  - id: D1
    description: "A bounded comma-separated hle: provider list maps each registered name to its mask bit, duplicate tokens are idempotent, and the six-name v2 list maps to MASK_ALL."
    requirement: HLE-12
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^runner\\.unit$'"
        status: pass
    human_judgment: false
  - id: D2
    description: "Unknown, malformed, and over-six-token providers refuse before execution with guest-not-executed and refused-before-run; a registered-but-unimplemented cpufastset SWI surfaces as hle-service-not-implemented."
    requirement: HLE-12
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^runner\\.unit$'"
        status: pass
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^hle\\.runner\\.cpuset$'"
        status: pass
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^runner\\.profile\\.refusal$'"
        status: pass
    human_judgment: false
  - id: D3
    description: "Multi-token and duplicate-token providers run as positives, and the 255-byte grammar boundary is refused as an unknown service."
    requirement: HLE-12
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^(runner\\.profile|hle\\.runner\\.cpuset)$'"
        status: pass
    human_judgment: false
  - id: D4
    description: "The no-profile and bios_provider none paths produce identical status, reason, cycles, instructions, and trace bytes."
    requirement: HLE-12
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^runner\\.profile$'"
        status: pass
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^hle\\.determinism$'"
        status: pass
    human_judgment: false

duration: 6min
completed: 2026-12-10
status: complete
---

# Phase 50 Plan 03: Contract Registry Profile and HLE Boot State Summary

**Bounded HLE provider-list parser with pre-run refusal of unknown or malformed tokens, idempotent duplicate handling, and a byte-identical mask-0 differential**

## Performance

- **Duration:** 6 min
- **Started:** 2026-12-10T06:32:07Z
- **Completed:** 2026-12-10T06:38:33Z
- **Tasks:** 3
- **Files modified:** 5

## Accomplishments

- Replaced the exact `hle:cpuset` compare with `gbl_runner_hle_mask_from_provider(provider, mask_out)` returning `OK`, `UNKNOWN`, `MALFORMED`, or `TOO_MANY`, backed by the closed `GBL_HLE_SERVICE_TABLE`.
- Mapped a non-OK parser status to `GBL_RUNNER_REFUSED` with `malformed-hle-provider` or `unknown-hle-service`, `guest-not-executed`, and `refused-before-run` at the install site after ROM identity verification.
- Added the runner-level ARM `0xEF0C0000` (`hle:cpufastset`) instruction-stop case and the `hle-service-not-implemented` classifier row, proving the named stop reaches the runner.
- Added multi-token and duplicate-token positives plus unknown-token and 255-byte-boundary refusals across `runner.profile`, `runner.profile.refusal`, and `hle.runner.cpuset`.
- Added a no-profile versus `bios_provider: none` differential that compares status, reason, cycles, instructions, and trace bytes exactly.

## Task Commits

1. **Task 1: Bounded provider-list parser, runner token case, and a status-returning API** - `46aa290f` (feat)
2. **Task 2: Update integration controls for the parser** - `793c28bd` (test)
3. **Task 3: Mask-0 differential control and full runner lane** - `4a14ee5e` (test)

## Files Created/Modified

- `runner/run.c` - two-pass provider-list parser, name lookup over the closed table, and refusal mapping at the install site.
- `runner/run.h` - `gbl_runner_hle_provider_status` enum and the two-argument parser declaration.
- `tests/runner_test.c` - status/mask mapping cases, updated dispatch control, the cpufastset instruction-stop case, and the classifier matrix row.
- `tests/gates/hle_runner.cmake` - multi-token positive claim and unknown-token refusal.
- `tests/gates/runner_case.cmake` - multi-token and duplicate positives, 255-byte boundary refusal, and the mask-0 differential block.

## Decisions Made

- The parser validates token shape and count first, then resolves names. This makes `hle:a,b,c,d,e,f,g` a `TOO_MANY` refusal as specified, rather than an `UNKNOWN` hit on the first name.
- `TOO_MANY` shares the `unknown-hle-service` refusal code with `UNKNOWN`; `MALFORMED` uses `malformed-hle-provider`.
- Duplicate tokens are idempotent by OR-ing the same bit, matching the profile grammar and closure behavior.
- A NULL `mask_out` is `MALFORMED`; NULL, empty, and non-`hle:` providers return `OK` with mask 0 and no refusal.
- The mask-0 differential compares full trace bytes by SHA-256 instead of a loose field check.

## Deviations from Plan

### In-scope test-control adjustment

**1. Replaced the `hle:unknown` instruction-stop row with `none`**
- **Found during:** Task 1 (bounded provider parser)
- **Issue:** `gbl_test_instruction_stop_json` still carried a `hle:unknown` row expecting the mask-0 `no-bios-swi` path. With the new status API, `hle:unknown` returns `UNKNOWN`, so that row no longer describes valid parser behavior.
- **Fix:** Changed the row's provider to `none` (a grammar-valid mask-0 provider), preserving the no-BIOS coverage while the dispatch test now exercises the unknown-token refusal through the parser itself.
- **Files modified:** `tests/runner_test.c`
- **Verification:** `runner.unit` passes with both the cpufastset not-implemented case and the mask-0 no-BIOS case.
- **Committed in:** `46aa290f`

---

**Total deviations:** 1 in-scope test-control adjustment (no auto-fixed bugs).
**Impact on plan:** No scope creep; the adjustment is the direct consequence of HLE-12's refusal requirement (Pitfall 9).

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Verification

- Task 1 verify: `cmake --build --preset ci` succeeded; focused ctest 13/13 passed (`runner.unit`, `runner.profile.refusal`, `hle.runner.cpuset`, plus matched timer/time controls).
- Task 2 verify: focused ctest 14/14 passed (`runner.unit`, `runner.profile`, `runner.profile.refusal`, `hle.runner.cpuset`, plus matched timer/time controls).
- Task 3 verify: focused ctest 8/8 passed (`runner.profile`, `hle.runner.cpuset`, `hle.determinism`, plus matched timer/time controls).
- Canonical `cmake --workflow --preset ci` is green: 1326 JUnit cases, 0 failures, 0 errors, 726 allowed diagnostics skips; the post `inventory.junit` step passed.
- `profiles/agb.json` and `profiles/agb-hle.json` were not touched; the mask-0 no-BIOS path is structurally unchanged and proven byte-identical by the differential.

## Next Phase Readiness

- The runner now accepts the six-name v2 provider list without relaxing the closed registry, ready for the `agb-hle` profile v2 in 50-04.
- The `unknown-hle-service` and `malformed-hle-provider` refusal codes are stable and covered at both the parser and CLI boundaries.
- The mask-0 differential is in place for later phases to keep the no-BIOS path byte-identical.

---
*Phase: 50-contract-registry-profile-and-hle-boot-state*
*Completed: 2026-12-10*

## Self-Check: PASSED

- All five plan files and this SUMMARY exist.
- Task commits `46aa290f`, `793c28bd`, and `4a14ee5e` are ancestors of HEAD.
- Full `cmake --workflow --preset ci` passed with 0 JUnit failures and a passing inventory post step.
