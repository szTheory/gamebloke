---
phase: 50-contract-registry-profile-and-hle-boot-state
plan: 05
subsystem: profile-gate
tags: [hle, profile, boot-state, gate, doc-sync, negative-controls]

# Dependency graph
requires:
  - phase: 50-contract-registry-profile-and-hle-boot-state
    plan: 04
    provides: agb-hle v2 with the project-selected bios_boot_state object and its doc table
provides:
  - gbl__profile_bios_boot_state pinning every project-selected boot-state value
  - bad-bios-boot-state and bad-bios-boot-state-equivalence reason codes
  - gbl__profile_doc_bios_boot_state_sync pinning the ## BIOS boot state table
  - doc-bios-boot-state-mismatch reason code
  - bad_bios_boot_state negative control registered in both inventories
affects: [50-06, 51, 52, 53, 54]

actuals:
  tokens: 3207
  tasks: 1
  commits: 1

plan_head_before: 6555f7e75f3ae3784810645b9c7fcd2b2a442e7d
plan_head_after: 15139022d8e987f78c5f530959cbcdebe92fcb11

tech-stack:
  added: []
  patterns:
    - a project-selected behavioral contract is pinned field by field in the profile gate and repeated as a synchronized doc table
    - the required-fields-only path carries the value validator so focused negatives reach it without the full document sync

key-files:
  created: []
  modified:
    - cmake/CheckProfile.cmake
    - tests/gates/profile_case.cmake
    - tests/gates.cmake
    - tests/inventory/ci.txt
    - tests/inventory/hygiene.txt

key-decisions:
  - "The boot-state value check runs from gbl__profile_required_fields and is gated on a non-empty hle.services array, so agb v16 skips it and the required-fields-only negatives still reach it."
  - "The equivalence label gets its own reason code so an unnegated Nintendo BIOS claim is reported as bad-bios-boot-state-equivalence, not a generic value mismatch."
  - "The doc sync compares the whole pinned ## BIOS boot state table exactly, so a stale value, a missing section, or an extra row all report doc-bios-boot-state-mismatch."
  - "zero_handler_policy is checked outside the pipe-delimited row list because its canonical text contains a semicolon."

patterns-established:
  - "A profile-declared boot contract lands with a value validator, a synchronized doc table, and a negative control that plants one mutation per reason code."

requirements-completed: [HLE-13]

coverage:
  - id: D1
    description: "The profile gate pins every project-selected BIOS boot-state value and the doc table, and the bad_bios_boot_state control proves each planted mutation fails with its expected code."
    requirement: HLE-13
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^(profile\\.lint|profile\\.lint\\.agb-hle|profile\\.pos\\.agb_hle|profile\\.nc\\.bad_bios_boot_state|profile\\.nc\\.bad_hle_service)$'"
        status: pass
      - kind: integration
        ref: "cmake --workflow --preset ci (junit.xml: 1327 tests, 0 failures, 0 errors, 726 allowed skips)"
        status: pass
    human_judgment: false

duration: 6min
completed: 2026-12-10
status: complete
---

# Phase 50 Plan 05: Profile BIOS Boot-State Gate Summary

**Project-selected BIOS boot state pinned field by field in the profile gate, mirrored by an exact `## BIOS boot state` doc table, with a negative control that proves each planted mutation fails**

## Performance

- **Duration:** 6 min
- **Started:** 2026-12-10T06:53:13Z
- **Completed:** 2026-12-10T06:59:11Z
- **Tasks:** 1
- **Files modified:** 5

## Accomplishments

- Added `gbl__profile_bios_boot_state`, called from `gbl__profile_required_fields` and gated on a non-empty `hle.services` array, pinning the object shape, `classification`, `hardware_qualification`, `equivalence`, the three stack pointers, the zero flag word and handler pointer, `zero_handler_policy`, `apply`, and `reapply`.
- Added `gbl__profile_doc_bios_boot_state_sync`, called from `gbl__profile_doc_sync` under the same gate, requiring the exact pinned `## BIOS boot state` table and reporting `doc-bios-boot-state-mismatch`.
- Added the `bad_bios_boot_state` control with a wrong `sp_irq`, an unnegated `nintendo-bios-equivalent` claim, a removed object, and a stale doc row, and registered it in `tests/gates.cmake` and both inventories.
- Kept `profile.lint` on `agb` v16 green: the profile declares no `hle.services` and its narrative has no boot-state section.

## Task Commits

1. **Task 1: Boot-state validator, doc sync, and profile negatives** - `15139022` (feat)

## Files Created/Modified

- `cmake/CheckProfile.cmake` - boot-state value validator, doc table sync, reason-code comment.
- `tests/gates/profile_case.cmake` - `bad_bios_boot_state` case with four planted mutations.
- `tests/gates.cmake` - registered `profile.nc.bad_bios_boot_state`.
- `tests/inventory/ci.txt` - added the control row in sorted order.
- `tests/inventory/hygiene.txt` - added the control row in sorted order.

## Decisions Made

- Gated both the value check and the doc sync on a non-empty `hle.services` array, matching the phase's scoping decision; `agb` v16 remains unaffected.
- Reported a non-`not-nintendo-bios-equivalent` string with `bad-bios-boot-state-equivalence`, while a missing or non-string field stays `bad-bios-boot-state`.
- Compared the whole doc table exactly so missing sections, stale values, and extra rows share one stable code.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Verification

- Focused selector: `profile.lint`, `profile.lint.agb-hle`, `profile.pos.agb_hle`, `profile.nc.bad_bios_boot_state`, and `profile.nc.bad_hle_service` all passed (5/5).
- Canonical `cmake --workflow --preset ci` is green: `junit.xml` reports 1327 tests, 0 failures, 0 errors, 726 allowed diagnostics skips; the `inventory.junit` post step passed with the expected count.
- `profiles/agb.json` and its evidence pin are untouched; `profile.lint` still passes without a `## BIOS boot state` section.

## Next Phase Readiness

- The boot-state contract now has gate teeth, so 50-06 can consume the pinned values with confidence that a profile or doc drift fails first.
- The new reason codes and control are registered, so the full lane reports any future boot-state drift.

---
*Phase: 50-contract-registry-profile-and-hle-boot-state*
*Completed: 2026-12-10*

## Self-Check: PASSED

- All five modified files and this SUMMARY exist.
- Task commit `15139022` is an ancestor of HEAD.
- Full `cmake --workflow --preset ci` passed with 0 JUnit failures and a passing inventory post step.
