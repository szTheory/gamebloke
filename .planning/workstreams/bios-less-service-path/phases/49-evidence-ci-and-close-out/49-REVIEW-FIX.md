---
phase: 49
fixed_at: 2026-12-10T01:58:05Z
review_path: .planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-REVIEW.md
iteration: 1
findings_in_scope: 8
fixed: 7
skipped: 1
status: partial
---

# Phase 49: Code Review Fix Report

**Fixed at:** 2026-12-10T01:58:05Z
**Source review:** `.planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-REVIEW.md`
**Iteration:** 1

**Summary:**
- Findings in scope: 8 (WR-01..03 required; IN-01..05 requested "if cheap")
- Fixed: 7
- Skipped: 1 (IN-02)

**Verification note:** `workflow.use_worktrees` is `false`, so all edits, tests
and commits ran in the main checkout at
`/Users/jon/projects/gamebloke` on branch
`gsd/phase-46-hle-dispatch-and-cpuset`. `python3 -B -m unittest -v
test_phase49_evidence` runs 38 tests (all pass) and `python3 -B
phase49_evidence.py` exits 0 on the real record, profile and docs.

## Fixed Issues

### WR-01: Overclaim detection has false negatives — noun-form and stacked-modifier claims pass

**Files modified:** `tests/gates/phase49_evidence.py`, `tests/gates/test_phase49_evidence.py`
**Commit:** 255eaea0
**Applied fix:** Added noun-form patterns anchored on the claim verb (`claims
[full|broad|hardware|interactive|complete|exact] compatibility|accuracy|
playability|real-time behavior|presentation`), allowed stacked modifiers in the
adjective patterns (`is now fully compatible`), added the hyphenated
`hardware-` accuracy form, and accepted `runs/executes/operates/plays at
real-time` in addition to `in real-time`. Added controls for each reproduced
form.
**Status:** fixed: requires human verification (detection-logic change; covered
by new tests, including all five reproduced strings).

### WR-02: Negated "not a Nintendo BIOS equivalent" is flagged as an overclaim

**Files modified:** `tests/gates/phase49_evidence.py`, `tests/gates/test_phase49_evidence.py`
**Commit:** 255eaea0
**Applied fix:** Replaced the bare `BIOS equivalent` match with assertive forms
(`is/are/becomes/serves as [a|the] [Nintendo] BIOS equivalent` and
`is/are/becomes equivalent to [the] Nintendo BIOS`), and added a clause-scoped
negation guard (`not|no|never|without|cannot|neither|nor|n't`) so a match
preceded by a negation is skipped. Added negated-equivalence controls for both
the record and docs paths.
**Status:** fixed: requires human verification (detection-logic change; covered
by new tests, including `This is not a Nintendo BIOS equivalent.`).

### WR-03: Close-out `commit` field cannot cover the diagnostics run it records

**Files modified:** `.planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-CLOSE-OUT.md`
**Commit:** 69f972d5
**Applied fix:** Added `ci_commit`, `hygiene_commit` and `diagnostics_commit`
to the frontmatter (`26820c03`, `26820c03`, `a4395eb7`) and a Diagnostics note
stating the passing run used a tree including `a4395eb7`, a child of
`26820c03`, while ci and hygiene ran at `26820c03`.

### IN-01: ci close-out line omits the 726 skipped tests

**Files modified:** `.planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-CLOSE-OUT.md`
**Commit:** 2d15dcf0
**Applied fix:** Recorded the result as "1323 tests (0 failed, 726 skipped, all
allowed by `skip-ok`)" instead of "1323/1323 tests". Verified against
`build/ci/junit.xml` (1323 cases, 0 failures, 726 skipped).

### IN-03: `--docs` replaces the default docs audit instead of adding to it

**Files modified:** `tests/gates/phase49_evidence.py`, `tests/gates/test_phase49_evidence.py`
**Commit:** bfa21ae8
**Applied fix:** `--docs` now appends to `DEFAULT_DOCS_PATHS` instead of
replacing it, the help text says so, and
`test_docs_flag_adds_to_the_default_docs_set` proves an overclaim in a default
doc still fails when an explicit `--docs` path is supplied.

### IN-04: Missing negative controls for the profile `schema` and top-level-not-object branches

**Files modified:** `tests/gates/test_phase49_evidence.py`
**Commit:** 8ff605a4
**Applied fix:** Added `test_profile_schema_change_is_reported` and
`test_profile_top_level_not_object_is_reported`.

### IN-05: Profile-unchanged evidence cites a working-tree-only diff

**Files modified:** `.planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-CLOSE-OUT.md`
**Commit:** 2df89047
**Applied fix:** Replaced `git diff --exit-code -- profiles/` with
`git diff --stat 6c6a3b47..HEAD -- profiles/` (empty), plus the per-file commit
history (`agb.json` last at `fb017b0d`, `agb-hle.json` only at `32f9ef03`) and
the existing `agb.json` SHA-256 pin.

## Skipped Issues

### IN-02: No routing control for the phase49 hygiene selection

**File:** `tests/ci_gates.cmake:62-72,97-104`
**Reason:** Not cheap in this pass. Adding a `gates.phase49.evidence.routing`
control registers a new test in both the `ci` and `hygiene` lanes, which
requires matching rows in `tests/inventory/ci.txt` and
`tests/inventory/hygiene.txt` and changes the lane counts recorded in the
Phase 49 close-out (`1323` ci / `82` hygiene). That is an inventory + record
change beyond a review fix; it should be a follow-up with a fresh lane run.
**Original issue:** `gates.phase45.records.routing` proves the phase45 record
gate is listed in `tests/inventory/hygiene.txt` and selected by the hygiene
preset's label filter; phase48 and phase49 have no equivalent control, so a
future inventory or filter edit could silently drop `gates.phase49.evidence.unit`
from the hygiene lane.

---

_Fixed: 2026-12-10T01:58:05Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
