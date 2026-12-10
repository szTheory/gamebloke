---
phase: 54
fixed_at: 2026-12-10T19:18:22Z
review_path: .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-REVIEW.md
iteration: 3
findings_in_scope: 4
fixed: 4
skipped: 0
status: all_fixed
---

# Phase 54: Code Review Fix Report

**Fixed at:** 2026-12-10T19:18:22Z
**Source review:** `.planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-REVIEW.md`
**Iteration:** 3

**Summary:**
- Findings in scope: 4
- Fixed: 4
- Skipped: 0

Scope note: `fix_scope` is `critical_warning`, so the one Warning was the
default target. IN-01, IN-04, and IN-06 were additionally fixed at the caller's
explicit direction as low-risk owner-facing consistency issues. IN-02, IN-03,
and IN-05 were left as recorded Info items (IN-05 is an owner policy question).

## Fixed Issues

### WR-01: New `epoch` assertions have no committed negative control

**Files modified:** `tests/gates/libretro_hle_session_oracle.cmake`,
`tests/gates/libretro_hle_session.cmake`,
`tests/gates/libretro_hle_session_controls.cmake`
**Commit:** `93a8f4cf`
**Applied fix:** Moved the inline epoch loop into a reusable
`session_epoch_verdict(out report)` judge in the oracle. It returns `PASS` or
`FAIL <reason>` with one of the stable reasons `epoch-fresh-without-publish`,
`epoch-publish-missing`, `epoch-stop-missing`, `epoch-publish-incomplete`, or
`epoch-retained-stale-wrong`. The gate now runs the real 12-run `epoch`
scenario unchanged in substance and fails with that reason. The offline controls
twin gained a synthetic epoch-advance report and seven permanent cases: the
positive report must pass, and each mutation must produce its exact reason —
retained run left `fresh` (the load-bearing clause), a fresh run whose
`epoch_end` does not advance, no fresh publish, an incomplete publish capture,
a retained epoch that moved, and no stale tail. The controls run now reports
`cases=58 all-ok`. The real scenario's positive assertions are unchanged.

### IN-01: Owner record template still documents the reversed marker order

**Files modified:** `.planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-OWNER-SESSION.md`
**Commit:** `f4c8ac12`
**Applied fix:** Reordered both occurrences (frontmatter `frame_observation` hint
and the "What to record" section) to the adapter's emitted order
`capture_state=2 captured_rows=160 fresh=1`. `status: blocking-human` and every
`<owner fills>` placeholder are unchanged.

### IN-04: `docs/verify.md` omits the new `epoch` scenario

**Files modified:** `docs/verify.md`
**Commit:** `2980667d`
**Applied fix:** Added `epoch` to the `hle.libretro-session` scenario list in the
gate-wiring section, matching `docs/verification.md` and the gate.

### IN-06: Dead `repo` variable in the session gate

**Files modified:** `tests/gates/libretro_hle_session.cmake`
**Commit:** `dfcad10e`
**Applied fix:** Deleted the unused
`get_filename_component(repo ...)` line after confirming `repo` appears nowhere
else in the file. The gate still receives `SRC`, `BIN`, `MODULE`, `CONSUMER`,
and `FIXTURES` explicitly.

## Verification

Verification ran in the **main checkout** (`workflow.use_worktrees` is `false`
for this project), using the canonical `build/ci` lane. No worktree was created.

- `hle.libretro-session`: passed (2.89 s), including the unchanged real `epoch`
  scenario through the factored verdict.
- `hle.libretro-session-controls`: passed; `cases=58 all-ok`, including the
  seven new epoch cases and their exact stable reasons.
- `gates.hle.evidence.unit`: passed.
- `gates.phase54.replay.unit`: passed.
- `gates.phase54.owner-session.unit`: passed (the reordered record still
  satisfies the template gate).
- `hygiene.tree`: passed.
- Combined run: 6/6 tests passed.

All locked Phase 54 decisions and the no-overclaim evidence ceiling are
preserved; no replay record, contract, adapter, or fixture behavior changed.

## Remaining out-of-scope findings

- **IN-02** (`docs/verification.md:946-947`): `frame_epoch` wording is still
  inaccurate. Not changed.
- **IN-03** (`tests/libretro_hle_session.c:161,428`): unused
  `frames_delivered` counter. Not changed.
- **IN-05** (`54-REPLAY.md:4`): commercial ROM filename in the tracked record;
  owner policy question. The replay record was not changed.

---

_Fixed: 2026-12-10T19:18:22Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 3_
