---
phase: 26-isolated-retroarch-setup-and-first-use-guide
plan: "02"
subsystem: infra
tags: [retroarch, libretro, cmake, python, ctest, documentation]
requires:
  - phase: 26-isolated-retroarch-setup-and-first-use-guide
    provides: [Isolated RetroArch preparation helper and synthetic no-launch preflight]
  - phase: 25-installable-libretro-core-and-relocated-module-proof
    provides: [GameblokeLibretro component layout and relocated-consumer evidence]
  - phase: 24.1-diagnostic-libretro-session-foundation
    provides: [Manifest-bound BIOS-free diagnostic and scripted Libretro PCM evidence]
provides:
  - Platform-specific first-use guide for installing the core, generating the local diagnostic, and preparing an isolated command.
  - Verification-document link and recurring checks for the guide's build, helper, manifest, and evidence contracts.
affects: [Phase 27 permitted-host RetroArch discovery and presentation]
actuals:
  tokens: 3612.5
  tasks: 2
  commits: 3
commits: 3
plan_head_before: b74c588074e57a82111a372bfc477e2e1038332a
plan_head_after: a176863c05260f6c098372d03ccf0f256112bc5d
tech-stack:
  added: []
  patterns: [Content-free guide checks, Manifest-selected local fixture path]
key-files:
  created: [docs/retroarch-first-use.md]
  modified: [docs/verify.md, tests/retroarch_preflight_test.py, tests/gates/linux_snapshot_docker.sh]
key-decisions:
  - "Document only the implemented Linux x86_64 and macOS arm64 layouts and use the manifest's exact diagnostic path."
  - "Keep application startup, discovery, visible presentation, and actual profile effects as a separate permitted-host Phase 27 check."
patterns-established:
  - "The content-free preflight checks guide links and claims against current CMake, metadata, and fixture-manifest contracts."
  - "A local producer rehearsal verifies installed outputs and command preparation with a marker stub that must remain uncalled."
requirements-completed: [DOC-01]
coverage:
  - id: D1
    description: "Copyable platform-specific install, local diagnostic generation, isolated command preparation, and precise evidence limits."
    requirement: DOC-01
    verification:
      - kind: integration
        ref: "retroarch.setup.preflight (CTest), cmake --workflow --preset ci"
        status: pass
    human_judgment: false
duration: 21m
completed: 2026-12-01
status: complete
---

# Phase 26 Plan 02: Isolated RetroArch First-Use Guide Summary

**A platform-matched first-use guide now builds the local diagnostic, prepares an isolated direct-load command, and separates preparation evidence from live RetroArch behavior.**

## Performance

- **Duration:** 21 minutes
- **Started:** 2026-12-01T06:14:19Z
- **Completed:** 2026-12-01T06:35:31Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- Added [the first-use guide](../../../../docs/retroarch-first-use.md) with Linux x86_64 `.so` and macOS arm64 `.dylib` layouts, the matching metadata path, CMake component installation, manifest-selected local diagnostic generation, helper options, executable-path discovery, and task-root cleanup.
- Linked the guide from [developer verification](../../../../docs/verify.md). The guide identifies unsupported persistent cartridge saves and save states, bounds Phase 24.1 PCM and Phase 25 installed-consumer evidence, and leaves application discovery, visible presentation, and actual profile effects for Phase 27's permitted-host `blocking-human` gate.
- Extended `retroarch.setup.preflight` with content-free checks for the platform rows, checked-in paths, real producer and helper names, documented flags, resolvable links, metadata claims, and evidence boundaries.
- Rehearsed the real local component and diagnostic producers on macOS arm64. The installed module and metadata matched the documented layout; the helper printed the isolated `--config`, `-L`, and diagnostic paths; all 17 writable config paths stayed below the task root; the executable stub marker remained absent. Task-owned outputs were removed.
- Fixed the synthetic Linux-lane witness to expect the `python3` package added to the CI lane by Plan 26.1. The focused witness and the canonical local workflow now pass.

## Verification

- Guide syntax: extracted the first shell block and ran `bash -n`; passed.
- Targeted content-free test: configured a unique ignored build directory with `cmake -S . -B "$phase26_test" -DGBL_LANE=ci -DCMAKE_BUILD_TYPE=Release`, then ran `ctest --test-dir "$phase26_test" --output-on-failure --no-tests=error -R '^retroarch[.]setup[.]preflight$'`; 1/1 CTest passed in 0.32 seconds. The Python test exercised four helper cases.
- Producer rehearsal commands: `cmake -S . -B "$phase26_run/local-build" -DGBL_LANE=local-libretro -DCMAKE_BUILD_TYPE=Release`; `cmake --build "$phase26_run/local-build" --target gamebloke_libretro gbl_libretro_audio_provenance`; `cmake --install "$phase26_run/local-build" --prefix "$phase26_run/install" --component GameblokeLibretro`; and `python3 -B scripts/prepare-retroarch.py --prefix "$phase26_run/install" --diagnostic "$phase26_image" --task-root "$phase26_run/launch" --retroarch "$phase26_run/retroarch-stub"`. Configure took 0.63 seconds, build/provenance 1.77 seconds, and install completed under 0.01 seconds. The helper reported “command prepared only; RetroArch was not run”; the stub was not invoked.
- After the witness correction, `sh -n tests/gates/linux_snapshot_docker.sh`, `cmake -P cmake/CiPreflight.cmake`, and the isolated `linux.snapshot` CTest passed; the focused CTest took 1.62 seconds total.
- First canonical local attempt, `cmake --workflow --preset ci`, exposed the stale witness expectation (`GBL_PACKAGES=gcc` rather than `GBL_PACKAGES=gcc python3`) in `linux.snapshot`. After updating that witness, the single canonical rerun passed on a clean clone at `a176863`. Configure reported 2.3 seconds; main CTest took 122 seconds; the full workflow took 131.67 seconds. The inventory reported 1,279 expected, 553 run, 726 allowed ARM-toolchain skips, and zero failures. `retroarch.setup.preflight` took 0.391 seconds; `linux.snapshot` took 1.732 seconds. The inventory post-check passed in 0.48 seconds. This local workflow has no packaging or artifact-upload stage.
- The pre-existing `build/ci` tree was left untouched (its CMake cache timestamp remained 2026-11-27). Both disposable CI clones and all task-owned guide/rehearsal build directories were removed. No RetroArch process was launched, no owner files were inspected, and no hosted CI or push was performed.

## Task Commits

1. **Task 1: Write and check the supported install and preparation walkthrough** — `d3d26d9` (`feat`)
2. **Task 2: Link the guide and verify the evidence limits** — `2233d5d` (`docs`)
3. **Rule 1 correction: Align the Linux snapshot witness with the CI package set** — `a176863` (`fix`)

The final summary is committed separately with the GSD commit tool after its self-check.

## Files Created/Modified

- `docs/retroarch-first-use.md` — Copyable install and command-preparation workflow, evidence boundaries, and upstream references.
- `docs/verify.md` — Discoverability link from the developer verification guide.
- `tests/retroarch_preflight_test.py` — Synthetic checks for guide contracts and existing no-launch preparation behavior.
- `tests/gates/linux_snapshot_docker.sh` — Synthetic witness assertion for the Linux CI `gcc python3` package set.

## Decisions Made

- Kept the documented host matrix to the two layouts already implemented and tested.
- Selected the diagnostic from its exact manifest row rather than searching for an arbitrary image.
- Kept actual application behavior and profile effects outside this preparation-only plan and inside Phase 27's permitted-host gate.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Test contract] Compare real and synthetic diagnostic paths against their own source digests**
- **Found during:** Task 1 and Task 2
- **Issue:** The content-free test fixture intentionally uses synthetic source bytes, so its generated filename cannot match the checked-in diagnostic's manifest digest. The metadata also quotes boolean-like values, and guide prose may wrap across Markdown lines.
- **Fix:** Check the checked-in manifest path against the checked-in source digest, check the synthetic fixture path against its synthetic digest, parse quoted metadata values, and normalize guide whitespace for evidence assertions.
- **Files modified:** `tests/retroarch_preflight_test.py`
- **Verification:** The targeted `retroarch.setup.preflight` CTest passed, including the synthetic helper and guide checks.
- **Committed in:** `2233d5d`

**2. [Rule 1 - Regression] Update the Linux snapshot witness for the CI Python package**
- **Found during:** Overall verification after Task 2
- **Issue:** Plan 26.1 added `python3` to the Linux `ci` package environment while the existing synthetic Docker witness still required only `gcc`, causing `linux.snapshot` to fail before its container-argument controls completed.
- **Fix:** Updated the witness to require the exact `GBL_PACKAGES=gcc python3` value passed by the CI lane.
- **Files modified:** `tests/gates/linux_snapshot_docker.sh`
- **Verification:** Focused `linux.snapshot` passed, followed by the full canonical local workflow and its inventory post-check.
- **Committed in:** `a176863`

**Total deviations:** 2 auto-fixed (2 Rule 1)
**Impact on plan:** One assertion correction and one cross-plan synthetic witness correction; neither changes product runtime behavior or expands the guide's scope.

## Issues Encountered

The first canonical CI attempt failed only at the stale `linux.snapshot` package assertion. The witness fix was made before the final canonical rerun; no unrelated test was skipped or left failing.

## User Setup Required

None for this plan. The guide prepares a command but does not run RetroArch. Actual application discovery and presentation remain Phase 27's separate permitted-host human gate.

## Next Phase Readiness

Phase 27 can use the guide and isolated preparation helper when an explicitly permitted host is available. The managed Mac launch denial remains in force. The local checks here do not claim runtime core discovery, video presentation, host audio, or actual profile behavior.

## Self-Check: PASSED

- Confirmed the summary, guide, verification link, preflight test, and Linux snapshot witness exist.
- Confirmed task commits `d3d26d9`, `2233d5d`, and `a176863` are ancestors of the measured plan head.
- Confirmed the plan commit count is 3 before the separate summary commit and the pre-existing `.planning/state.json` change remains untouched.

---
*Phase: 26-isolated-retroarch-setup-and-first-use-guide*
*Completed: 2026-12-01*
