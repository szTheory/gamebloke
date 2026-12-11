---
phase: 54-visible-retroarch-session-and-golden-sun-replay
reviewed: 2026-12-10T19:13:21Z
depth: standard
iteration: 2
files_reviewed: 26
files_reviewed_list:
  - include/gamebloke/gamebloke.h
  - src/machine.c
  - src/cpu.c
  - tests/state_check.h
  - tests/determinism_test.c
  - adapters/libretro/gamebloke_libretro.c
  - adapters/libretro/gamebloke_libretro.info
  - tests/libretro_hle_session.c
  - tests/gates/libretro_hle_session.cmake
  - tests/gates/libretro_hle_session_oracle.cmake
  - tests/gates/libretro_hle_session_controls.cmake
  - tests/fixtures/instruction_image.c
  - CMakeLists.txt
  - tests/core.cmake
  - tests/inventory/ci.txt
  - tests/gates/phase54_owner_session.py
  - tests/gates/test_phase54_owner_session.py
  - scripts/play-hle-session-local.sh
  - docs/phase54-owner-session-runbook.md
  - tests/ci_gates.cmake
  - tests/inventory/hygiene.txt
  - tests/gates/phase54_replay.py
  - tests/gates/test_phase54_replay.py
  - docs/verification.md
  - docs/verify.md
  - contracts/hle-evidence.json
findings:
  critical: 0
  warning: 1
  info: 6
  total: 7
  necessity: 0
status: issues_found
---

# Phase 54: Code Review Report (iteration 2)

**Reviewed:** 2026-12-10T19:13:21Z
**Depth:** standard
**Files Reviewed:** 26
**Status:** issues_found

## Summary

This iteration re-read the current state of all 26 Phase 54 files after the five
fix commits (`8d037b64`, `3da4126d`, `4bf5af4b`, `13eb71eb`, `56f5ec71`). The
four prior CR/WR findings are genuinely fixed and I verified each against the
source and the running gates:

- **CR-01** — `scripts/play-hle-session-local.sh:202` and the runbook now match
  the adapter's emitted order `capture_state=... captured_rows=... fresh=...`
  (`adapters/libretro/gamebloke_libretro.c:636-642`). The literal substring the
  `--smoke` grep needs is now produced.
- **WR-01** — `owned-hle-frame-stop.gba` is generated, registered in
  `GBL_OWNED_FIXTURE_NAMES`, and the new `epoch` scenario asserts a fresh/stale
  boundary with `capture_state=2`, `captured_rows=160`, and a fixed `epoch_end`.
  I ran the consumer directly (12 runs): runs 1-5 are `fresh=true` with
  `epoch_end > epoch_start`, runs 6-12 are `fresh=false` with an unchanged
  `epoch_end=5`, deterministically across two runs. Dropping the epoch clause
  would mark runs 6-12 fresh, so the assertion is load-bearing.
- **WR-02** — `src/cpu.c:5225` now compares `capture_epoch` in
  `gbl_cpu_time_preview_matches_machine`, and `determinism.phase10` (which mutates
  `capture_epoch` at `tests/determinism_test.c:4894`) passes.
- **WR-03** — both `open -a` calls now pass `$app_bundle`
  (`scripts/play-hle-session-local.sh:185,227`).

The two CI gaps the fixer closed are also real: `contracts/hle-evidence.json`
registers `hle.libretro-session`, and `tests/gates/test_phase54_replay.py:209`
splits the Windows home-path literal so `hygiene.tree` passes.

Verification run locally in `build/ci`: `hle.libretro-session` (3.04 s) and
`hle.libretro-session-controls` pass; `gates.hle.evidence.unit`,
`gates.phase54.owner-session.unit`, `gates.phase54.replay.unit`, and
`hygiene.tree` pass; 41/41 `hle|libretro|phase54` tests and 24/24
`determinism.phase10`-selected tests pass. `sh -n` on the launcher passes.

No Critical findings remain. One Warning (test adequacy of the new epoch
assertions) and six Info items (four carried over from iteration 1, two new doc
inconsistencies) remain. No necessity findings: the IWRAM policy clears and the
`capture_epoch` publish guard are documented contracts/defense-in-depth, not
guards against impossible states.

## Warnings

### WR-01: New `epoch` assertions have no committed negative control

**File:** `tests/gates/libretro_hle_session.cmake:211-270`
**Issue:** The `epoch` scenario's inline checks are the only place that proves
the adapter's `capture_epoch > run_start_epoch` clause is load-bearing. The fix
report records a one-off manual negative control (temporarily dropping the clause
from the adapter, observing `epoch-fresh-without-publish`, then restoring it),
but nothing in the tree reproduces that control. The gate's own `controls` stage
only mutates `pass_report`/`mask0_report`/`reset_report` against the oracle's
judge rules; it does not cover the inline epoch loop. A later refactor that
skipped the stale-run loop (for example, changing the `RANGE` bounds) would pass
every committed test while silently dropping the proof, and the project's
standard is that important gates carry a meaningful, repeatable negative control.
**Fix:** Factor the epoch assertions into a function (e.g. in
`libretro_hle_session_oracle.cmake`) that takes a report, then add a controls case
that mutates a retained run's `fresh` to `true` (or zeroes `epoch_end`) and
requires the epoch verdict to fail with its stable reason. Alternatively add an
explicit negative-control stage that runs the same function over a mutated copy
of `epoch_report` and asserts `FAIL epoch-fresh-without-publish`.

## Info

### IN-01: Owner record template still documents the reversed marker order

**File:** `.planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-OWNER-SESSION.md:12,36`
**Issue:** The runbook was corrected by CR-01, but the owner-facing record
template still shows `fresh=1 capture_state=2 captured_rows=160` in both the
frontmatter hint and the "What to record" section. The adapter emits
`capture_state=... captured_rows=... fresh=...`, and the owner-session gate does
not validate `frame_observation`, so an owner who copies the template will record
a marker shape that never appears in the log and the gate will still pass. This
is the remaining half of prior IN-01 (the record file is outside the 26-file
list but is the artifact the runbook fills).
**Fix:** Reorder both occurrences to `capture_state=2 captured_rows=160 fresh=1`.

### IN-02: `docs/verification.md` still mischaracterizes `frame_epoch`

**File:** `docs/verification.md:946-947`
**Issue:** The text says `frame_epoch` "tracks publish activity rather than the
per-run capture epoch". The header comment defines `frame_epoch` as the frame
index and `capture_epoch` as the publish count
(`include/gamebloke/gamebloke.h:183-187`); a frame advances without a publish.
This is prior IN-02, unchanged.
**Fix:** Reword to "`frame_epoch` is the frame index and advances even when no
complete capture publishes; it cannot tell a fresh publish from retained pixels."

### IN-03: Consumer `frames_delivered` counter is still written but never read

**File:** `tests/libretro_hle_session.c:161,428`
**Issue:** `hle_state.frames_delivered` is incremented in `hle_video` and never
read or reported, so it is dead state that can drift from the reported runs.
This is prior IN-03, unchanged.
**Fix:** Remove the field and its increment, or surface it in the report and
assert on it.

### IN-04: `docs/verify.md` omits the new `epoch` scenario

**File:** `docs/verify.md:674-680`
**Issue:** The gate-wiring section lists the scenarios the gate runs as
`hle-pass`, `hle-reset`, `mask0`, `invalid-option`, `fallback-v0`, `input-none`,
`input-held`, `input-disabled-none`, `input-disabled-held`, `boot-sp`, and
`stale`. The gate now also runs `epoch`
(`tests/gates/libretro_hle_session.cmake:218-270`), and
`docs/verification.md:985-987` lists it, so the two docs disagree. The
`hle.libretro-session-controls` doc check does not assert the scenario list, so
nothing catches the drift.
**Fix:** Add `epoch` to the `docs/verify.md` scenario list (and optionally name
`owned-hle-frame-stop.gba`).

### IN-05: Replay record still pins the commercial ROM filename

**File:** `.planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-REPLAY.md:4`
**Issue:** The tracked record pins `rom_file: Golden Sun (USA, Europe).gba`
(required by `tests/gates/phase54_replay.py:58`). It contains no ROM bytes,
digest, or private path, but the project constraint forbids commercial artifacts
in tracked files and the prior review asked for an owner policy confirmation.
No such decision is recorded, so this remains open (prior IN-04, unchanged).
**Fix:** Keep if the owner accepts a title-name reference in this local/private
record; otherwise replace with a neutral label and update the gate's pinned
value.

### IN-06: Dead `repo` variable in the session gate

**File:** `tests/gates/libretro_hle_session.cmake:9`
**Issue:** `get_filename_component(repo "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)`
computes `repo`, but the variable is never used in the file. It is harmless but
misleading dead code in a gate whose other inputs are explicit.
**Fix:** Delete the line (the gate already receives `SRC`, `BIN`, `MODULE`,
`CONSUMER`, and `FIXTURES`).

---

_Reviewed: 2026-12-10T19:13:21Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
