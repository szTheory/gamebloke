---
phase: 52-halt-and-intrwait-vblankintrwait
plan: 03
subsystem: cpu-hle
tags: [gba, arm7tdmi, hle, swi, halt, intrwait, vblankintrwait, determinism, parity-gate, state-digest]

# Dependency graph
requires:
  - phase: 52-halt-and-intrwait-vblankintrwait
    plan: 01
    provides: the per-service planner dispatcher and the shared wait fixture
  - phase: 52-halt-and-intrwait-vblankintrwait
    plan: 02
    provides: gbl_cpu_state.intrwait_active/intrwait_flags and the intrwait/vblankintrwait registry tags
provides:
  - intrwait_active and intrwait_flags coverage in gbl_test_cpu_equal, gbl_test_cpu_is_direct_start, and gbl_test_digest_cpu
  - two CHECK_CPU_FIELD mutation controls for the wait fields
  - test_hle_wait_state_helpers and a 27-assertion hle.wait suite
  - explicit PLANNERS mapping for halt/intrwait/vblankintrwait plus three wrong-tag negative controls
affects: [52-04, 53, 54]

# Actuals (#2632) — chars/4 over the realized diff (estimate was 28000 tokens)
actuals:
  tokens: 1794
  tasks: 2
  commits: 2
  plan_head_before: 9c30a2f0c172cb4f3b4514f43d5564853946423f
  plan_head_after: f0e44fba8dd8a19823079a5a53fb6e39cdab96b4

tech-stack:
  added: []
  patterns:
    - "The canonical CPU equality, direct-start predicate, digest, and CHECK_CPU_FIELD mutation control all inspect every wait-state field, so a wait-state difference cannot pass silently"
    - "Every implemented planner tag is pinned in the parity gate's explicit PLANNERS mapping with a wrong-tag negative control"

key-files:
  created: []
  modified:
    - tests/state_check.h
    - tests/cpu_test.c
    - tests/gates/test_hle_parity.py

key-decisions:
  - "test_hle_wait_state_helpers uses two test_case assertions: a fresh load must be direct-start, and a wait-state change must break direct-start, canonical equality, and the digest at once"
  - "The parity gate fixes a mapping mismatch by correcting the registry tag, never by relaxing the gate"

patterns-established:
  - "A new CPU state field lands in gbl_test_cpu_equal, gbl_test_cpu_is_direct_start, gbl_test_digest_cpu, and a CHECK_CPU_FIELD entry in the same change that adds it"

requirements-completed: [HLE-18, HLE-19, HLE-20]

coverage:
  - id: D1
    description: "intrwait_active and intrwait_flags are compared by gbl_test_cpu_equal, required zero by gbl_test_cpu_is_direct_start, and folded into gbl_test_digest_cpu"
    requirement: HLE-20
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#test_hle_wait_state_helpers (build/ci/cpu_test hle.wait)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Two CHECK_CPU_FIELD mutation controls make a change to either wait field fail the canonical equality and digest state-field test"
    requirement: HLE-20
    verification:
      - kind: unit
        ref: "tests/cpu_test.c#test_lifecycle (build/ci/cpu_test lifecycle)"
        status: pass
    human_judgment: false
  - id: D3
    description: "The parity gate maps halt, intrwait, and vblankintrwait to their planner tags and rejects a wrong tag for any of them"
    requirement: HLE-18
    verification:
      - kind: unit
        ref: "tests/gates/test_hle_parity.py#test_halt_planner_tag_fails; test_intrwait_planner_tag_fails; test_vblankintrwait_planner_tag_fails (ctest -R gates.hle.parity.unit)"
        status: pass
    human_judgment: false
  - id: D4
    description: "The existing cpu.hle and cpu.hle.determinism suites prove the CpuSet plan, executor, cycles, trace, and registers are byte-identical after the dispatch refactor"
    requirement: HLE-20
    verification:
      - kind: unit
        ref: "build/ci/cpu_test hle; build/ci/cpu_test hle.determinism; build/ci/cpu_test hle.irq"
        status: pass
    human_judgment: false

duration: 1 min
completed: 2026-12-10
status: complete
---

# Phase 52 Plan 03: Wait-state determinism and parity mapping Summary

**The two wait fields now feed the canonical CPU equality, direct-start predicate, digest, and mutation control, and the parity gate pins the halt/intrwait/vblankintrwait planner tags with three wrong-tag drift controls while the CpuSet suites stay byte-identical.**

## Performance

- **Duration:** 1 min
- **Started:** 2026-12-10T12:35:20Z
- **Completed:** 2026-12-10T12:36:46Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments
- Added `intrwait_active` and `intrwait_flags` to `gbl_test_cpu_equal`, `gbl_test_cpu_is_direct_start`, and `gbl_test_digest_cpu` so a wait-state difference cannot pass silently.
- Added two `CHECK_CPU_FIELD` mutation controls and `test_hle_wait_state_helpers`; `hle.wait` is now 27 assertions.
- Added the halt/intrwait/vblankintrwait entries to the parity gate's explicit `PLANNERS` mapping and three wrong-tag negative controls.
- Confirmed `cpu.hle`, `cpu.hle.determinism`, and `cpu.hle.irq` pass unchanged, proving the dispatch refactor left CpuSet byte-identical.

## Task Commits

Each task was committed atomically:

1. **Task 1: Canonical state coverage for the wait fields** - `edfb5c66` (test)
2. **Task 2: Parity planner mapping and CpuSet regression proof** - `f0e44fba` (test)

**Plan metadata:** see final docs commit.

## Files Created/Modified
- `tests/state_check.h` - `intrwait_active`/`intrwait_flags` in equality, direct-start, and digest helpers.
- `tests/cpu_test.c` - two `CHECK_CPU_FIELD` entries, `test_hle_wait_state_helpers`, `hle.wait` count 25 -> 27.
- `tests/gates/test_hle_parity.py` - `PLANNERS` entries and three wrong-tag negative controls.

## Decisions Made
- `test_hle_wait_state_helpers` uses two `test_case` assertions: a fresh load must be direct-start, and a single wait-state change must break direct-start, canonical equality, and the digest together.
- The parity gate is never relaxed: a planner mismatch is fixed by correcting the registry tag.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Ready for plan 52-04 to complete the remaining phase artifacts (contract prose, docs, and registration chain).
- The full canonical lane (`cmake --workflow --preset ci`) runs at the phase gate, not per task.
- No blockers.

---
*Phase: 52-halt-and-intrwait-vblankintrwait*
*Completed: 2026-12-10*

## Self-Check: PASSED
