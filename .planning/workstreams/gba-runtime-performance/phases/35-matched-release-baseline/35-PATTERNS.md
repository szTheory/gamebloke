# Phase 35: Matched Release Baseline — Pattern Map

**Mapped:** 2026-12-04  
**Files analyzed:** benchmark driver, receipt gate, CTest/ARM-lane integration  
**Analogs found:** 5 / 5 responsibilities

## Scope Notes

The roadmap requires a separate, admitted-workload benchmark that compares one host boundary at a time, preserves guest observations, and proves a bad run fails. No existing file implements that whole job. The closest timing code is a 60-frame Libretro marker test, not the Phase 35 workload; use the analogs below for individual patterns rather than treating that metric as the benchmark.

Owner changes are present in `CMakeLists.txt`, `adapters/libretro/gamebloke_libretro.c`, `tests/libretro_frontend_test.c`, `AGENTS.md`, and related docs/tests. They were dirty during this mapping. The new benchmark should use a separate entry point and preserve those edits byte-for-byte. Bind the receipt to every effective changed source/build input; a commit hash alone does not identify this worktree's build.

## File Classification

| New/Modified File or Responsibility | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| Dedicated Phase 35 benchmark driver (new path chosen by planner) | host-side test/benchmark | request-response plus callback streaming | `tests/libretro_frontend_test.c` | partial: Libretro setup, clock and callback checks; wrong workload and too few frames |
| Phase 35 receipt validator and negative controls (new path chosen by planner) | test utility/gate | file I/O and batch validation | `tests/gates/diagnostic_receipt.cmake`, `tests/gates/diagnostic_receipt_controls.cmake` | strong for fail-closed evidence binding and negative controls; adapt fields to performance receipts |
| Bounded fixture admission and correctness route | integration gate | subprocess, fixture file I/O, JSON result checking | `tests/gates/homebrew_rkanoid.cmake` | strong for the exact admitted fixture and semantic replay controls; not a throughput harness |
| ARM diagnostics CTest registration/verification (if changed) | test/config | batch | `tests/diagnostics.cmake`, `cmake/GblTests.cmake`, `CMakePresets.json` | strong for required lane, inventory and JUnit behavior |
| Bounded worker/scratch cleanup (if a new long-lived runner is needed) | process utility | subprocess | `tests/gates/rkanoid_supervise.py` | strong for deadlines, process-group ownership and cleanup |

## Pattern Assignments

### Dedicated benchmark driver

**Analog:** `tests/libretro_frontend_test.c` (tracked; currently has separate owner edits near its dispatch code)

`monotonic_nanoseconds()` uses `CLOCK_MONOTONIC`, and `run_frames()` keeps the measured call loop simple:

```c
static uint64_t monotonic_nanoseconds(void)
{
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) return 0u;
    return (uint64_t)now.tv_sec * UINT64_C(1000000000) +
           (uint64_t)now.tv_nsec;
}

static void run_frames(core_api *api, unsigned count)
{
    unsigned index;
    for (index = 0u; index < count; ++index) api->run();
}
```

Source: `tests/libretro_frontend_test.c:720-732`.

`test_video_refresh()` counts callbacks, validates dimensions/pitch, hashes delivered pixels and detects null/duplicate frames (`tests/libretro_frontend_test.c:351-388`). In the `live` mode, setup runs 60 frames, measures a second 60-frame loop, checks the neutral frame digest, then emits elapsed time and FPS (`tests/libretro_frontend_test.c:1802-1850`).

Copy the host-clock and callback-observation ideas into a new benchmark entry point. Do not extend this existing file: it is owner-dirty and its `release_cadence` metric measures a different marker guest, with audio callbacks disabled. The new 120-guest-frame window must establish actual guest progress and valid frame state, not infer work from `retro_run` calls or callback count. Check clock failure explicitly; this helper's zero sentinel is only safe when each caller rejects it.

### Fixture admission and guest correctness

**Analog:** `tests/gates/homebrew_rkanoid.cmake`

The gate pins the `rkanoid-fast-smoke` source, lock, patch, build recipe, license/notice, `agb` v16 direct-start/BIOS-none/ROM-only profile and expected image digest (`tests/gates/homebrew_rkanoid.cmake:3-46`). Its ordered `checks_remaining`/`stage` and `homebrew_fail()` report the first failed stage and later checks not run (`:48-57`).

`homebrew_run()` invokes `gamebloke-run` with a fixed cycle budget and scripted input, then parses JSON fields for stop reason, profile, input, guest progress, valid frame and raw video (`tests/gates/homebrew_rkanoid.cmake:303-369`). The following checks reject malformed or mismatched observations (`:371-420`). The route also includes `right`, `right-repeat`, `no-right`, and replay comparison controls.

Use this route as the fixture admission and semantic correctness oracle. Keep benchmark sampling separate from setup, compilation and correctness assertions. Preserve the original early input checkpoint: a longer final measurement may no longer show the same final pixels, so compare the specific expected input/application and frame evidence instead of assuming the earlier distinct image remains the final state.

### Receipt validation and negative controls

**Analogs:** `tests/gates/diagnostic_receipt.cmake`; `tests/gates/diagnostic_receipt_controls.cmake`

The receipt checker requires explicit inputs, normalizes source/build roots, and rejects unsafe output roots (`diagnostic_receipt.cmake:1-25`). `read_actual_identity()` computes the actual manifest/source-input and runner hashes; `check_identity()` compares those values with the receipt and refuses stale source or binaries (`:40-71`). `check_case()` rejects missing, symlinked, directory, out-of-root or digest-mismatched artifacts before evaluating semantic fields (`:73-98`).

The control harness borrows known-good evidence, mutates one field, runs the real gate, restores all originals, and requires the named refusal (`diagnostic_receipt_controls.cmake:35-50`, `:52-73`). Reuse that non-vacuous pattern for missing/skipped samples, wrong mode/build identity, invalid frame/stop, and malformed receipt cases. A success flag in a JSON receipt is not sufficient: derive status from validated fields and actual artifacts. Bind the performance receipt to the complete measured source/build inputs, effective flags, fixture, host and sample rows.

### Process bounds and scratch ownership

**Analog:** `tests/gates/rkanoid_supervise.py`

`run_worker()` creates a private `TemporaryDirectory`, starts a new session, checks a monotonic deadline while waiting, and on timeout/cancellation signals the owned process group before reporting (`rkanoid_supervise.py:21-66`). Reuse these ownership and cleanup rules if the Phase 35 benchmark needs a supervised child or temporary output. Use a task-specific scratch prefix and never terminate unrelated host processes.

### ARM CTest integration, inventory and JUnit

**Analogs:** `tests/diagnostics.cmake`, `cmake/GblTests.cmake`, `cmake/InventoryCompare.cmake`, `CMakePresets.json`, `.github/workflows/ci.yml`

`tests/diagnostics.cmake:34-74` registers the setup test, fixture-dependent receipt rows and final execution-set guard with `gbl_add_test`; dependencies and required/skippable status are explicit. `cmake/GblTests.cmake:13-60` records each exact test name and sorted labels in a configure-time inventory. `inventory.junit` is a separate `post` test (`:71-79`), while `InventoryCompare.cmake:21-58` rejects unsorted or mismatched inventories.

`CMakePresets.json:44-70` selects the admitted diagnostics ARM group and requires diagnostics. Its `diagnostics-arm` test preset writes `build/diagnostics-arm/junit.xml`, excludes `post` from the main test step, and uses `noTestsAction: error` (`:172-204`). The CI workflow invokes `cmake --workflow --preset diagnostics-arm` (`.github/workflows/ci.yml:147-199`). Add a bounded benchmark characterization only to the correct ARM group, update the literal sorted inventory, and keep missing/skipped rows visible. Do not claim local or virtual-host evidence as hosted runner timing.

## Shared Patterns

- Use `gbl_add_test(NAME ... LABELS ... COMMAND ...)` for top-level CTest registration; keep names in its allowed lowercase/dot/dash format and update the corresponding literal inventory.
- Bind file evidence to actual hashes and safe contained regular paths before trusting its contents. Refuse malformed, missing, skipped or stale results rather than defaulting them to success.
- Keep guest cycles/work, logical input, stop state, valid raw frame, callback counts, host elapsed time and CTest/setup time as separate receipt fields.
- Give the correctness gate a meaningful bad-run control that returns quickly but fails for observed guest work/frame correctness even when callbacks are populated.
- Keep the measurement executable separate from the existing owner-dirty Libretro test and CMake edits. If integration must touch `CMakeLists.txt`, preserve its current identity/fingerprint changes exactly and add only the required registration.

## No Existing Analog

There is no current driver that runs the admitted Arkanoid image through multiple matched Release observation modes, gathers at least five fresh-state 120-frame samples per mode, reports medians/spread, and binds the complete run to an effective source/build receipt. The existing cadence metric is only 60 frames of a marker guest and does not enable audio callbacks. Phase 35 therefore needs a dedicated benchmark entry point and a performance-specific receipt/validator; compose them with the fixture, receipt, supervisor and CTest patterns above.

## Metadata

**Analog search scope:** `tests/`, `tests/gates/`, `tests/diagnostics.cmake`, `cmake/`, `CMakePresets.json`, `.github/workflows/ci.yml`  
**Tracked analog files:** all paths listed above were verified with `git ls-files`.  
**Pattern extraction date:** 2026-12-04
