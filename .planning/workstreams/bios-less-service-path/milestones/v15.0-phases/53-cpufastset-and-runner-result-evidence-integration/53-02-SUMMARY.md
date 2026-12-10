---
phase: 53-cpufastset-and-runner-result-evidence-integration
plan: 02
subsystem: cpu/hle
tags: [hle, cpufastset, cpuset, contract, evidence, docs]

# Dependency graph
requires:
  - phase: 53-cpufastset-and-runner-result-evidence-integration
    plan: 01
    provides: CpuFastSet planner/executor, guard stop, and hle.cpufastset selector
provides:
  - success-path CpuFastSet behavior matrix (rounding, overshoot, fill, bit-26, CpuSet isolation)
  - implemented cpufastset parameters, guard, and return contract
  - implemented profile and evidence narrative
affects: [53-03, 53-04]

actuals:
  tokens: 3240
  tasks: 2
  commits: 2
plan_head_before: 7af44cde9e9fb9ffb084bd85605f6b2a623cbcf2
plan_head_after: cda31bfe8c8531ca44cd77535f206526e99b3f07

tech-stack:
  added: []
  patterns:
    - Success-path decode matrix seeded beyond the logical destination to observe the rounded overshoot
    - Contract prose mirrors the implemented planner while the pinned identity fields stay unchanged

key-files:
  created: []
  modified:
    - tests/cpu_test.c
    - contracts/hle-services.json
    - docs/profile-agb-hle.md
    - docs/evidence-contract.md

key-decisions:
  - "The count-12 copy test seeds sixteen source words and asserts the full sixteen-word rounded write, making the documented four-word overshoot observable"
  - "The bit-26 test uses the same count-1 copy with bit 26 set and asserts the identical eight-word transfer and 20-cycle charge"
  - "The CpuSet isolation test seeds a word past the count-2 destination and asserts it is untouched, proving the CpuFastSet decode did not leak"
  - "The contract keeps name, kind, swi, encodings, identity_basis, identity_sources, and evidence_ceiling pinned; only parameters, guard, and return describe implemented behavior"

requirements-completed: [HLE-21]

coverage:
  - id: D1
    description: "CpuFastSet success-path matrix proves rounded copy/fill, the documented overshoot, bit-26 indifference, and CpuSet isolation"
    requirement: HLE-21
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#hle.cpufastset (41/41)"
        status: pass
    human_judgment: false
  - id: D2
    description: "The cpufastset contract and profile/evidence docs describe the implemented decode, guard, register policy, and overshoot without overclaiming"
    requirement: HLE-21
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R hle\\.lint|gates\\.hle\\.parity\\.unit|profile\\.lint\\.agb-hle|gates\\.phase49\\.evidence\\.unit (4/4)"
        status: pass
    human_judgment: false

duration: 2 min
completed: 2026-12-10
status: complete
---

# Phase 53 Plan 02: CpuFastSet Behavior Matrix and Service Contract Summary

**CpuFastSet's rounded copy/fill, overshoot, bit-26 indifference, and CpuSet isolation are proven in 41 assertions, and the contract and docs now describe exactly that implemented service.**

## Performance

- **Duration:** 2 min
- **Started:** 2026-12-10T14:24:29Z
- **Completed:** 2026-12-10T14:26:31Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- Added four success-path tests to `hle.cpufastset`: a count-12 copy that writes sixteen words (four-word overshoot) for 36 cycles, a fill count 1 that replicates one word across eight rounded words for 20 cycles, a bit-26-set copy that proves bit 26 is not a datasize bit, and a CpuSet count-2 control that still copies exactly two words, charges 8 cycles, and pins `r3 = 0x170`.
- Updated the `hle.cpufastset` group to its exact emitted count of 41 assertions.
- Recorded the implemented `cpufastset` contract: parameters (21-bit count, bit-24 fill, bit-26 ignored), guard (rounded 32-bit-wrapped span below `0x02000000`, count-0 abort, refusal sets Z and writes nothing), and return (8-word rounding with up to seven words of documented overshoot, r0/r1 advance to the rounded end, r2 preserved, r3 unspecified).
- Rewrote the profile BIOS-provider narrative for the implemented service and named `cpuset`/`cpufastset` copy/fill in the evidence contract, preserving the pinned service-list sentence and every non-claim.

## Task Commits

Each task was committed atomically:

1. **Task 1: Rounded copy/fill, overshoot, bit-26, and CpuSet-isolation tests** - `b2360b24` (test)
2. **Task 2: Implemented CpuFastSet contract and profile/evidence narrative** - `cda31bfe` (docs)

**Plan metadata:** `SUMMARY commit` (docs: complete plan)

## Files Created/Modified

- `tests/cpu_test.c` - four success-path tests, the four group-array entries, and `hle.cpufastset` 26u -> 41u
- `contracts/hle-services.json` - cpufastset `parameters`, `guard`, and implemented `return`; identity fields unchanged
- `docs/profile-agb-hle.md` - implemented CpuFastSet narrative; pinned `hle.services` sentence and non-claims preserved
- `docs/evidence-contract.md` - authored-HLE sentence now names `cpuset`/`cpufastset` copy/fill

## Decisions Made

- The overshoot test seeds sixteen source words and asserts all sixteen destination words, so the documented four-word overshoot (count 12 rounds to 16) is observed rather than inferred.
- The bit-26 test reuses the count-1 copy shape with bit 26 set, so any datasize path would produce a different width and fail.
- The CpuSet isolation test seeds `iwram[0x28]` beyond the count-2 destination and asserts it is unchanged, proving the new decode did not leak into CpuSet.
- The contract describes only implemented behavior; the pinned identity, encoding, and evidence-ceiling fields are untouched.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The CpuFastSet success-path matrix and the implemented contract/docs are in place for Plans 03-04 to add the owned synthetic ROM, runner evidence, and relocation check.
- CpuSet remains byte-identical: `hle` (86/86) and `hle.determinism` pass, and the four contract/docs gates pass.
- The full `cmake --workflow --preset ci` lane remains the wave-merge/phase-gate check, not a per-task gate.

## Self-Check: PASSED
