---
phase: 54-visible-retroarch-session-and-golden-sun-replay
plan: 06
subsystem: docs/verification-and-gates
tags: [docs, doc-claim, hle, libretro, registration-parity, cmake-gate]

# Dependency graph
requires:
  - phase: 54-visible-retroarch-session-and-golden-sun-replay
    plan: 03
    provides: "hle.libretro-session gate, controls twin, scenario names, and the HLE report schema"
  - phase: 54-visible-retroarch-session-and-golden-sun-replay
    plan: 04
    provides: "gates.phase54.owner-session.unit registration and the owner runbook"
  - phase: 54-visible-retroarch-session-and-golden-sun-replay
    plan: 05
    provides: "gates.phase54.replay.unit registration and the replay record"
provides:
  - "## HLE Libretro session report section in docs/verification.md"
  - "### HLE Libretro session gates section in docs/verify.md"
  - "doc_claim_check (HLE twin), two real-doc checks, and registration parity"
affects: [verify-work, phase-54-audit]

actuals:
  tokens: 3619
  tasks: 2
  commits: 2

tech-stack:
  added: []
  patterns:
    - "Doc-claim checks scope each section by heading level and require fixed fragments, the exact ceiling sentence, and no forbidden overclaim"
    - "Registration parity reads the real tests/core.cmake and tests/ci_gates.cmake and fails a synthetic copy with one removed gate name"

key-files:
  created: []
  modified:
    - docs/verification.md
    - docs/verify.md
    - tests/gates/libretro_hle_session_controls.cmake

key-decisions:
  - "The HLE controls twin repeats the Arkanoid doc_claim_check pattern verbatim so both lanes scope, fragment-check, ceiling-check, and overclaim-check the same way"
  - "Registration parity reads the real core and ci gate files and proves registration-missing with a synthetic removed-name copy, rather than trusting doc fragments alone"
  - "HLE-25 stays an open blocking-human gate; the docs record it as open and make no presentation or playability claim"

metrics:
  duration: 2min
  started: "2026-12-10T18:17:27Z"
  completed: "2026-12-10T18:19:34Z"
  tasks: 2
  files: 3

status: complete
plan_head_before: a7ef159355324db64870bd07891d7fc93262b93e
plan_head_after: 61ad85601f5f2fa5cad96ee85c04fa7b22befe6b
commits: 2
---

# Phase 54 Plan 06: HLE Session Docs and Registration Parity Summary

**Machine-checked HLE Libretro session report and gate-wiring docs, with section-scoped doc-claim checks and registration parity against the real core and ci gate files**

## Performance

- **Duration:** 2 min
- **Started:** 2026-12-10T18:17:27Z
- **Completed:** 2026-12-10T18:19:34Z
- **Tasks:** 2
- **Files changed:** 3

## Accomplishments

- `docs/verification.md` gains `## HLE Libretro session report`, documenting the built module and `libretro_hle_session` consumer on owned synthetic fixtures, the `gamebloke_hle` option (`none` default, `agb-hle`, v2 registration with a `SET_VARIABLES` v0 fallback), load install and reset re-apply of the mask and boot state, the `capture_epoch` published-capture count and the exact freshness rule, the owned input proof with its input-disabled control, the report shape and counters, the controls, and how to run it locally.
- `docs/verify.md` gains `### HLE Libretro session gates`, documenting `hle.libretro-session` and `hle.libretro-session-controls` (labels, scenarios, timeouts), `gates.phase54.owner-session.unit`, `gates.phase54.replay.unit`, their ci and ci+hygiene lane membership, and the sorted inventory requirement.
- `tests/gates/libretro_hle_session_controls.cmake` gains the Arkanoid `doc_claim_check` helper, synthetic good/gutted/overclaim negative controls (each rule fails for its own reason), real-doc checks for both sections, and a `doc_registration_check` that reads `tests/core.cmake` and `tests/ci_gates.cmake`.
- The registration parity check passes on the real files and fails a synthetic copy with `hle.libretro-session-controls` removed, reporting `registration-missing`.
- The controls twin now reports `cases=51 all-ok` and passes in the ci lane.

## Task Commits

1. **Task 1: Document the HLE session report and check its ceiling** - `64fdc402` (docs)
2. **Task 2: Document the gate wiring and check the second section** - `61ad8560` (docs)

**Plan metadata:** committed after SUMMARY creation (docs)

## Files Created/Modified

- `docs/verification.md` - `## HLE Libretro session report` section
- `docs/verify.md` - `### HLE Libretro session gates` section
- `tests/gates/libretro_hle_session_controls.cmake` - `doc_claim_check`, synthetic controls, two real-doc checks, registration parity, and the `registration-missing` negative control

## Decisions Made

- The HLE controls twin repeats the existing `libretro_session_controls.cmake` `doc_claim_check` pattern verbatim, so the Arkanoid and HLE lanes scope, fragment-check, ceiling-check, and overclaim-check the same way.
- Registration parity reads the real `tests/core.cmake` and `tests/ci_gates.cmake` rather than trusting doc fragments alone; a synthetic copy with one gate name removed must fail `registration-missing`.
- The docs name the actual registrations: `hle.libretro-session` and `hle.libretro-session-controls` are ci-lane, with timeouts 5 and 60; the phase 54 record gates carry `gate records unit` and run in ci+hygiene with timeout 60.
- `HLE-25` remains an open `blocking-human` gate. The docs state that presentation and playability remain `blocking-human`; they do not mark the gate complete.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## Threat Flags

None - no new network, auth, filesystem-write, or save/serialization surface. T-54-07 (exact ceiling sentence plus forbidden overclaim phrases in both scoped sections) and T-54-17 (documented gate names checked against the real registrations) are mitigated by the controls twin. T-54-SC does not apply: no registry packages were installed.

## Known Stubs

None. `HLE-25` is an intentionally open `blocking-human` gate, not a stub; it is documented as open and is not marked complete.

## Next Phase Readiness

- Both docs sections are green under the machine checks in the ci lane.
- The documented gate names, labels, scenarios, and lane membership match the registrations landed in plans 54-03, 54-04, and 54-05.
- The evidence ceiling is explicit in both sections: no compatibility, accuracy, real-time, presentation, playability, or Nintendo BIOS equivalence claim.
- `HLE-25` remains an open `blocking-human` gate for the owner's permitted-host session.

---

*Phase: 54-visible-retroarch-session-and-golden-sun-replay*
*Completed: 2026-12-10*

## Self-Check: PASSED

- Files exist: `docs/verification.md`, `docs/verify.md`, `tests/gates/libretro_hle_session_controls.cmake`, `54-06-SUMMARY.md`.
- Task commits `64fdc402` and `61ad8560` are ancestors of HEAD.
- `ctest --test-dir build/ci -R '^hle\.libretro-session-controls$'` passes with `cases=51 all-ok`.
