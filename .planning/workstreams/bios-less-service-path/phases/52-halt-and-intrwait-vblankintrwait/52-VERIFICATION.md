---
phase: 52-halt-and-intrwait-vblankintrwait
verified: 2026-12-10T13:37:28Z
status: passed
score: 17/17 must-haves verified
covered_files: [".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-01-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-01-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-02-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-02-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-03-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-03-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-04-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-04-SUMMARY.md", "contracts/hle-evidence.json", "contracts/hle-services.json", "docs/profile-agb-hle.md", "include/gamebloke/gamebloke.h", "src/cpu.c", "src/hle_services.h", "tests/core.cmake", "tests/cpu_test.c", "tests/gates/test_hle_parity.py", "tests/inventory/asan.txt", "tests/inventory/ci.txt", "tests/state_check.h"]
covered_digest: "v4:sha256:242f97d3fd88bd7abb150939221e09165da66ea0b66f4b095510f7269582973c"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 52: Halt and IntrWait/VBlankIntrWait Verification Report

**Phase Goal:** The wait services behave per the recorded specification: `Halt` reuses the existing HALTED power state, and `IntrWait`/`VBlankIntrWait` wait on the guest-owned flag word while the IRQ trampoline runs the guest handler — with per-service planner dispatch replacing the hardcoded CpuSet planner.
**Verified:** 2026-12-10T13:37:28Z
**Status:** passed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| #   | Truth   | Status     | Evidence       |
| --- | ------- | ---------- | -------------- |
| 1   | SWI 0x02 under the halt HLE bit enters HALTED when no interrupt is pending and continues at the sequential fetch without retiring a second instruction | ✓ VERIFIED | `src/cpu.c:5617-5627` sets HALTED only when `(IF & IE) & 0x3FFF == 0`; `test_hle_halt_round_trip` asserts HALTED, `instructions==1`, `execution_address==0x08000004` (hle.wait ok 2) |
| 2   | A HALTED machine wakes on `(IE AND IF) != 0` with IME=0 and CPSR.I=1 | ✓ VERIFIED | `test_hle_halt_round_trip` sets IF=IE=0x0008, CPSR.I=1, IME=0 and asserts `WAKE_PENDING` with IF unchanged (hle.wait ok 3) |
| 3   | Halt returns immediately when an interrupt is already pending and leaves IF unchanged | ✓ VERIFIED | `gbl_cpu_hle_swi_execute_halt` pending branch skips HALTED; `test_hle_halt_immediate_pending` asserts RUNNING, `wait_cycles==0`, IF unchanged (hle.wait ok 5) |
| 4   | CpuSet planner/executor keep observable behavior; cpu.hle, cpu.hle.irq, cpu.hle.determinism pass unchanged | ✓ VERIFIED | CpuSet body differs only by `plan->planner = GBL_HLE_PLANNER_CPUSET` and the rename; `cpu_test hle` 95 ok, `hle.irq` 52 ok, `hle.determinism` 1 ok |
| 5   | IntrWait preserves CPSR.I, does not set IE, forces IME=1 through a 16-bit data-slot write, and clears flag_word AND r1 before waiting when r0 != 0 | ✓ VERIFIED | `gbl_cpu_hle_plan_intrwait` adds data slot `0x04000208` width 2 value 1; `test_hle_intrwait_discards_and_waits` asserts CPSR.I clear, IE=0, IME=1, flag 0x0003→0x0002 (hle.wait ok 8) |
| 6   | The r0=0 immediate case clears the already-matched bits and returns without HALTED or wait cycles | ✓ VERIFIED | `wait_immediate` skips the HALTED transition; `test_hle_intrwait_immediate_r0_zero` asserts flag→0, RUNNING, `wait_cycles==0` (hle.wait ok 10) |
| 7   | While waiting the boundary sampler runs the guest handler; the post-sampler completion clears matched bits and wait state before decode | ✓ VERIFIED | Completion at `src/cpu.c:6058-6065` after the sampler and before decode at 6066, gated on `!asynchronous_irq && !irq_trampoline_active`; `test_hle_intrwait_discards_and_waits` asserts counter==1, flag→0, wait cleared (hle.wait ok 9) |
| 8   | VBlankIntrWait is IntrWait(1,1): ignores r0/r1, clears the VBlank flag bit, waits for the handler | ✓ VERIFIED | `gbl_cpu_hle_plan_intrwait(vblank=true)` uses discard=1/flags=1 and never reads r0/r1; `test_hle_vblankintrwait_is_intrwait_1_1` sets r0=r1=0 and asserts flags==1, 0x0003→0x0002, handler run (hle.wait ok 11-12) |
| 9   | A CPSR.I=1 wait and a handler that acks IF without writing the flag word both end in the bounded CYCLE_BUDGET/WAIT_TIMEOUT result | ✓ VERIFIED | Serviceability gate `intrwait_blocked` at `src/cpu.c:5411-5416`; `test_hle_intrwait_cpsr_i_times_out`, `test_hle_intrwait_ack_without_flag_times_out`, `test_hle_intrwait_no_progress_times_out` all assert TIMEOUT/CYCLE_BUDGET/WAIT_TIMEOUT (hle.wait ok 13-20) |
| 10  | The canonical CPU equality, direct-start predicate, and digest all cover intrwait_active and intrwait_flags | ✓ VERIFIED | `tests/state_check.h:513-514, 561, 796-798`; `test_hle_wait_state_helpers` proves a wait-state change breaks all three (hle.wait ok 29-30) |
| 11  | The CHECK_CPU_FIELD mutation control detects a change to either new field | ✓ VERIFIED | `tests/cpu_test.c:625-626`; `cpu_test lifecycle` exits 0 with all state-field mutations detected |
| 12  | The parity gate maps halt, intrwait, and vblankintrwait to their planner tags, and a wrong tag fails | ✓ VERIFIED | `tests/gates/test_hle_parity.py:82-88`; negative controls `test_halt_planner_tag_fails`, `test_intrwait_planner_tag_fails`, `test_vblankintrwait_planner_tag_fails`; `gates.hle.parity.unit` passes |
| 13  | cpu.hle and cpu.hle.determinism prove the CpuSet plan/executor/cycles/trace/registers are byte-identical after the refactor | ✓ VERIFIED | `cpu_test hle` (95), `hle.determinism` (1), `hle.determinism.mutated` (1) all pass; CpuSet diff is planner-tag assignment + rename only |
| 14  | The contract return text for halt, intrwait, vblankintrwait describes implemented behavior and no longer says registered-but-not-implemented | ✓ VERIFIED | `contracts/hle-services.json:55,71,87`; the only remaining "registered in Phase 50 but not implemented" is the cpufastset entry at line 39; `hle.lint` passes |
| 15  | The evidence ceiling, identity basis, identity sources, encodings, kind, and SWI numbers are unchanged | ✓ VERIFIED | `git diff cef5df28 -- contracts/hle-services.json` changes only the three `return` strings; all `evidence_ceiling` strings and schema fields untouched; `hle.lint` validates them |
| 16  | The profile narrative names the three waits implemented and cpufastset as the remaining unimplemented service, preserving non-claims | ✓ VERIFIED | `docs/profile-agb-hle.md:45-64`; provider list and pinned boot-state table unchanged; `profile.lint.agb-hle` and `gates.hle.evidence.unit` pass |
| 17  | hle.lint, profile.lint.agb-hle, and the canonical lane pass | ✓ VERIFIED | `ctest -R "hle\.lint\|profile\.lint\.agb-hle\|gates\.hle\.parity\.unit\|gates\.hle\.evidence\.unit"` 4/4; `cmake --workflow --preset ci` green (junit 1330 tests, 0 failures, 0 errors, 726 allowed skips) |

**Score:** 17/17 truths verified (0 present, behavior-unverified)

### Required Artifacts

| Artifact | Expected    | Status | Details |
| -------- | ----------- | ------ | ------- |
| `src/cpu.c` | planner enum, `gbl_hle_plan.planner`, halt/intrwait planners+executors, dispatcher, completion check, serviceability gate | ✓ VERIFIED | All present and wired; dispatcher at 5655, completion at 6058 and 6444, gate at 5411 |
| `src/hle_services.h` | `halt`, `intrwait`, `vblankintrwait` planner tags | ✓ VERIFIED | Rows tag `halt`, `intrwait`, `vblankintrwait`; `cpufastset` remains `none` |
| `include/gamebloke/gamebloke.h` | `intrwait_active`, `intrwait_flags` in `gbl_cpu_state` | ✓ VERIFIED | Lines 778-779 |
| `tests/cpu_test.c` | wait fixture, 11 wait tests, `hle.wait` group (30) | ✓ VERIFIED | 30 `test_case` calls, declared group count 30u, TAP plan 30 |
| `tests/state_check.h` | wait fields in equality, direct-start, digest | ✓ VERIFIED | Lines 513-514, 561, 796-798 |
| `tests/gates/test_hle_parity.py` | `PLANNERS` entries + three wrong-tag controls | ✓ VERIFIED | Lines 82-88, 494-514 |
| `tests/core.cmake` | `hle.wait` selector | ✓ VERIFIED | Line 435 |
| `tests/inventory/ci.txt` | `cpu.hle.wait` row | ✓ VERIFIED | Line 129, sorted |
| `tests/inventory/asan.txt` | `cpu.hle.wait` (and pre-existing boot_state/hle.irq) rows | ✓ VERIFIED | Lines 65, 75, 76, sorted; asan configure has no inventory mismatch (CR-01) |
| `contracts/hle-evidence.json` | `cpu.hle.wait` check id | ✓ VERIFIED | Line 23 |
| `contracts/hle-services.json` | implemented return text, retained evidence ceiling | ✓ VERIFIED | Only return strings changed |
| `docs/profile-agb-hle.md` | implemented wait-services narrative + remaining cpufastset | ✓ VERIFIED | Lines 45-64 |

### Key Link Verification

| From | To  | Via | Status | Details |
| ---- | --- | --- | ------ | ------- |
| `src/hle_services.h` | `src/cpu.c` | registry tag token-pasted to `GBL_HLE_PLANNER_<tag>` | ✓ WIRED | `gbl_cpu_hle_service_planner` lookup; parity gate pins the mapping |
| `src/cpu.c` (dispatch) | `src/cpu.c` (executor) | `gbl_cpu_hle_swi_execute` switch on `hle_plan.planner` | ✓ WIRED | Cases for CPUSET/HALT/INTRWAIT/VBLANKINTRWAIT |
| `src/cpu.c` (plan/executor) | `include/gamebloke/gamebloke.h` | set/clear `intrwait_active`/`intrwait_flags` | ✓ WIRED | Executor sets at 5645-5647; completion clears at 5693-5694 |
| `tests/cpu_test.c` | `src/cpu.c` | fixture runs SWI, sets IF/IE, observes handler + flag word | ✓ WIRED | All 11 wait tests execute the real machine loop |
| `tests/state_check.h` | `include/gamebloke/gamebloke.h` | equality/direct-start/digest read the two fields | ✓ WIRED | Lines 513-514, 561, 796-798 |
| `tests/gates/test_hle_parity.py` | `src/hle_services.h` | parses each row planner tag, pins to `PLANNERS` | ✓ WIRED | Gate passes; wrong-tag controls fail as expected |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
| -------- | ------------- | ------ | ------------------ | ------ |
| IntrWait/VBlank completion | 16-bit flag word | guest IWRAM `0x03007FF8` via `gbl_cpu_hle_flag_word` | Yes — handler writes it, completion reads it | ✓ FLOWING |
| IME force | `interrupt_master_enable` | 16-bit data-write slot to `0x04000208` committed by effect path | Yes — test asserts IME 0→1 | ✓ FLOWING |
| Halt wake | `interrupt_flags & interrupt_enable` | machine IRQ state through `gbl_cpu_wait_halted` | Yes — test sets IF/IE and observes `WAKE_PENDING` | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| Build is current | `cmake --build build/ci --target cpu_test` | ninja: no work to do | ✓ PASS |
| Wait suite | `build/ci/cpu_test hle.wait` | 30/30 ok, exit 0 | ✓ PASS |
| CpuSet regression | `build/ci/cpu_test hle` | 95 ok, exit 0 | ✓ PASS |
| IRQ dispatch seam | `build/ci/cpu_test hle.irq` | 52 ok, exit 0 | ✓ PASS |
| Determinism | `build/ci/cpu_test hle.determinism` / `.mutated` | 1 ok each, exit 0 | ✓ PASS |
| State-field mutation | `build/ci/cpu_test lifecycle` | 9 ok, exit 0 | ✓ PASS |
| HLE/profile gates | `ctest -R "hle\.lint\|profile\.lint\.agb-hle\|gates\.hle\.parity\.unit\|gates\.hle\.evidence\.unit"` | 4/4 passed | ✓ PASS |
| Canonical lane | `cmake --workflow --preset ci` | configure+build+test+ci-post; junit 1330 tests, 0 failures, 0 errors, 726 skipped (allowed); `hygiene.tree` passes | ✓ PASS |
| asan inventory parity (CR-01) | `cmake --preset asan -B /tmp/gbl-asan-cfg -DCMAKE_C_COMPILER=cc` | Configuring/Generating done, no `inventory: configure-mismatch` | ✓ PASS |

### Probe Execution

Not applicable — this is not a migration/tooling phase and the PLAN/SUMMARY declare no `probe-*.sh` scripts. Verification used the canonical CTest lane and named TAP selectors.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
| ----------- | ---------- | ----------- | ------ | -------- |
| HLE-18 | 52-01, 52-03, 52-04 | Halt maps to HALTED, wakes on `(IE & IF) != 0` independent of IME/CPSR.I, returns immediately when pending, does not clear IF | ✓ SATISFIED | `test_hle_halt_round_trip`, `test_hle_halt_immediate_pending`, `test_hle_halt_mask_zero_control`; contract + profile text |
| HLE-19 | 52-02, 52-03, 52-04 | IntrWait preserves CPSR.I, does not set IE, forces IME=1, waits on the flag word while the handler runs, clears matched bits, completes r0=0 immediate; VBlankIntrWait is IntrWait(1,1) | ✓ SATISFIED | Six IntrWait/VBlank tests plus the unit-limit completion test; contract + profile text |
| HLE-20 | 52-01, 52-02, 52-03, 52-04 | Per-service SWI planner dispatch replaces the hardcoded CpuSet planner; tests prove each service gets its own plan/executor and cpuset stays byte-identical | ✓ SATISFIED | Dispatcher + registry tags; `hle`, `hle.irq`, `hle.determinism`; parity gate + negative controls; state helpers |

No orphaned requirements: REQUIREMENTS.md maps only HLE-18/19/20 to Phase 52, and every ID is claimed by at least one plan.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
| ---- | ---- | ------- | -------- | ------ |
| — | — | No TBD/FIXME/XXX markers, empty returns, or placeholder stubs in any phase-modified file | ℹ️ Info | None |

Informational observations carried from `52-REVIEW.md` (out of scope for the fix pass, none affects a must-have):
- IN-02: the `r0=0`, flag-not-yet-set (`wait_write == false`) IntrWait path is not directly exercised. The required r0=0 *immediate* case is covered; this is a coverage gap, not a behavioral failure.
- IN-05: the `intrwait_active` header comment says "set by ... plan" while the commit-time executor writes it. Comment accuracy only.

### Human Verification Required

None. All phase behaviors are deterministic and covered by passing automated tests in the canonical lane; no visual, real-time, or external-service claims are involved.

### Gaps Summary

No gaps. All 17 plan must-haves and all three ROADMAP success criteria are verified against the codebase, the focused selectors pass, all HLE/profile gates pass, and the full canonical `ci` lane is green. The previously reported pre-existing `hygiene.tree` home-path failure is resolved on this branch, and the review's CR-01 asan inventory gap is fixed (asan configures without an inventory mismatch). The review's WR-01 unit-limit completion defect is fixed and regression-tested by `test_hle_intrwait_completion_at_unit_limit`.

---

_Verified: 2026-12-10T13:37:28Z_
_Verifier: Claude (gsd-verifier)_
