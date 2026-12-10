---
phase: 53-cpufastset-and-runner-result-evidence-integration
plan: 03
subsystem: cpu/hle
tags: [hle, cpufastset, fixture, runner, evidence, ci]

# Dependency graph
requires:
  - phase: 53-cpufastset-and-runner-result-evidence-integration
    plan: 01
    provides: CpuFastSet planner/executor and guard stop
  - phase: 53-cpufastset-and-runner-result-evidence-integration
    plan: 02
    provides: CpuFastSet behavior matrix and implemented service contract
provides:
  - owned-hle-cpufastset.gba generated from the owned fixture generator
  - synthetic-control-hle-cpufastset fixture-index row with owned-synthetic provenance
  - hle.runner.cpufastset PASS and mask-0 control gate
  - cpu.hle.cpufastset and hle.runner.cpufastset registration, inventory, and evidence rows
affects: [53-04]

actuals:
  tokens: 4092
  tasks: 2
  commits: 2
plan_head_before: dd90bae053b303c72773eb04c99a0671b5ec812d
plan_head_after: 518b620fc1a7a2470b3ec0775eb6170a8c1288ae

tech-stack:
  added: []
  patterns:
    - Owned synthetic ARM ROM that verifies rounded-count copy and fill in guest before the PASS mailbox
    - Cloned CpuSet evidence chain (generator to index to runner gate to inventory/manifest) with a mask-0 control

key-files:
  created:
    - tests/gates/hle_runner_cpufastset.cmake
  modified:
    - tests/fixtures/instruction_image.c
    - CMakeLists.txt
    - cmake/GenerateFixtureIndex.cmake
    - tests/core.cmake
    - tests/inventory/ci.txt
    - contracts/hle-evidence.json

key-decisions:
  - "The owned ROM uses a count of 1 so the eight-word rounding is exercised end to end; the guest verifies destination word 0 and the rounded word 7 for both copy and fill"
  - "CpuFastSet source data lives at 0x1E0 (not the CpuSet 0x1B8) because the 0x138..0x1B7 budget cannot hold two SWIs, four comparisons, and their literals"
  - "The runner gate proves PASS/guest-mailbox-pass with case 4802 under agb-hle and the no-bios-swi mask-0 control on the same ROM"
  - "The evidence manifest keeps its single fixture object; only the two check ids are added, consistent with Phase 52"

requirements-completed: [HLE-22]

coverage:
  - id: D1
    description: "An owned synthetic CpuFastSet ROM exercises SWI 0x0C copy and fill with a rounded count and is published with owned-synthetic fixture-index provenance"
    requirement: HLE-22
    verification:
      - kind: integration
        ref: "cmake --build build/ci --target gbl_owned_instruction_images gbl_fixture_indexes; test -f build/ci/generated/fixtures/owned-hle-cpufastset.gba"
        status: pass
    human_judgment: false
  - id: D2
    description: "The runner gate reports PASS/guest-mailbox-pass with case 4802 under agb-hle and stops no-bios-swi with no profile"
    requirement: HLE-22
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R hle\\.runner\\.cpufastset"
        status: pass
    human_judgment: false
  - id: D3
    description: "cpu.hle.cpufastset and hle.runner.cpufastset are registered, sorted, and reconciled between the CI inventory and the evidence manifest"
    requirement: HLE-22
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R gates\\.hle\\.evidence\\.unit"
        status: pass
    human_judgment: false

duration: 4 min
completed: 2026-12-10
status: complete
---

# Phase 53 Plan 03: CpuFastSet Owned ROM and Runner Evidence Summary

**An owned synthetic CpuFastSet ROM proves SWI 0x0C copy/fill through the real control runner under `agb-hle` with a `no-bios-swi` mask-0 control, and both check ids are reconciled in public CI.**

## Performance

- **Duration:** 4 min
- **Started:** 2026-12-10T14:29:12Z
- **Completed:** 2026-12-10T14:32:49Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- Added `make_hle_cpufastset_image` to `tests/fixtures/instruction_image.c`: an ARM-only guest that runs SWI 0x0C copy (count 1, rounded to eight words) and fill (count 1, fixed word at `0x1E4`), verifies destination word 0 and word 7 in guest, and reaches the five-word PASS mailbox with case id 4802.
- Emitted `owned-hle-cpufastset.gba`, listed it in `GBL_OWNED_FIXTURE_NAMES`, and passed `GBL_CONTROL_HLE_CPUFASTSET_IMAGE` into the fixture index.
- Extended `cmake/GenerateFixtureIndex.cmake` to detect the new image, publish `synthetic-control-hle-cpufastset`, set its generated source path, and add its control check pair with the default `LicenseRef-Gamebloke-Synthetic-Control` provenance.
- Added `tests/gates/hle_runner_cpufastset.cmake`: the ROM runs PASS/guest-mailbox-pass with the full provider and case 4802 under `profiles/agb-hle.json`, and the same ROM with no profile stops `GUEST_STOP`/`no-bios-swi`.
- Registered `hle.cpufastset` in the CPU selector and `hle.runner.cpufastset` in CTest, added both sorted inventory rows, and reconciled both check ids in `contracts/hle-evidence.json`.

## Task Commits

Each task was committed atomically:

1. **Task 1: Owned CpuFastSet ROM and fixture-index control row** - `dd2e7593` (feat)
2. **Task 2: Runner gate, selector registration, inventory, and evidence manifest** - `518b620f` (test)

**Plan metadata:** `SUMMARY commit` (docs: complete plan)

## Files Created/Modified

- `tests/fixtures/instruction_image.c` - `HLE_CPUFASTSET_*` offsets, `make_hle_cpufastset_image`, and the `generate_all` emission
- `CMakeLists.txt` - `owned-hle-cpufastset.gba` fixture name and `GBL_CONTROL_HLE_CPUFASTSET_IMAGE`
- `cmake/GenerateFixtureIndex.cmake` - detect, `control_ids`, control branch, and `control_checks` pair
- `tests/gates/hle_runner_cpufastset.cmake` - PASS and mask-0 control gate (new)
- `tests/core.cmake` - `hle.cpufastset` selector and `hle.runner.cpufastset` CTest registration
- `tests/inventory/ci.txt` - `cpu.hle.cpufastset` and `hle.runner.cpufastset` sorted rows
- `contracts/hle-evidence.json` - `cpu.hle.cpufastset` and `hle.runner.cpufastset` check ids

## Decisions Made

- The count is 1 so the eight-word rounding is exercised through the real runner; the guest checks word 0 and the rounded word 7, which is where a decode that ignored rounding would diverge.
- CpuFastSet data was placed at `0x1E0` rather than reusing CpuSet's `0x1B8`; the `0x138..0x1B7` budget is only 32 words and cannot hold two SWIs plus four comparisons and their literals.
- The gate names only the PASS and mask-0 controls; the count-0 and guard stops stay covered by the `hle.cpufastset` unit selector, as the plan directs.
- The manifest keeps its single `fixture` object and adds only the two check ids, consistent with the Phase 52 `cpu.hle.wait` addition.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- `inventory.junit` fails when run standalone because it is a `post`-labeled step that reads the `junit.xml` written by the main ctest run ("expected 1332, ran 0"). It is not part of this plan's verify command; the configure-time inventory compare and `gates.hle.evidence.unit` both pass, confirming the new rows are sorted and reconciled.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 53-04 can extend `runner_relocation.cmake` to re-run `owned-hle-cpufastset.gba` through the installed/moved runner and assert the same provider and case 4802.
- The owned ROM runs 443 cycles under a 1000-cycle budget, so the relocation gate has ample headroom.
- The full `cmake --workflow --preset ci` lane remains the wave-merge/phase-gate check, not a per-task gate.

## Self-Check: PASSED
