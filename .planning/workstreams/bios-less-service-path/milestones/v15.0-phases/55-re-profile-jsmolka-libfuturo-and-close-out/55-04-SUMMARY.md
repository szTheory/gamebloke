---
phase: 55-re-profile-jsmolka-libfuturo-and-close-out
plan: 04
subsystem: libfuturo-adapter
tags: [phase21-archive, bgr555, rgb24, installed-consumer, local-validation]

# Dependency graph
requires:
  - "55-03 (pure BGR555LE-to-RGB24 conversion and libfuturo.rgb24 test)"
provides:
  - "Restored Phase 21 archive under .planning/milestones/v5.0-phases/ with a passing preflight"
  - "Local driver that validates the archived literals through the installed GameblokeCoreApi package"
  - "55-LIBFUTURO.md prototype record with the actual libfuturo HEAD and no-adoption boundary"
affects: [55-05, 55-06]

actuals:
  tokens: 56173
  tasks: 2
  commits: 2

tech-stack:
  added: []
  patterns:
    - "Restore the archive from the gsd/v4.0-audio tip and let --archive-preflight verify containment"
    - "Configure the example against an installed GameblokeCoreApi prefix, not the raw build tree"
    - "Validate archived literals locally through the public API plus the pure conversion function"

key-files:
  created:
    - examples/libfuturo-adapter/main.c
    - examples/libfuturo-adapter/CMakeLists.txt
    - .planning/workstreams/bios-less-service-path/phases/55-re-profile-jsmolka-libfuturo-and-close-out/55-LIBFUTURO.md
  modified:
    - .planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit/ (restored, 20 files)

key-decisions:
  - "Restore the archive from the gsd/v4.0-audio tip 614d1c10, not a72dd49c, so the current preflight passes"
  - "Configure the driver with -Dgamebloke_DIR against the installed GameblokeCoreApi component so gamebloke::api resolves"
  - "Record the actual libfuturo checkout HEAD read at execution time (73bc0515), overriding the stale research/environment commit"

patterns-established:
  - "Local-only prototype: the driver links the installed public API; convert.c stays pure and the libfuturo header is never vendored or linked"

requirements-completed: [HLE-29]

coverage:
  - id: D1
    description: "Archive restored and the BGR555LE-to-RGB24 conversion validates against the archived terminal, row-1, extent/stride, and mid-value literals through the installed core API"
    requirement: HLE-29
    verification:
      - kind: local
        ref: "sh scripts/check-installed-consumer.sh --archive-preflight; cmake install component; ./build/libfuturo-adapter/gamebloke-libfuturo-adapter build/phase21-local/fixture/phase21-diagnostic.gba"
        status: pass
    human_judgment: false

duration: 2min
completed: 2026-12-10
status: complete
plan_head_before: 26dad3764abc6a8feaddaa92f3672273fa3f9ae1
plan_head_after: d61444c637f300910aa347fa307d724a6338174d
commits: 2
---

# Phase 55 Plan 04: Restore the Phase 21 archive and validate the libfuturo RGB24 prototype Summary

**Restored the Phase 21 archive from the `gsd/v4.0-audio` tip and proved the BGR555LE-to-RGB24 conversion against the archived literals through an installed `GameblokeCoreApi` package, with no link, vendored header, GBA profile, or extension-request filing**

## Performance

- **Duration:** 2 min
- **Started:** 2026-12-10T21:09:11Z
- **Completed:** 2026-12-10T21:11:13Z
- **Tasks:** 2
- **Files modified:** 23 (20 restored archive files plus 3 authored/restored files)

## Accomplishments

- Restored `.planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit/` from the `gsd/v4.0-audio` tip `614d1c10`; `sh scripts/check-installed-consumer.sh --archive-preflight` printed `phase21-archive: references verified`.
- Built the archived diagnostic with the host C17 recipe; the generated `phase21-diagnostic.gba` is 1,024 bytes and matches the manifest SHA-256 `761db470…e339`.
- Added `examples/libfuturo-adapter/main.c`, a local driver that reads the diagnostic, creates an `agb` direct-start ROM-only machine, replays the archived input timeline, advances 200,000 units under a 300,000-cycle ceiling, and reads the complete 76,800-byte BGR555LE frame.
- Validated the archived literals end to end: terminal at 197,285 cycles and 17,957 retired instructions; BGR555 row 1 at byte 480 `1f 00 e0 03 00 00`; RGB24 row 1 at byte 720 `ff 00 00 00 ff 00 00 00 00`; extent 115,200 at stride 720; mid-value `0x0010 -> 84 00 00`; caller tails preserved.
- Added `examples/libfuturo-adapter/CMakeLists.txt`, which configures against the installed package prefix (`-Dgamebloke_DIR=build/lib/cmake/gamebloke`) and links `gamebloke::api`; no libfuturo `find_package` or link is present.
- Wrote `55-LIBFUTURO.md` with the actual libfuturo checkout HEAD, the measured/inspected/fit/follow-up structure, the input-timing interface gap, and the no-adoption boundary.

## Task Commits

Each task was committed atomically:

1. **Task 1: Restore the archive and validate one archived literal through the installed API and conversion** - `ba415d9a` (feat)
2. **Task 2: Write the 55-LIBFUTURO.md prototype record** - `d61444c6` (docs)

**Plan metadata:** pending final docs commit.

## Files Created/Modified

- `.planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit/` - Restored Phase 21 planning archive (20 files, including `LIBFUTURO-FIT.md` and `fixture-manifest.json`).
- `examples/libfuturo-adapter/main.c` - Local driver: installed-consumer ROM checks, API create/load/input/advance/read-video, conversion, and archived-literal validation.
- `examples/libfuturo-adapter/CMakeLists.txt` - Example project configured against the installed `GameblokeCoreApi` component.
- `.planning/workstreams/bios-less-service-path/phases/55-.../55-LIBFUTURO.md` - Prototype record.

## Decisions Made

- Restored from the branch tip `614d1c10` rather than the CONTEXT's `a72dd49c`; the tip's manifest notice path passes the current preflight, and the plan required this.
- Configured through an installed prefix so `find_package(gamebloke CONFIG)` resolves the exported `gamebloke::api` target; `gameblokeTargets.cmake` does not exist in `build/ci`.
- Recorded the actual libfuturo HEAD `73bc0515…` read at execution time; the research's `3ff0dae…` and the environment note's `34b77498…` were both stale.

## Deviations from Plan

### Environment-note correction (not a plan change)

**1. [Observation] libfuturo checkout HEAD differs from the environment note**
- **Found during:** Task 2
- **Issue:** The environment notes said to record `34b77498…`, but the local checkout HEAD at execution time was `73bc051596985eb1532ed2398e24a49bbe1a9be6`.
- **Resolution:** The plan explicitly requires the actual checkout HEAD read at execution time, and its verify block checks `git -C ../libfuturo rev-parse HEAD`. Recorded the actual HEAD `73bc0515…` and re-confirmed `LF_VIDEO_RGB24 = 2` and the input declarations at that HEAD.
- **Files modified:** `55-LIBFUTURO.md`
- **Commit:** `d61444c6`

No other deviations. The archive restore, driver behavior, and record follow the plan.

## Issues Encountered

- The diagnostic generator compares its argument string against the compile-time `GBL_PHASE21_OUTPUT_DIR` exactly. The first build/run used a relative argument with an absolute define and was rejected; re-running with the same absolute path for both produced the expected 1,024-byte fixture. This was correct generator usage, not a source change.
- Pre-existing untracked `tests/gates/__pycache__/`, `55-PATTERNS.md`, and `54-VERIFICATION.md` were left untouched; they are out of scope for this plan.

## Known Stubs

None.

## Threat Flags

None. No new network endpoint, auth path, file access pattern, or schema change was introduced. The driver reads only the local ignored diagnostic and links the installed public component; the restored archive is untrusted planning text validated by the containment-checking preflight and never executed.

## Next Phase Readiness

- HLE-29 is satisfied: the thin BGR555LE-to-RGB24 prototype validates against the restored Phase 21 archive through an installed `GameblokeCoreApi` package.
- No adoption, link, vendored header, GBA profile, or extension-request filing commitment is made; the input-timing extension request remains an owner gate.
- Plan 55-05/55-06 can reference `55-LIBFUTURO.md` for the close-out and evidence ceiling.

---

## Self-Check: PASSED

- `examples/libfuturo-adapter/main.c` and `CMakeLists.txt` exist and build against the installed prefix.
- `55-LIBFUTURO.md` exists and passes the plan's grep checks; no 64-hex digest, private path, or home path is present.
- The restored archive preflight prints `phase21-archive: references verified`.
- Both task commits (`ba415d9a`, `d61444c6`) are ancestors of HEAD.

---
*Phase: 55-re-profile-jsmolka-libfuturo-and-close-out*
*Completed: 2026-12-10*
