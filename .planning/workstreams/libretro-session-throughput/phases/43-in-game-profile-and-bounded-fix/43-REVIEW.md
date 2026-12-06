---
phase: 43-in-game-profile-and-bounded-fix
reviewed: 2026-12-06T00:00:00Z
depth: deep
files_reviewed: 10
files_reviewed_list:
  - src/machine.c
  - src/cpu.c
  - src/audio_internal.h
  - tests/witness/rkanoid_measure.c
  - tests/gates/phase43_profile.py
  - tests/gates/test_phase43_profile.py
  - tests/gates/test_phase41_measure.py
  - tests/ci_gates.cmake
  - tests/inventory/ci.txt
  - docs/verification.md
findings:
  critical: 0
  warning: 6
  info: 6
  total: 12
  necessity: 1
status: issues_found
---

# Phase 43: Code Review Report

**Reviewed:** 2026-12-06
**Depth:** deep (cross-file)
**Files Reviewed:** 10
**Status:** issues_found

## Summary

The src/ changes (`gbl_machine_time_preview_reset`, `gbl_machine_time_preview_assign`, `gbl_machine_time_copy_preview_for_assign`) are correct as written. I traced every reader of `ppu_row_captures[]` and `ppu_row_capture_count` (machine.c 2396-2446, 4142, 4166, 4201, 4272; cpu.c 4418-4518; tests/state_check.h). All of them bound the array by the count. The writer zeroes each entry before filling it (`*capture = (gbl_ppu_row_capture){ 0 }`). A refused prepare writes only the local `candidate`, so `*preview` stays untouched. `commit_time_checked` rejects `count > GBL_PPU_ROW_CAPTURE_MAX` before anything else. `assign` falls back to a full copy when the count is out of range, and `preview` never aliases `candidate`. The struct layout and size are unchanged. Stale tail bytes never reach the machine, so they cannot reach snapshots or hashes. No critical issue was found.

The remaining risk is that safety depends on two unchecked invariants: the layout, and "everything bounds by the count". There are also robustness gaps in the Python harness, mostly in verdict soundness and cleanup. Nothing here is a security hole. The `sample(1)` parser is regex-only and fails closed. Argv is list-based with no shell. Hex-only revisions are validated before they reach git. Output is written with `O_EXCL|O_NOFOLLOW` after a symlink-walk. The CI test adds no speed threshold.

## Warnings

### WR-01: Public `gbl_machine_prepare_operations` no longer fully defines the caller's preview [FIXED]

**File:** `src/machine.c:3763-3794` (consumers: `include/gamebloke/gamebloke.h:1031`, `tests/*_test.c`)
**Issue:** `gbl_machine_prepare_operations` is public API. After a successful prepare it used to leave every byte of `*preview` defined (`*preview = candidate`). Now the bytes of `ppu_row_captures[count..MAX)` keep the caller's prior content. For an uninitialized caller preview that content is indeterminate stack. The header contract ("simulates ... and leaves preview unchanged on refusal") says nothing about this. Any consumer that whole-struct memcmps, hashes, serializes or copies a prepared preview (several tests do `memcmp(&preview, ...)` or `changed = preview`) now has nondeterministic tail bytes. That is invisible today only because the existing comparisons are self-vs-self or bounded by the count. A twin-run `memcmp` of two independently prepared previews would be flaky, and MSan would flag reads of the uninitialized tail.
**Fix:** Document the contract on the public declaration: "bytes of ppu_row_captures at or beyond ppu_row_capture_count are unspecified; compare or hash only the live prefix." Better, keep the full-copy semantics on the public entry point and use `assign` only on the internal cpu path, where `prepared_time` is private to `gbl_cpu_run_audio`.

### WR-02: `reset` and `assign` hard-code the field order with no compile-time check [FIXED]

**File:** `src/machine.c:3036-3047`, `src/machine.c:3772-3794`
**Issue:** Both functions rely on the layout `... ppu_row_capture_count, ppu_row_captures[], ppu_memory_write_count, ...` (`gamebloke.h:405-409`). The head copy covers `[0, offsetof(ppu_row_captures))` and the tail covers `[offsetof(ppu_memory_write_count), end)`. A field later inserted between the array and `ppu_memory_write_count`, or the array moved, is silently neither zeroed nor copied. For `assign` that means a candidate field is dropped from the published preview. For `reset` it leaves stale state in a field that a whole-struct zero used to clear. Nothing fails at build time.
**Fix:** Add `_Static_assert(offsetof(gbl_machine_time_preview, ppu_row_capture_count) < offsetof(gbl_machine_time_preview, ppu_row_captures), "...")`. Add a second assert that `offsetof(ppu_memory_write_count) >= offsetof(ppu_row_captures) + sizeof(((gbl_machine_time_preview*)0)->ppu_row_captures)`. Add a third that `ppu_memory_write_count` is the first field after the array (for example, assert `offsetof(ppu_memory_write_count) - offsetof(ppu_row_captures) - sizeof(array)` is less than `_Alignof(size_t)`).

### WR-03: `validate-decision` and `prof03-gate` cannot detect omitted leaves [FIXED]

**File:** `tests/gates/phase43_profile.py:1100-1135, 1184-1193`
**Issue:** The verdict is recomputed only over rows present in the Leaves table. `check_leaves_table` bounds only `sum(listed) <= total`. A record that drops a leaf which cleared 20 percent (or has `no-cheap-win` while a hidden leaf was above the bar) still validates, and `prof03-gate` then reports `not-triggered`. `decide` is sound because it renders from the receipt, but the CI and tracked-record check (`TrackedDecisionTests`, `prof03-gate`) is described as recomputing the verdict, and it only recomputes over what the record chose to show.
**Fix:** Require the Leaves table to be the receipt's top-N by mean share (`TOP_RECORD_LEAVES`) in the pinned order. At minimum require that the largest unlisted count (`total - listed - unresolved`) cannot reach the bar: refuse when `total - listed >= ceil(BAR_PERCENT * total / 100)` for a single unlisted leaf unless a residual row is declared.

### WR-04: Decision and compare records are not bound to a Release build or to the stated revisions [FIXED]

**File:** `tests/gates/phase43_profile.py:514-523, 1505-1530, 1622-1629`
**Issue:**
- `capture --driver PATH` skips the Release check (`cache = {}`). The receipt records `override: true`, but `decide` and `validate_decision` ignore the flag. A decision record with `verdict`/`prof03` can therefore be produced and committed from an arbitrary non-Release binary, and the record's header has no field that exposes that.
- `compare` stores `baseline_rev` and `candidate_rev` as caller-supplied strings (40-hex format-checked only). Nothing ties either driver or witness to its revision, so the receipt's "two named builds" provenance is an assertion.
**Fix:** Make `decide` refuse a receipt with `driver.override` true (or put an `override`/`build_type` line in the decision header and validate it). For compare, have `build-variant` emit a sidecar with the revision and driver digest, and have `compare` verify it. Alternatively, drop the rev fields from the claim.

### WR-05: `build-variant` leaves partial state that blocks retry and can mask the original error [FIXED]

**File:** `tests/gates/phase43_profile.py:1678-1721`
**Issue:**
- When `git worktree add` fails after creating `src_dir`, `added` stays False and the directory is never cleaned.
- When configure or build fails, `out_dir` is left behind.
- Either way the next run refuses with `variant-exists` until the operator deletes it by hand.
- If `git worktree remove` raises (`run_process` wraps `BenchError`) inside `finally` while an exception is in flight, the new `MeasureError` replaces the real build failure. The `sys.exc_info()` guard covers only the non-zero exit path.
- The configured `out_dir` records absolute paths into the removed `src_dir`, so a later incremental `cmake --build` of that directory fails.
**Fix:** In the failure path, remove `out_dir` and `src_dir` (after `git worktree prune`). Wrap the cleanup call so it logs and never raises while an error is propagating. State in the docs that the variant directory is one-shot.

### WR-06: CI unit tests depend on exactly one `43-DECISION.md` anywhere under `.planning/` [FIXED]

**File:** `tests/gates/test_phase43_profile.py:2274-2279, 2348-2352`
**Issue:** `TrackedDecisionTests` and `DocsTests` use `rglob("43-DECISION.md")` over all of `.planning` and raise if the count is not 1. A phase archive or milestone copy that duplicates the file (the repo already has archived copies of earlier phases under `.planning/milestones/...`) breaks the hermetic CI gate `gates.phase43.profile.unit`. A planning-state change that is unrelated to code then fails the gate, and `.planning` is not otherwise a code input to CI. The test also hard-codes the "no code change was made" prose in `NOT_TRIGGERED`, which is the opposite of the actual outcome (the record is `promote`).
**Fix:** Pin the single tracked path (or a constant list of allowed paths), or copy the record into `tests/gates/fixtures/`. Drop or conditionally guard `NOT_TRIGGERED` so a future edit cannot contradict the real verdict.

## Info

### IN-01: Redundant `gbl_machine_time_preview_reset(&prepared_time)` in the CPU hot loop

**File:** `src/cpu.c:5134-5136`
**Category:** necessity
**Issue:** The only reads of `prepared_time` happen after `gbl_cpu_build_time_operations` returns true (lines 5174, 5255, 5428). On that path `assign` has already overwritten every byte except the ignored array tail. On failure the loop `break`s and never reads it. The reset therefore guards no reachable state, yet it zeroes the events, input_events, timers and PPU head on every instruction unit. That is work the phase was meant to remove. The comment ("Everything but the ignored row-capture tail is defined before the builder publishes into it") describes a property of `assign`, not of this call.
**Fix:** Delete the call and the comment, and keep `prepared_time` uninitialized with a note that `assign` defines it. If a defined value on the failure path is wanted for sanitizers, use a single `memset` of the head only.

### IN-02: `gbl_machine_time_preview_reset` and `assign` have external linkage

**File:** `src/machine.c:3037, 3763`; `src/audio_internal.h:78-81`
**Issue:** Both are declared in an internal header but defined non-static, so they become exported symbols in a shared build. `assign` also copies with `gbl_machine_copy_bytes` (a forward byte loop), which is undefined for overlapping ranges. A future `assign(p, p)` call with the same pointer would corrupt nothing but does needless work, and an overlapping pair would break.
**Fix:** Mark them `GBL_INTERNAL` (or the project's visibility macro), and early-return when `destination == source`.

### IN-03: Hygiene email allowlist is suffix-matched

**File:** `tests/gates/phase43_profile.py:921-925, 982-984`
**Issue:** `EMAIL_ALLOWED.search` is applied to the matched address. Alternatives such as `git@github\.com$` and `noreply@github\.com$` are not anchored at the start, so `alicegit@github.com` or `x.noreply@github.com` pass. The check is meant to keep real addresses out of tracked records.
**Fix:** Use `fullmatch` with explicit local parts, for example `(git|noreply)@github\.com|[^@]+@users\.noreply\.github\.com`.

### IN-04: `decide` mislabels all create failures and can leave a partial file

**File:** `tests/gates/phase43_profile.py:1349-1356`
**Issue:** Every `OSError` from `os.open` is reported as `decision-already-exists`, including a permission error or a missing directory race. If the write fails after the file is created, the partial record stays and blocks the retry with the same misleading code.
**Fix:** Catch `FileExistsError` for that code and report others as `decision-path-unsafe`. Write to a temporary sibling and `os.link` or `os.rename` it into place.

### IN-05: Capture driver pipes are not drained while the sampler runs, and non-`MeasureError` exceptions leak the child

**File:** `tests/gates/phase43_profile.py:347-360`
**Issue:** The driver's stdout and stderr are `PIPE` but are read only after the sampler returns. A driver that writes more than the pipe buffer to stderr would block until the timeout. `kill_group` runs only for `MeasureError`, so a `KeyboardInterrupt` or `OSError` from `process_identity` or `run_sampler` leaves the process group running.
**Fix:** Catch `BaseException` around the sampler section and call `kill_group`. Redirect stderr to a bounded temporary file.

### IN-06: Compare classification ignores sign agreement and candidate spread

**File:** `tests/gates/phase43_profile.py:1451-1467`
**Issue:** `improvement-verified` requires only that the median paired gain exceeds the baseline spread. It does not require a majority (or all) of the pair gains to be positive, and it ignores candidate spread, so a bimodal series can qualify. This is a conservative-enough design for a characterization, but the receipt labels it "verified".
**Fix:** Also require that all or most `gain_signs` are `+`, and consider `median_gain > max(base_spread, cand_spread)`.

---

_Reviewed: 2026-12-06_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
