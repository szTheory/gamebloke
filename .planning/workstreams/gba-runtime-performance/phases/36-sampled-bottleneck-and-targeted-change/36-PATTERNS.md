# Phase 36: Sampled Bottleneck and Targeted Change - Pattern Map

**Mapped:** 2026-12-04
**Files analyzed:** 8 prospective paths/artifacts
**Nearest analogs found:** 8 / 8 (none is a profile-specific collector or report parser)

> Scope note: no `36-CONTEXT.md` exists, and `36-RESEARCH.md` does not name a committed source-file target list. Phase 35 has not been planned or executed. The CPU, machine, and Libretro paths below are conditional seams only; none is a selected optimization target. The Phase 35 receipt must choose the measured mode before profiling, and only a symbolized, corroborated Phase 36 profile may select a code path.

## File Classification

| Prospective file/path | Role | Data Flow | Closest Analog | Match Quality / Status |
|-----------------------|------|-----------|----------------|------------------------|
| Phase 36 capture/report artifacts (exact filenames TBD) | utility | batch / transform | `tests/gates/homebrew_rkanoid.cmake` | partial; fixed workload orchestration, but no profiler wrapper exists |
| Phase 36 profile-report consistency check (path TBD, only if a reusable checker is added) | test / utility | transform | `tests/gates/diagnostic_receipt.cmake` | role-match; fail-closed identity and artifact validation, not a profile parser |
| `CMakePresets.json` (conditional profile-build preset) | config | transform | existing diagnostics and Release presets | role-match; only change if a persistent symbolized optimized build preset is justified |
| `src/cpu.c` (conditional candidate) | model | batch / request-response | `src/cpu.c` bounded run path | exact code-role match; hypothetical until sampled |
| `src/machine.c` (conditional candidate) | model | event-driven | `src/machine.c` prepare/commit path | exact code-role match; hypothetical until sampled |
| `adapters/libretro/gamebloke_libretro.c` (conditional candidate) | adapter | event-driven / request-response | `retro_run` in the same file | exact role match; only relevant if Phase 35 selects Libretro mode |
| `tests/gates/homebrew_rkanoid.cmake` (existing replay boundary; extend only if evidence requires) | test | batch | same file | exact role and data-flow match for fixed workload/replay checks |
| `CMakeLists.txt` (conditional test registration) | config | transform | current `homebrew.rkanoid.gameplay` CTest registration | role-match; do not register profiling as CI work |

## Pattern Assignments

### Phase 36 capture/report artifacts (exact filenames TBD)

**Analog:** `tests/gates/homebrew_rkanoid.cmake`

The existing gate admits the fixture before running it, invokes a bounded runner in fresh processes, validates guest and raw-frame observations, repeats identical timed input, and checks a changed-input control. Its workload/profile declarations are at `tests/gates/homebrew_rkanoid.cmake:3-38`; the replay and changed-input checks are at `tests/gates/homebrew_rkanoid.cmake:443-465`.

**Workload and replay pattern** (lines 398-465):

```cmake
if(NOT right_sha STREQUAL repeat_sha)
  homebrew_fail("identical timed input did not reproduce the raw frame")
endif()
message(STATUS "homebrew-rkanoid: replay_equal=true")
list(REMOVE_ITEM checks_remaining replay-comparison)
set(stage changed-input-comparison)
if(right_sha STREQUAL no_right_sha)
  homebrew_fail("Right input did not change the raw frame")
endif()
```

For profiling, bind every capture to the eventual Phase 35 receipt and its selected mode. Keep build/setup outside the capture interval; attach `/usr/bin/sample` to the exact benchmark PID. Sampling is for attribution only. Use the existing unprofiled Release route for throughput and preserve its fixed work, semantic progress, raw-output validity, replay, and changed-input checks.

### Phase 36 profile-report consistency check (path TBD, if added)

**Analog:** `tests/gates/diagnostic_receipt.cmake`

There is no profile-report checker in the phase artifacts. The closest tracked pattern verifies required inputs and fails closed when a receipt's source/build identity is stale. `check_identity` binds each document to its run token, source commit, manifest digest, source-input digest, and built runner hashes (`tests/gates/diagnostic_receipt.cmake:50-70`).

**Identity validation pattern** (lines 50-70):

```cmake
function(check_identity doc)
  check_run_token("${doc}")
  string(JSON source_commit GET "${doc}" source_commit)
  string(JSON expected_source GET "${run}" source_commit)
  if(NOT source_commit STREQUAL expected_source)
    message(FATAL_ERROR "diagnostic-receipt: source-pin-mismatch")
  endif()
  string(JSON bound_manifest GET "${doc}" manifest_sha256)
  string(JSON bound_inputs GET "${doc}" source_input_sha256)
  if(NOT bound_manifest STREQUAL actual_manifest_sha OR NOT bound_inputs STREQUAL actual_inputs_sha)
    message(FATAL_ERROR "diagnostic-receipt: stale-authority")
  endif()
endfunction()
```

If planning adds a cheap report check, use this fail-closed shape for required identity fields and mismatches. The check should reject missing samples, unresolved symbols, an absent or mismatched Phase 35 receipt, and inconsistent binary/workload identity. Do not add a profiler dependency or a profile job to CI. The report's final path and schema remain planning decisions because Phase 35 has not produced the process/mode contract yet.

### `CMakePresets.json` (conditional profile-build preset)

**Analog:** `CMakePresets.json` existing `diagnostics` / `diagnostics-arm` Release configuration.

The project already keeps configure/build lanes in presets (`CMakePresets.json:6-9,44-62`). If the phase introduces a persistent profile preset, make it separate from the throughput preset and preserve the effective optimized flags while adding symbols. Record the compiler and actual effective flags; do not assume `RelWithDebInfo` produces equivalent code. A one-off local configure may be enough, so the research does not require a new preset.

### `src/cpu.c` (conditional candidate; not selected)

**Analog:** `src/cpu.c`, `gbl_cpu_run_audio` and its per-unit timing preparation.

The bounded CPU run validates its inputs before execution, prepares time operations for each unit, and stops on refusal rather than committing incomplete work (`src/cpu.c:4786-4825,5134-5158`). The timing builder delegates preparation to the canonical machine (`src/cpu.c:4137-4164`).

**Run-path pattern** (lines 5134-5158):

```c
if (!gbl_cpu_build_time_operations(
        machine, &unit, time_operations, &time_operation_count,
        &prepared_time, &time_status)) {
    run_result.termination = GBL_RUN_STOPPED;
    run_result.reason = time_status == GBL_TIME_STATUS_INVALID_ARGUMENT
                            ? GBL_RUN_REASON_INVALID_CPU_STATE
                            : gbl_cpu_time_refusal_reason(time_status);
    break;
}
if (time_status != GBL_TIME_STATUS_OK) {
    run_result.termination = GBL_RUN_STOPPED;
    run_result.reason = gbl_cpu_time_refusal_reason(time_status);
    break;
}
```

Treat `gbl_cpu_run` / `gbl_cpu_run_audio` as possible sampled symbols only. If a profile selects this path, preserve cycle-budget, refusal, timing, and progress semantics; pair the existing focused runner checks with the fixed fixture replay. Do not optimize this loop based on the file name or historical FPS.

### `src/machine.c` (conditional candidate; not selected)

**Analog:** `src/machine.c` prepare/commit boundary.

The machine prepares event/time changes against a candidate preview, validates operations and bounds, and commits only a validated preview (`src/machine.c:3728-3828,4190-4248`). This keeps refusal behavior and machine state mutation explicit.

**Commit guard pattern** (lines 4190-4210):

```c
if (machine == NULL || !machine->initialized || preview == NULL ||
    preview->event_count > GBL_EVENT_CAPACITY ||
    preview->input_event_count > GBL_INPUT_EVENT_CAPACITY ||
    preview->input_event_cursor > preview->input_event_count ||
    (preview->dma_transaction_active &&
     preview->dma_transaction_dispatched >
         GBL_MACHINE_MAX_EVENT_DISPATCH) ||
    !gbl_ppu_commit_preview_valid(machine, preview)) {
    return false;
}
```

`gbl_machine_prepare_operations_audio_internal` and `gbl_machine_commit_time_checked` are only candidate symbols until the report names them. If selected, retain the prepare/validate/commit separation and select the corresponding boundary test only after the actual stack identifies the subsystem.

### `adapters/libretro/gamebloke_libretro.c` (conditional candidate; not selected)

**Analog:** `retro_run` in the same file.

This adapter applies the current logical input, runs the canonical CPU to a frame deadline, captures audio when enabled, then delivers audio/video callbacks (`adapters/libretro/gamebloke_libretro.c:424-560`). It is an adapter path rather than canonical machine work. The file is Git-tracked but modified in the current worktree; retain the owner's edits and include their bytes in build identity.

**Core call pattern** (lines 424-560):

```c
while (gbl_retro_machine->master_cycles < gbl_retro_next_deadline) {
    const uint64_t remaining = gbl_retro_next_deadline -
                               gbl_retro_machine->master_cycles;
    options.cycle_budget = remaining + budget_slack;
    if (audio_capture_active) {
        run_status = gbl_cpu_run_audio(
            gbl_retro_machine, &options, &result, &audio_capture,
            gbl_retro_audio_staging, sizeof(gbl_retro_audio_staging),
            audio_capture_end_cycle);
    } else {
        run_status = gbl_cpu_run(gbl_retro_machine, &options, &result);
    }
}
```

Use this seam only if the Phase 35 receipt says the measured workload is Libretro. If it instead identifies the headless runner, adapter callback, audio, and presentation costs are outside that measured mode and are not candidates.

### `tests/gates/homebrew_rkanoid.cmake` (existing workload/replay boundary)

**Analog:** same file; exact match.

The gate locks the fixture's profile to `agb/direct-start/none/rom-only`, no save, and no peripherals (`tests/gates/homebrew_rkanoid.cmake:3-38`). It runs fixed-cycle input cases, checks guest/result/frame claims, validates output bytes, repeats the same input, and requires a changed-input output (`tests/gates/homebrew_rkanoid.cmake:280-465`). Reuse its semantic-plus-byte-level checks for a candidate replay. Extend this gate only if the receipt/profile workflow needs an additional assertion; do not weaken the existing guest-work controls.

### `CMakeLists.txt` (conditional test registration)

**Analog:** existing `homebrew.rkanoid.gameplay` registration (`CMakeLists.txt:708-725`).

The gate is in the diagnostics ARM lane, labeled as core/game/guest/integration work, and runs with the manifest and locked toolchain. Follow that registration style only for a distinct local validation boundary. The research says profiling should not run in CI; a report consistency check may be local and cheap without adding a CI sampling job. `CMakeLists.txt` is modified in the current worktree, so preserve its user changes and include its current contents in the profile-build identity.

## Shared Patterns

### Receipt and build identity

**Sources:** `tests/gates/diagnostic_receipt.cmake:50-70`; `.planning/ROADMAP.md:82-91`
**Apply to:** every profile capture and any machine-readable attribution report.

Bind report data to the future Phase 35 receipt, selected mode, fixture/image, input and work bounds, source snapshot including dirty files, profile-binary digest, compiler/effective flags, host architecture, sampler identity/settings, exact PID/executable/arguments, and capture interval. `HEAD` by itself is not enough in this dirty checkout. If any symbol or identity cannot be resolved, retain the blocker and do not select a source target.

### Deterministic machine and adapter boundary

**Sources:** `src/cpu.c:4137-4164`; `src/machine.c:3728-3828,4190-4248`; `adapters/libretro/gamebloke_libretro.c:424-560`
**Apply to:** whichever path the future profile names.

Keep host sampling outside the canonical machine. Preserve CPU bounded-run and refusal behavior, machine preview/commit semantics, and adapter callback work only when that adapter mode is the measured mode.

### Behavior checks and throughput

**Sources:** `tests/gates/homebrew_rkanoid.cmake:398-465`; PERF-03 in `.planning/REQUIREMENTS.md:28-31`
**Apply to:** one future, evidence-selected candidate.

Use sampled profiles only to attribute stacks and relative sample weight. Use unprofiled Release runs to determine throughput. Keep the fixed guest workload, fresh state, semantic progress, valid raw frame, same-input replay, changed-input control, and affected subsystem checks. Sample counts are not invocation counts or exact per-call costs.

## No Exact Analog Found

There is no existing Gamebloke profile report, native sampling wrapper, or Phase 36 profile-report consistency checker. The closest identity-check pattern is the diagnostic receipt gate above; the closest workload/replay pattern is the homebrew fixture gate. A persistent helper or report schema should be planned only after the Phase 35 receipt exposes the exact process and mode.

| Prospective item | Role | Data Flow | Reason |
|------------------|------|-----------|--------|
| Reusable native sampling wrapper (only if needed; exact path TBD) | utility | batch | No existing project wrapper; direct `/usr/bin/sample` invocation is already the research recommendation. |
| Profile report schema/checker (only if useful; exact path TBD) | test / utility | transform | No profile report format or checker exists; receipt checker provides the closest identity-validation pattern. |

## Metadata

**Analog search scope:** `src/`, `adapters/libretro/`, `tests/`, `tests/gates/`, root CMake configuration, and Phase 36 research/validation artifacts.
**Files scanned:** 7 tracked source/config analogs were read; adjacent tests were searched to keep regression selection profile-dependent.
**Tracked-source check:** every code/config analog named here is present in `git ls-files`; ignored mirrors were not used.
**Worktree note:** preserve the owner's dirty changes. In particular, `CMakeLists.txt`, `adapters/libretro/gamebloke_libretro.c`, and Libretro test files have uncommitted modifications. Include all effective source/build inputs in the profile identity.
**Pattern extraction date:** 2026-12-04
