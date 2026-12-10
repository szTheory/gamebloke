---
phase: 45-authority-service-identity-and-profile-contract
reviewed: 2026-12-09T06:54:55Z
depth: standard
files_reviewed: 24
files_reviewed_list:
  - tests/gates/phase45_records.py
  - tests/gates/test_phase45_records.py
  - tests/gates/phase45_routing.cmake
  - tests/ci_gates.cmake
  - tests/gates.cmake
  - tests/core.cmake
  - tests/inventory/ci.txt
  - tests/inventory/hygiene.txt
  - tests/inventory/asan.txt
  - contracts/hle-services.json
  - profiles/agb-hle.json
  - docs/profile-agb-hle.md
  - cmake/CheckProfile.cmake
  - cmake/CheckHleServices.cmake
  - cmake/CheckContract.cmake
  - tests/gates/hle_case.cmake
  - tests/gates/profile_case.cmake
  - runner/run.h
  - runner/main.c
  - runner/run.c
  - runner/result.c
  - tests/gates/runner_case.cmake
  - tests/runner_test.c
  - CMakePresets.json
findings:
  critical: 0
  warning: 1
  info: 4
  total: 5
  necessity: 0
status: issues_found
---

# Phase 45: Code Review Report (final re-review)

**Reviewed:** 2026-12-09T06:54:55Z
**Depth:** standard
**Files Reviewed:** 24
**Status:** issues_found

## Summary

This is the final standard-depth re-review after the iteration-2 fixes for the
three residual warnings (WR-01 coordinated equivalence clauses, WR-02
escaped/nested provider parity, WR-03 bounded `hle.services` sentence). I
re-ran the affected gates and controls directly rather than trusting the fix
commits:

- `cmake -P cmake/CheckHleServices.cmake` on the real registry: `hle: ok (1
  entries)`; `hle` controls (`copy`, `bad_evidence_ceiling`,
  `bad_identity_sources`, `bad_swi`) pass.
- `cmake -P cmake/CheckProfile.cmake` on both `profiles/agb.json` and
  `profiles/agb-hle.json`: both `profile: ok`; the `agb_hle` and
  `bad_hle_service` controls pass.
- `ctest --test-dir build/ci -R "^(hle\.|profile\.|runner\.profile)"`:
  58/58 pass, including `profile.pos.agb_hle`, `runner.profile`, and
  `runner.profile.refusal`.
- `python3 -B -m unittest -v test_phase45_records`: 19/19 pass.
- `cmake --preset hygiene` configures cleanly (inventory parity holds), and
  `ctest --preset hygiene -R phase45` selects and passes both
  `gates.phase45.records.unit` and `gates.phase45.records.routing` — CR-01
  remains fixed.
- No-flag runner output still emits `"bios_provider": "none"`; `agb-hle` escaped,
  nested, and escaped-key profiles round-trip through `gamebloke-run --profile`.

Verdict on the three residuals:

- **WR-02 (runner/provider parity): resolved.** The reader now decodes JSON
  string escapes in the top-level key and provider value, and ignores a nested
  `bios_provider`; I confirmed `hle:cpuset` → `hle:cpuset`, an escaped key,
  and a nested provider all behave as the CMake loader does, while an invalid
  escape still refuses as `bad-bios-provider`. No regression found.
- **WR-03 (bounded `hle.services` sentence): resolved for the reported case.**
  The extra-name repro is now `doc-hle-mismatch`. Two narrower scope issues
  remain below (Info).
- **WR-01 (coordinated equivalence clauses): NOT fully resolved.** The two
  iteration-2 repros are now rejected, but the same class is still reachable
  through other coordinators (`or`, `but`, em dash, parentheses, newlines,
  `and/or`). Reported as the one Warning below.

No Critical issues remain and no regression was found in the changed surface.

## Narrative Findings (AI reviewer)

### Warnings

#### WR-01: Evidence-ceiling equivalence rule still laundered by non-`and` coordination (residual of WR-01)

**File:** `cmake/CheckHleServices.cmake:108-127`
**Issue:** The iteration-2 fix splits the `evidence_ceiling` on `;`, `.`, `,`
and the literal coordinating `" and "`, then requires each clause containing
both `Nintendo` and `equivalen` to carry its own negation. The two reported
repros are now rejected, but any other coordinator keeps two claims in one
clause, so a negation before the first occurrence launders the second. I ran
`cmake -DSERVICES=<mutated copy> -P cmake/CheckHleServices.cmake` on a copy of
the real registry and each of these printed `hle: ok (1 entries)`:

- `not Nintendo BIOS equivalence or Nintendo BIOS equivalence`
- `not Nintendo BIOS equivalence but Nintendo BIOS equivalence`
- `not Nintendo BIOS equivalence yet Nintendo BIOS equivalence`
- `not Nintendo BIOS equivalence — Nintendo BIOS equivalence`
- `not Nintendo BIOS equivalence (Nintendo BIOS equivalence)`
- `not Nintendo BIOS equivalence and/or Nintendo BIOS equivalence`
- `not Nintendo BIOS equivalence\nNintendo BIOS equivalence` (newline, not a
  split delimiter)

The primary-source rule is sound because it counts every occurrence against the
negated ones; the equivalence rule still uses the weaker per-clause test. This
is the same gate-effectiveness class the previous review raised, so it stays a
Warning (not a new regression): the fix narrowed the hole but did not close it.
**Fix:** Mirror the primary-source counting discipline: `MATCHALL` every
`Nintendo … equivalen` occurrence and every occurrence with an attached
negation, and fail when the total exceeds the negated count. Alternatively split
on all coordinators and clause punctuation (`,` `;` `.` `!` `?`, `and`, `or`,
`but`, `yet`, `/`, em dash, parentheses, newlines) and require every
`Nintendo … equivalen` clause to carry its own negation. Add controls for the
`or` and em-dash strings above to `tests/gates/hle_case.cmake` (the
`bad_evidence_ceiling` case already has the comma/`and` controls).

### Info

#### IN-01: `doc-hle-mismatch` bounds only the pinned sentence (residual scope of WR-03)

**File:** `cmake/CheckProfile.cmake:3242-3259`
**Issue:** The new boundary logic examines the text between the end of the
pinned phrase and the next `.`/`!`/`?`. That fixes the reported same-sentence
append, but an extra backticked service in a *later* sentence is not seen. With
`docs/profile-agb-hle.md` mutated to append ` It also names \`other\`.` after
`registry.`, `profile.lint.agb-hle` still prints `profile: ok (agb v1, …)`.
Conversely, the check is over-broad within the sentence: any legitimate inline
code span after the pinned phrase (for example `… lives in
\`contracts/hle-services.json\`.`) produces `doc-hle-mismatch`, because every
backtick is treated as another service name. Neither shape is present in the
current document, so the committed gate passes; this is a robustness note, not
a current failure.
**Fix:** If the invariant is "the narrative names exactly the set", reject any
backticked `[A-Za-z0-9_]+` token elsewhere in the document that is not in the
set, or restrict the same-sentence scan to backticked tokens that look like
service names and exclude known paths/keys. Add one control for the
later-sentence extra name and one positive for a legitimate trailing code span.

#### IN-02: Runner structural skip accepts invalid escapes the strict loader rejects

**File:** `runner/run.c:557-560`, `runner/run.c:972`
**Issue:** When a string value is skipped structurally (`output == NULL`, used by
`gbl_runner_profile_parse_value` for every non-provider string), the reader
advances two bytes for any `\X` without validating the escape. The CMake strict
loader rejects an invalid escape anywhere in the document, so a profile such as
`{"bios_provider":"none","junk":"\q"}` is refused by `profile.lint` but accepted
by `gamebloke-run --profile`. This is the benign direction of the WR-02 parity
gap (the runner accepts a superset in fields it ignores) and predates the fix,
so it is not a regression, but `docs/evidence-contract.md` now states the two
boundaries "accept the same language" without that qualifier.
**Fix:** Either validate the escape's second byte in the structural-skip branch
(return false for anything outside `"\/bfnrtu`), or narrow the documentation
claim to the provider value and its 255-byte bound.

#### IN-03: No runner-side negative control for the 256-byte provider bound (carry-over of prior IN-01)

**File:** `tests/gates/runner_case.cmake:575-599`, `tests/runner_test.c`
**Issue:** The controls prove the CMake grammar refuses a 256-byte provider and
accepts 255, and the runner round-trips a 255-byte `hle:` provider
(`valid-hle-boundary.json`). There is still no runner refusal fixture for a
256-byte provider, so the mirrored bound is only proven on the CMake side.
Unchanged by this iteration.
**Fix:** Add a `profile-inputs` fixture (`"hle:" + 252 name bytes`) and a
`profile_refusal` expectation of `bad-bios-provider`.

#### IN-04: Non-string `hle.services` entry reports the wrong defect (carry-over of prior IN-02)

**File:** `cmake/CheckProfile.cmake:3489-3491`
**Issue:** A non-string element in `hle.services` produces
`hle.services[i]: empty`, which describes an empty value rather than a type
error. The finding is correct; only the diagnostic is misleading for a future
profile author. Unchanged by this iteration.
**Fix:** Emit a distinct message such as `hle.services[i]: not a non-empty
string`.

---

_Reviewed: 2026-12-09T06:54:55Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
