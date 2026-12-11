---
phase: 50-contract-registry-profile-and-hle-boot-state
plan: 02
subsystem: hle-registry
tags: [hle, registry, cmake-gate, parity, mask-bits, irq]

# Dependency graph
requires:
  - phase: 50-contract-registry-profile-and-hle-boot-state
    plan: 01
    provides: registry schema /2, five-field C table, planner tags, named not-implemented stop
provides:
  - six-service closed registry with halt, intrwait, vblankintrwait, and irq
  - six-row per-service CMake pin table and bad-kind/irq-with-swi/swi-missing-swi controls
  - mask bits 2-5 and a six-bit GBL_HLE_SERVICE_MASK_ALL
  - parity gate pinned to kind, planner, and per-service mask bits
affects: [50-03, 50-04, 50-05, 50-06, 52]

actuals:
  tokens: 3360
  tasks: 2
  commits: 2

tech-stack:
  added: []
  patterns:
    - per-service pin table keyed by name with an explicit kind
    - irq row excluded from the SWI lookup by GBL_HLE_NO_SWI

key-files:
  created: []
  modified:
    - contracts/hle-services.json
    - cmake/CheckHleServices.cmake
    - src/hle_services.h
    - include/gamebloke/gamebloke.h
    - tests/gates/hle_case.cmake
    - tests/gates/test_hle_parity.py
    - tests/gates.cmake
    - tests/inventory/ci.txt
    - tests/inventory/hygiene.txt

key-decisions:
  - "The closed set is six services; irq is kind irq with no SWI and no encodings, and GBL_HLE_NO_SWI keeps it out of the SWI lookup."
  - "Mask bits 2-5 are halt, intrwait, vblankintrwait, and irq; GBL_HLE_SERVICE_MASK_ALL is six bits."
  - "The parity gate pins the full mask-bit order and adds irq-with-SWI and irq kind-drift controls."

patterns-established:
  - "A pinned irq row carries `-` in the swi/thumb/arm columns so every row keeps six columns."

requirements-completed: [HLE-11]

coverage:
  - id: D1
    description: "The closed registry declares six services with explicit kind; the gate refuses bad-kind, irq-with-swi, and swi-missing-swi, and the mask exposes bits 2-5."
    requirement: HLE-11
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^(hle\\.(lint|pos\\.copy|nc\\.(bad_kind|irq_with_swi|swi_missing_swi))|gates\\.hle\\.parity\\.unit)$'"
        status: pass
    human_judgment: false
  - id: D2
    description: "The parity gate pins kind, planner tag, and each service's mask bit, and fails on kind, planner, mask-bit, missing/extra row, and irq-with-SWI drift."
    requirement: HLE-11
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^(gates\\.hle\\.parity\\.unit|hle\\.lint|cpu\\.hle|hle\\.determinism)$'"
        status: pass
    human_judgment: false

duration: 9min
completed: 2026-12-10
status: complete
---

# Phase 50 Plan 02: Contract Registry Profile and HLE Boot State Summary

**Six-service closed HLE registry with explicit kind, irq kept out of the SWI lookup, and a parity gate that pins kind, planner, and per-service mask bits**

## Performance

- **Duration:** 9 min
- **Started:** 2026-12-10T06:20:00Z
- **Completed:** 2026-12-10T06:28:01Z
- **Tasks:** 2
- **Files modified:** 9

## Accomplishments

- Closed `contracts/hle-services.json` at six services: `cpuset`, `cpufastset`, `halt` (SWI 0x02), `intrwait` (0x04), `vblankintrwait` (0x05), and `irq` (`kind: "irq"`, no SWI, no encodings, `handler_pointer` and `zero_handler_policy`).
- Extended the per-service CMake pin table to six rows and kept the kind branch: SWI rows require a number and both encodings, the irq row refuses a SWI and skips encoding checks.
- Added `GBL_HLE_SERVICE_HALT`, `INTRWAIT`, `VBLANKINTRWAIT`, and `IRQ` (bits 2-5) and extended `GBL_HLE_SERVICE_MASK_ALL` to all six bits.
- Added `bad_kind`, `irq_with_swi`, and `swi_missing_swi` controls, registered them, and added sorted rows to both inventories.
- Finalized the parity gate: full mask-bit order, cpuset-only planner, and new halt/irq mask drift, irq-with-SWI, and irq kind-drift controls.

## Task Commits

1. **Task 1: Expand to the full six-service closed set with kind validation** — `5c115108` (feat)
2. **Task 2: Finalize the parity gate for kind, planner, and per-service mask bits** — `b3968518` (test)

## Files Created/Modified

- `contracts/hle-services.json` — added halt, intrwait, vblankintrwait, and irq entries.
- `cmake/CheckHleServices.cmake` — six-name closed set and six-row pin table.
- `src/hle_services.h` — six-row `GBL_HLE_SERVICE_TABLE`; irq uses `GBL_HLE_NO_SWI`.
- `include/gamebloke/gamebloke.h` — mask bits 2-5 and six-bit `MASK_ALL`.
- `tests/gates/hle_case.cmake` — six-entry positives and the three kind controls.
- `tests/gates/test_hle_parity.py` — six-service mask-bit pins and new drift controls.
- `tests/gates.cmake` — registered the three new controls.
- `tests/inventory/ci.txt`, `tests/inventory/hygiene.txt` — sorted `hle.nc.*` rows.

## Decisions Made

- The irq row has no SWI and no encodings; `GBL_HLE_NO_SWI` makes the SWI lookup skip it, so it can never map a guest SWI to the IRQ mask bit.
- The three new SWI services use planner `none`, so a guest call takes the named `hle-service-not-implemented` stop rather than the CpuSet planner.
- The parity gate keeps the existing cpuset r3 checks and adds per-service drift controls.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Verification

- Task 1 verify: `cmake --build --preset ci` succeeded; focused ctest — 6/6 passed (`hle.lint`, `hle.pos.copy`, `hle.nc.bad_kind`, `hle.nc.irq_with_swi`, `hle.nc.swi_missing_swi`, `gates.hle.parity.unit`).
- Task 2 verify: focused ctest — 9/9 passed (the four named targets plus five matched timer/time tests).
- Canonical `cmake --workflow --preset ci` is green: 1326 JUnit cases, 0 failures; the post `inventory.junit` step passed (`expected 1326, ran 600, skipped 726 (allowed 726)`).
- `profiles/agb.json` and `profiles/agb-hle.json` were not touched; the mask-0 no-BIOS path and the CpuSet path are structurally unchanged.

## Next Phase Readiness

- The six-service registry, mask constants, and parity gate are in place for the runner provider-list parser in 50-03 and the profile v2 work in 50-04.
- The `irq` row and `GBL_HLE_NO_SWI` shape are supported by the validator and parity gate, ready for the Phase 51 trampoline.

---
*Phase: 50-contract-registry-profile-and-hle-boot-state*
*Completed: 2026-12-10*

## Self-Check: PASSED

- All nine plan files and this SUMMARY exist.
- Task commits `5c115108` and `b3968518` are ancestors of HEAD.
- Full `cmake --workflow --preset ci` passed with 0 JUnit failures and a passing inventory post step.
