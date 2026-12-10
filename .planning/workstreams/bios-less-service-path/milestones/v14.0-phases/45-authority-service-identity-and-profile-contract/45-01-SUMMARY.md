---
phase: 45-authority-service-identity-and-profile-contract
plan: 01
subsystem: testing
tags: [gsd-records, decision-record, swi-identity, text-gate, ctest, cmake, python-unittest]

# Dependency graph
requires:
  - phase: 44-golden-sun-stop-attribution
    provides: first-stop evidence (Thumb SWI 0x0B at PC 0x08006864, 265 instructions / 34,935 cycles) and the G4 options note the owner chose S1 from
provides:
  - G4 decision record (S1 authorized, blocking-human, owner, 2026-12-08)
  - SWI 0x0B identity record labelled secondary-source-qualified with no primary-source claim
  - hermetic phase45_records text gate registered as gates.phase45.records.unit in the CI lane
affects: [45-02-profile, 45-03-registry, 45-04-runner, phase-46-hle-dispatch, phase-47-installed-consumer]

actuals:
  tokens: 4800
  tasks: 3
  commits: 3

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Tracked planning records validated by a hermetic Python text gate with ordered frontmatter keys"
    - "Gate red-turn proof by mutating a temp copy of the real record, never the tracked file"

key-files:
  created:
    - .planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-G4-DECISION.md
    - .planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-SWI-0B-IDENTITY.md
    - tests/gates/phase45_records.py
    - tests/gates/test_phase45_records.py
  modified:
    - tests/ci_gates.cmake
    - tests/inventory/ci.txt

key-decisions:
  - "Use a phase-specific schema string (gamebloke.phase45-decision/1 and gamebloke.phase45-swi-identity/1), not the phase44 options schema"
  - "Enforce a fixed ordered frontmatter key set in the gate, mirroring the phase44 record parser"
  - "Pin the exact authorization, no-BIOS, ordering and rights phrases after whitespace normalization so wrapped prose still matches"
  - "Keep gates.phase45.records.unit in the ci lane only (ci.txt), matching the ci_gates.cmake lane guard"

patterns-established:
  - "Record gate: parse ordered frontmatter, then assert pinned phrases and forbidden overstatements"
  - "Negative control: a temp-copy mutation must produce a finding so the gate cannot pass vacuously"

requirements-completed: [HLE-01]

coverage:
  - id: D1
    description: "G4 decision record states S1 authorization for the named cpuset subset and agb-hle profile, the no-BIOS-bytes/no-BIOS-file/no-private-content boundary, the no-implementation-first ordering fact, and the rights constraints"
    requirement: "HLE-01"
    verification:
      - kind: unit
        ref: "tests/gates/test_phase45_records.py#DecisionRecordTests"
        status: pass
    human_judgment: false
  - id: D2
    description: "SWI 0x0B identity record names Thumb DF0B and ARM SWI #0x0B0000 (EF0B0000) as CpuSet, states ARM SWI #0x0B is not the same service, labels the identity secondary-source-qualified, and records the unlocated primary source"
    requirement: "HLE-01"
    verification:
      - kind: unit
        ref: "tests/gates/test_phase45_records.py#IdentityRecordTests"
        status: pass
    human_judgment: false
  - id: D3
    description: "Hermetic records text gate registered as gates.phase45.records.unit and listed in the CI inventory"
    requirement: "HLE-01"
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^gates\\.phase45\\.records\\.unit$'"
        status: pass
    human_judgment: false

# Metrics
duration: 2min
completed: 2026-12-09
status: complete
plan_head_before: 8fbfa0d796313d9bb4a9162405b675c41bd575be
plan_head_after: c6cdf48e8e5ce3e29b40eba72229066467432dd8
---

# Phase 45 Plan 01: Authority and Service Identity Records Summary

**G4 S1 authorization and the SWI 0x0B CpuSet identity are now tracked, machine-checked records, committed in an order that proves no implementation preceded the decision.**

## Performance

- **Duration:** 2 min
- **Started:** 2026-12-09T04:28:40Z
- **Completed:** 2026-12-09T04:30:50Z
- **Tasks:** 3
- **Files modified:** 6 (4 created, 2 modified)

## Accomplishments

- `45-G4-DECISION.md` records the owner's S1 decision with the locked frontmatter (`gate: G4`, `gate_class: blocking-human`, `decision: S1`, `status: authorized`, `decided_by: owner`, `decided_at: 2026-12-08`), the authorization scope, the no-BIOS/no-private-content boundary, the "no implementation started before the decision" fact, and the verbatim rights constraints.
- `45-SWI-0B-IDENTITY.md` records Thumb `DF0B` and ARM `SWI #0x0B0000` (`EF0B0000`) as `CpuSet`, states ARM `SWI #0x0B` is not the same service, labels the identity `secondary-source-qualified`, and records the primary AGB System Call Reference as unlocated with no primary-source claim.
- `tests/gates/phase45_records.py` validates both records hermetically (ordered frontmatter, pinned phrases, forbidden overstatements); `tests/gates/test_phase45_records.py` proves the gate red-turns on a mutated temp copy. `gates.phase45.records.unit` passes in the CI lane.
- Commit order is provable in history: G4 record, then identity record, then the gate; no profile/runner/validator commit precedes the decision record.

## Task Commits

Each task was committed atomically:

1. **Task 1: Commit the G4 decision record (S1) as the first commit** - `9f7e3dd` (docs)
2. **Task 2: Commit the SWI 0x0B identity record** - `32f1352` (docs)
3. **Task 3: Add the hermetic records text gate and register it** - `c6cdf48` (test)

**Plan metadata:** final `docs(phase-45)` commit (summary, state, roadmap, requirements)

## Files Created/Modified

- `.planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-G4-DECISION.md` - owner G4 S1 authorization record
- `.planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-SWI-0B-IDENTITY.md` - SWI 0x0B identity record, secondary-source-qualified
- `tests/gates/phase45_records.py` - hermetic frontmatter/phrase validator for both records
- `tests/gates/test_phase45_records.py` - 16 hermetic unittest cases, including mutated-copy red-turn proofs
- `tests/ci_gates.cmake` - registers `gates.phase45.records.unit` in the CI lane
- `tests/inventory/ci.txt` - adds `gates.phase45.records.unit gate,unit`

## Decisions Made

- Used phase-specific schema strings (`gamebloke.phase45-decision/1`, `gamebloke.phase45-swi-identity/1`) so the phase-45 records cannot be mistaken for the phase-44 options note.
- Enforced a fixed ordered frontmatter key set in the gate, matching the established phase44 record-parser pattern.
- Matched pinned phrases after whitespace normalization, so wrapping the prose does not weaken the gate.
- Kept the gate in the `ci` lane only, consistent with `tests/ci_gates.cmake` being included under `GBL_LANE STREQUAL "ci"`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Created the configured phase branch before committing**
- **Found during:** Pre-execution setup
- **Issue:** The executor started on the protected `main` branch and the configured `gsd/phase-45-authority-service-identity-and-profile-contract` branch did not exist. The pre-commit guard refuses commits on the default branch.
- **Fix:** Created and switched to the configured phase branch off current HEAD, which holds the unpushed phase-45 planning commits (forking off `origin/main` would have dropped the PLAN/CONTEXT artifacts). No file content changed.
- **Files modified:** none
- **Verification:** `git rev-parse --abbrev-ref HEAD` reports the phase branch; all three task commits landed on it.
- **Committed in:** branch setup (no commit)

---

**Total deviations:** 1 auto-fixed (1 blocking)
**Impact on plan:** No scope change. The branch is the project's configured phase branch; the task commits and plan ordering are unaffected.

## Issues Encountered

- Pre-existing uncommitted changes to `.planning/config.json` and `.planning/workstreams/bios-less-service-path/state.json` were present before execution and were left untouched by this plan.
- `git.base-branch --is-protected main` returns `true` in this repo, so committing on `main` is intentionally blocked; the phase branch is the correct target.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The authority layer for Phase 45 is in place: later profile/registry/runner plans can cite the S1 scope and the secondary-source-qualified identity.
- `gates.phase45.records.unit` is green and registered in the CI lane; the gate red-turns on a mutated record copy.
- No BIOS bytes, BIOS file, or private content were added; the tracked records are public-CI safe.

## Self-Check: PASSED

- `45-G4-DECISION.md` exists; commit `9f7e3dd` is its only introducing commit.
- `45-SWI-0B-IDENTITY.md` exists; commit `32f1352` is its only introducing commit.
- `gates.phase45.records.unit` passes (ctest, 546/546) and is listed once in `tests/inventory/ci.txt`.
- Commits `9f7e3dd`, `32f1352`, `c6cdf48` are ancestors of HEAD.

---
*Phase: 45-authority-service-identity-and-profile-contract*
*Completed: 2026-12-09*
