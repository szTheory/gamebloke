---
phase: 55-re-profile-jsmolka-libfuturo-and-close-out
plan: 05
subsystem: evidence
tags: [evidence-ceiling, hermetic-gate, ci, hygiene, records, overclaim]

# Dependency graph
requires:
  - phase: 55-01
    provides: "55-REPROFILE.md with the measured post-fix characterization"
  - phase: 55-02
    provides: "55-JSMOLKA.md with the pinned pass-count table"
  - phase: 55-04
    provides: "55-LIBFUTURO.md with the validated RGB24 prototype literals"
provides:
  - "docs/v15.0-evidence-ceiling.md: the exact v15.0 ceiling, non-claims, preserved agb v16 evidence, local lanes, open gates, and scope"
  - "tests/gates/phase55_evidence.py: hermetic ceiling and three-lane-record gate"
  - "gates.phase55.evidence.unit: ci and hygiene record gate"
affects: [55-06, "v15.0 milestone audit"]

# Actuals (#2632)
actuals:
  tokens: 11794
  tasks: 2
  commits: 2
  plan_head_before: fbdc5f6525089e2e60f8a63dd6195ccf6b5afe4c
  plan_head_after: 829a4a2912068a7965073706427654ea36ca5117

tech-stack:
  added: []
  patterns:
    - "Import the Phase 49 overclaim engine instead of reimplementing it"
    - "Copy the Phase 54 ordered-frontmatter and redaction machinery for lane records"
    - "Accept both re-profile shapes: measured with counters, or skipped-arm-toolchain-absent without"

key-files:
  created:
    - docs/v15.0-evidence-ceiling.md
    - tests/gates/phase55_evidence.py
    - tests/gates/test_phase55_evidence.py
  modified:
    - tests/ci_gates.cmake
    - tests/inventory/ci.txt
    - tests/inventory/hygiene.txt
    - .gitignore

key-decisions:
  - "The ceiling names the exact six-service batch, the Phase 54 HARNESS_FAIL/cpu-time-refused outcome at 759,909 cycles with no recorded next stop and a valid frame at epoch 2, and the three Phase 55 local lanes."
  - "The gate imports phase49_evidence for the negation-aware overclaim engine and copies phase54_replay for frontmatter, redaction, and the wrapped-digest scan; neither prior module is edited."
  - "The re-profile check requires guest-work counter names only when status is measured, so a skipped-arm-toolchain-absent record without a counter table is accepted."
  - "The jsmolka record is checked for the pinned revision, ci_gate: none, the 91/102/13 counts, the stop tests, and the not-a-full-suite-pass sentence; a full-suite claim and a 64-hex digest are refused."
  - "The libfuturo record is checked for the four none fields, the actual 40-hex HEAD, the conversion literals, and no adoption; a 64-hex digest is refused."

patterns-established:
  - "Record gate registration: gbl_add_test in the ci+hygiene block with LABELS gate records unit, TIMEOUT 60, and sorted rows in both inventories."

requirements-completed: [HLE-30]

coverage:
  - id: D1
    description: "The v15.0 evidence ceiling is recorded and machine-checked for every required phrase, the exact non-claim sentence, the agb v16 pin, and the no-tag/no-release/no-publication scope."
    requirement: HLE-30
    verification:
      - kind: unit
        ref: "tests/gates/test_phase55_evidence.py"
        status: pass
    human_judgment: false
  - id: D2
    description: "gates.phase55.evidence.unit is registered in ci and hygiene, checks the three lane records, and accepts both re-profile shapes."
    requirement: HLE-30
    verification:
      - kind: integration
        ref: "cmake --preset ci && ctest --test-dir build/ci -R '^gates\\.phase55\\.evidence\\.unit$' --output-on-failure"
        status: pass
      - kind: integration
        ref: "cmake --workflow --preset hygiene"
        status: pass
    human_judgment: false

duration: 8min
completed: 2026-12-10
status: complete
---

# Phase 55 Plan 05: v15.0 evidence ceiling and hermetic gate Summary

**The exact v15.0 ceiling, its non-claims, and all three Phase 55 lane records are now machine-checked in ci and hygiene, with both re-profile shapes accepted.**

## Performance

- **Duration:** ~8 min
- **Started:** 2026-12-10T21:12Z
- **Completed:** 2026-12-10T21:20Z
- **Tasks:** 2
- **Files modified:** 7 (3 created, 4 modified)

## Accomplishments

- `docs/v15.0-evidence-ceiling.md` states the exact ceiling: the `hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq` batch under `agb-hle` v2, owned synthetic ROMs in public CI, the Phase 54 `HARNESS_FAIL`/`cpu-time-refused` outcome at `759,909` cycles with no recorded next stop and a valid frame at epoch 2, and the three Phase 55 local lanes.
- `tests/gates/phase55_evidence.py` reuses the Phase 49 overclaim engine and the Phase 54 frontmatter/redaction machinery to check the ceiling, the `agb` v16 pin, and `55-REPROFILE.md`, `55-JSMOLKA.md`, and `55-LIBFUTURO.md`; both `measured` (with counters) and `skipped-arm-toolchain-absent` (without) re-profile records pass.
- `tests/gates/test_phase55_evidence.py` has 53 tests with a red case per rule: missing phrases, every assertive overclaim form, wrong profile version/hash/id/schema, wrong jsmolka count, missing stop phrase, full-suite claim, libfuturo adoption claim, 64-hex digests, a `/private/` path, and missing files.
- `gates.phase55.evidence.unit` is registered in the shared ci+hygiene block with `LABELS gate records unit`, `TIMEOUT 60`, and sorted rows in both inventories.

## Task Commits

Each task was committed atomically:

1. **Task 1: Write the v15.0 ceiling and the hermetic gate with its controls** - `de301fa4` (feat)
2. **Task 2: Register gates.phase55.evidence.unit in ci and hygiene** - `829a4a29` (feat)

**Plan metadata:** pending (docs: complete plan)

## Files Created/Modified

- `docs/v15.0-evidence-ceiling.md` - The public v15.0 ceiling record enforced by `gates.phase55.evidence.unit`.
- `tests/gates/phase55_evidence.py` - Hermetic gate for the ceiling, the `agb` v16 pin, and the three lane records.
- `tests/gates/test_phase55_evidence.py` - 53 positive and negative controls for every gate rule.
- `tests/ci_gates.cmake` - Registers `gates.phase55.evidence.unit` in the ci+hygiene block.
- `tests/inventory/ci.txt` - Sorted `gates.phase55.evidence.unit gate,records,unit` row.
- `tests/inventory/hygiene.txt` - Sorted `gates.phase55.evidence.unit gate,records,unit` row.
- `.gitignore` - Ignores generated Python bytecode so the signature tree scan stays clean.

## Decisions Made

- The ceiling names the exact six-service batch and the exact Phase 54 outcome rather than a generic HLE summary, so the gate can pin every value.
- The gate imports `phase49_evidence` and copies the Phase 54 frontmatter/redaction helpers; neither prior module is modified.
- The jsmolka counts (91/102/13) and the stop tests are pinned as required phrases; a full-suite claim is refused with a negation-aware pattern.
- The libfuturo HEAD is validated as 40 lowercase hex, and the four `none` fields plus the conversion literals are required.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Ignored generated Python bytecode**
- **Found during:** Task 2 (hygiene workflow verification)
- **Issue:** The hygiene workflow's `signature.tree` gate failed with `binary-not-allowlisted: tests/gates/__pycache__/phase49_evidence.cpython-315.pyc`. The bytecode was pre-existing generated output and was not gitignored, so the tree scan treated it as an unlisted binary.
- **Fix:** Added `__pycache__/` and `*.pyc` to `.gitignore` so the scan excludes generated bytecode.
- **Files modified:** `.gitignore`
- **Verification:** `cmake --workflow --preset hygiene` then passed 85/85.
- **Committed in:** `829a4a29` (part of Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 Rule 3)
**Impact on plan:** The `.gitignore` change is required for the hygiene lane to pass on a working tree that has run the Python gates. No source, test, or profile behavior changed.

## Issues Encountered

None beyond the deviation above.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- HLE-30's machine-checked half is satisfied. Plan 06 writes `55-CLOSE-OUT.md` and updates the workstream state; HLE-25 remains `blocking-human`.
- No tag, release, publication, or libfuturo extension-request filing was made. `profiles/agb.json` remains at the v16 pin.

---
*Phase: 55-re-profile-jsmolka-libfuturo-and-close-out*
*Completed: 2026-12-10*

## Self-Check: PASSED

- All three task files and the SUMMARY exist.
- Both task commits (`de301fa4`, `829a4a29`) are ancestors of HEAD.
- `python3 -B tests/gates/phase55_evidence.py` prints `phase55-evidence ok` and exits 0.
