---
phase: 50-contract-registry-profile-and-hle-boot-state
plan: 01
subsystem: hle-registry
tags: [hle, registry, cmake-gate, swi-dispatch, parity, tracer]

# Dependency graph
requires:
  - phase: 46-hle-cpuset-service
    provides: closed cpuset registry /1, CpuSet planner, mask-0 no-BIOS path
  - phase: 49-hle-evidence-manifest
    provides: evidence manifest and runner reason-token conventions
provides:
  - contracts/hle-services.json schema gamebloke.hle-services/2 with per-service kind
  - per-service CMake pin table (kind, SWI, encodings, identity sources)
  - five-field GBL_HLE_SERVICE_TABLE and planner-tag dispatch
  - GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED and runner token hle-service-not-implemented
  - parity gate coverage for kind, SWI, mask bit, and planner tag
affects: [50-02, 50-03, 50-04, 50-05, 50-06, 52]

actuals:
  tokens: 10250
  tasks: 1
  commits: 1

tech-stack:
  added: []
  patterns:
    - name-keyed CMake pin table for a closed registry
    - X-macro planner tag resolving dispatch identity
    - named terminal stop for registered-but-unimplemented services

key-files:
  created:
    - .planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/deferred-items.md
  modified:
    - contracts/hle-services.json
    - cmake/CheckHleServices.cmake
    - src/hle_services.h
    - include/gamebloke/gamebloke.h
    - src/cpu.c
    - runner/run.c
    - tests/cpu_test.c
    - tests/gates/hle_case.cmake
    - tests/gates/test_hle_parity.py
    - tests/gates/phase41_measure.py
    - tests/gates/test_phase41_measure.py

key-decisions:
  - "The registry schema is /2 with an explicit kind on every service; cpufastset is the tracer entry."
  - "The C table is five fields (name, kind, swi, mask_bit, planner); planner `none` takes a named stop, never the CpuSet planner."
  - "GBL_HLE_NO_SWI is UINT32_MAX and skips irq rows in the SWI lookup."
  - "Identity sources are pinned per service instead of one global cpuset pair."

patterns-established:
  - "Per-service registry pins: name|kind|swi|thumb|arm|sources rows validated by name."
  - "Planner-tag dispatch: only the cpuset row can reach gbl_cpu_hle_plan_cpuset."

requirements-completed: [HLE-11]

coverage:
  - id: D1
    description: "Registry schema /2 declares a kind per service and the cpuset/cpufastset tracer pair; the build gate accepts two entries and refuses schema /1."
    requirement: HLE-11
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^hle\\.(lint|pos\\.copy|nc\\.bad_schema)$'"
        status: pass
    human_judgment: false
  - id: D2
    description: "An SWI 0x0C under GBL_HLE_SERVICE_CPUFASTSET stops with GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED without CpuSet effects, while SWI 0x0B under cpuset still copies."
    requirement: HLE-11
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#test_hle_cpufastset_named_stop (ctest -R '^cpu\\.hle$')"
        status: pass
    human_judgment: false
  - id: D3
    description: "The C table, contract, and mask constants agree by name, kind, SWI, mask bit, and planner tag; the parity gate fails on drift."
    requirement: HLE-11
    verification:
      - kind: unit
        ref: "tests/gates/test_hle_parity.py#HleParityTests.test_real_table_matches_contract (ctest -R '^gates\\.hle\\.parity\\.unit$')"
        status: pass
    human_judgment: false

duration: 14min
completed: 2026-12-10
status: complete
---

# Phase 50 Plan 01: Contract Registry Profile and HLE Boot State Summary

**Closed HLE registry v2 with per-service kind, a cpufastset tracer, and a named hle-service-not-implemented stop that keeps CpuSet semantics off unimplemented services**

## Performance

- **Duration:** 14 min
- **Started:** 2026-12-10T06:04:42Z
- **Completed:** 2026-12-10T06:18:45Z
- **Tasks:** 1
- **Files modified:** 11

## Accomplishments

- Bumped `contracts/hle-services.json` to `gamebloke.hle-services/2`, added `kind` to every service, and registered `cpufastset` (SWI 0x0C, `DF0C` / `EF0C0000`) beside `cpuset`.
- Replaced the cpuset-only validator pins with a name-keyed table that validates kind, SWI, both encodings, and per-service identity sources, keeping the closed-set and `hle: ok (N entries)` contract.
- Extended `GBL_HLE_SERVICE_TABLE` to `X(name, kind, swi, mask_bit, planner)` and made `gbl_cpu_dispatch_swi` branch on the planner tag; `none` takes `GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED` instead of the CpuSet planner.
- Mapped the new stop to `GBL_RUN_REASON_GUEST_STOP` and the runner token `hle-service-not-implemented`.
- Extended the parity gate to kind, SWI, mask bit, and planner tag, and added `test_hle_cpufastset_named_stop` to `cpu.hle`.

## Task Commits

1. **Task 1: End-to-end cpufastset registration and named stop** — `8b7d9c93` (feat)

## Files Created/Modified

- `contracts/hle-services.json` — schema /2, per-service kind, cpufastset entry.
- `cmake/CheckHleServices.cmake` — name-keyed pin table; kind/SWI/encoding/identity validation; `bad-kind`, `swi-missing-swi`, `irq-with-swi` reason codes.
- `src/hle_services.h` — five-field table rows for cpuset and cpufastset.
- `include/gamebloke/gamebloke.h` — `GBL_HLE_SERVICE_CPUFASTSET`, extended `MASK_ALL`, `GBL_HLE_NO_SWI`, stop reason 19.
- `src/cpu.c` — planner enum/helper, kind-aware mask lookup, planner-tag dispatch, stop-result mapping.
- `runner/run.c` — `hle-service-not-implemented` reason token.
- `tests/cpu_test.c` — cpufastset named-stop assertion plus cpuset control; hle group count 86 → 95.
- `tests/gates/hle_case.cmake` — two-entry positives and schema `/1` bad-schema control.
- `tests/gates/test_hle_parity.py` — five-field parser, per-service mask/planner pins, kind and planner negatives.
- `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py` — stop-reason table and count synced to enum 19 (deviation).
- `.planning/phases/50-.../deferred-items.md` — pre-existing hygiene failure logged.

## Decisions Made

- `cpufastset` is registered with a `return` that states it is unimplemented and claims no register effects, so the contract does not assert CpuSet-like behavior.
- Identity sources are per-service pins; `cpufastset` pins `GBATEK BIOS Functions` and `GBA BIOS Reference, SWI 0x0C CpuFastSet`.
- The `irq` row shape (`GBL_HLE_NO_SWI`, no encodings) is supported by the validator now even though no `irq` entry exists yet, so 50-02 can add it without reworking the gate.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Synced the Phase 41 stop-reason table to enum value 19**
- **Found during:** Task 1 verification (`ctest --preset ci`)
- **Issue:** `tests/gates/test_phase41_measure.py::test_cpu_stop_table_equals_header` asserts the `gbl_cpu_stop_reason` enum has 19 members and matches `phase41_measure.CPU_STOP`; adding `GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED = 19` made it 20.
- **Fix:** Added index 19 to `CPU_STOP` and updated the expected count to 20.
- **Files modified:** `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py`
- **Verification:** `ctest -R '^gates\.phase41\.measure\.unit$'` passes.
- **Committed in:** `8b7d9c93`

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** The enum-adjacent parity table had to move with the new stop reason; no scope creep.

## Issues Encountered

- **Pre-existing `hygiene.tree` failure.** `cmake --workflow --preset ci` stops at `hygiene.tree` because `.planning/research/v15.0-first-visible-session/PITFALLS.md:666` contained an absolute home-directory path example (committed in `09261e7b`, untouched by this plan; since fixed in `d78ea00b`). Logged in `deferred-items.md` per the executor scope boundary. Excluding that one test, `ctest --preset ci -E '^hygiene\.tree$'` passes 1322/1322.
- **Symlinked REQUIREMENTS.md.** `gsd_run query requirements mark-complete` replaced the `.planning/REQUIREMENTS.md` symlink with a regular file. The update was moved to its target, `.planning/workstreams/bios-less-service-path/REQUIREMENTS.md`, and the symlink restored; only the target file is modified in git.

## Verification

- Plan `<verify>`: `cmake --build --preset ci` succeeded; `ctest --test-dir build/ci -R '^(hle\.(lint|pos\.copy|nc\.bad_schema)|gates\.hle\.parity\.unit|cpu\.hle)$'` — 10/10 passed (all five targets pass; ctest also matched unrelated time/timer tests, which passed).
- All HLE-named tests: 27/27 passed, including `cpu.hle`, `cpu.hle.determinism`, `hle.determinism`, `hle.runner.cpuset`, `profile.lint.agb-hle`, `gates.hle.parity.unit`, and `gates.hle.evidence.unit`.
- Full CI test set minus the pre-existing hygiene failure: 1322/1322 passed.
- Mask 0 and the CpuSet path are structurally unchanged; `profiles/agb.json` and `profiles/agb-hle.json` were not touched.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The registry seam, per-service gate, planner-tag dispatch, and named stop are in place for 50-02 to expand the closed set to `halt`, `intrwait`, `vblankintrwait`, and `irq`.
- 50-02 can add the `irq` row (`GBL_HLE_NO_SWI`, no encodings) and its negative controls without changing the gate structure.
- The pre-existing `hygiene.tree` failure must be resolved (see `deferred-items.md`) before the phase can claim a green canonical workflow.

---
*Phase: 50-contract-registry-profile-and-hle-boot-state*
*Completed: 2026-12-10*

## Self-Check: PASSED

- `50-01-SUMMARY.md` exists.
- `deferred-items.md` exists.
- All nine plan files exist.
- Task commit `8b7d9c93` is an ancestor of HEAD.
