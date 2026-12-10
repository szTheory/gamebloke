---
phase: 50-contract-registry-profile-and-hle-boot-state
plan: 04
subsystem: profile-evidence
tags: [hle, profile, boot-state, evidence-pins, doc-sync]

# Dependency graph
requires:
  - phase: 50-contract-registry-profile-and-hle-boot-state
    plan: 03
    provides: six-name bounded provider-list parser and the named not-implemented stop
provides:
  - agb-hle profile_version 2 with the six-service provider and service list
  - project-selected bios_boot_state object and its documented values
  - "## BIOS boot state" narrative table and the named-stop policy
  - reconciled agb-hle v2 pins in the evidence manifest, unit gate, and runner controls
affects: [50-05, 50-06, 51, 52, 53, 54]

actuals:
  tokens: 3269
  tasks: 2
  commits: 3

plan_head_before: acfd33be1306c0511d54526195d10b3ae7ac1511
plan_head_after: d81db7e56172c52fc32ff0c8bed7cb19965fab2b

tech-stack:
  added: []
  patterns:
    - profile identity is a coordinated wave across JSON, narrative, manifest, and every consumer pin
    - a project-selected boot state is labeled in the profile and repeated as a synchronized doc table

key-files:
  created: []
  modified:
    - profiles/agb-hle.json
    - docs/profile-agb-hle.md
    - tests/gates/profile_case.cmake
    - contracts/hle-evidence.json
    - tests/gates/test_hle_evidence.py
    - tests/gates/hle_runner.cmake
    - tests/gates/runner_relocation.cmake
    - tests/runner_test.c

key-decisions:
  - "profile_version becomes 2 while contract_version stays 16, so the cloned v16 policy sections keep their minimum-version checks."
  - "The boot state carries classification, hardware_qualification, and equivalence labels alongside the five documented values, so the profile cannot imply Nintendo BIOS equivalence."
  - "The provider and hle.services arrays use the same six names in the same order, at the runner's six-token run-time bound."
  - "The doc's pinned hle.services sentence names all six services and ends immediately after the last name, keeping the doc-sync match bounded to the sentence."

patterns-established:
  - "A profile identity bump lands with its narrative and every evidence pin in one wave; the full CI lane is the check that no pin was missed."

requirements-completed: [HLE-13]

coverage:
  - id: D1
    description: "agb-hle is profile_version 2 with the six-name provider/service list and a project-selected bios_boot_state, and the narrative matches."
    requirement: HLE-13
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^profile\\.lint\\.agb-hle$'"
        status: pass
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^profile\\.pos\\.agb_hle$'"
        status: pass
    human_judgment: false
  - id: D2
    description: "The evidence manifest, unit gate, runner gate, relocation gate, and runner test pin v2 and the full provider."
    requirement: HLE-13
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^gates\\.hle\\.evidence\\.unit$'"
        status: pass
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^hle\\.runner\\.cpuset$'"
        status: pass
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^runner\\.relocation$'"
        status: pass
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^runner\\.unit$'"
        status: pass
    human_judgment: false
  - id: D3
    description: "The agb v16 profile bytes and the historical Phase 48 replay record are unchanged."
    requirement: HLE-13
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^gates\\.phase49\\.evidence\\.unit$'"
        status: pass
      - kind: other
        ref: "git diff --stat acfd33be..HEAD -- profiles/agb.json (empty) and grep -c hle:cpuset 48-REPLAY.md (2)"
        status: pass
    human_judgment: false

duration: 7min
completed: 2026-12-10
status: complete
---

# Phase 50 Plan 04: Profile v2 and HLE Boot State Summary

**agb-hle v2 declaring the six-service provider and a project-selected BIOS boot state, with every evidence pin reconciled and agb v16 untouched**

## Performance

- **Duration:** 7 min
- **Started:** 2026-12-10T06:42:30Z
- **Completed:** 2026-12-10T06:49:57Z
- **Tasks:** 2
- **Files modified:** 8

## Accomplishments

- Bumped `profiles/agb-hle.json` to `profile_version: 2` while keeping `contract_version: 16`, and set the provider and `hle.services` lists to the same six names in the same order.
- Added the top-level `bios_boot_state` object with the project-selected classification, UNKNOWN hardware qualification, not-Nintendo-BIOS-equivalent label, the three stack pointers, the zero flag word, the zero handler pointer, and the apply/reapply policy.
- Rewrote the `## BIOS provider` narrative for the full provider, the `hle-service-not-implemented` named stop, and the six-token run-time bound, and added a synchronized `## BIOS boot state` table.
- Reconciled every `agb-hle` identity pin: the evidence manifest, the unit-gate constants and provider-drift anchor, the runner gate claim and closing message, the relocation gate, and the in-process runner assertion.
- Proved `profiles/agb.json` and the historical Phase 48 replay record are unchanged.

## Task Commits

1. **Task 1: Profile v2, narrative, and profile positives** - `e2f9c8d3` (feat)
2. **Task 2: Pin-drift wave for the agb-hle v2 identity** - `60c007a0` (test)
3. **Follow-up: retarget the doc extra-name control** - `d81db7e5` (test)

## Files Created/Modified

- `profiles/agb-hle.json` - v2 identity, six-service lists, and the `bios_boot_state` object.
- `docs/profile-agb-hle.md` - v2 version lines, full-provider paragraph, pinned service sentence, and the `## BIOS boot state` table.
- `tests/gates/profile_case.cmake` - v2 positive regexes, full-list escaped/nested anchors, and the retargeted extra-name control.
- `contracts/hle-evidence.json` - `agb_hle_profile` v2 and full provider; `agb` v16 pin and checks list unchanged.
- `tests/gates/test_hle_evidence.py` - `AGB_HLE_VERSION = 2`, full `AGB_HLE_PROVIDER`, and the full-list drift anchor.
- `tests/gates/hle_runner.cmake` - full-provider happy-path claim and closing message.
- `tests/gates/runner_relocation.cmake` - full-provider relocation expectation.
- `tests/runner_test.c` - full-provider assertion for the `GBL_RUNNER_TEST_AGB_HLE_PROFILE` execute call.

## Decisions Made

- Kept `contract_version: 16`; only `profile_version` moved to 2, preserving the CPU/IRQ/PPU/audio minimum-version checks.
- Used the research's exact `bios_boot_state` key set and string spellings so Phase 50-05 can pin them with stable reason codes.
- Wrote the doc's pinned `hle.services` sentence to end immediately after `irq`, so the bounded sentence match cannot see an extra backticked name.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Retargeted the doc extra-name negative control**
- **Found during:** Canonical `cmake --workflow --preset ci` verification
- **Issue:** `profile.nc.bad_hle_service` anchored its extra-backticked-name mutation on the retired doc text `list names `cpuset`, whose`. The v2 sentence no longer contains `, whose`, so `gbl_text_mutate` reported `mutate: no-match` and the control failed.
- **Fix:** Anchored the mutation on the full v2 sentence and appended `` `other` `` before the period, preserving the control's intent (an extra name in the pinned sentence is a `doc-hle-mismatch`, not a substring hit).
- **Files modified:** `tests/gates/profile_case.cmake`
- **Verification:** `profile.nc.bad_hle_service` passes; the full `cmake --workflow --preset ci` lane is green.
- **Committed in:** `d81db7e5`

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** The fix is the direct consequence of the task 1 narrative change and is test-control only. No scope creep.

## Issues Encountered

- The first full CI run failed only on `profile.nc.bad_hle_service`; the control anchor was retargeted and the full lane re-run green.
- `gsd_run query requirements.mark-complete HLE-13` replaced the `.planning/REQUIREMENTS.md` symlink with a regular file instead of writing through it. The symlink was restored with `git checkout -- .planning/REQUIREMENTS.md`, and the HLE-13 checkbox and traceability row were applied directly to `.planning/workstreams/bios-less-service-path/REQUIREMENTS.md`.

## User Setup Required

None - no external service configuration required.

## Verification

- Task 1 verify: `cmake --build --preset ci` succeeded; `profile.lint.agb-hle` and `profile.pos.agb_hle` passed (2/2).
- Task 2 verify: `cmake --build --preset ci` succeeded; `gates.hle.evidence.unit`, `gates.phase49.evidence.unit`, `hle.runner.cpuset`, `runner.relocation`, and `runner.unit` passed (15/15 matched).
- Canonical `cmake --workflow --preset ci` is green: `junit.xml` reports 1326 tests, 0 failures, 0 errors, 726 allowed diagnostics skips; the post `inventory.junit` step passed.
- `git diff --stat acfd33be..HEAD -- profiles/agb.json` is empty; the Phase 48 replay record still records `hle:cpuset` twice and was not modified.

## Next Phase Readiness

- The `agb-hle` profile now declares the full provider and the explicit boot state, ready for 50-05 to add the boot-state gate reason codes and doc-sync enforcement.
- Every consumer pin names v2 and the full provider, so later phases inherit one consistent identity.
- `agb` v16 and the mask-0 no-BIOS path are unchanged and still proven by the existing differential.

---
*Phase: 50-contract-registry-profile-and-hle-boot-state*
*Completed: 2026-12-10*

## Self-Check: PASSED

- All eight modified files and this SUMMARY exist.
- Task commits `e2f9c8d3`, `60c007a0`, and `d81db7e5` are ancestors of HEAD.
- Full `cmake --workflow --preset ci` passed with 0 JUnit failures and a passing inventory post step.
