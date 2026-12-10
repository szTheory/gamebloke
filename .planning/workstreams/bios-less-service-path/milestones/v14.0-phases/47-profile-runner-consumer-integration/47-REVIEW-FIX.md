---
phase: 47-profile-runner-consumer-integration
fixed_at: 2026-12-09T23:30:16Z
review_path: .planning/workstreams/bios-less-service-path/phases/47-profile-runner-consumer-integration/47-REVIEW.md
iteration: 1
findings_in_scope: 5
fixed: 5
skipped: 0
status: all_fixed
---

# Phase 47: Code Review Fix Report

**Fixed at:** 2026-12-09T23:30:16Z
**Source review:** `.planning/workstreams/bios-less-service-path/phases/47-profile-runner-consumer-integration/47-REVIEW.md`
**Iteration:** 1

**Summary:**
- Findings in scope: 5
- Fixed: 5
- Skipped: 0

The configured `fix_scope` was `critical_warning` (WR-01 only), but the run
focus explicitly enumerated WR-01 and IN-01..IN-04, so all five findings were
applied. No locked decisions or `profiles/agb.json` were changed.

## Fixed Issues

### WR-01: Wrong image-capacity bound when reusing `arm_image_builder` for the 0x240-byte HLE ROM

**Files modified:** `tests/fixtures/instruction_image.c`
**Commit:** `1eb49567`
**Status:** fixed: requires human verification (bounds/logic change; regenerated layout inspected)
**Applied fix:** Added an explicit `capacity` field to `arm_image_builder` and made
`arm_emit`/`arm_finish` check it instead of the hard-coded `PLAYABLE0_IMAGE_SIZE`.
`make_playable0_image` sets `capacity = PLAYABLE0_IMAGE_SIZE`; `make_hle_cpuset_image`
sets `capacity = IMAGE_SIZE` (0x240) and refuses assembly before `arm_finish` writes
the literal pool if `cursor + literal_count * 4 > HLE_CPUSET_DATA_OFFSET` (0x1B8).

### IN-01: HLE literal pool overlaps the reserved `THUMB_CODE_OFFSET` (0x1A0)

**Files modified:** `tests/fixtures/instruction_image.c`
**Commit:** `dd5a537b`
**Applied fix:** Documented the ARM-only HLE layout (entry 0x000, mailbox 0xC0,
code 0x138, literal pool 0x188..0x1A7, fixed data 0x1B8) and recorded that the
reserved `THUMB_CODE_OFFSET` (0x1A0) is intentionally unused by this image because
it contains no Thumb code. The WR-01 data-offset guard enforces the 0x1B8 limit.

### IN-02: Evidence gate does not validate the manifest's `profile`, `fixture`, or pin paths

**Files modified:** `tests/gates/test_hle_evidence.py`
**Commit:** `fe10aae4`
**Applied fix:** `check_evidence` now validates `manifest.profile == "agb-hle"`,
the exact `fixture.generator`/`fixture.artifact` values (rejecting unknown/missing
fixture keys), `agb_profile.path`, and `agb_hle_profile.path`. Added five negative
controls that mutate in-memory copies and assert the specific finding.

### IN-03: Relocated HLE check omits guest-not-run and host-path-leak assertions

**Files modified:** `tests/gates/runner_relocation.cmake`
**Commit:** `67d4c253`
**Applied fix:** The missing-profile control now requires `fixture.ran == false` and
`termination == "refused-before-run"`, and both `hle_json` and `missing_profile_json`
are scanned for `${SRC}`/`${BIN}`/install-prefix host-path leaks, mirroring
`gbl_check_relocation`.

### IN-04: CLI gate does not assert an empty stderr on successful runs

**Files modified:** `tests/gates/hle_runner.cmake`
**Commit:** `5d1f4b6f`
**Applied fix:** `run_json` now fails if a run with the expected exit status writes
anything to stderr.

## Verification

All checks ran in the main checkout (`workflow.use_worktrees` is `false`, so no
isolated worktree was created; results are reproducible from this tree).

- `cc -std=c17 -Wall -Wextra -fsyntax-only tests/fixtures/instruction_image.c` — passed.
- Rebuilt `gbl_owned_instruction_images` and regenerated fixtures; decoded
  `owned-hle-cpuset.gba`: literals occupy 0x188..0x1A7 and the fixed data words
  at 0x1B8 remain `55667788`/`11223344` (no clobber).
- `cd tests/gates && python3 -B -m unittest -v test_hle_evidence` — 15 tests, `OK`
  (real tree passes; five new negatives fail as expected).
- `ctest -R "^runner.relocation$"` in `build/ci` — passed.
- `ctest -R "^hle.runner.cpuset$"` in `build/ci` after the fixture rebuild — passed.

---

_Fixed: 2026-12-09T23:30:16Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
