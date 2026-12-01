# Phase 28: Drill Dozer Startup Diagnosis - Pattern Map

**Mapped:** 2026-12-01  
**Files analyzed:** 4 likely source/test files  
**Tracked analogs found:** 5 / 5

## File Classification

The new helper and Python test names below are proposed names; CONTEXT.md and RESEARCH.md lock behavior, not filenames.

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `scripts/verify-drill-dozer-startup-local.py` (proposed) | utility / local route orchestrator | request-response + file-I/O + subprocess | `scripts/verify-retail-triage-local.py` | role-match; same private bounded-run flow, but not host execution or this title's authority |
| `tests/drill_dozer_startup_local_test.py` (proposed) | test | batch + file-I/O + subprocess sentinels | `tests/retail_triage_local_test.py` | role-match; synthetic refusal boundary |
| `adapters/libretro/gamebloke_libretro.c` (likely telemetry seam) | adapter | event-driven callback / frame stream | Existing callback site in this file; synthetic consumer in `tests/libretro_frontend_test.c` | baseline seam; route-specific telemetry has no separate analog |
| `tests/libretro_frontend_test.c` (likely callback assertions) | test | event-driven callback | Existing synthetic frontend callback assertions in this file | exact for callback contract; not actual RetroArch presentation |

Runner files below are existing contracts to consume, not expected changes: `runner/run.h`, `runner/run.c`, and `runner/result.c`.

## Pattern Assignments

### `scripts/verify-drill-dozer-startup-local.py` (proposed utility, request-response + file-I/O)

**Primary analog:** `scripts/verify-retail-triage-local.py`

**Imports pattern** (lines 11-25): use standard-library `argparse`, `hashlib`, `json`, `os`, `re`, `stat`, `subprocess`, `tempfile`, `time`, `uuid`, `Path`, and typed data only. No new package is indicated.

**Contained private paths** (lines 195-250):

```python
if relative.is_absolute() or any(part in ("", ".", "..") for part in relative.parts):
    raise RetailError("storage-boundary")
# Reject symlinks in every existing component before resolving aliases.
...
if stat.S_ISLNK(metadata.st_mode):
    raise RetailError("storage-boundary")
...
resolved.relative_to(root.resolve(strict=True))
...
if tracked.returncode != 0 or tracked.stdout:
    raise RetailError("storage-boundary")
if ignored_result.returncode != 0:
    raise RetailError("storage-boundary")
```

Use the containment, symlink, hard-link, ignored-output, and tracked-file checks for private authority/evidence paths. Phase 28 must define its own exact authority record and permitted content path. **Do not copy** Phase 24's `APPROVED_TITLES`, `APPROVED_HEADERS`, candidate IDs, or its three-role allowlist (lines 35-60, 523-536); that authority is title-scoped and cannot admit Drill Dozer.

**Fail-closed ordering and private receipt** (lines 758-798, 828-853; 1350-1384): validate build/profile/output bindings first, then establish content and host authority before opening commercial bytes or spawning either process. Phase 24's `_candidate_and_input` checks its own source binding before `_bounded_read` (lines 655-683); copy only this ordering principle, not its title-specific check. Bind receipt fields against an independently supplied expected tuple:

```python
binding_fields = {
    "case_id": "case_id",
    "image_sha256": "image_sha256",
    "input_file_sha256": "input_file_sha256",
    "input_timeline_sha256": "canonical_input_sha256",
    "profile_sha256": "profile_sha256",
    "build": "build",
}
for receipt_field, expected_field in binding_fields.items():
    if admission.get(receipt_field) != expected[expected_field]:
        errors.append(f"binding:{expected_field}")
```

Phase 28's validator needs its own `authority`, `host`, `route`, `retroarch`, `save_policy`, and per-layer outcome bindings. A digest is identity evidence after authority passes, not permission. Preserve the native runner JSON nested and unchanged; distinguish absent/skipped observations from refusal or success.

**Private artifact and bounded subprocess pattern** (lines 856-883, 1475-1528, 1556-1600): create a fresh per-attempt directory with restrictive permissions; create files exclusively with no-follow semantics and mode `0600`; run the deterministic runner with `stdin=DEVNULL`, captured output, a wall-clock watchdog, and terminate/kill fallback. Record host elapsed time separately from emulated cycle bounds. The existing helper's receipt already separates admission, host process outcome, wrapper validation, runner result, and stop reason (lines 1556-1600). Phase 28 should add fresh-state/profile/core/host/config bindings and independent callback/presentation/input outcomes.

### `tests/drill_dozer_startup_local_test.py` (proposed test, synthetic file-I/O refusal)

**Analog:** `tests/retail_triage_local_test.py`

Use generated temporary input and a runner-started sentinel to prove refusals happen before process spawn (lines 288-326):

```python
sentinel = workspace / "runner-started"
with self.assertRaises(retail.RetailError) as caught:
    retail._test_run_case(..., spawn_sentinel=sentinel)
self.assertEqual(caught.exception.code, expected_code)
self.assertFalse(sentinel.exists(), "refused input touched the runner sentinel")
```

The existing invalid-path test supplies a `.sav`-shaped schedule path and expects preflight refusal (lines 455-467). That is a synthetic metadata check only; Phase 28 should add an instrumented file-open/write sentinel as well as process-start sentinels, and assert no commercial ROM or save file is opened. Generate all fixtures; do not use a real game, save, or host launch in these tests.

### `runner/run.h`, `runner/run.c`, and `runner/result.c` (existing guest/frame contract)

**Analogs:** `runner/run.c` for execution/refusal ordering; `runner/result.c` for the emitted native result.

`gbl_runner_options` already carries `rom_path`, `cycle_budget`, a copied logical input timeline, and optional video output (`runner/run.h:36-60`). Invalid timeline and runner options produce explicit `REFUSED` status, reason, postcondition, and `refused-before-run`; the copied timeline is digested before the runner reads the ROM, and the ROM load is reported separately (`runner/run.c:1129-1200, 1229-1232, 1391-1419`):

```c
if (!input_timeline_valid) {
    result->status = GBL_RUNNER_REFUSED;
    gbl_runner_set_reason(result, "invalid-input-timeline");
    gbl_runner_set_refusal(result, "invalid-input-timeline", "guest-not-executed");
    gbl_runner_set_termination(result, "refused-before-run");
    return result->status;
}
/* Timeline digest is recorded before reading the ROM. */
read_status = gbl_runner_read_rom(options, result, &rom_bytes, &rom_length);
```

Keep native distinctions among missing/refused content, a run that reached guest execution, guest stop/budget, and loader admission. `runner/result.c:1551-1582` emits frame capture `state`, `reason`, epoch, sample cycle, and completion cycle independently; `:1811-1879,1941-2009` emits schema `gamebloke.result/1`, status/reason/refusal, machine/profile claim, input timeline, time bounds, `phase10`, and `raw_video`. Do not reduce those fields to a black-screen label or infer a valid frame from a raw artifact's existence.

### `adapters/libretro/gamebloke_libretro.c` and `tests/libretro_frontend_test.c` (callback seam and test contract)

**Analog:** `tests/libretro_frontend_test.c` for synthetic callback semantics. The adapter file is the implementation seam to instrument, not an existing route-receipt writer.

The adapter only marks a completed frame after checking `GBL_VIDEO_CAPTURE_VALID` and all visible rows (`adapters/libretro/gamebloke_libretro.c:235-258`). `retro_run` then invokes the frontend's registered video callback with either complete pixels or a `NULL` duplicate (`:516-539`); the callback invocation is the narrow place for minimal route-specific delivery telemetry. Preserve the current separation: let the route helper write receipts and host artifacts, and never add commercial-content or save-file writes to the canonical adapter. The load path creates fresh state and loads the frontend's in-memory buffer (`:571-603`); memory-export callbacks return `NULL`/zero (`:625-635`), which does not by itself prove RetroArch performed no save-file access.

The synthetic frontend keeps total callbacks, complete callbacks, duplicate callbacks, shape, and input polling as separate fields (`tests/libretro_frontend_test.c:77-102`). Its callback validates 240x160 dimensions/stride and distinguishes a complete pixel buffer from `NULL` (`:324-355`):

```c
frontend.callback_shape_ok = width == 240u && height == 160u &&
                             pitch == 240u * sizeof(uint32_t);
++frontend.frames;
if (!frontend.callback_shape_ok) return;
if (data == NULL) {
    ++frontend.duplicate_callbacks;
    return;
}
++frontend.complete_callbacks;
```

Assertions around `:442-499` check that callback counts/shapes match complete-frame and duplicate behavior. Reuse this synthetic boundary for adapter semantics only; it cannot establish that RetroArch visibly presented a frame or accepted host input. If actual route callback delivery cannot be observed, report it missing rather than borrowing the synthetic count.

## Shared Patterns

### Authority and save refusal

**Source:** `scripts/verify-retail-triage-local.py:195-250, 655-683`; `tests/retail_triage_local_test.py:296-326, 455-467`  
**Apply to:** the new local route helper and synthetic refusal test.

Use exact authority evidence first, then bounded path validation, then digest the authorized bytes. Refuse before file access/process spawn on absent or mismatched authority, identity, route tuple, or any save input/access request. The Phase 24 role binding is not reusable as authority.

### Keep observations at their own boundary

**Sources:** `runner/result.c:1811-1879,1941-2009`; `adapters/libretro/gamebloke_libretro.c:516-539`; `tests/libretro_frontend_test.c:324-355`  
**Apply to:** route receipt and callback telemetry.

Nest runner output unchanged. Report guest progress/stop, valid complete frame, adapter callback delivery, actual RetroArch presentation, and host input response as independent fields; give every missing/skipped layer a reason. No tracked code analog currently records actual RetroArch presentation/input response for a commercial route, so that evidence must remain missing unless a specifically authorized host route captures it.

## No Analog Found

| Concern | Reason |
|---------|--------|
| Actual commercial RetroArch presentation and input-response receipt | The synthetic Libretro consumer proves only callback semantics; Phase 27's preparation/receipt concerned a generated diagnostic and is not this route's host authorization or observation. |
| Route-specific callback telemetry in a real RetroArch execution | Existing adapter invokes the callback but has no route receipt writer or callback-count field. The telemetry addition should be minimal and must not turn a callback into a presentation claim. |

## Metadata

**Analog search scope:** `scripts/`, `tests/`, `runner/`, and `adapters/libretro/`  
**Files scanned:** 5 strongest tracked analogs plus the adapter target seam  
**Tracked-source gate:** `git ls-files --` returned paths for every analog named above; no ignored runtime mirror paths are used.  
**Pattern extraction date:** 2026-12-01
