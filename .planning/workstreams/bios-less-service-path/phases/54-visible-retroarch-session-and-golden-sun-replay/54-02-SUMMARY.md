---
phase: 54-visible-retroarch-session-and-golden-sun-replay
plan: 02
subsystem: adapters/libretro
tags: [libretro, core-options, hle-mask, reset, capture-epoch, markers]

# Dependency graph
requires:
  - phase: 54-visible-retroarch-session-and-golden-sun-replay
    plan: 01
    provides: "capture_epoch in gbl_ppu_timing_state for per-run freshness"
provides:
  - "runtime gamebloke_hle core option (none default | agb-hle) registered as v2 with a SET_VARIABLES fallback"
  - "mask + project-selected boot-state install after gbl_load_rom, and re-apply after every reset"
  - "cached gbl_retro_hle_mask / gbl_retro_run_index cleared on destroy"
  - "stable hle-option, hle-reset, and frame-observation markers"
  - "core_options = \"true\" and core_options_version = \"2.0\" in gamebloke_libretro.info"
affects: [54-03-hle-session-consumer, 54-04-owner-session, 54-06-docs-and-registration]

actuals:
  tokens: 2011
  tasks: 3
  commits: 3

tech-stack:
  added: []
  patterns:
    - "Core option v2 registration with GET_CORE_OPTIONS_VERSION gate and SET_VARIABLES fallback"
    - "Cache the validated mask at load; re-apply mask + boot state after the reset clears so a refusal's terminal flag survives"
    - "Per-run freshness marker computed from capture_epoch, capture_state, and captured_rows, with delivery left unchanged"

key-files:
  created: []
  modified:
    - adapters/libretro/gamebloke_libretro.c
    - adapters/libretro/gamebloke_libretro.info

key-decisions:
  - "Empty/unset/none maps to mask 0; agb-hle maps to GBL_HLE_SERVICE_MASK_ALL; any other non-empty value refuses the load with fixed text and destroys the machine"
  - "The reset re-apply runs after the existing clears (including the terminal-flag clear) so a refusal's sticky flag is not wiped in the same call"
  - "The frame-observation marker is the freshness authority; gbl_retro_copy_completed_frame and gbl_retro_record_video_delivery stay byte-identical"
  - "run_start_epoch is captured once per loaded retro_run and compared to the post-run capture_epoch"

patterns-established:
  - "Adapter-owned HLE selection: the machine mask is zeroed by reset, so only the adapter can restore the cached selection"
  - "Marker grammar Gamebloke marker <name> key=value ... at RETRO_LOG_DEBUG, emitted through the log callback like existing markers"

requirements-completed: [HLE-23, HLE-24]

coverage:
  - id: D1
    description: "retro_set_environment registers gamebloke_hle (none|agb-hle) as v2 when the frontend reports version >= 2, otherwise SET_VARIABLES"
    requirement: HLE-23
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^libretro\\.core\\.identity$'"
        status: pass
    human_judgment: false
  - id: D2
    description: "retro_load_game maps none/empty/unset to mask 0 and agb-hle to GBL_HLE_SERVICE_MASK_ALL, installs mask then boot state, and refuses any other non-empty value with no loaded state"
    requirement: HLE-23
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^libretro\\.core\\.identity$'"
        status: pass
    human_judgment: false
  - id: D3
    description: "retro_reset re-applies the cached mask and boot state after the existing clears, marks the session terminal on refusal, and emits hle-reset"
    requirement: HLE-23
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^libretro\\.core\\.identity$'"
        status: pass
    human_judgment: false
  - id: D4
    description: "Each loaded retro_run emits one frame-observation marker with stable token order and fresh computed from capture_epoch/capture_state/captured_rows"
    requirement: HLE-24
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^libretro\\.core\\.identity$'"
        status: pass
    human_judgment: false
  - id: D5
    description: ".info advertises core_options = \"true\" and core_options_version = \"2.0\" without changing savestate/libretro_saves/needs_fullpath/is_experimental"
    requirement: HLE-23
    verification:
      - kind: integration
        ref: "ctest --test-dir build/ci -R '^libretro\\.package\\.layout$'"
        status: pass
    human_judgment: false

metrics:
  duration: 3min
  started: "2026-12-10T17:37:29Z"
  completed: "2026-12-10T17:40:27Z"
  tasks: 3
  files: 2

status: complete
plan_head_before: dfeb073cbf35c5cee2a6d7fe5251d1eeda403829
plan_head_after: e4dc108412ae1416bbd2b8037ad63ec7741d0ec8
commits: 3
---

# Phase 54 Plan 02: Libretro HLE Core Option, Reset Re-apply, and Per-Run Freshness Summary

**Runtime `gamebloke_hle` core option that installs the HLE mask after load, re-applies it after reset, and reports per-run capture freshness, with the default `none` delivery path untouched**

## Performance

- **Duration:** 3 min
- **Started:** 2026-12-10T17:37:29Z
- **Completed:** 2026-12-10T17:40:27Z
- **Tasks:** 3
- **Files modified:** 2

## Accomplishments

- Registered `gamebloke_hle` (`none` default, `agb-hle`) with `RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2` when the frontend reports options version >= 2, otherwise `RETRO_ENVIRONMENT_SET_VARIABLES`.
- `retro_load_game` now reads the option after `gbl_load_rom`, maps empty/unset/`none` to mask 0 and `agb-hle` to `GBL_HLE_SERVICE_MASK_ALL`, installs the mask then the project-selected boot state, caches the mask, and emits the `hle-option` marker. Any other non-empty value refuses the load with fixed text and destroys the machine.
- `retro_reset` re-applies the cached mask and boot state after the existing clears (including the terminal-flag clear), so a refusal sets a sticky terminal flag that survives the rest of the reset; success emits `hle-reset`.
- Each loaded `retro_run` emits one `frame-observation` marker with `start_epoch`/`end_epoch`/`capture_state`/`captured_rows`/`fresh`, where `fresh` requires a new published capture, a valid state, and 160 captured rows.
- `.info` advertises `core_options = "true"` and `core_options_version = "2.0"`; `savestate`, `libretro_saves`, `needs_fullpath`, and `is_experimental` are unchanged.

## Task Commits

1. **Task 1: Register and install the runtime gamebloke_hle core option** - `272bf168` (feat)
2. **Task 2: Re-apply the cached HLE mask and boot state on reset** - `375a8f63` (feat)
3. **Task 3: Emit per-run frame-observation marker and advertise core options** - `e4dc1084` (feat)

**Plan metadata:** committed after SUMMARY creation (docs)

## Files Created/Modified

- `adapters/libretro/gamebloke_libretro.c` - option defs/registration/read, mask+boot install on load, reset re-apply, cached-mask lifecycle, per-run `frame-observation` marker
- `adapters/libretro/gamebloke_libretro.info` - `core_options = "true"`, `core_options_version = "2.0"`

## Decisions Made

- The reset re-apply runs after the `gbl_retro_terminal_reported = false` clear (and the final pixel memset); otherwise a refusal's sticky flag would be cleared in the same call and `retro_run` could silently continue mask-0.
- The `frame-observation` marker is emitted through the log callback (guarded on a non-NULL log, matching the existing `video-delivery`/`complete-frame` markers) so it does not fall back to a per-frame UI message when a frontend supplies no log interface. The automated consumer and the owner RetroArch log both provide one.
- The marker uses `run=%u` with the run counter cast to `unsigned`, preserving the plan's token format while keeping the file-scope counter `uint64_t` as specified.
- `gbl_retro_copy_completed_frame` and `gbl_retro_record_video_delivery` are unchanged; the marker, not the delivered frame, is the freshness authority.

## Deviations from Plan

None - plan executed as written. The only implementation detail beyond the literal action text is the `gbl_retro_log != NULL` guard on the per-run marker, which follows the research code example and the existing marker convention; it does not change observable behavior for any frontend that supplies a log callback.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Threat Flags

None - no new network, auth, filesystem-write, or save/serialization surface. T-54-01 (exact option match plus destroy-on-refusal), T-54-10 (cached mask plus reset re-apply plus sticky terminal flag), and T-54-11 (markers carry only counters, epochs, capture state, mask, and boot-state status) are implemented as planned.

## Known Stubs

None.

## Next Phase Readiness

- The option key/values, install/reset seams, cached mask, and three markers are ready for plan 54-03's `hle.libretro-session` consumer and gate.
- The behavioral proof of option selection, install, reset re-apply, mask-0, fallback-v0, freshness, and input response is deferred to plan 54-03 as planned; this plan proves the build and `libretro.core.identity` / `libretro.package.layout` only.
- `libretro.core.identity`, `libretro.core.identity.nc.stale`, and `libretro.package.layout` stay green.

---
*Phase: 54-visible-retroarch-session-and-golden-sun-replay*
*Completed: 2026-12-10*

## Self-Check: PASSED

- Both modified files and this SUMMARY exist on disk.
- Task commits `272bf168`, `375a8f63`, and `e4dc1084` are ancestors of HEAD.
