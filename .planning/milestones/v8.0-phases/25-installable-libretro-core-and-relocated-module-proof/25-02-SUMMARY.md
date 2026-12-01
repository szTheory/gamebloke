---
phase: 25-installable-libretro-core-and-relocated-module-proof
plan: '02'
subsystem: testing
tags: [cmake, ctest, libretro, relocation, local-fixture]

requires:
  - phase: 25-installable-libretro-core-and-relocated-module-proof
    provides: Checked GameblokeLibretro component install and relocation helpers.
provides:
  - Local-only dynamic audio consumer loading the moved Libretro module.
  - Package preflight controls proving missing or renamed artifacts stop launch.
affects: [26-isolated-retroarch-setup-and-first-use-guide]

actuals:
  tokens: 4500
  tasks: 2
  commits: 0

tech-stack:
  added: []
  patterns: [relocated dynamic consumer, preflight refusal controls, bounded CTest timeout]

key-files:
  created:
    - tests/gates/libretro_relocated_consumer.cmake
  modified:
    - CMakeLists.txt
    - tests/inventory/local-libretro.txt

key-decisions:
  - "Load the module only from the verified moved prefix, with loader search overrides cleared."
  - "Keep the generated no-BIOS diagnostic and dynamic consumer checks in the local-libretro lane."
  - "Bound the audio consumer at 80 seconds and its CTest case at 90 seconds, based on the measured existing runtime."

patterns-established:
  - "Preflight validates the installed package before invoking either the guest consumer or a probe."
  - "Local CTest entries sharing the install manifest use a resource lock and remain outside CI and ASAN inventories."

requirements-completed: [SMOKE-01]
coverage:
  - id: D1
    description: "Run the existing audio consumer through the relocated installed module and verify guest, audio, input, lifecycle, refusal, state, buffer, and retry behavior."
    requirement: SMOKE-01
    verification:
      - kind: integration
        ref: "libretro.frontend.audio on native macOS arm64; final-local.log"
        status: pass
      - kind: integration
        ref: "libretro.frontend.relocated_artifacts; final-local.log"
        status: pass
    human_judgment: false

metrics:
  duration: not-measured
  completed: 2026-11-30
  status: complete
---

# Phase 25 Plan 02: Relocated Libretro Consumer Summary

**The local audio consumer now loads the installed-and-moved Libretro module, and package preflight refuses incomplete artifacts before launching a process.**

## Performance

- **Duration:** Not measured reliably.
- **Completed:** 2026-11-30.
- **Tasks:** 2 complete.
- **Implementation files:** 3.
- **Task commits:** None. The owner prohibited staging and commits; `HEAD` is unchanged.

## Accomplishments

- Added a local-only script-mode driver that uses Plan 25-01's checked install helper, verifies the moved package, and passes only the absolute moved module path to the existing audio consumer.
- Preserved the consumer's guest and content-refusal checks, including state/buffer postconditions, deterministic replay, early stop, clean retry, and four semantic PASS lines. The audio test has an 80-second child timeout and a 90-second CTest timeout.
- Added three production-preflight refusal controls for a missing module, missing metadata, and misnamed metadata, plus an intact-package probe that confirms launch occurs only when preflight passes.
- Kept both new local checks out of the CI and ASAN inventories, retained the `CI=true` configuration refusal, and added the shared install resource lock.

## Verification

- Final native macOS arm64 local-libretro run passed 3/3: audio 44.55 seconds, artifact controls 0.20 seconds, and duplicate-mode control 1.93 seconds (46.68 seconds total). The audio output contained `libretro.tracer`, `libretro.audio`, `libretro.input`, and `libretro.lifecycle` PASS lines.
- A fresh `CI=true` configure refused `local-libretro` before fixture generation. The CI and ASAN inventories contain neither local-libretro test.
- Canonical `cmake --workflow --preset ci` passed. CTest took 153.64 seconds; the post-inventory check took 0.68 seconds; total workflow wall time was about 162 seconds. The inventory reported 1,278 registered, 552 executed, and 726 allowed skips; every executed check passed.
- `git diff --check` passed. Spec review found no findings; the standards review's module-name duplication suggestion was fixed, and affected local checks passed afterward.
- All task-owned temporary build directories were removed and their logged paths were verified absent. Evidence logs remain under `/private/tmp/gamebloke-phase25-p02-evidence.LOezcYkK/`.

## Task Commits

None. Per the owner's instruction, the implementation and this summary remain uncommitted and unstaged.

## Decisions Made

Used the proven installed package as the only module input to the consumer. Preflight refusals return a reason and `not-run` child status separately; the positive probe returns its distinctive child status separately from the wrapper result.

## Deviations from Plan

**1. Reused the validated module basename instead of repeating platform mappings.**
- **Found during:** Standards review.
- **Issue:** The first driver version repeated the Linux/Darwin module leaf selection.
- **Fix:** Derive the installed leaf from the module basename already validated by the shared preflight.
- **Verification:** Final audio, artifact-control, and duplicate checks passed after the change.

**2. Restarted a detached test launch that exited before CMake started.**
- **Found during:** Task 1 verification.
- **Issue:** The first detached launch produced an empty log and no test process.
- **Fix:** Relaunched with a managed background session.
- **Verification:** The audio test passed twice, including the final combined local-libretro run.

**Total deviations:** 2; both stayed within the planned local verification scope.

## Issues Encountered

The expected CI refusal worked, and the first detached launch exited before CMake; both conditions were handled. No unresolved local implementation issue remains.

## User Setup Required

None for local verification.

## Next Phase Readiness

SMOKE-01 is complete from local evidence. PKG-01's implementation and CI selection are in place, but its Ubuntu x86_64 and macOS arm64 hosted results remain pending because the prior hosted-run authorization stop is active. Phase 25 remains `human_needed`; do not mark the phase complete or advance to Phase 26 until the owner renews authorization and both hosted jobs pass. The existing no-stage/no-commit restriction also remains in force.

---
*Phase: 25-installable-libretro-core-and-relocated-module-proof*
*Plan: 02*
*Completed: 2026-11-30*

## Self-Check: PASSED

The summary records the Plan 25-02 deliverable, local verification evidence, and remaining hosted gate. The created driver exists, `SMOKE-01` is the only requirement declared by this plan, no commits were made, and `HEAD` is unchanged.
