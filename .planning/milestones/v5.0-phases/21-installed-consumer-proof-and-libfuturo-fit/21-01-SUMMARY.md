---
phase: 21-installed-consumer-proof-and-libfuturo-fit
plan: "01"
subsystem: testing
tags: [cmake, c17, installed-package, provenance, raw-media]

requires:
  - phase: 20-bounded-core-api
    provides: [opaque versioned C API, GameblokeCoreApi install component]
provides:
  - Relocated public-only C consumer with guest, input, and literal raw A/V checks
  - Local-only diagnostic provenance and rights validation with drift controls
  - Reproducible ignored proof receipt for Plan 21-02
affects: [21-02, installed-consumer-evidence]

actuals:
  tokens: 25622
  tasks: 2
  commits: 2
commits: 2
plan_head_before: 98ccbbc784db46cd3d4eebf802b7583c94fbbc0a
plan_head_after: e7eb490d895f2b528fdbed7fb68fa360e0d00321

tech-stack:
  added: []
  patterns:
    - CMake config-mode consumer isolated from repository and original package paths
    - Fixture metadata bound to source revision, recipe, digest, and explicit local grant
key-files:
  created:
    - examples/installed-consumer/CMakeLists.txt
    - examples/installed-consumer/README.md
    - scripts/check-installed-consumer.sh
    - scripts/check-installed-consumer.cmake
    - tests/fixtures/phase21_diagnostic.c
    - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/fixture-manifest.json
    - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-DIAGNOSTIC-NOTICE.md
  modified:
    - examples/installed-consumer/consumer.c
    - .planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-VALIDATION.md
key-decisions:
  - "Keep the original BIOS-free diagnostic authorized only for local Phase 21 verification; assert no public license or redistribution right."
  - "Use semantic guest checks and literal decoded media bytes as correctness evidence; keep hashes for identity and repeatability."
  - "Use the typed relocated gamebloke_DIR:PATH cache entry and fail when the installed package is unavailable."
requirements-completed: [CONS-01, EVID-01, EVID-02]

coverage:
  - id: D1
    description: "Build and run an external C17 consumer from the moved GameblokeCoreApi package, with deterministic guest input and literal raw media assertions."
    requirement: CONS-01
    verification:
      - kind: integration
        ref: "sh scripts/check-installed-consumer.sh --negative-controls"
        status: pass
    human_judgment: false
  - id: D2
    description: "Validate the exact local diagnostic source, build recipe, digest, and owner-approved local-only rights scope."
    requirement: EVID-01
    verification:
      - kind: integration
        ref: "sh scripts/check-installed-consumer.sh --negative-controls"
        status: pass
    human_judgment: false
  - id: D3
    description: "Compare independent guest and BGR555LE/S16LE observations, replay outputs, and timing/media negative controls."
    requirement: EVID-02
    verification:
      - kind: integration
        ref: "sh scripts/check-installed-consumer.sh --negative-controls"
        status: pass
    human_judgment: false

duration: 29min
completed: 2026-11-23
status: complete
---

# Phase 21 Plan 01: Installed Consumer Proof Summary

**A relocated public C consumer reproduces a local BIOS-free diagnostic with literal BGR555LE video and pre-PWM S16LE audio evidence.**

## Performance

- **Duration:** 29 minutes from the first recorded local verification attempt through final verification.
- **Started:** 2026-11-24T03:19:58Z (first recorded run; the prior executor's initial implementation work predates this timing record).
- **Completed:** 2026-11-24T03:48:17Z.
- **Tasks:** 2.
- **Files modified:** 9, including the required validation record.
- **Final focused feedback time:** 5 seconds on Apple clang 21, CMake 4.4.3, Ninja 1.13.2, macOS arm64.

## Accomplishments

- Built the external C17 consumer from the moved `GameblokeCoreApi` install only. The package config, public header, and static archive resolved beneath the moved prefix; the consumer source, build tree, and working directory were outside the repository. A package-missing configure failed with CMake's package-specific diagnostic.
- Ran two fresh processes with the same ROM and timestamped input. Both observed guest case 21001 PASS at 197,285 cycles, one complete 240x160 frame in epoch 0, and 385 stereo audio frames. The literal pixels were `0x001f`, `0x03e0`, and `0x0000`; samples at cycles 4096 and 8192 were `(8192, -6144)`.
- Shifted the A input from cycle 1024 to 1536 while preserving the final logical mask; the guest returned case 21001 FAIL. Separate check-only mutations were rejected by the video and audio literal predicates.
- Bound the 1024-byte generated diagnostic to generator revision `085849b29d56dd6d9105de77ccf0cd07d41056fb`, source SHA-256 `a646d1bc41263c0f55d6562125ed824ed50c5483b117a1c0c2f84bff4a63a230`, and ROM SHA-256 `761db4704851ed0deb327f6f8201cf35a44aae14593d26828efe7715a311e339`. The manifest and notice preserve the owner's local Phase 21 grant, no asserted public license, and no public CI, upload, or redistribution permission.
- Preserved normalized proof, raw frame/audio files, package/compiler inputs, identities, and control results under ignored `build/phase21-local/evidence/20261124T034437Z-56560/`. The normalized receipt is `proof.json`; Plan 21-02 can read this evidence without using the generated image outside the existing local authorization.

## Task Commits

1. **Task 1: Run one original timed-input diagnostic through the relocated public package** — `085849b` (`feat`).
2. **Task 2: Admit the exact diagnostic to the local proof and document standalone use** — `e7eb490` (`feat`).

## Files Created/Modified

- `examples/installed-consumer/CMakeLists.txt` — isolated config-mode consumer linked only to `gamebloke::api`.
- `examples/installed-consumer/consumer.c` — checked file input, caller allocator accounting, timed guest input, bounded execution, and measured raw media receipt.
- `examples/installed-consumer/README.md` — standalone build/run instructions and exact local proof command.
- `scripts/check-installed-consumer.sh` — local fixture generation, package/source/build relocation, explicit package discovery, replay, and negative controls.
- `scripts/check-installed-consumer.cmake` — manifest, rights, source/image identity, semantic evidence, and raw-byte validation.
- `tests/fixtures/phase21_diagnostic.c` — original bounded C17 host generator for the BIOS-free diagnostic.
- `fixture-manifest.json` and `21-DIAGNOSTIC-NOTICE.md` — fixture-specific source/build/digest provenance and local-use scope.
- `21-VALIDATION.md` — Plan 21-01 task rows and local evidence outcomes.

## Decisions Made

- Keep fixture authorization specific to one local Phase 21 diagnostic; the manifest asserts no public license, and matching digests establish identity only.
- Serialize decoded values from the returned media buffers and the submitted timeline so normalized evidence reflects the installed consumer's actual observations.
- Treat the first complete direct-start video frame as epoch 0, matching the core's frame-epoch behavior at the first VBlank.
- Keep audio identified as pre-PWM model output and hardware qualification UNKNOWN.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Initialize the size-tagged observation output**
- **Found during:** Task 1 verification.
- **Issue:** The consumer called `gbl_v1_observe` with `observation.struct_size == 0`, so the public API correctly refused the call.
- **Fix:** Set `struct_size` before observing.
- **Files modified:** `examples/installed-consumer/consumer.c`.
- **Verification:** The full relocated-consumer command passed.
- **Committed in:** `085849b`.

**2. [Rule 1 - Bug] Use the actual first complete frame epoch**
- **Found during:** Task 1 verification.
- **Issue:** The initial assertion expected epoch 1, but the first complete frame after reset is epoch 0; the core advances the epoch at the start of the next frame.
- **Fix:** Assert epoch 0 and record that value in the manifest.
- **Files modified:** `examples/installed-consumer/consumer.c`, `fixture-manifest.json`.
- **Verification:** Literal video assertions and the full local proof passed.
- **Committed in:** `085849b` and `e7eb490`.

**3. [Rule 2 - Missing Critical] Add the missing-package negative control**
- **Found during:** Task 2 extension of the inherited Task 1 harness.
- **Issue:** The first executor had declared a missing-package build path but did not run the configure control required by Task 1's done criteria.
- **Fix:** Configure the copied consumer with package and prefix discovery disabled, then require the specific `gamebloke` package failure.
- **Files modified:** `scripts/check-installed-consumer.sh`.
- **Verification:** The control failed specifically because the package config was unavailable.
- **Committed in:** `e7eb490`.

**4. [Rule 1 - Bug] Publish measured values in normalized consumer evidence**
- **Found during:** Task 2 manifest/evidence integration.
- **Issue:** The inherited consumer receipt wrote hard-coded expected pixel/sample values and input timestamps instead of values decoded from its output buffers and submitted timeline.
- **Fix:** Serialize actual decoded BGR555LE/S16LE bytes and actual event timestamps/masks; compare those observations and raw bytes independently against the manifest.
- **Files modified:** `examples/installed-consumer/consumer.c`, `scripts/check-installed-consumer.cmake`.
- **Verification:** Manifest evidence and literal byte checks passed; both media mutation controls failed with their expected rejection reasons.
- **Committed in:** `e7eb490`.

## Issues Encountered

- The continuing executor inherited uncommitted implementation work. The first integration run exposed the observation-size and frame-epoch issues; fixes were committed only after the proof passed. No separate RED-only commit was made because the implementation predated this continuation and `workflow.tdd_mode` was disabled.
- During verification, the new CMake checker needed corrections for full Git hash validation, wrapped notice text, and little-endian expected-byte encoding. The final full negative-control run passed.
- The SDK commit operation initially hit the sandbox's read-only `.git` boundary. Retrying the same scoped GSD query commit with metadata-write access succeeded for both task commits.

## User Setup Required

None. The owner-provided local fixture authorization is already recorded and remains scoped to local Phase 21 verification.

## Next Phase Readiness

Plan 21-02 can use the retained normalized receipt and compiler/package inputs under `build/phase21-local/evidence/20261124T034437Z-56560/`. The generated ROM remains ignored and local. Plan 21-02 should inspect the current LibFuturo source state only; it should not modify the separate repository or treat this proof as a LibFuturo adoption decision.

---
*Phase: 21-installed-consumer-proof-and-libfuturo-fit*
*Completed: 2026-11-23*

## Self-Check: PASSED

- All planned code, evidence, validation, and summary files exist.
- Both task commits (`085849b`, `e7eb490`) are ancestors of HEAD.
- The persisted plan ledger measures two task commits from `98ccbbc` through `e7eb490`.
