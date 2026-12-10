---
phase: 51-irq-trampoline
plan: 04
subsystem: hle / registry-contract-docs
tags: [hle, irq, planner-tag, parity-gate, contract, profile-narrative, negative-control]

requires:
  - phase: 51-irq-trampoline
    plan: 01
    provides: "the irq planner enum and the trampoline entry/return units the tag now names"
  - phase: 51-irq-trampoline
    plan: 02
    provides: "handler-pointer classes, nested refusal, and the implemented behavior the contract and narrative describe"
provides:
  - "irq registry row planner tag irq, with a planner-tag comment that names both implemented planners"
  - "explicit cpuset/irq/default-none parity mapping and test_irq_planner_tag_fails drift control"
  - "implemented irq.return text covering frame, sentinel, four return forms, pointer classes, and nested refusal"
  - "profile narrative naming the implemented IRQ trampoline and its four must-nots"
affects: [52-wait-services]

actuals:
  tokens: 1760
  tasks: 2
  commits: 2
  plan_head_before: d1eac63ee77b12818f126782a861eae028d4c097
  plan_head_after: fe530c5259e509707bf889c304a2048c83f270d1

tech-stack:
  added: []
  patterns:
    - "Explicit planner-tag mapping in the parity gate: a dict of implemented planners plus a default none, so a new planner is a deliberate gate change"
    - "A wrong-tag negative control mutates the irq row back to none and asserts the finding names the irq planner mismatch"
    - "Contract return text and profile narrative describe the same implemented trampoline while the evidence ceiling stays verbatim"

key-files:
  created: []
  modified:
    - src/hle_services.h
    - tests/gates/test_hle_parity.py
    - contracts/hle-services.json
    - docs/profile-agb-hle.md

key-decisions:
  - "The registry tag change is the only production-data change: src/cpu.c already dispatches the irq planner from the boundary sampler, so the tag now names implemented behavior without touching any mask-0 path"
  - "The parity gate maps planner tags with an explicit cpuset/irq dict plus a default none, and test_irq_planner_tag_fails fails if the irq row drifts back to none"
  - "The contract return text and profile narrative describe the same frame, sentinel, four return forms, pointer classes, and nested refusal; the evidence ceiling keeps its project-selected wording and direct no-Nintendo-BIOS-equivalence negation"
  - "No new profile field records the sentinel: it stays in the phase record and GBL_HLE_IRQ_RETURN_SENTINEL, so the pinned agb-hle profile and its digest are unchanged"

patterns-established:
  - "Planner-tag pinning: every implemented planner is an explicit parity-gate entry with a wrong-tag control"
  - "Contract-and-narrative pairing: the registry return text and the profile prose describe the same implemented behavior and the same evidence ceiling"

requirements-completed: [HLE-14, HLE-16, HLE-17]

coverage:
  - id: D1
    description: "The closed registry's irq row carries the irq planner tag, and the parity gate pins cpuset/irq/default-none with a wrong-tag control that fails if the tag drifts back to none"
    requirement: HLE-14
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R gates\\.hle\\.parity\\.unit"
        status: pass
    human_judgment: false
  - id: D2
    description: "The irq.return contract text describes the implemented frame, sentinel, four return forms, pointer classes, and nested refusal, and the profile narrative names the trampoline as implemented with its four must-nots, within the unchanged evidence ceiling"
    requirement: HLE-16
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R hle\\.lint"
        status: pass
      - kind: unit
        ref: "ctest --test-dir build/ci -R profile\\.lint\\.agb-hle"
        status: pass
      - kind: unit
        ref: "ctest --test-dir build/ci -R gates\\.hle\\.evidence\\.unit"
        status: pass
    human_judgment: false

duration: 10min
completed: 2026-12-10
status: complete
---

# Phase 51 Plan 04: Registry, Parity Gate, Contract, and Profile Narrative Summary

**The closed registry now tags `irq` as the `irq` planner, a wrong-tag control fails any drift back to `none`, and the contract and profile narrative describe the implemented trampoline — frame, sentinel, four return forms, pointer classes, nested refusal, and the four must-nots — inside the unchanged evidence ceiling.**

## Performance

- **Duration:** 10 min
- **Started:** 2026-12-10T09:59:15Z
- **Completed:** 2026-12-10T10:09:00Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- Changed the `irq` row's planner tag from `none` to `irq` in `GBL_HLE_SERVICE_TABLE`, leaving its name, kind, `GBL_HLE_NO_SWI`, and mask bit unchanged, and rewrote the planner-tag comment to name `cpuset` and `irq` as implemented planners and `none` as a registered-but-unimplemented named stop.
- Replaced the parity gate's two-value planner ternary with an explicit `PLANNERS` mapping (`cpuset` -> `cpuset`, `irq` -> `irq`, default `none`) and added `test_irq_planner_tag_fails`, which mutates the irq tag back to `none` and asserts the `irq planner tag` finding. All existing irq controls (`test_irq_mask_bit_fails`, `test_irq_row_with_swi_fails`, `test_irq_kind_drift_fails`, `test_wrong_planner_fails`) still pass.
- Replaced the `irq.return` contract text with the implemented behavior: an accepted boundary IRQ enters IRQ mode, saves `{r0-r3,r12,lr}` (24 bytes) at SP_irq minus 24, validates the `0x03007FFC` handler against zero/BIOS/I-O/unaligned/unmapped classes while forcing ARM, returns through the readable sentinel `0x03007FF4` accepting the sentinel and sentinel minus 4 for `BX LR`, `POP {pc}`, `LDMFD sp!, {...,pc}`, and `SUBS PC, LR, #4`, and refuses a nested entry with a named stop.
- Updated the `agb-hle` profile narrative to name the implemented IRQ trampoline and state explicitly that it does not acknowledge `IF`, does not write `0x03007FF8`, does not change `IME` or `IE`, and does not install a default handler, while keeping the project-selected, secondary-source-qualified, and no-Nintendo-BIOS-equivalence framing.
- Kept the `evidence_ceiling` string and the pinned `agb-hle` profile byte-identical in substance; no new profile field was added for the sentinel.

## Task Commits

Each task was committed atomically:

1. **Task 1: Registry irq planner tag and parity negative control** - `bf4323f1` (feat)
2. **Task 2: Contract return text and profile narrative** - `fe530c52` (docs)

**Plan metadata:** see the plan-completion commit that follows this SUMMARY.

## Files Created/Modified

- `src/hle_services.h` - `irq` planner tag `none` -> `irq`; planner-tag comment updated; no other row changed
- `tests/gates/test_hle_parity.py` - explicit `PLANNERS` mapping and `test_irq_planner_tag_fails` negative control
- `contracts/hle-services.json` - implemented `irq.return` text; `evidence_ceiling` unchanged
- `docs/profile-agb-hle.md` - implemented IRQ trampoline paragraph with the four must-nots

## Decisions Made

- The registry tag change is the only production-data change: `src/cpu.c` already dispatches the `irq` planner from the boundary sampler, so the tag now names implemented behavior and no mask-0 path changes.
- The parity gate pins planner tags with an explicit mapping rather than a name comparison, so a new implemented planner is a deliberate gate change; the wrong-tag control covers drift in the other direction.
- The contract and narrative describe the same implemented behavior and the same evidence ceiling; the sentinel stays recorded in the phase record and `GBL_HLE_IRQ_RETURN_SENTINEL`, so the pinned `agb-hle` profile and its digest are untouched.
- HLE-17 is shared with plan 51-03; this SUMMARY copies the plan's requirement array, and the shared-ID gate can now settle it because both declaring plans have SUMMARYs.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- The first canonical lane run failed `signature.tree` because a direct `python3 -m unittest` invocation during verification created `tests/gates/__pycache__/test_hle_parity.cpython-315.pyc`, which the signature gate correctly flags as a non-allowlisted binary. Removing the generated `__pycache__` directory and re-running the lane made it green; no source, test, contract, or profile file was affected.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The registry, parity gate, contract, and profile narrative now agree that `irq` is the implemented trampoline planner, with a negative control guarding drift.
- Phase 52 wait services can rely on the registry seam naming the implemented IRQ planner and on the contract/narrative describing the same trampoline behavior and evidence ceiling.
- The pinned `agb` v16 profile, the `agb-hle` profile bytes, and the mask-0 no-BIOS path are unchanged.

## Self-Check: PASSED

- `ctest --test-dir build/ci -R "gates\.hle\.parity\.unit"` passes (1/1).
- `ctest --test-dir build/ci -R "hle\.lint|profile\.lint\.agb-hle|gates\.hle\.(parity|evidence)\.unit"` passes (4/4).
- `cmake --workflow --preset ci` is green: inventory.junit reports 1329 expected, 603 ran, 726 skipped (allowed 726), 0 failures.
- Task commits exist on `gsd/phase-51-irq-trampoline`: `bf4323f1`, `fe530c52`.
