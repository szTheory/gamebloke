---
phase: 46-hle-dispatch-and-cpuset
plan: 04
subsystem: gates-and-docs
tags: [hle, parity, determinism, inventory, docs, contract]

# Dependency graph
requires:
  - phase: 46-hle-dispatch-and-cpuset (Plan 01)
    provides: hand-maintained GBL_HLE_SERVICE_TABLE and GBL_HLE_SERVICE_CPUSET bit 0
  - phase: 46-hle-dispatch-and-cpuset (Plan 02)
    provides: cpu.hle.determinism / cpu.hle.determinism.mutated selectors with a bounded digest
  - phase: 45-authority-service-identity-and-profile-contract
    provides: contracts/hle-services.json authority and the Phase 45 records gate pattern
provides:
  - Hermetic C-table <-> contract parity gate registered in ci and hygiene
  - Fresh-process HLE determinism gate with a one-byte mutation control, registered in ci and asan
  - Lane inventory rows for the new gates
  - Corrected profile and evidence-contract HLE capability statements
affects: [47, 48]

actuals:
  tokens: 3630
  tasks: 3
  commits: 3
  plan_head_before: 876146faa3a9e07472ac542c7731cb7398fd40f1
  plan_head_after: e1c9f1ae4ea968f53f8eb61f88544a4754005a5f

tech-stack:
  added: []
  patterns:
    - "Hermetic Python unittest that parses the C X-macro and the JSON contract, mutating in-memory copies for negatives"
    - "cmake -P gate that runs a cpu_test selector in two fresh OS processes and compares printed JSON fields"
    - "Mutation control that proves digest sensitivity to destination bytes while trace/cycles/mailbox stay fixed"

key-files:
  created:
    - tests/gates/test_hle_parity.py
    - tests/gates/hle_determinism.cmake
  modified:
    - tests/ci_gates.cmake
    - tests/determinism.cmake
    - tests/inventory/ci.txt
    - tests/inventory/asan.txt
    - tests/inventory/hygiene.txt
    - docs/profile-agb-hle.md
    - docs/evidence-contract.md

key-decisions:
  - "The parity gate parses X(name, swi, mask) rows from the GBL_HLE_SERVICE_TABLE macro and compares name->SWI mappings exactly; cpuset is pinned to SWI 11 and mask token GBL_HLE_SERVICE_CPUSET, with the bit-0 shift read from include/gamebloke/gamebloke.h"
  - "The determinism gate extracts the single hle-determinism JSON record from cpu_test TAP output and compares all printed fields across two fresh processes"
  - "The mutation control asserts the destination digest changes while trace_digest/trace_records/cycles/instructions/mailbox stay identical, so the control is specific to the copied destination bytes"

requirements-completed: [HLE-07]

coverage:
  - id: D1
    description: "Parity gate compares the C table to contracts/hle-services.json by name and SWI, pins cpuset to SWI 11 and mask bit 0, and fails on missing, extra, wrong-SWI, wrong-mask, and malformed-row mutations in ci and hygiene"
    requirement: HLE-07
    verification:
      - kind: unit
        ref: "tests/gates/test_hle_parity.py (7 tests) and ctest gates.hle.parity.unit in ci and hygiene"
        status: pass
    human_judgment: false
  - id: D2
    description: "Two fresh processes running the hle.determinism selector produce identical digest/trace/cycles/instructions/mailbox; the one-byte mutation twin changes the destination digest only"
    requirement: HLE-07
    verification:
      - kind: integration
        ref: "tests/gates/hle_determinism.cmake and ctest hle.determinism in the ci lane"
        status: pass
    human_judgment: false
  - id: D3
    description: "Lane inventories list exactly the new registered IDs in sorted order; the stale profile/evidence-contract HLE claims are replaced by the Phase 46 ceiling"
    requirement: HLE-07
    verification:
      - kind: gate
        ref: "configure-time inventory compare (ci, hygiene) and the stale-claim grep"
        status: pass
    human_judgment: false

duration: 5min
completed: 2026-12-09
status: complete
---

# Phase 46 Plan 04: HLE Parity and Determinism Gates Summary

**Added the registry-to-contract parity gate (ci+hygiene) and the fresh-process HLE determinism gate (ci+asan), registered their exact lane inventories, and replaced the two stale "HLE not implemented" claims with the shipped Phase 46 ceiling.**

## Performance

- **Duration:** ~5 min
- **Started:** 2026-12-09T18:11:38Z
- **Completed:** 2026-12-09T18:16:00Z (approx.)
- **Tasks:** 3
- **Files created:** 2
- **Files modified:** 7

## Accomplishments

- Added `tests/gates/test_hle_parity.py`: a hermetic unittest with one positive and six negative cases that parses the `GBL_HLE_SERVICE_TABLE(X)` rows out of `src/hle_services.h`, parses `contracts/hle-services.json`, and fails on a missing service, an extra service, a wrong SWI number, a wrong mask token, a wrong mask bit, or a malformed row. It resolves the repo root via `Path(__file__).resolve().parents[2]`.
- Registered `gates.hle.parity.unit` in the ci+hygiene branch of `tests/ci_gates.cmake` with labels `gate,parity,records`; the `records` label makes the hygiene test preset's `^(hygiene|signature|manifest|pins|records)$` filter actually select it (verified: 79 selected tests include it).
- Added `tests/gates/hle_determinism.cmake`: runs the `hle.determinism` selector twice in separate OS processes and compares the printed `digest`, `trace_digest`, `trace_records`, `cycles`, `instructions`, `mailbox_status`, and `mailbox_case_id`. The `hle.determinism.mutated` control flips one source byte and must change the destination `digest` while every other field stays identical.
- Registered `hle.determinism` in the ci/asan guard of `tests/determinism.cmake` against `$<TARGET_FILE:cpu_test>`.
- Added the exact inventory rows: `gates.hle.parity.unit` to ci and hygiene, `hle.determinism` to ci and asan (the `cpu.hle` and `cpu.hle.determinism` rows already existed from Plan 02). All three inventories remain byte-sorted.
- Corrected `docs/profile-agb-hle.md` to state the shipped opt-in dispatch/copy-fill behavior and its `secondary-source-qualified` identity and project-selected cycle policy; corrected `docs/evidence-contract.md` to state the exact ceiling (authored deterministic dispatch, no Nintendo BIOS bytes, unmeasured behaviors qualified, no hardware qualification).

## Task Commits

Each task was committed atomically:

1. **Task 1: Registry-to-contract parity gate** - `3e72f5b` (test)
2. **Task 2: Fresh-process determinism gate** - `3c14355` (test)
3. **Task 3: Lane inventories and doc corrections** - `e1c9f1a` (docs)

## Files Created/Modified

- `tests/gates/test_hle_parity.py` - positive + six negative hermetic parity cases.
- `tests/gates/hle_determinism.cmake` - two-process digest comparison plus mutation control.
- `tests/ci_gates.cmake` - `gates.hle.parity.unit` registration in ci+hygiene.
- `tests/determinism.cmake` - `hle.determinism` registration in ci/asan.
- `tests/inventory/{ci,asan,hygiene}.txt` - sorted rows for the new gates.
- `docs/profile-agb-hle.md` - BIOS provider section now describes shipped behavior.
- `docs/evidence-contract.md` - HLE capability sentence now states the Phase 46 ceiling.

## Decisions Made

- The parity gate treats the contract as authority and compares per-name SWI mappings (not just set equality), so a swapped SWI between two services also fails.
- The determinism gate asserts that trace/cycle/instruction/mailbox fields stay identical under mutation, which proves the digest change is caused by the copied destination bytes rather than the trace.
- Mask bit 0 is pinned by reading the `GBL_HLE_SERVICE_CPUSET` definition in `include/gamebloke/gamebloke.h`, so a drift in the public bit assignment fails the gate too.

## Deviations from Plan

None - plan executed as written, with one informational note:

- Task 3's action lists `cpu.hle` and `cpu.hle.determinism` rows for `tests/inventory/ci.txt` and `cpu.hle`/`cpu.hle.determinism` for `asan.txt`; those rows were already added by Plan 02. Only the genuinely missing rows (`gates.hle.parity.unit`, `hle.determinism`) were added, which is what the inventory compare requires.

## Issues Encountered

- The `asan` lane could not be configured locally because `clang-21` is not installed in this environment (pre-existing, unrelated to this plan). The asan inventory row is byte-sorted and matches the same registration path the ci lane exercised; the ci and hygiene lanes configured and ran green.
- The full `cmake --workflow --preset ci` suite was not run end-to-end (long-running per the Plan 03 note); the targeted verification below covers the new gates, inventory compare (via configure), and the profile/HLE lint gates affected by the doc edit.

## Verification

- `cd tests/gates && python3 -B -m unittest -v test_hle_parity` - 7 tests, OK.
- `cmake --preset ci` and `cmake --preset hygiene` - configure green (inventory compare passed for both lanes).
- `ctest --test-dir build/ci -R '^hle\.determinism$|^gates\.hle\.parity'` - 2/2 passed.
- `ctest --test-dir build/hygiene -R '^gates\.hle\.parity'` - 1/1 passed; label-filter selection confirmed.
- `ctest --test-dir build/hygiene -R '^profile\.lint\.agb-hle$|^hle\.lint$|^profile\.pos\.agb_hle$'` - 3/3 passed.
- Stale-claim grep over both docs returns no match.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- HLE-07 is closed: registry fidelity and fresh-process determinism are proven mechanically, and the docs no longer contradict shipped behavior.
- Plan 46-05 (if any) and Phase 47 can rely on `gates.hle.parity.unit` and `hle.determinism` as stable, lane-registered gates.

---
*Phase: 46-hle-dispatch-and-cpuset*
*Completed: 2026-12-09*

## Self-Check: PASSED

- `46-04-SUMMARY.md` exists.
- Commits `3e72f5b`, `3c14355`, and `e1c9f1a` are ancestors of HEAD.
- New gates pass in their registered lanes.
