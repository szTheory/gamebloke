---
phase: 53-cpufastset-and-runner-result-evidence-integration
plan: 04
subsystem: cpu/hle
tags: [hle, cpufastset, relocation, installed-consumer, runner, evidence, ci]

# Dependency graph
requires:
  - phase: 53-cpufastset-and-runner-result-evidence-integration
    plan: 03
    provides: owned-hle-cpufastset.gba and the hle.runner.cpufastset build-tree gate
  - phase: 53-cpufastset-and-runner-result-evidence-integration
    plan: 01
    provides: CpuFastSet planner/executor and guard stop
provides:
  - second gbl_check_relocation_hle run for owned-hle-cpufastset.gba
  - installed-profile assertion of the full provider, semantic pass, and case_id 4802
  - installed-runner mask-0 control asserting GUEST_STOP/no-bios-swi on the same ROM
affects: []

actuals:
  tokens: 1293
  tasks: 1
  commits: 1
plan_head_before: c661570a2ba694b945a45fee8f03cafc8d24484b
plan_head_after: eab974b415e549cd1175b997fe3728b678161cd4

tech-stack:
  added: []
  patterns:
    - Installed-consumer relocation check cloned from the CpuSet run for a second owned ROM
    - Mask-0 control on the relocated runner proving the installed profile enables HLE

key-files:
  created: []
  modified:
    - tests/gates/runner_relocation.cmake

key-decisions:
  - "The CpuFastSet relocation run reuses the locally rebuilt clean_env and installed_runner inside gbl_check_relocation_hle rather than adding a new test registration"
  - "The installed cpufastset run asserts the same full provider and semantic pass as the build-tree gate, with case_id 4802, and returns installed-profile-observation-mismatch on any field mismatch"
  - "The mask-0 control uses a distinct installed-cpufastset-mask0-control-failed reason so a profile-vs-ROM regression is diagnosable"
  - "Both new JSON outputs are added to the existing host-path leak check"

requirements-completed: [HLE-22]

coverage:
  - id: D1
    description: "The installed/moved runner re-runs owned-hle-cpufastset.gba under the installed agb-hle profile and reports GUEST_STOP/unregistered-content with the full provider, semantic pass, and case_id 4802"
    requirement: HLE-22
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R \"runner\\.relocation\""
        status: pass
    human_judgment: false
  - id: D2
    description: "The same installed runner with no profile stops GUEST_STOP/no-bios-swi on that ROM, proving the installed profile rather than the ROM enables HLE"
    requirement: HLE-22
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R \"runner\\.relocation\""
        status: pass
    human_judgment: false

duration: 3 min
completed: 2026-12-10
status: complete
---

# Phase 53 Plan 04: Installed-Consumer CpuFastSet Relocation Summary

**The relocated runner re-runs the owned CpuFastSet ROM under the installed `agb-hle` profile, reporting the full provider and case 4802, with a mask-0 control that stops `no-bios-swi`.**

## Performance

- **Duration:** 3 min
- **Started:** 2026-12-10T14:34:50Z
- **Completed:** 2026-12-10T14:37:34Z
- **Tasks:** 1
- **Files modified:** 1

## Accomplishments

- Extended `gbl_check_relocation_hle` in `tests/gates/runner_relocation.cmake` with a second run of `owned-hle-cpufastset.gba` through the installed/moved runner under the installed `agb-hle` profile.
- Asserted exit status 1, empty stderr, `GUEST_STOP`/`unregistered-content`, the full provider `hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq`, `semantic.state=pass`, and `semantic.case_id=4802`; mismatches return `installed-profile-observation-mismatch` with a detail naming status, reason, provider, and semantic values.
- Added a mask-0 control that runs the same installed runner with no profile and asserts `GUEST_STOP`/`no-bios-swi`, proving the installed profile, not the ROM, enables HLE.
- Added the new cpufastset and mask-0 JSON outputs to the existing host-path leak check.

## Task Commits

Each task was committed atomically:

1. **Task 1: Installed-consumer CpuFastSet run and mask-0 control** - `eab974b4` (test)

**Plan metadata:** `SUMMARY commit` (docs: complete plan)

## Files Created/Modified

- `tests/gates/runner_relocation.cmake` - second `gbl_check_relocation_hle` run, mask-0 control, leak-check and success-detail updates

## Decisions Made

- Reused the function-scoped `clean_env` and `installed_runner`; no new CTest registration was added, extending `runner.relocation`'s observations as the plan directs.
- Used a distinct `installed-cpufastset-mask0-control-failed` reason token so a mask-0 regression is distinguishable from the profile-observation mismatch.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- `runner.relocation_admitted` and `diagnostics.execute` were skipped by the focused run because the pinned ARM toolchain receipt is absent in this environment; `runner.relocation` and `runner.relocation_control` passed. The admitted/diagnostics lane is unaffected by this plan's change and remains covered by the canonical lane when the toolchain is present.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The installed-consumer/relocation check now covers both memory services (`cpuset` case 4801 and `cpufastset` case 4802) with mask-0 controls.
- Phase 53's four plans are complete; the phase gate is the full `cmake --workflow --preset ci` lane.
- No private, BIOS, or unowned content enters the relocation gate; the ROM remains the generated owned fixture.

## Self-Check: PASSED
