---
phase: 52-halt-and-intrwait-vblankintrwait
verified: 2026-12-10T23:00:44Z
status: passed
score: 17/17 must-haves verified
covered_files: [".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-01-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-01-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-02-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-02-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-03-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-03-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-04-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/52-halt-and-intrwait-vblankintrwait/52-04-SUMMARY.md", "contracts/hle-evidence.json", "contracts/hle-services.json", "docs/profile-agb-hle.md", "include/gamebloke/gamebloke.h", "src/cpu.c", "src/hle_services.h", "tests/core.cmake", "tests/cpu_test.c", "tests/gates/test_hle_parity.py", "tests/inventory/asan.txt", "tests/inventory/ci.txt", "tests/state_check.h"]
covered_digest: "v4:sha256:898a152c008a24b8179244acede2c280f82f9f6e93ebb97115c587a71ff2d8ae"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 17/17
  gaps_closed: []
  gaps_remaining: []
  regressions: []
deferred:
  - truth: "The profile narrative names cpufastset as the remaining registered-but-unimplemented service"
    addressed_in: "Phase 53"
    evidence: "Phase 53 implements CpuFastSet; docs/profile-agb-hle.md:47-65 now names cpufastset as an implemented service, so the point-in-time 'remaining unimplemented' clause is superseded rather than failed. The Phase 52 intent (waits named implemented, non-claims preserved) still holds."
---

# Phase 52: Halt and IntrWait/VBlankIntrWait Verification Report

**Phase Goal:** The wait services behave per the recorded specification: `Halt` reuses the existing HALTED power state, and `IntrWait`/`VBlankIntrWait` wait on the guest-owned flag word while the IRQ trampoline runs the guest handler — with per-service planner dispatch replacing the hardcoded CpuSet planner.
**Verified:** 2026-12-10T23:00:44Z
**Status:** passed
**Re-verification:** Yes — regenerated at current HEAD (`39fb3515`) after later phases (53-55) changed shared files (`contracts/hle-services.json`, `contracts/hle-evidence.json`, `docs/profile-agb-hle.md`, `tests/*`). No gap-closure round; no regressions found.

## Goal Achievement

### Observable Truths

| #   | Truth   | Status     | Evidence       |
| --- | ------- | ---------- | -------------- |
| 1   | SWI 0x02 under the halt HLE bit enters HALTED when no interrupt is pending and continues at the sequential fetch without retiring a second instruction | ✓ VERIFIED | `src/cpu.c:5805-5815` sets HALTED only when `(IF & IE) & 0x3FFF == 0`; `test_hle_halt_round_trip` asserts HALTED, `instructions==1`, `execution_address==0x08000004` (hle.wait ok 2) |
| 2   | A HALTED machine wakes on `(IE AND IF) != 0` with IME=0 and CPSR.I=1 | ✓ VERIFIED | `test_hle_halt_round_trip` sets IF=IE=0x0008, CPSR.I=1, IME=0 and asserts `WAKE_PENDING` with IF unchanged (hle.wait ok 3) |
| 3   | Halt returns immediately when an interrupt is already pending and leaves IF unchanged | ✓ VERIFIED | `gbl_cpu_hle_swi_execute_halt` pending branch skips HALTED; `test_hle_halt_immediate_pending` asserts RUNNING, `wait_cycles==0`, IF unchanged (hle.wait ok 5) |
| 4   | CpuSet planner/executor keep observable behavior; cpu.hle, cpu.hle.irq, cpu.hle.determinism pass unchanged | ✓ VERIFIED | CpuSet executor at `src/cpu.c:5627` is the unchanged body behind the dispatcher; `cpu_test hle` 86/86, `hle.irq` 52/52, `hle.determinism` 1/1, all exit 0 |
| 5   | IntrWait preserves CPSR.I, does not set IE, forces IME=1 through a 16-bit data-slot write, and clears flag_word AND r1 before waiting when r0 != 0 | ✓ VERIFIED | `gbl_cpu_hle_plan_intrwait` adds data slot `0x04000208` width 2 value 1 (`src/cpu.c:2851`); `test_hle_intrwait_discards_and_waits` asserts CPSR.I clear, IE=0, IME=1, flag 0x0003→0x0002 (hle.wait ok 10) |
| 6   | The r0=0 immediate case clears the already-matched bits and returns without HALTED or wait cycles | ✓ VERIFIED | `wait_immediate` skips the HALTED transition (`src/cpu.c:5832`); `test_hle_intrwait_immediate_r0_zero` asserts flag→0, RUNNING, `wait_cycles==0` (hle.wait ok 13) |
| 7   | While waiting the boundary sampler runs the guest handler; the post-sampler completion clears matched bits and wait state before decode | ✓ VERIFIED | Completion call at `src/cpu.c:6249-6256` after the sampler and before decode at 6257, gated on `!asynchronous_irq && !irq_trampoline_active`; `test_hle_intrwait_discards_and_waits` asserts counter==1, flag→0, wait cleared (hle.wait ok 11) |
| 8   | VBlankIntrWait is IntrWait(1,1): ignores r0/r1, clears the VBlank flag bit, waits for the handler | ✓ VERIFIED | `gbl_cpu_hle_plan_intrwait(vblank=true)` uses discard=1/flags=1 and never reads r0/r1 (`src/cpu.c:2828-2830`); `test_hle_vblankintrwait_is_intrwait_1_1` sets r0=r1=0 and asserts flags==1, 0x0003→0x0002, handler run (hle.wait ok 15-16) |
| 9   | A CPSR.I=1 wait and a handler that acks IF without writing the flag word both end in the bounded CYCLE_BUDGET/WAIT_TIMEOUT result | ✓ VERIFIED | Serviceability gate `intrwait_blocked` at `src/cpu.c:5509-5514`, used at 5531-5541 and 5598-5604; `test_hle_intrwait_cpsr_i_times_out`, `test_hle_intrwait_ack_without_flag_times_out`, `test_hle_intrwait_no_progress_times_out` all assert TIMEOUT/CYCLE_BUDGET/WAIT_TIMEOUT (hle.wait ok 19, 22, 25) |
| 10  | The canonical CPU equality, direct-start predicate, and digest all cover intrwait_active and intrwait_flags | ✓ VERIFIED | `tests/state_check.h:514-515, 562, 798-799`; `test_hle_wait_state_helpers` proves a wait-state change breaks all three (hle.wait ok 29-30) |
| 11  | The CHECK_CPU_FIELD mutation control detects a change to either new field | ✓ VERIFIED | `tests/cpu_test.c:625-626`; `cpu_test lifecycle` 9/9, exit 0, all state-field mutations detected |
| 12  | The parity gate maps halt, intrwait, and vblankintrwait to their planner tags, and a wrong tag fails | ✓ VERIFIED | `tests/gates/test_hle_parity.py:87-89`; negative controls at 496-515; `gates.hle.parity.unit` passes (31 python tests OK) |
| 13  | cpu.hle and cpu.hle.determinism prove the CpuSet plan/executor/cycles/trace/registers are byte-identical after the refactor | ✓ VERIFIED | `cpu_test hle` 86/86, `hle.determinism` 1/1, `hle.determinism.mutated` 1/1, all exit 0; CpuSet diff is planner-tag assignment + rename only |
| 14  | The contract return text for halt, intrwait, vblankintrwait describes implemented behavior and no longer says registered-but-not-implemented | ✓ VERIFIED | `contracts/hle-services.json` halt/intrwait/vblankintrwait `return` strings; only cpufastset (Phase 53 scope) carries implemented text too; `hle.lint` passes |
| 15  | The evidence ceiling, identity basis, identity sources, encodings, kind, and SWI numbers are unchanged for the wait services | ✓ VERIFIED | Compared each wait entry against phase base `cef5df28`: changed fields = `['return']` only for halt, intrwait, and vblankintrwait; all other fields identical; `hle.lint` validates them |
| 16  | The profile narrative names the three waits implemented and preserves non-claims; cpufastset's "remaining unimplemented" status is superseded by Phase 53 | ✓ VERIFIED (deferred clause) | `docs/profile-agb-hle.md:45-75` names Halt, IntrWait, VBlankIntrWait implemented and preserves the no-Nintendo-BIOS-equivalence framing; the cpufastset-remaining clause was correctly superseded by Phase 53 (see Deferred Items); `profile.lint.agb-hle` and `gates.phase49.evidence.unit` pass |
| 17  | hle.lint, profile.lint.agb-hle, and the canonical lane pass | ✓ VERIFIED | `ctest -R "hle\.lint\|profile\.lint\.agb-hle\|gates\.hle\.parity\.unit\|gates\.hle\.evidence\.unit"` 4/4 now; full canonical lane recorded green at this HEAD (expected 1338, ran 1337, 1 allowed skip) and not re-run per instruction |

**Score:** 17/17 truths verified (0 present, behavior-unverified)

### Deferred Items

Items not literally met at HEAD but explicitly addressed in a later milestone phase.

| # | Item | Addressed In | Evidence |
|---|------|-------------|----------|
| 1 | Profile names cpufastset as the remaining registered-but-unimplemented service | Phase 53 | Phase 53 implements CpuFastSet; `docs/profile-agb-hle.md:47-65` now names it implemented. The Phase 52 deliverable (waits named implemented, non-claims preserved) holds. |

### Decision Coverage

No trackable decisions in CONTEXT.md (`check.decision-coverage-verify` returned `skipped: true`, `reason: "no trackable decisions"`). The CONTEXT decisions are nonetheless reflected in code and tests: Halt→HALTED with `(IE & IF)` wake and no HALTCNT model; IntrWait preserves CPSR.I/IE, forces IME=1, flag-word wait, r0=0 immediate, bounded timeout; VBlankIntrWait = IntrWait(1,1); per-service planner dispatch.

### Required Artifacts

| Artifact | Expected    | Status | Details |
| -------- | ----------- | ------ | ------- |
| `src/cpu.c` | planner enum, `gbl_hle_plan.planner`, halt/intrwait planners+executors, dispatcher, completion check, serviceability gate | ✓ VERIFIED | All present and wired; enum 160-175, planner 2764/2818, executors 5805/5824, dispatcher 5843, completion 5873, run-loop calls 6249 and 6638, gate 5509 |
| `src/hle_services.h` | `halt`, `intrwait`, `vblankintrwait` planner tags | ✓ VERIFIED | Rows tag `halt`, `intrwait`, `vblankintrwait`; `cpufastset` now also implemented by Phase 53 |
| `include/gamebloke/gamebloke.h` | `intrwait_active`, `intrwait_flags` in `gbl_cpu_state` | ✓ VERIFIED | Lines 783-784 |
| `tests/cpu_test.c` | wait fixture, 11 wait tests, `hle.wait` group (30) | ✓ VERIFIED | 11 `test_case`-based wait tests + 30 TAP assertions, declared group count 30u, TAP plan 30 |
| `tests/state_check.h` | wait fields in equality, direct-start, digest | ✓ VERIFIED | Lines 514-515, 562, 798-799 |
| `tests/gates/test_hle_parity.py` | `PLANNERS` entries + three wrong-tag controls | ✓ VERIFIED | Lines 87-89, controls 496-515 |
| `tests/core.cmake` | `hle.wait` selector | ✓ VERIFIED | Line 471 |
| `tests/inventory/ci.txt` | `cpu.hle.wait` row | ✓ VERIFIED | Line 130, sorted |
| `tests/inventory/asan.txt` | `cpu.hle.wait` (and pre-existing boot_state/hle.irq) rows | ✓ VERIFIED | Line 77, sorted |
| `contracts/hle-evidence.json` | `cpu.hle.wait` check id | ✓ VERIFIED | Line 24 |
| `contracts/hle-services.json` | implemented return text, retained evidence ceiling | ✓ VERIFIED | Only `return` fields changed for the three wait services; ceilings/identity/encodings unchanged |
| `docs/profile-agb-hle.md` | implemented wait-services narrative + non-claims | ✓ VERIFIED | Lines 45-75 |

### Key Link Verification

| From | To  | Via | Status | Details |
| ---- | --- | --- | ------ | ------- |
| `src/hle_services.h` | `src/cpu.c` | registry tag token-pasted to `GBL_HLE_PLANNER_<tag>` | ✓ WIRED | `gbl_cpu_hle_service_planner` lookup (2594-2602); parity gate pins the mapping |
| `src/cpu.c` (dispatch) | `src/cpu.c` (executor) | `gbl_cpu_hle_swi_execute` switch on `hle_plan.planner` | ✓ WIRED | Cases for CPUSET/CPUFASTSET/HALT/INTRWAIT/VBLANKINTRWAIT at 5850-5865 |
| `src/cpu.c` (plan/executor) | `include/gamebloke/gamebloke.h` | set/clear `intrwait_active`/`intrwait_flags` | ✓ WIRED | Executor sets at 5833-5834; completion clears at 5884-5885 |
| `tests/cpu_test.c` | `src/cpu.c` | fixture runs SWI, sets IF/IE, observes handler + flag word | ✓ WIRED | All 11 wait tests execute the real machine loop |
| `tests/state_check.h` | `include/gamebloke/gamebloke.h` | equality/direct-start/digest read the two fields | ✓ WIRED | Lines 514-515, 562, 798-799 |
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
| Wait suite | `build/ci/cpu_test hle.wait` | 30/30 ok, exit 0 | ✓ PASS |
| CpuSet regression | `build/ci/cpu_test hle` | 86/86 ok, exit 0 | ✓ PASS |
| IRQ dispatch seam | `build/ci/cpu_test hle.irq` | 52/52 ok, exit 0 | ✓ PASS |
| Determinism | `build/ci/cpu_test hle.determinism` / `.mutated` | 1/1 ok each, exit 0 | ✓ PASS |
| State-field mutation | `build/ci/cpu_test lifecycle` | 9/9 ok, exit 0 | ✓ PASS |
| HLE/profile gates | `ctest -R "hle\.lint\|profile\.lint\.agb-hle\|gates\.hle\.parity\.unit\|gates\.hle\.evidence\.unit"` | 4/4 passed | ✓ PASS |
| Evidence/doc gates | `ctest -R "gates\.phase49\.evidence\.unit\|gates\.phase43\.profile\.unit"` | 2/2 passed | ✓ PASS |
| Canonical lane | `cmake --workflow --preset ci` | Recorded green at this HEAD: expected 1338, ran 1337, 1 allowed skip (not re-run per instruction) | ✓ PASS (recorded) |

### Probe Execution

Not applicable — this is not a migration/tooling phase and the PLAN/SUMMARY declare no `probe-*.sh` scripts. Verification used the named TAP selectors and CTest gates.

### Test Quality Audit

| Test File | Linked Req | Active | Skipped | Circular | Assertion Level | Verdict |
|-----------|-----------|--------|---------|----------|-----------------|---------|
| `tests/cpu_test.c` (`hle.wait`) | HLE-18, HLE-19, HLE-20 | 30 | 0 | None | Behavioral (multi-step machine runs) | PASS |
| `tests/gates/test_hle_parity.py` | HLE-20 | 31 | 0 | None | Value/behavioral (negative controls) | PASS |
| `tests/state_check.h` | HLE-20 | exercised by `hle.wait` | 0 | None | Behavioral (equality/digest) | PASS |

**Disabled tests on requirements:** 0.
**Circular patterns detected:** 0 (the wait tests use a hand-encoded handler and hardcoded expected values, not system-generated baselines).
**Insufficient assertions:** 0.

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

None. This is a deterministic CPU/HLE foundation phase with no user-facing elements. All phase behaviors are covered by passing automated tests in the canonical lane; no visual, real-time, or external-service claims are involved, and no truth is present-but-behavior-unverified.

### Gaps Summary

No gaps. All 17 plan must-haves and all three ROADMAP success criteria are verified against the current tree at HEAD `39fb3515`. The focused TAP selectors pass (hle.wait 30/30, hle 86/86, hle.irq 52/52, determinism 1/1, lifecycle 9/9), and the HLE/profile/evidence gates pass 6/6 across the two targeted CTest invocations. The canonical lane was already green at this HEAD (expected 1338, ran 1337, 1 allowed skip) and was not re-run per instruction.

Re-verification note: the only must-have that no longer reads literally true is the profile's "cpufastset is the remaining unimplemented service" clause. Phase 53 implemented CpuFastSet and correctly updated the profile; this is a later-phase supersession recorded under Deferred Items, not a Phase 52 regression. The wait-service narrative and every evidence-ceiling non-claim are intact.

---

_Verified: 2026-12-10T23:00:44Z_
_Verifier: Claude (gsd-verifier)_
