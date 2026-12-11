---
phase: 51-irq-trampoline
verified: 2026-12-10T22:59:51Z
status: passed
score: 18/18 must-haves verified
covered_files: [".planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-01-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-01-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-02-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-02-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-03-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-03-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-04-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/51-irq-trampoline/51-04-SUMMARY.md", "contracts/hle-evidence.json", "contracts/hle-services.json", "docs/profile-agb-hle.md", "include/gamebloke/gamebloke.h", "runner/run.c", "src/cpu.c", "src/hle_services.h", "src/machine.c", "tests/core.cmake", "tests/cpu_test.c", "tests/gates/phase41_measure.py", "tests/gates/test_hle_parity.py", "tests/gates/test_phase41_measure.py", "tests/inventory/ci.txt", "tests/runner_test.c", "tests/state_check.h"]
covered_digest: "v4:sha256:00b88e3506f9e3bcc1a1efdc8801f8aec4088e84d0d9da4faf314a943d906b0e"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 18/18
  gaps_closed: []
  gaps_remaining: []
  regressions: []
---

# Phase 51: IRQ Trampoline Verification Report

**Phase Goal:** When the IRQ HLE capability is enabled, an accepted boundary IRQ enters IRQ mode, saves the BIOS-specified register frame, dispatches to the guest handler at `0x03007FFC`, and returns through a readable sentinel to the interrupted instruction — without acknowledging `IF`, writing the flag word, or installing a default handler.
**Verified:** 2026-12-10T22:59:51Z
**Status:** passed
**Re-verification:** Yes — report regenerated at the current HEAD because later phases (52-55) changed shared files (`src/cpu.c`, `contracts/hle-services.json`, `contracts/hle-evidence.json`, `docs/profile-agb-hle.md`, `src/hle_services.h`)

## Goal Achievement

### Observable Truths

| #   | Truth   | Status     | Evidence       |
| --- | ------- | ---------- | -------------- |
| 1 | An accepted boundary IRQ with the IRQ HLE bit enters IRQ mode, pushes the 24-byte `{r0-r3,r12,lr}` frame to the IRQ stack, and refills at the guest handler without retiring a guest instruction. | ✓ VERIFIED | `gbl_cpu_plan_hle_irq_entry` (src/cpu.c:2977), `gbl_cpu_hle_irq_execute_entry` (3076) commits `spsr[1]`, `cpsr=IRQ|I`, `SP_irq-=24`, `LR_irq=sentinel`; sampler schedules entry at 6221 and the advance branch (6531) executes it. `test_hle_irq_round_trip` (tests/cpu_test.c:19289) asserts frame words and `result.instructions == 1`. |
| 2 | A return to the readable sentinel pops the frame, restores CPSR from `SPSR_irq`, clears the active flag, and resumes at the interrupted instruction with IRQ bank SP and LR restored. | ✓ VERIFIED | `gbl_cpu_plan_hle_irq_return` (3105) reads the six frame words from the recorded base and applies the single status effect from `spsr[1]`; the advance branch sets `execution_address = irq_return_address - 4`, clears both pipeline entries, and clears `irq_trampoline_active` (6630). `test_hle_irq_round_trip` asserts `cpsr == spsr[1] == TEST_CPSR_SYSTEM`, `SP_irq == boot`, `LR_irq == 0x08000004`, `execution_address == 0x08000000`. |
| 3 | With the IRQ bit clear (mask 0 and mask CPUSET), the boundary IRQ still stops as `no-bios-irq` with unchanged cycles, instruction count, `last_exception`, and `irq_observation`. | ✓ VERIFIED | Sampler branches to `gbl_cpu_schedule_exception(GBL_EXCEPTION_IRQ)` when the IRQ bit is absent (6229-6234). `test_hle_irq_mask_zero_control` (19832) asserts GUEST_STOP, cycles 1, instructions 0, `last_exception=IRQ`, `stop_reason=IRQ_NO_BIOS`, and identical observation fields. |
| 4 | The entry cost is charged exactly once through the canonical time authority, and `run_result_components_match` holds for the entry and epilogue units. | ✓ VERIFIED | Entry sets `internal_cycles = 1`; every `hle.irq` test runs through `run_units`/`run_traced_units`, which require `run_result_components_match` (tests/cpu_test.c:229-284). |
| 5 | A zero handler pointer stops with `hle-irq-handler-zero` before any memory effect. | ✓ VERIFIED | `gbl_cpu_hle_validate_handler` (2918, zero branch 2931-2934); pointer-class matrix (19901) asserts GUEST_STOP, exact reason, zero cycles/instructions, unchanged frame/banks/SPSR. |
| 6 | BIOS, I/O, unaligned, unmapped, and ROM-tail handler pointers each stop with a distinct named reason. | ✓ VERIFIED | Validator classifies unaligned (2936-2939), BIOS (2949-2952), I/O (2953-2956), unmapped (2957-2961), ROM-tail (2962-2970). `test_hle_irq_pointer_classes` (19893) exercises `0x00000010`, `0x04000000`, `0x02000002`, `0x05000000`, `0x08000100`. |
| 7 | A bit-0-set handler pointer is forced to ARM and still runs as ARM; bit 1 set is an unaligned stop. | ✓ VERIFIED | Validator clears bit 0 (2935) and refuses bit 1 (2936-2939). Matrix asserts `0x02000001` accepted and `execution_address == 0x02000000`; `0x02000002` refused as unaligned. |
| 8 | A second accepted boundary IRQ while `irq_trampoline_active` stops with `hle-irq-nested` instead of overwriting `SPSR_irq`, `LR_irq`, or the frame. | ✓ VERIFIED | Nested check is first in the entry planner (2991-2995). `test_hle_irq_nested_refusal` (19988) asserts the reason, zero cycles/instructions, and unchanged `spsr[1]`, `SP_irq`, `LR_irq`, frame. |
| 9 | A zero or unmapped `SP_irq` stops with `hle-irq-stack-invalid` and writes no bytes outside the mapped frame. | ✓ VERIFIED | Stack guard (3012-3021) plus whole-span physical check `gbl_cpu_hle_irq_frame_span_valid` (2866). `test_hle_irq_stack_invalid` (20072) (zero SP, whole-IWRAM digest unchanged) and `test_hle_irq_reserved_tail_guard` (20114; `0x03007FFC`, `0x03008000`, mirrored `0x03FFFFFC` refused; `0x03007FF4` accepted) pass. |
| 10 | `BX LR`, `POP {pc}`, `LDMFD sp!, {...,pc}`, and `SUBS PC, LR, #4` all reach the sentinel or sentinel minus 4 and resume at the interrupted instruction; a direct frame-pop form also lands on the sentinel. | ✓ VERIFIED | Sentinel gate accepts `0x03007FF4` and `0x03007FF0` (5993-5998). Entry writes the sentinel into the frame LR slot (3088), so direct `LDMFD sp!,{r0-r3,r12,pc}`/`^` also trap. `test_hle_irq_return_forms` (20267) covers all six cases with real ARM encodings and asserts restored registers/CPSR/banks and resume at `0x08000000`. |
| 11 | After a no-op handler round trip, `IF`, `0x03007FF8`, `IME`, `IE`, and the handler pointer word are unchanged; the trampoline emits no IF acknowledgement, flag-word write, IME/IE change, or default-handler install. | ✓ VERIFIED | `test_hle_irq_must_not_effects` (20345) seeds a nonzero flag word, captures before/after, asserts equality of the flag word, handler pointer, `interrupt_flags`, `interrupt_enable`, `interrupt_master_enable`; scans the bus trace for `0x04000200`/`0x04000202`/`0x04000208` and finds none. |
| 12 | Asynchronous units emit no `GBL_TRACE_INSTRUCTION` record and retire no guest instruction; the instruction trace count equals the retired count. | ✓ VERIFIED | `test_hle_irq_trace_count_stability` (20412) asserts an entry-only unit retires nothing and emits no instruction record, a full round trip's instruction-record count equals `result.instructions` and the retired delta, and the sentinel/sentinel-4 never appear as instruction records. |
| 13 | Mask 0 and IRQ-bit-clear runs produce byte-identical `no-bios-irq` stops with the same cycles and trace. | ✓ VERIFIED | `test_hle_irq_mask_irq_bit_clear_control` (20541) compares every trace record via `arm_block_trace_record_equal` and all result fields; both stop at cycles 1 / instructions 0 / `IRQ_NO_BIOS`. |
| 14 | The closed registry's `irq` row carries the `irq` planner tag, and the C table compiles because `GBL_HLE_PLANNER_irq` is defined. | ✓ VERIFIED | `src/hle_services.h:27` row `X(irq, irq, GBL_HLE_NO_SWI, GBL_HLE_SERVICE_IRQ, irq)`; `GBL_HLE_PLANNER_IRQ` and `#define GBL_HLE_PLANNER_irq` in src/cpu.c; build clean. |
| 15 | The parity gate maps `cpuset`→`cpuset`, `irq`→`irq`, everything else→`none`, and a wrong `irq` tag is a failing negative control. | ✓ VERIFIED | `PLANNERS` dict at tests/gates/test_hle_parity.py:83-91; `test_irq_planner_tag_fails` (489) mutates the tag to `none` and asserts the `irq planner tag` finding. `gates.hle.parity.unit` passes. |
| 16 | The `irq.return` contract text describes the implemented frame, sentinel, four return forms, pointer classes, and nested refusal, and keeps the evidence ceiling. | ✓ VERIFIED | `contracts/hle-services.json` irq `return` (line 106) names the 24-byte frame, `0x03007FFC` handler, zero/BIOS/I/O/unaligned/unmapped stops, sentinel `0x03007FF4` + sentinel-4, four return forms, and nested refusal; `evidence_ceiling` (line 107) is "project-selected trampoline contract; secondary-source-qualified dispatcher identity; no Nintendo BIOS equivalence". |
| 17 | The profile narrative names the IRQ trampoline as implemented and states it does not acknowledge `IF`, write the flag word, change `IME`/`IE`, or install a default handler. | ✓ VERIFIED | `docs/profile-agb-hle.md:77-83` states all four must-nots and the implemented dispatcher, within the project-selected/secondary-source framing and the retained evidence ceiling. |
| 18 | The full canonical lane `cmake --workflow --preset ci` is green. | ✓ VERIFIED | Recorded green at this HEAD: 1338 expected, 1337 ran, 1 allowed skip (full lane not re-run per verification instruction). Targeted re-checks at this HEAD: `hle.irq` 52/52, 18/18 selected CTest gates, `hygiene.tree` pass. |

**Score:** 18/18 truths verified (0 present, behavior-unverified)

### Re-Verification: Current-Tree Confirmation

This report regenerates the prior `passed` report, whose `covered_digest` was `910b226…`. The digest now differs (`00b88e3…`) because phases 52-55 modified shared files. The must-haves were therefore re-checked against the current tree rather than carried forward:

- IRQ entry, sentinel epilogue, validator, nested refusal, stack guards, sampler branch, sentinel gate, and active-flag clear are all present at the cited lines and unchanged in behavior.
- The registry still tags the `irq` row as `irq`; the parity gate's `PLANNERS` mapping now also names the later-phase planners but still pins `irq`→`irq`, and its negative control passes.
- The `irq.return` contract text and `evidence_ceiling`, and the profile narrative's four must-nots, are intact and within the evidence ceiling (no compatibility/accuracy/playability/real-time/presentation claims).
- `test_hle_irq_mask_irq_bit_clear_control` still asserts byte-identical mask-0 vs IRQ-bit-clear stops across cycles, result fields, `last_exception`, and every trace record.

No regressions and no gaps.

### Required Artifacts

| Artifact | Expected    | Status | Details |
| -------- | ----------- | ------ | ------- |
| `src/cpu.c` | unit kinds, entry/return planners, sentinel gate, sampler branch, advance branches, validators | ✓ VERIFIED | Present, substantive, wired; build clean with warnings-as-errors. |
| `include/gamebloke/gamebloke.h` | `irq_trampoline_active`, `GBL_HLE_IRQ_RETURN_SENTINEL`, `GBL_HLE_PLANNER_IRQ`, stop reasons 20-26, frame/return fields | ✓ VERIFIED | Stop reasons at 623-629, sentinel at 666, active flag at 771. |
| `src/machine.c` | boot-state clear derived from `GBL_HLE_BOOT_*` constants (WR-04) | ✓ VERIFIED | `gbl_machine_clear_iwram_word` + constant call sites. |
| `runner/run.c` | stable hyphenated names for the seven HLE IRQ stops | ✓ VERIFIED | Cases at 1993-2013; `runner.unit` passes. |
| `tests/runner_test.c` | seven stop-reason table rows | ✓ VERIFIED | Rows at 180-192; `runner.unit` passes. |
| `tests/cpu_test.c` | `hle.irq` selector with round trip, mask controls, pointer classes, nested, stack, reserved tail, epilogue guard, return forms, must-nots, trace, trace-identical mask | ✓ VERIFIED | 12 test functions, 52 assertions, `CPU_TEST_GROUP("hle.irq", 52u, ...)`. |
| `tests/state_check.h` | active-flag/frame/return coverage in equality, direct-start, and digest | ✓ VERIFIED | Lines 511-513, 560-561, 794-796. |
| `tests/core.cmake` | `cpu.hle.irq` CTest registration | ✓ VERIFIED | Selector in the core list at line 471; ctest lists `cpu.hle.irq` (Test #160, Passed). |
| `tests/inventory/ci.txt` | `cpu.hle.irq` row | ✓ VERIFIED | Line 129. |
| `contracts/hle-evidence.json` | `cpu.hle.irq` check id | ✓ VERIFIED | Line 23; `gates.hle.evidence.unit` passes. |
| `src/hle_services.h` | irq planner tag `irq` | ✓ VERIFIED | Line 27. |
| `tests/gates/test_hle_parity.py` | explicit planner mapping + `test_irq_planner_tag_fails` | ✓ VERIFIED | Lines 83-91, 489; gate passes. |
| `contracts/hle-services.json` | implemented `irq.return` text | ✓ VERIFIED | Lines 106-107. |
| `docs/profile-agb-hle.md` | implemented trampoline narrative + four must-nots | ✓ VERIFIED | Lines 77-83. |

### Key Link Verification

| From | To  | Via | Status | Details |
| ---- | --- | --- | ------ | ------- |
| `src/cpu.c` | `include/gamebloke/gamebloke.h` | unit kinds, sentinel, active flag, stop reasons | ✓ WIRED | All referenced symbols resolve; build succeeds. |
| `src/cpu.c` (boundary sampler) | `src/cpu.c` (sentinel gate) | entry scheduled on accepted IRQ with HLE bit; epilogue scheduled at sentinel/sentinel-4 | ✓ WIRED | Sampler at 6221; gate at 5993-5998; guarded by `!asynchronous_irq`. |
| `tests/cpu_test.c` | `src/cpu.c` | `hle.irq` drives entry, handler, all return forms, epilogue | ✓ WIRED | 52/52 TAP assertions pass. |
| `src/hle_services.h` | `tests/gates/test_hle_parity.py` | parity gate parses the irq row tag and pins it to `irq` | ✓ WIRED | `gates.hle.parity.unit` passes. |
| `contracts/hle-services.json` | `docs/profile-agb-hle.md` | contract and narrative describe the same implemented behavior and evidence ceiling | ✓ WIRED | Text matches; `hle.lint` and `profile.lint.agb-hle` pass. |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
| -------- | ------------- | ------ | ------------------ | ------ |
| IRQ entry planner | handler word | `machine->iwram[0x7FFC]` read directly | Yes | ✓ FLOWING |
| IRQ entry planner | frame register values | `gbl_cpu_read_register` for r0-r3, r12 | Yes | ✓ FLOWING |
| IRQ epilogue | frame words | six bus read slots at recorded `irq_frame_base` | Yes | ✓ FLOWING |
| IRQ epilogue | resume PC | `irq_return_address` recorded at entry | Yes | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| IRQ trampoline matrix | `build/ci/cpu_test hle.irq` | TAP `1..52`, 52 ok, exit 0 | ✓ PASS |
| Targeted phase gates | `ctest --test-dir build/ci -R '^(cpu\.hle\.irq|cpu\.hle|cpu\.hle\.determinism|runner\.unit|hle\.lint|gates\.hle\.parity\.unit|gates\.hle\.evidence\.unit|profile\.lint\.agb-hle)$'` | 18/18 passed | ✓ PASS |
| Hygiene gate | `ctest --test-dir build/ci -R '^hygiene\.tree$'` | Passed (60.1s) | ✓ PASS |
| Canonical full lane | `cmake --workflow --preset ci` | Recorded green at this HEAD (1338 expected / 1337 ran / 1 allowed skip); not re-run per instruction | ✓ PASS (recorded) |

### Probe Execution

Not applicable — no `probe-*.sh` declared or discovered for this phase; evidence is C unit selectors and CTest gates.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
| ----------- | ---------- | ----------- | ------ | -------- |
| HLE-14 | 51-01, 51-04 | IRQ HLE bit + accepted boundary IRQ enters IRQ mode, pushes frame, loads handler at `0x03007FFC`, returns via sentinel; bit clear keeps byte-identical `no-bios-irq`. | ✓ SATISFIED | Truths 1-4, 13; `hle.irq` round trip and mask controls; contract and registry. |
| HLE-15 | 51-03 | Does not acknowledge `IF`, write `0x03007FF8`, set `IME`/`IE`, or install a default handler. | ✓ SATISFIED | Truth 11; `test_hle_irq_must_not_effects` and trace-address scan. |
| HLE-16 | 51-02, 51-04 | Zero/BIOS/unused/I-O/unaligned/unmapped pointers → named terminal stop; four return forms intercepted; nested entry refused. | ✓ SATISFIED | Truths 5-10; pointer matrix, nested refusal, reserved-tail and epilogue guards, return forms. |
| HLE-17 | 51-03, 51-04 | Unit tests cover the trampoline matrix (four return forms, pointer classes, Thumb bit, nested policy) and mask-0 negative control; trace/instruction counts stable. | ✓ SATISFIED | Truths 10, 12, 13; `hle.irq` 52 assertions. |

No orphaned requirements: `REQUIREMENTS.md` maps exactly HLE-14..HLE-17 to Phase 51, and all four appear in plan frontmatter.

### Anti-Patterns Found

None. No `TBD`/`FIXME`/`XXX`, placeholder returns, empty implementations, or hardcoded-empty data in the phase's implementation files. (The one `XXXX` hit in `runner/run.c:351` is a comment describing a four-hex-digit escape, not a debt marker.)

### Code Review Follow-Up

All five in-scope review findings (CR-01, WR-01..WR-04) are present in the code and covered by passing tests:

- CR-01 reserved-tail guard: `gbl_cpu_hle_irq_frame_span_valid` checks the physical IWRAM span; `test_hle_irq_reserved_tail_guard` passes.
- WR-01 epilogue SP validation: `gbl_cpu_hle_irq_stack_word_valid` + recorded frame base; `test_hle_irq_epilogue_stack_guard` passes.
- WR-02 direct frame-pop return: sentinel written into the frame LR slot; direct `LDMFD ...{pc}`/`^` cases pass.
- WR-03 pipeline untouched before preflight: pipeline clear removed from the sentinel gate.
- WR-04 boot-state offsets: derived from `GBL_HLE_BOOT_*`; parity gate extended.

The three informational review items (IN-01 epilogue trace `instruction_address=0`, IN-02 return-overflow mapped to stack-invalid, IN-03 clearing the IRQ mask mid-trampoline wedges the gate) remain out of fix scope and do not affect any must-have.

### Human Verification Required

None. All phase behaviors are covered by automated C unit tests and CTest gates.

### Gaps Summary

No gaps. The IRQ trampoline remains fully implemented and behaviorally verified at the current HEAD: entry, 24-byte frame, handler dispatch, sentinel return for every documented form, named hostile-pointer and nested stops, the must-nots, trace stability, and the mask-0/IRQ-bit-clear byte-identical control all pass. Later phases changed shared files but did not alter the IRQ behavior, contract, registry tag, or profile evidence ceiling.

---

_Verified: 2026-12-10T22:59:51Z_
_Verifier: Claude (gsd-verifier)_
