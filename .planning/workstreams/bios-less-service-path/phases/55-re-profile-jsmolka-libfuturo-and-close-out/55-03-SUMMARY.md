---
phase: 55-re-profile-jsmolka-libfuturo-and-close-out
plan: 03
subsystem: libfuturo-adapter
tags: [bgr555, rgb24, c17, ctest, inventory]

# Dependency graph
requires: []
provides:
  - "Pure BGR555LE-to-RGB24 conversion at stride 720 and extent 115,200"
  - "Owned-synthetic known-answer behavior test registered as libfuturo.rgb24"
  - "libfuturo.rgb24 rows in the ci and asan inventories"
affects: [55-04]

actuals:
  tokens: 2735
  tasks: 2
  commits: 2

tech-stack:
  added: []
  patterns:
    - "expand5 = (c << 3) | (c >> 2) shared with the Libretro adapter"
    - "Owned-synthetic C known-answer test with refusal cases"

key-files:
  created:
    - examples/libfuturo-adapter/convert.h
    - examples/libfuturo-adapter/convert.c
    - tests/gates/libfuturo_rgb24_test.c
  modified:
    - tests/core.cmake
    - tests/inventory/ci.txt
    - tests/inventory/asan.txt

key-decisions:
  - "Use the same expand5 and BGR555 extraction as the Libretro adapter so the two host conversions share one policy"
  - "Refuse short input or short capacity by writing nothing and reporting extent 0; on success write exactly 115,200 bytes so a caller tail is preserved"
  - "Register libfuturo.rgb24 in tests/core.cmake (ci and asan lanes) with sorted gate,unit rows in both inventories"

patterns-established:
  - "libfuturo conversion test is owned-synthetic: convert.c plus a known-answer test, no archive/ROM/network/Docker"

requirements-completed: [HLE-29]

coverage:
  - id: D1
    description: "Thin BGR555LE-to-RGB24 conversion (expand5, R/G/B order, stride 720, extent 115,200, bit 15 masked, tail preserved) with owned-synthetic known-answer coverage"
    requirement: HLE-29
    verification:
      - kind: unit
        ref: "ctest --test-dir build/ci -R '^libfuturo\\.rgb24$' --output-on-failure"
        status: pass
    human_judgment: false

duration: 2min
completed: 2026-12-10
status: complete
plan_head_before: c304a7cd9ddd85ed3cc053c3c6deb73384b00893
plan_head_after: 3447b05fde96690c9b9b4ce0202cb100cbf7714f
---

# Phase 55 Plan 03: libfuturo BGR555LE-to-RGB24 conversion Summary

**Thin BGR555LE-to-RGB24 conversion at stride 720 and extent 115,200, proven by an owned-synthetic known-answer test registered as `libfuturo.rgb24` in the ci and asan lanes**

## Performance

- **Duration:** 2 min
- **Started:** 2026-12-10T21:04:20Z
- **Completed:** 2026-12-10T21:06:17Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments

- Added `gbl_rgb24_from_bgr555` with the same `expand5 = (c << 3) | (c >> 2)` and BGR555 extraction as the Libretro adapter, writing R/G/B bytes in order.
- Enforced the fixed geometry: 76,800 source bytes, 115,200 destination bytes, stride 720, bit 15 never read, caller tail past 115,200 preserved.
- Refused short input and short capacity with a zero extent and no destination write.
- Extended the owned-synthetic test to the archived Phase 21 vectors: `0x001f -> ff 00 00`, `0x03e0 -> 00 ff 00`, `0x0000 -> 00 00 00`, `0x0010 -> 84 00 00`, row 1 at byte 720, full extent/stride, tail preservation, bit-15 masking, and both refusals.
- Registered `libfuturo.rgb24` in `tests/core.cmake` and added sorted `gate,unit` rows to `tests/inventory/ci.txt` and `tests/inventory/asan.txt`; `cmake --preset ci` passed its inventory compare.

## Task Commits

Each task was committed atomically:

1. **Task 1: Convert one owned BGR555LE vector to RGB24 end to end** - `8e165275` (feat)
2. **Task 2: Complete the conversion vectors and register libfuturo.rgb24 in ci and asan** - `3447b05f` (test)

**Plan metadata:** pending final docs commit.

## Files Created/Modified

- `examples/libfuturo-adapter/convert.h` - Fixed width/stride/extent constants and the conversion declaration.
- `examples/libfuturo-adapter/convert.c` - Pure BGR555LE-to-RGB24 conversion with refusal and tail preservation.
- `tests/gates/libfuturo_rgb24_test.c` - Owned-synthetic known-answer test, 11 cases.
- `tests/core.cmake` - `libfuturo.rgb24` executable and `gbl_add_test` registration.
- `tests/inventory/ci.txt` - Sorted `libfuturo.rgb24 gate,unit` row.
- `tests/inventory/asan.txt` - Sorted `libfuturo.rgb24 gate,unit` row.

## Decisions Made

- Shared the Libretro adapter's `expand5` and channel extraction rather than inventing a second conversion policy.
- Used macros (not `static const`) for the geometry constants so no translation unit trips `-Wunused-const-variable`.
- Kept the test as a plain C executable matching `tests/hash_test.c` rather than adding a `cmake -P` driver.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- The plan notes the asan lane cannot be configured on this macOS host because it requires `clang-21`. The `libfuturo.rgb24` asan inventory row was therefore asserted directly from `tests/inventory/asan.txt`; the ci lane configured, built, and ran the test green. This is the plan's documented local-verification scope, not a deviation.
- Pre-existing untracked `tests/gates/__pycache__/` (from earlier phase gate runs) was left untouched; it is out of scope for this plan.

## Known Stubs

None.

## Threat Flags

None. No new network endpoint, auth path, file access pattern, or schema change was introduced. The CI test reads only tracked source and owned synthetic bytes; no libfuturo header or library is included or linked.

## Next Phase Readiness

- Plan 55-04 can restore the Phase 21 archive and validate the full path against the archived literals using this conversion function.
- HLE-29's conversion half is satisfied; no adoption, link, profile, or extension-request filing commitment is made.

---
*Phase: 55-re-profile-jsmolka-libfuturo-and-close-out*
*Completed: 2026-12-10*

## Self-Check: PASSED

All six created/modified source files exist, both task commits are ancestors of HEAD, and the SUMMARY file is on disk.
