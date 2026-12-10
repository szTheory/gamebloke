---
phase: 49-evidence-ci-and-close-out
reviewed: 2026-12-10T01:51:20Z
depth: standard
files_reviewed: 6
files_reviewed_list:
  - docs/v14.0-evidence-ceiling.md
  - tests/gates/phase49_evidence.py
  - tests/gates/test_phase49_evidence.py
  - tests/ci_gates.cmake
  - .planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-CLOSE-OUT.md
  - .planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-TIMEOUT-PR.md
findings:
  critical: 0
  warning: 3
  info: 5
  total: 8
  necessity: 0
status: issues_found
---

# Phase 49: Code Review Report

**Reviewed:** 2026-12-10T01:51:20Z
**Depth:** standard
**Files Reviewed:** 6
**Status:** issues_found

## Summary

Reviewed the evidence-ceiling record, its hermetic gate and unit tests, the ci/hygiene registration, and the close-out and timeout-PR records. The ceiling record is factually sound: `hle:cpuset` is SWI 11 (`0x0B`) in `contracts/hle-services.json`, and the replay stop (`no-bios-irq`, PC `0x08006866`, `198573` cycles) matches `48-REPLAY.md`; the pinned `agb` v16 SHA-256 and version match `profiles/agb.json` exactly. All 25 gate unit tests pass.

The close-out is largely honest. Its ci/hygiene/diagnostics counts match the recorded junit artifacts and inventories: `build/ci/junit.xml` has 1323 cases (0 failures, 726 skipped), `build/hygiene/junit.xml` has 82 cases (1 skipped), and `build/diagnostics/junit.xml` has 796 cases (0 skipped). No `v14*` tag exists locally or on origin and no v14.0 release exists. The timeout PR record is accurate: commit `b753ee87` is a single-file 60→45 change on `ci/phase44-trace-timeout`, whose merge-base equals `origin/main`; PR #26 is open with one changed file and `autoMergeRequest: null`.

The main defects are in the gate's overclaim detection, which has both false negatives (an assertive noun-form or stacked-modifier overclaim passes) and a false positive (a negated "not a Nintendo BIOS equivalent" is flagged), and in the close-out's single `commit` field, which cannot cover the diagnostics run it records because the diagnostics inventory fix is a later commit. No necessity findings.

## Warnings

### WR-01: Overclaim detection has false negatives — noun-form and stacked-modifier claims pass

**File:** `tests/gates/phase49_evidence.py:40-58,63-76,86-98`
**Issue:** The required non-claim phrases are bare nouns (`compatibility`, `accuracy`, `playability`, `real-time behavior`, `presentation`), and each forbidden regex requires `is`/`are` plus at most one optional modifier. Assertive overclaims in noun form or with two modifiers therefore pass. Reproduced against the real record:

```
"This milestone claims full compatibility with commercial games." -> []
"The game is now fully playable."                               -> []
"The core is now fully compatible with commercial games."        -> []
"The emulator is hardware-accurate."                             -> []
"The core runs at real-time speed."                              -> []
```

The 49-01 summary documents that bare nouns pass, but the plan's stated guarantee ("every assertive overclaim is a gate failure") is not met: a record could replace its non-claim prose with "This milestone claims full compatibility, accuracy, playability, real-time behavior, and presentation." and still pass, because the required nouns remain. The `REQUIRED_PHRASES` check only proves the words appear somewhere, not that they appear in a negated context.
**Fix:** Pin the exact non-claim sentence (or a set of negated forms) instead of bare nouns, and extend the regexes to noun-form and stacked-modifier assertions, e.g.:

```python
(re.compile(r"\bclaims? (?:full |broad |hardware |interactive )?"
            r"(?:compatibility|accuracy|playability|real-time behavior|presentation)\b",
            re.IGNORECASE), "assertive claim"),
(re.compile(r"\b(?:is|are) (?:(?:fully|broadly|now|highly|hardware|interactive|bit|cycle|pixel)\s+)+"
            r"(?:compatible|playable|accurate)\b", re.IGNORECASE), "overclaim"),
```

Add negative controls for a noun-form claim and a two-modifier claim.

### WR-02: Negated "not a Nintendo BIOS equivalent" is flagged as an overclaim

**File:** `tests/gates/phase49_evidence.py:72-75`
**Issue:** `\b(?:a |the )?(?:Nintendo )?BIOS equivalent\b` matches regardless of a preceding negation. Reproduced:

```
check_record(real + "This is not a Nintendo BIOS equivalent.") -> ['... assertive overclaim: BIOS equivalence']
check_docs("This is not a Nintendo BIOS equivalent.")          -> ['assertive overclaim: BIOS equivalence']
```

The 49-01 decision says "negated non-claims ... pass", but only the `no ... claim` form is handled; the `not a ... equivalent` form is not. A future legitimate correction such as "the HLE is not a Nintendo BIOS equivalent" would fail CI, and the docs audit would reject valid prose.
**Fix:** Require assertive context or skip matches preceded by `not`, `no`, `never`, or `without` in the same clause, or replace this pattern with the explicit forbidden assertive forms. Add a negative control for the negated `equivalent` phrasing.

### WR-03: Close-out `commit` field cannot cover the diagnostics run it records

**File:** `.planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-CLOSE-OUT.md:6,47-58`
**Issue:** The frontmatter records a single `commit: 26820c03`, but the diagnostics section says the first diagnostics configure failed and the missing `diagnostics.native.hle` row was then added to the three inventories. That fix is commit `a4395eb7`, a child of `26820c03` (`git diff --stat 26820c03 80b5e0b8` shows `tests/inventory/diagnostics*.txt`). The diagnostics junit is timestamped `20:34:44`; `26820c03` is `20:27:51` and `a4395eb7` is `20:35:30`, so the passing diagnostics run was obtained on a tree that includes the uncommitted inventory fix, not at `26820c03`. A reader will assume all three workflow results belong to the single recorded commit.
**Fix:** Record the commit per workflow (e.g., `ci_commit`, `hygiene_commit`, `diagnostics_commit`) or state explicitly that diagnostics ran at `a4395eb7` (or later) while ci/hygiene ran at `26820c03`.

## Info

### IN-01: ci close-out line omits the 726 skipped tests

**File:** `.planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-CLOSE-OUT.md:27-29`
**Issue:** `build/ci/junit.xml` has 1323 cases with 726 `<skipped>`, and `tests/inventory/ci.txt` has 726 non-post `skip-ok` rows. "ran 1323/1323 tests" mirrors CTest's headline but overstates execution; the hygiene and diagnostics lines state their skip counts (1 and 0).
**Fix:** Record the result as "1323 tests, 0 failed, 726 skipped (all allowed by `skip-ok`)".

### IN-02: No routing control for the phase49 hygiene selection

**File:** `tests/ci_gates.cmake:62-72,97-104`
**Issue:** `gates.phase45.records.routing` proves the phase45 record gate is listed in `tests/inventory/hygiene.txt` and selected by the hygiene preset's label filter. Phase48 and phase49 have no equivalent control, so a future inventory or filter edit could silently drop `gates.phase49.evidence.unit` from the hygiene lane — the lane the close-out relies on to run it on docs/planning-only PRs.
**Fix:** Generalize the routing control to take the test name as a parameter, or add a `gates.phase49.evidence.routing` control mirroring `phase45_routing.cmake`.

### IN-03: `--docs` replaces the default docs audit instead of adding to it

**File:** `tests/gates/phase49_evidence.py:197-200`
**Issue:** When `--docs` is supplied, `docs = [Path(item) ...]` discards `DEFAULT_DOCS_PATHS`, so `python phase49_evidence.py --docs somefile.md` silently stops auditing `docs/evidence-contract.md` and `docs/profile-agb-hle.md`. CI uses the defaults through unittest, so impact is low, but the CLI is easy to misuse.
**Fix:** Append explicit paths to the defaults, or document that `--docs` replaces the default set.

### IN-04: Missing negative controls for the profile `schema` and top-level-not-object branches

**File:** `tests/gates/test_phase49_evidence.py:96-121`
**Issue:** `check_profile` has distinct branches for a wrong `schema` and a non-object top level (`phase49_evidence.py:125-142`), but no test exercises them. A regression in either branch would go undetected.
**Fix:** Add `test_profile_schema_change_is_reported` and `test_profile_top_level_not_object_is_reported`.

### IN-05: Profile-unchanged evidence cites a working-tree-only diff

**File:** `.planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-CLOSE-OUT.md:73-74`
**Issue:** `git diff --exit-code -- profiles/` compares the working tree to the index, so it proves no uncommitted change, not that the milestone's commits left `profiles/` untouched. The claim is true (verified `git diff --stat 6c6a3b47..HEAD -- profiles/` is empty), but the cited command does not establish it, and `profiles/agb-hle.json` has no hash pin.
**Fix:** Cite a milestone-range diff (e.g., `git diff <milestone-base>..HEAD -- profiles/`) or `git log --oneline -- profiles/`, in addition to the `agb.json` SHA-256 pin.

---

_Reviewed: 2026-12-10T01:51:20Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
