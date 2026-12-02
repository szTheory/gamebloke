---
phase: 28-drill-dozer-startup-diagnosis
plan: "02"
subsystem: testing
tags: [libretro, retroarch, host-evidence, sandbox]

requires:
  - phase: 28-drill-dozer-startup-diagnosis
    provides: "Private metadata-only preflight and generated-runner observations"
provides:
  - "Identity-free Libretro callback and complete-frame markers tied to actual delivery"
  - "Isolated RetroArch configuration preparation and a separate host/save-evidence gate"
  - "Synthetic controls for missing authority, host identity drift, effective config, and save denial"
affects: [phase-28, phase-29]

actuals:
  tokens: 13700
  tasks: 2
  commits: 3

tech-stack:
  added: []
  patterns: [callback-return telemetry, default-deny host readiness evidence]

key-files:
  created:
    - scripts/drill_dozer_retroarch.py
  modified:
    - adapters/libretro/gamebloke_libretro.c
    - scripts/verify-drill-dozer-startup-local.py
    - tests/drill_dozer_startup_local_test.py
    - tests/libretro_frontend_test.c

key-decisions:
  - "Emit only fixed debug markers after the actual video callback returns; keep callback evidence distinct from application presentation and input response."
  - "A host route remains blocked unless its exact effective configuration and OS-enforced save denial are evidenced; preparation never launches RetroArch."
  - "The current sandbox facility's policy-application refusal is recorded as a pre-launch blocker, not treated as a successful save boundary."

patterns-established:
  - "Per-load adapter markers report the first video delivery and the first freshly copied valid frame without content identity or file I/O."
  - "Host readiness compares the attempt's app/core/info/config/profile identities, selected video driver, input mapping, sandbox controls, and save policy independently."

requirements-completed: [DRILL-01, DRILL-02, DRILL-03, DRILL-05]

coverage:
  - id: D1
    description: "Installed Libretro callback markers follow the registered video callback, distinguish a copied complete frame, and reset across content loads."
    requirement: DRILL-03
    verification:
      - kind: integration
        ref: "ctest --test-dir <task-build> --output-on-failure --no-tests=error -R '^libretro[.]frontend[.](audio|duplicate|relocated_artifacts)$'"
        status: pass
    human_judgment: false
  - id: D2
    description: "The gated host path refuses missing attempt authority, synthetic evidence, changed host/config identities, unobserved effective config, and unproven save denial without launching RetroArch."
    requirement: DRILL-01
    verification:
      - kind: unit
        ref: tests/drill_dozer_startup_local_test.py#DrillDozerPreflightTest
        status: pass
    human_judgment: false

duration: 29min
completed: 2026-12-02
status: complete
---

# Phase 28 Plan 02: Libretro callback and host evidence

**Libretro delivery is now observable at callback return, while the RetroArch path requires independently bound host and save-denial evidence.**

## Performance

- **Duration:** 29 min
- **Started:** 2026-12-02T00:18:09Z
- **Completed:** 2026-12-02T00:47:00Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Added fixed, identity-free debug markers for the first actual Libretro video delivery and first freshly copied valid frame. The installed-consumer route checks callback-return ordering, no callback/logger behavior, duplicate handling, fresh loads, and unchanged save/serialization exports.
- Added isolated config preparation with explicit core/info paths, task-local paths, and disabled save-state auto-load/save, history, overrides, and remaps. The verifier's `run-gated` command validates attempt authority before reading host evidence and never starts RetroArch.
- Added host-evidence validation for the exact app/core/info/config/profile, video driver, input mapping, measured effective config, positive evidence write, denied unrelated/save-shaped reads, denied save creation, and separate presentation/input observations. Synthetic host evidence and callback markers cannot qualify a commercial host observation.

## Task Commits

1. **28-02-01: Observe an installed adapter delivering one generated frame** — `73e9fc2` (`feat(28-02): add Libretro callback delivery markers`)
2. **28-02-02 RED: Host activation gate contract** — `fa8284d` (`test(28-02): add host activation gate check`)
3. **28-02-02: Prepare isolated host evidence and gate activation** — `3af7413` (`feat(28-02): gate host readiness on confinement evidence`)

The RED evidence at `.gsd/tdd-evidence/28-02/red-001.json` records the missing host-activation gate. The TDD classifier returned `RED_EVIDENCE_OK`; the target failed because the verifier had no independent gate yet. The current sandbox policy result is retained at `.gsd/tdd-evidence/28-02/sandbox-probe.json`.

## Verification and Limits

- The local Libretro lane built the core and consumer; `libretro.frontend.audio`, `libretro.frontend.relocated_artifacts`, and `libretro.frontend.duplicate` all passed.
- The synthetic preflight and host tests passed (15 tests), including config drift, missing effective configuration, save-denial failure, callback/presentation separation, and no-spawn ordering.
- The host's `sandbox-exec` command returned `Operation not permitted` while applying the default-deny policy (`sandbox-apply-denied`). The permitted evidence write and denied-read/save controls could not run under that policy, so host save denial is not proven. Effective RetroArch configuration, selected video driver, presentation, and input response remain unobserved.
- No RetroArch process, commercial game content, BIOS, or save file was accessed. Generated CMake artifacts and task-owned temporary directories were removed.

## Deviations from Plan

The host policy check produced an explicit pre-launch blocker instead of proving readiness. This follows the plan's fail-closed branch; no broader host access or alternate sandbox was attempted.

## Next Phase Readiness

Plan 28-03 can record the current metadata-only disposition. The live branch remains unavailable until exact Drill Dozer content/rights authority, a matching attempt-specific host grant, and enforceable save denial exist. No machine behavior has yet been observed for Drill Dozer.

---
*Phase: 28-drill-dozer-startup-diagnosis*
*Completed: 2026-12-02*
