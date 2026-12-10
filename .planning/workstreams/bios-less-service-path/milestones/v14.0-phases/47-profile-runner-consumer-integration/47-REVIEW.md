---
phase: 47-profile-runner-consumer-integration
reviewed: 2026-12-09T23:22:40Z
depth: standard
files_reviewed: 15
files_reviewed_list:
  - tests/gates/hle_runner.cmake
  - tests/fixtures/instruction_image.c
  - CMakeLists.txt
  - cmake/GenerateFixtureIndex.cmake
  - tests/runner_test.c
  - tests/gates/timer0_guest.cmake
  - tests/core.cmake
  - tests/inventory/ci.txt
  - tests/inventory/asan.txt
  - tests/inventory/hygiene.txt
  - tests/gates/runner_relocation.cmake
  - tests/gates/libretro_package.cmake
  - contracts/hle-evidence.json
  - tests/gates/test_hle_evidence.py
  - tests/ci_gates.cmake
findings:
  critical: 0
  warning: 1
  info: 4
  total: 5
  necessity: 0
status: issues_found
---

# Phase 47: Code Review Report

**Reviewed:** 2026-12-09T23:22:40Z
**Depth:** standard
**Files Reviewed:** 15
**Status:** issues_found

## Summary

Reviewed the Phase 47 (Profile/Runner/Consumer Integration) changes: the generated
owned ARM `EF0B0000` `owned-hle-cpuset.gba` fixture and its mailbox/PASS logic, the
`hle.runner.cpuset` CLI gate and its no-HLE/unsupported-SWI controls, the
conditional `synthetic-control-hle-cpuset` control-index row and the timer0
legacy/current manifest equality, the `share/gamebloke/profiles/` install and the
relocated-runner profile assertions, and the `contracts/hle-evidence.json` /
`gates.hle.evidence.unit` reconciliation gate. Phase 47 was isolated from the
Phase 46 baseline (`7cc8a4a6..HEAD`), and pre-existing Phase 46 code was not
re-reviewed.

Verification performed against the existing `build/ci` and `build/local-timer0`
trees: `hle.runner.cpuset`, `runner.relocation` (clean), `timer0.guest.cli`,
`libretro.package.layout`, and `python3 -B -m unittest -v test_hle_evidence` all
pass. The mailbox layout, SWI encoding, control-index row, inventory ordering,
and profile digests were independently decoded and cross-checked. The core logic
is sound; the one substantive defect is a latent (not currently triggered)
capacity-bound mismatch in the new fixture builder. Necessity review was
performed (rubric read); no necessity findings apply.

## Warnings

### WR-01: Wrong image-capacity bound when reusing `arm_image_builder` for the 0x240-byte HLE ROM

**File:** `tests/fixtures/instruction_image.c:80,157,612`
**Issue:** `make_hle_cpuset_image` (lines 589-653) reuses `arm_image_builder`, but
the builder's bounds checks in `arm_emit` (`builder->cursor + 4u >
PLAYABLE0_IMAGE_SIZE`) and `arm_finish` (`literal_base + literal_count * 4u >
PLAYABLE0_IMAGE_SIZE`) compare against `PLAYABLE0_IMAGE_SIZE` (`0x800`), not the
actual target buffer size `IMAGE_SIZE` (`0x240`). The function passes an
`image[IMAGE_SIZE]` buffer, so any future growth of the instruction block or
literal pool into `[0x240, 0x800)` would make `put_u32` write past the 576-byte
array. The literal pool also is not bounded against the fixed source/fill data at
`HLE_CPUSET_DATA_OFFSET` (`0x1B8`), so growth could silently clobber the copy/fill
source words instead of failing assembly. Today the code ends at `0x1A8` and the
data is at `0x1B8`, so no overflow occurs — this is a latent defect, not a current
crash.
**Fix:** Give the builder an explicit capacity and data bound, e.g.:
```c
typedef struct arm_image_builder {
    ...
    size_t capacity;   /* actual image size for bounds checks */
} arm_image_builder;
/* arm_emit / arm_finish: use builder->capacity instead of PLAYABLE0_IMAGE_SIZE */
/* make_playable0_image: builder.capacity = PLAYABLE0_IMAGE_SIZE; */
/* make_hle_cpuset_image: builder.capacity = IMAGE_SIZE; */
```
and in `make_hle_cpuset_image`, after `arm_finish`, reject the image if
`literal_base + literal_count * 4u > HLE_CPUSET_DATA_OFFSET` so the fixed data
can never be overwritten.

## Info

### IN-01: HLE literal pool overlaps the reserved `THUMB_CODE_OFFSET` (0x1A0)

**File:** `tests/fixtures/instruction_image.c:584-653`
**Issue:** The HLE image places its literal pool at `0x188..0x1A7` (eight literals),
which writes nonzero bytes across `THUMB_CODE_OFFSET = 0x1A0`. The plan for this
fixture explicitly reserved the Thumb region ("do not write into the Thumb region
`THUMB_CODE_OFFSET = 0x1A0`"). This is harmless for the current ARM-only image
because no Thumb code exists and no gate inspects those bytes, but it creates a
latent collision if Thumb code is ever added to this fixture.
**Fix:** Move the literal pool below `0x1A0` (e.g., lower `HLE_CPUSET_CODE_OFFSET`
or the data offset), or add a comment/assertion that this image is ARM-only and
that `0x1A0` is intentionally unused.

### IN-02: Evidence gate does not validate the manifest's `profile`, `fixture`, or pin paths

**File:** `tests/gates/test_hle_evidence.py:158-211`
**Issue:** `check_evidence` validates `checks`, the `agb`/`agb-hle` version and
provider pins, and the `agb` digest, but it never checks `manifest["profile"]`,
the `fixture.generator`/`fixture.artifact` values, or `agb_profile.path` /
`agb_hle_profile.path`. A manifest that pinned the wrong fixture artifact,
generator, profile, or path would still pass the gate even though the gate exists
to make the evidence record authoritative.
**Fix:** Add checks such as
`manifest.get("profile") == "agb-hle"`,
`manifest.get("fixture") == {"generator": "tests/fixtures/instruction_image.c", "artifact": "generated/fixtures/owned-hle-cpuset.gba"}`,
and the two `path` fields, with negative controls for each.

### IN-03: Relocated HLE check omits guest-not-run and host-path-leak assertions

**File:** `tests/gates/runner_relocation.cmake:483-514`
**Issue:** `gbl_check_relocation_hle`'s missing-profile control asserts
`REFUSED`/`profile-missing` but not that the guest did not run (e.g.
`fixture ran == false` / `termination == "refused-before-run"`), and unlike the
sibling `gbl_check_relocation`, it never scans the HLE result JSON for
`${SRC}`/`${BIN}`/`${sandbox}` host-path leaks. Both properties are already true
today, but the gate does not prove them.
**Fix:** Parse and assert `fixture ran` is false (or `termination` is
`refused-before-run`) for the missing-profile control, and run the same
`string(FIND ...)` leak check used by `gbl_check_relocation` on `hle_json` and
`missing_profile_json`.

### IN-04: CLI gate does not assert an empty stderr on successful runs

**File:** `tests/gates/hle_runner.cmake:36-68`
**Issue:** `run_json` checks the exit status, JSON fields, single-line shape, and
host-path leakage, but it does not fail when a run succeeds while writing to
stderr. The relocated-runner gate does require empty stderr, so a runner that
started emitting warnings on the PASS/no-HLE/unsupported paths would be caught
there but not here.
**Fix:** After a successful `execute_process`, add
`if(NOT "${error}" STREQUAL "") message(FATAL_ERROR "... wrote stderr: ${error}") endif()`.

---

_Reviewed: 2026-12-09T23:22:40Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
