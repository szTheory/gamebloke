---
phase: 42-libretro-session-instrumentation
reviewed: 2026-12-05T00:00:00Z
depth: standard
files_reviewed: 13
files_reviewed_list:
  - adapters/libretro/gamebloke_libretro.c
  - docs/verification.md
  - docs/verify.md
  - tests/diagnostics.cmake
  - tests/gates/libretro_session.cmake
  - tests/gates/libretro_session_controls.cmake
  - tests/gates/libretro_session_oracle.cmake
  - tests/gates/libretro_session_validate.cmake
  - tests/gates/phase37_arm.py
  - tests/gates/python_gate_controls.py
  - tests/gates/test_phase37_arm.py
  - tests/inventory/diagnostics-arm.txt
  - tests/libretro_session.c
findings:
  critical: 0
  warning: 2
  info: 4
  total: 6
status: issues_found
---

# Phase 42: Code Review Report

**Reviewed:** 2026-12-05
**Depth:** standard
**Files Reviewed:** 13
**Status:** issues_found

## Summary

Every focus area held up; no BLOCKER found.

- **Adapter:** `retro_get_memory_data` and `retro_get_memory_size` return IWRAM
  (`GBL_IWRAM_SIZE` = 0x8000) only for `RETRO_MEMORY_SYSTEM_RAM` while
  `gbl_retro_loaded` and the machine pointer are set. Every other id, and every
  unloaded state, returns NULL/0. `gbl_retro_machine_destroy` clears
  `gbl_retro_loaded`, and a failed load destroys the machine. The machine struct
  is calloc'd and stable across `retro_reset`.
- **C consumer:** I traced the facts, ROM admission and sampling paths.
  - Facts are read through a bounded 16 KiB buffer. The buffer, line and value
    charset are validated, duplicate required keys are refused, and every span is
    range-checked against IWRAM (`session_iwram_span`, `session_rom_word`).
  - `blocks_size % block_size == 0` and `block_size - bonusx_offset >= 2` make
    the two-byte sample read in-bounds.
  - ROM admission uses `open(O_NOFOLLOW|O_NONBLOCK)`, `fstat`, and a regular-file,
    even-size, 0xC0 to 32 MiB check. The SHA-256 check happens before `dlopen`,
    so no core sees an unadmitted byte.
  - CLI parsing rejects duplicates and caps numerics; labels are `[a-z0-9-]{1,32}`.
  - The JSON string writer escapes `"`, `\` and control characters. Unsigned
    arithmetic in the audio backlog bookkeeping cannot underflow (checked
    `offered < backlog`).
- **CMake gates:**
  - The report is only ever read through `string(JSON ... ERROR_VARIABLE)`.
  - Every numeric field is regex-checked `^[0-9]+$` before `math()` or `if()`.
  - Strings from the report (label, module, core_version) are never evaluated or
    interpolated into commands. The receipt's `profile` is only written after
    the verdict has pinned it to agb/direct-start/none.
  - I ran the offline twin (61 cases, all ok) and `test_phase37_arm.py` (23 tests,
    OK), and the consumer compiles clean under `-Wall -Wextra -Wpedantic -std=c11`.
- **Host-clock flake:**
  - Only `core_duty_permille` reads the clock, and it is self-relative.
  - The throttle control's duty is bounded at or below 250 by construction
    (the sleep is at least 3x the measured run), so it cannot flake. The
    passing run only needs core time to be at least half of wall time.
  - The replay comparison covers the `deterministic` object only; no timing is
    inside it.
- **`phase37_arm.py` narrowing:** `LIVE_UNCHECKED` gains exactly the adapter.
  `docs/retroarch-first-use.md` and `CMakeLists.txt` still refuse, and tests
  pin both (`test_first_use_doc_drift_still_refuses`,
  `test_combined_adapter_and_cmakelists_drift_names_cmakelists`,
  `test_widening_guard`). The `python_gate_controls.py` mutation anchor was updated
  consistently.

The remaining findings are coverage and robustness gaps, not defects in the shipped behavior.

## Warnings

### WR-01: "Everything else NULL/0" is asserted but not proven (FIXED 307e3c0)

**File:** `tests/libretro_session.c:954-980` (also `tests/libretro_frontend_test.c:1721`)
**Issue:** The adapter comment and `docs/verification.md` claim that only
`RETRO_MEMORY_SYSTEM_RAM` is exported. The consumer checks only:
- SYSTEM_RAM before load (NULL/0);
- SYSTEM_RAM after load (non-NULL, 0x8000 bytes);
- SAVE_RAM after load (NULL/0).

No gate checks the other ids (RTC=1, VIDEO_RAM=3, or an out-of-range id such as
0xFFFF). Nothing checks that SYSTEM_RAM returns NULL/0 after `retro_unload_game`
or after a refused load. A regression that exports EWRAM or VRAM, or leaves a
dangling pointer after unload, would pass both this gate and the existing
frontend test.
**Fix:** In the probe path, loop `id` over `{0,1,3,4,5,6,7,0xFFFFu}` after load
and require NULL/0 for each. After `api.unload_game()`, re-query SYSTEM_RAM and
refuse with `system-ram-unexpected` if it is not NULL/0. Add a matching refusal
phrase to the controls twin if the probe output is parsed.

### WR-02: Doc-claim check is document-wide, so it can pass with the section gutted and can break on unrelated edits (FIXED d235da8)

**File:** `tests/gates/libretro_session_controls.cmake:334-362`
**Issue:** `doc_claim_check` only scopes the heading lookup. The fragment checks,
the ceiling sentence and the forbidden-phrase scan all run over the whole file.
- Fragments such as `derived`, `retro_run` and `consumer-defined` occur many times
  in `docs/verification.md` (15 matches in the file), so deleting the section
  body, leaving only the heading, still passes.
- The ceiling sentence also appears in the second new section and in
  `docs/verify.md`.
- Conversely, any future unrelated paragraph in `docs/verification.md` containing
  a forbidden phrase (for example "runs at full speed") fails this
  Phase 42 control.

Synthetic controls prove the check can fail, but not that it binds to the
documented section.
**Fix:** Extract the section text (from the heading line to the next heading of
equal or higher level) with `string(FIND)` and `string(SUBSTRING)`. Run the fragment, ceiling
and forbidden checks on that substring, and add a synthetic control where the
fragment exists outside the section only.

## Info

### IN-01: Clock failure can silently pass the duty rule

**File:** `tests/libretro_session.c:682-687, 758-762, 841`
**Issue:** `session_now_ns` returns 0 on `clock_gettime` failure. If only the
`after` read fails, `after - before` wraps to a huge `core_run_ns`. The duty is
then clamped to 1000, so the self-relative rule passes. If every read fails,
`wall_ns` is 0, duty is 0 and the gate fails, but with the misleading reason
`core-duty-low`. `CLOCK_MONOTONIC` essentially cannot fail on the supported
hosts, so this is low risk.
**Fix:** Make `session_now_ns` report failure (a bool and out-parameter) and have
`session_run_schedule` return `"clock-failed"`. Drop the clamp, or refuse
`duty > 1000` in the consumer rather than clamping it.

### IN-02: Dead variable `known`

**File:** `tests/libretro_session.c:420, 439, 444`
**Issue:** `known` is assigned and then discarded with `(void)known;`. The
comment about ignored keys is the only meaning.
**Fix:** Remove the variable and the `(void)` line; keep the comment.

### IN-03: Interface-version mismatch reported as `abi-symbol-missing`

**File:** `tests/libretro_session.c:938-942`
**Issue:** `api.api_version() != RETRO_API_VERSION` returns the same refusal
reason as a missing symbol, which blurs two distinct failures in gate output.
**Fix:** Return a separate reason such as `abi-version-mismatch`.

### IN-04: Hard-coded restore of the mutated oracle constant; "read-only" adapter comment is convention only

**File:** `tests/gates/libretro_session_controls.cmake:147-150`; `adapters/libretro/gamebloke_libretro.c:653-663`
**Issue:**
- The controls set `SESSION_BOUND_RUN` to 11 and then restore it with a literal
  `9`. That is correct today (`WITNESS_BOUND_EPOCH` 8 + 1) but breaks every
  later case silently if the oracle constant changes.
- The adapter returns a writable `uint8_t *`, so "read-only" in its comment is a
  documentation promise. A frontend cheat or achievement hook can write to
  guest IWRAM. This is the owner-accepted export; the comment could say so.

**Fix:** Save the value first (`set(saved_bound "${SESSION_BOUND_RUN}")`) and
restore it from the saved variable. In the adapter comment, say "frontends must
not write through this pointer".

---

_Reviewed: 2026-12-05_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
