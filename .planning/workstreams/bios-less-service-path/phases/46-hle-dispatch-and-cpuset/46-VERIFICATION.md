---
phase: 46-hle-dispatch-and-cpuset
verified: 2026-12-09T20:05:00Z
status: passed
score: 12/12 must-haves verified
covered_files: [".planning/workstreams/bios-less-service-path/phases/46-hle-dispatch-and-cpuset/46-01-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/46-hle-dispatch-and-cpuset/46-01-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/46-hle-dispatch-and-cpuset/46-02-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/46-hle-dispatch-and-cpuset/46-02-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/46-hle-dispatch-and-cpuset/46-03-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/46-hle-dispatch-and-cpuset/46-03-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/46-hle-dispatch-and-cpuset/46-04-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/46-hle-dispatch-and-cpuset/46-04-SUMMARY.md", "docs/evidence-contract.md", "docs/profile-agb-hle.md", "include/gamebloke/gamebloke.h", "runner/run.c", "runner/run.h", "src/bus.c", "src/cpu.c", "src/hle_services.h", "src/machine.c", "tests/ci_gates.cmake", "tests/core.cmake", "tests/cpu_test.c", "tests/determinism.cmake", "tests/gates/core_mutation.cmake", "tests/gates/hle_determinism.cmake", "tests/gates/mutation_objects.cmake", "tests/gates/phase41_measure.py", "tests/gates/test_hle_parity.py", "tests/gates/test_phase41_measure.py", "tests/inventory/asan.txt", "tests/inventory/ci.txt", "tests/inventory/hygiene.txt", "tests/runner_test.c"]
covered_digest: "v4:sha256:17666ef4d491f91d7574516e02bea7f9b61ba0aead093068f970fb8063c22306"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 46: HLE Dispatch and CpuSet Verification Report

**Phase Goal:** The CPU dispatches ARM and Thumb SWI instructions to HLE services by service number with the correct return PC/ISA, and `hle:cpuset` performs specification-based copy/fill with the guard and register/mode behavior — deterministically, without fetching a BIOS vector — while the no-BIOS control still stops at the same PC and cycle.
**Verified:** 2026-12-09T20:05:00Z
**Status:** passed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Thumb `DF0B` dispatches to the registered `cpuset` service, copies a count-1 16-bit unit, and continues to the next sequentially fetched instruction without fetching vector 8 | ✓ VERIFIED | `test_hle_thumb_cpuset_copy` passes: dest bytes 0x34/0x12, `instructions == 2`, `execution_address == 0x08000004`, no `GBL_TRACE_EXCEPTION`; dispatch at `src/cpu.c:2676-2680` calls `gbl_cpu_dispatch_swi(..., opcode & 0xFF, ..., true)` |
| 2 | ARM service number is bits 23:16: `EF0B0000` dispatches and returns to SWI PC+4 in ARM ISA; `EF00000B` does not dispatch | ✓ VERIFIED | `test_hle_arm_dispatch` asserts `execution_address == 0x08000008`, T bit 0, no SVC write; `test_hle_arm_unsupported_stop` proves `EF00000B` stops `UNSUPPORTED_HLE_SWI`; ARM site `src/cpu.c:3383-3385` uses `(opcode >> 16) & 0xFF` |
| 3 | A condition-false ARM SWI is a no-op sequential fetch, never dispatching HLE | ✓ VERIFIED | Top-level condition annul `src/cpu.c:3332-3340` plus SWI-site guard `3375-3382`; `test_hle_arm_condition_false_noop` passes with no stop and no memory effect |
| 4 | The mask setter refuses any bit outside `GBL_HLE_SERVICE_MASK_ALL` (`INVALID_ARGUMENT`, no mutation); mask 0 restores the exact no-BIOS path and reset clears the mask | ✓ VERIFIED | `src/machine.c:5957-5966` validates before assignment; reset at `src/machine.c:5779`; `test_hle_setter_refusal` passes |
| 5 | A mask-on unregistered service stops terminally with `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI` at the SWI PC, 0 cycles, 0 instructions | ✓ VERIFIED | `gbl_cpu_dispatch_swi` sets `HLE_STOP` (`src/cpu.c:2651-2653`); terminal branch breaks before charge (`5422-5444`); `test_hle_arm_unsupported_stop` asserts cycles/instructions 0 and `execution_address == SWI PC` |
| 6 | `hle:cpuset` decodes count bits 0-20, fill bit 24, 32-bit bit 26, ignores other bits, and performs ascending-order align-down copy/fill for 16/32-bit units | ✓ VERIFIED | Constants `src/cpu.c:42-44`; planner `2542-2621`; executor `5004-5085`; `test_hle_cpuset_{16bit_copy,32bit_copy,16bit_fill,32bit_fill,ignored_bits,unaligned,overlap}` pass |
| 7 | The BIOS/unused-region guard refuses a source start or wrapped end below 0x02000000 before any write; count 0 is a continuing no-op that sets Z and transfers nothing | ✓ VERIFIED | Guard `src/cpu.c:2577-2592` runs in the planner before effects/execution; count-0 branch `2569-2575`; `test_hle_cpuset_{guard_start,guard_end,count_zero}` pass with Z set and destinations unchanged |
| 8 | Successful transfers set r3 = 0x170, preserve r2 and caller flags, advance r0/r1 on 32-bit (fill r0 += 4) and leave them on 16-bit, and never enter SVC or alter the SVC bank/SPSR or vector | ✓ VERIFIED | Effect scheduling `src/cpu.c:2599-2620`; `test_hle_cpuset_mode_effects`, `32bit_copy`, `16bit_fill`, `32bit_fill` assert all register/flags/mode invariants |
| 9 | HLE charges the project-selected fixed policy `4 + count × (1\|2)` exactly once via `gbl_bus_internal`; the mask-0 no-BIOS control still stops at PC 0x8 with 15 cycles / 1 instruction | ✓ VERIFIED | Cost `src/cpu.c:2594-2597`; preflight `3510/3519`; one internal op `4366-4382`; charge once `5610-5622`; `test_hle_no_bios_control_image` asserts 15 cycles / 1 instruction / vector 8 matching the pre-existing baseline at `tests/cpu_test.c:866-879` |
| 10 | The runner maps only the exact `hle:cpuset` token to the cpuset mask bit, applies it after machine/ROM identity, and leaves `none`/`project-stub`/empty/unknown off with a stable refusal shape | ✓ VERIFIED | `gbl_runner_hle_mask_from_provider` uses `strcmp` (`runner/run.c:479-485`); applied with failure `hle-service-mask-refused` (`2337-2353`); `gbl_test_hle_mask_mapping` and the dispatch-observable profile case pass in `runner.unit` |
| 11 | The runner result contract names the two new stops `unsupported-hle-swi` and `hle-cpuset-guard` without changing existing tokens | ✓ VERIFIED | `gbl_runner_classify_guest_stop` cases at `runner/run.c:1887-1892`; `gbl_test_guest_stop_json_matrix` and instruction-table rows pass |
| 12 | A parity gate compares the C table to `contracts/hle-services.json` and fails on drift; a fresh-process determinism gate compares two runs with a red mutation control; lane inventories and stale docs are corrected | ✓ VERIFIED | `gates.hle.parity.unit`, `hle.determinism`, `cpu.hle.determinism` all pass; parity gate pins name/SWI/mask/r3 effect site; inventories list the IDs in ci/asan/hygiene; stale-claim grep returns no match |

**Score:** 12/12 truths verified (0 present, behavior-unverified)

### Deferred Items

None. The two pre-existing failures recorded in `deferred-items.md` (`hygiene.tree`, `gates.phase44.trace.unit`) now pass on the current tree (re-run: both PASSED), so nothing is deferred.

### Advisory (New Scope, Unevidenced)

None — initial verification; no new-scope unevidenced findings.

### Required Artifacts

| Artifact | Expected | Status | Details |
| --- | --- | --- | --- |
| `src/hle_services.h` | Closed X-macro registry | ✓ VERIFIED | `GBL_HLE_SERVICE_TABLE(X)` expands exactly `X(cpuset, 11u, GBL_HLE_SERVICE_CPUSET)` |
| `include/gamebloke/gamebloke.h` | Mask macros, stop values 17/18, machine field, setter, write-lane projector | ✓ VERIFIED | Lines 616-624, 852, 953, 1027 present |
| `src/machine.c` | Setter + reset clearing | ✓ VERIFIED | Setter validates then mutates; reset sets mask 0 |
| `src/bus.c` | Public non-timing region write projector | ✓ VERIFIED | `gbl_bus_project_write_lane` at 895-914 no-ops IO/BIOS/unmapped |
| `src/cpu.c` | Dispatch, CpuSet planner/executor, guard, effects, cycle charge | ✓ VERIFIED | Full implementation with named run-loop steps |
| `runner/run.c` / `runner/run.h` | Exact provider-to-mask mapping; stop classification | ✓ VERIFIED | Non-static helper declared in `run.h`; two classifier cases |
| `tests/gates/test_hle_parity.py` | Hermetic C-table ↔ contract parity | ✓ VERIFIED | Positive + 6 negative cases; r3 effect-site check |
| `tests/gates/hle_determinism.cmake` | Fresh-process determinism with mutation control | ✓ VERIFIED | Two-process field compare + one-byte mutation |
| `tests/inventory/{ci,asan,hygiene}.txt` | Exact lane rows | ✓ VERIFIED | `cpu.hle`, `cpu.hle.determinism`, `gates.hle.parity.unit`, `hle.determinism` in correct lanes |
| `docs/profile-agb-hle.md`, `docs/evidence-contract.md` | Corrected ceiling statements | ✓ VERIFIED | Describe shipped behavior; no stale claims |

### Key Link Verification

| From | To | Via | Status | Details |
| --- | --- | --- | --- | --- |
| `src/cpu.c` | `src/hle_services.h` | `GBL_HLE_SERVICE_TABLE` lookup in `gbl_cpu_hle_service_mask` | ✓ WIRED | `src/cpu.c:2525-2536` |
| `src/machine.c` | `include/gamebloke/gamebloke.h` | setter validates `mask & ~GBL_HLE_SERVICE_MASK_ALL` | ✓ WIRED | Refusal before mutation |
| `src/cpu.c` | `src/bus.c` | `gbl_bus_project_read` + `gbl_bus_project_write_lane` for CpuSet units | ✓ WIRED | Executor 5036-5078 |
| `src/cpu.c` | time authority | `gbl_bus_internal` single HLE charge | ✓ WIRED | Run loop 5610-5622 |
| `runner/run.c` | `include/gamebloke/gamebloke.h` | `gbl_runner_hle_mask_from_provider` → `gbl_machine_set_hle_services` | ✓ WIRED | 2340-2345 |
| `runner/run.c` | `src/cpu.c` stop enum | `gbl_runner_classify_guest_stop` cases | ✓ WIRED | 1887-1892 |
| `tests/gates/test_hle_parity.py` | `contracts/hle-services.json` | exact name/SWI/mask compare | ✓ WIRED | Gate passes; negatives mutate in-memory copies |
| `tests/gates/hle_determinism.cmake` | `tests/cpu_test.c` selectors | two fresh OS processes compare digest | ✓ WIRED | Gate passes with red mutation control |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
| --- | --- | --- | --- | --- |
| `src/cpu.c` CpuSet executor | source value | `gbl_bus_project_read` at guest r0 | Yes | ✓ FLOWING |
| `src/cpu.c` CpuSet executor | destination bytes | `gbl_bus_project_write_lane` per lane | Yes | ✓ FLOWING |
| `src/cpu.c` HLE unit | `hle_internal_cycles` | decoded count/width from guest r2 | Yes | ✓ FLOWING |
| `runner/run.c` | mask | exact profile `bios_provider` token | Yes | ✓ FLOWING |
| determinism selector | digest | trace records + cycles + instructions + mailbox + destination | Yes | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| --- | --- | --- | --- |
| Core HLE selector | `ctest --test-dir build/ci -R '^(cpu\.hle|cpu\.hle\.determinism)'` | Test #153, #154 Passed | ✓ PASS |
| Fresh-process determinism gate | `ctest --test-dir build/ci -R '^hle\.determinism$'` | Test #268 Passed | ✓ PASS |
| Registry parity gate | `ctest --test-dir build/ci -R '^gates\.hle\.parity\.unit$'` | Test #523 Passed | ✓ PASS |
| Runner unit/profile | `ctest --test-dir build/ci -R '^(runner\.unit|runner\.profile)'` | 13/13 passed | ✓ PASS |
| Pre-existing deferred gates | `ctest -R '^gates\.phase44\.trace\.unit$\|^hygiene\.tree$'` | Both Passed | ✓ PASS |

### Probe Execution

Not applicable — the phase declares no `scripts/*/tests/probe-*.sh` probes; all verification is CTest/Python/CMake gates (executed above).

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
| --- | --- | --- | --- | --- |
| HLE-04 | 46-01, 46-03 | ARM/Thumb SWI dispatch with correct service number and return PC/ISA; condition-false no-op; unsupported named terminal stop | ✓ SATISFIED | Truths 1, 2, 3, 4, 5, 10; `cpu.hle` + `runner.unit` pass |
| HLE-05 | 46-02 | `hle:cpuset` 16/32-bit copy/fill with documented count/width/fixed-source flags, source guard, register/mode effects | ✓ SATISFIED | Truths 6, 7, 8; `cpu.hle` matrix passes |
| HLE-06 | 46-02 | No BIOS vector, no SVC/SPSR change, documented cycle policy, unchanged no-BIOS control PC/cycle | ✓ SATISFIED | Truths 8, 9; `test_hle_no_bios_control_image` and mode-effects cases pass |
| HLE-07 | 46-03, 46-04 | CpuSet matrix + negative controls; two fresh processes identical trace/cycles/mailbox | ✓ SATISFIED | Truths 11, 12; parity + determinism gates pass |

No orphaned requirements: REQUIREMENTS.md maps exactly HLE-04..07 to Phase 46, all claimed by plans.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
| --- | --- | --- | --- | --- |
| — | — | No TBD/FIXME/XXX markers in phase-modified implementation files | — | None |

Review disposition (46-REVIEW-DISPOSITION.md): all 4 findings (1 warning, 3 info) fixed; code confirms WR-01 (no redundant clear/vacuous assert), IN-01 (effect-site regex), IN-02 (dead `control` field removed), IN-03 (unreachable `guard_refused` branch removed).

### Human Verification Required

None. All phase behaviors are covered by automated unit/integration/gate evidence; no visual, real-time, external-service, or subjective judgment is required.

### Gaps Summary

No gaps. The dispatch seam, CpuSet planner/executor, guard, register/mode effects, cycle policy, runner mapping, stop vocabulary, and verification gates are all present, wired, exercised, and pass on the current tree.

---

_Verified: 2026-12-09T20:05:00Z_
_Verifier: Claude (gsd-verifier)_
