---
phase: 45-authority-service-identity-and-profile-contract
reviewed: 2026-12-09T06:26:27Z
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
  warning: 3
  info: 2
  total: 5
  necessity: 0
status: issues_found
---

# Phase 45: Code Review Report (iteration 2)

**Reviewed:** 2026-12-09T06:26:27Z
**Depth:** standard
**Files Reviewed:** 24
**Status:** issues_found

## Summary

This re-review verifies the iteration-1 fixes for CR-01 and WR-01..WR-06 and
looks for regressions. I re-ran the production gates and the new controls
directly: `hle.lint`, `hle` controls (`copy`, `bad_evidence_ceiling`,
`bad_identity_sources`, `bad_swi`), `profile.lint` (`agb` and `agb-hle`),
`profile` controls (`agb_hle`, `bad_hle_service`, `bad_bios_provider`,
`doc_version_mismatch`, and the `copy` / `coordinated_change` /
`bus_policy_copy` positives), `result.example`, the Phase 45 record unit suite
(19/19), and the routing control. I also configured both `hygiene` and `ci`
lanes cleanly; `ctest --test-dir build/hygiene -R gates.phase45` runs and passes
both tests, and the hygiene preset filter selects them (78 tests). CR-01 is
genuinely fixed: the record gate now runs on a `.planning/`-only pull request.

Prior findings confirmed resolved: CR-01 (record gate runs in hygiene),
WR-03 (HLE shape validated for every provider form), WR-04 (narrative no longer
claims current HLE execution), WR-06 (identity frontmatter pins `swi_thumb`,
`swi_arm`, `status`). Prior WR-05 is mostly resolved. Prior WR-01 and WR-02 are
only partially resolved: each still has a reproducible bypass/divergence, below.

Previously reported and still open, intentionally out of scope for the
iteration-1 fix run: WR-07 (necessity: unreachable `provider_out`/capacity guard
in `gbl_runner_read_profile`, `runner/run.c:747-750`), IN-01 (hygiene preset
filter scope), IN-02 (policy-version diagnostics name `profile_version` when the
value came from `contract_version`), IN-03 (runner scanner leniency for skipped
string escapes). These are unchanged by this iteration and are not re-numbered
here.

No Critical issues remain. The three Warnings are gate-effectiveness residuals
in the code the iteration-1 fixes touched; each is proven with a reproduced
mutation.

## Critical Issues

None.

## Warnings

### WR-01: HLE evidence-ceiling equivalence check is still bypassable by a coordinated clause (residual of prior WR-01)

**File:** `cmake/CheckHleServices.cmake:108-122`
**Issue:** The fix splits the ceiling on `;` and `.` only, then accepts a clause
that contains any negation before `Nintendo` or `equivalen`. An unnegated
equivalence claim in the *same* comma/`and`-coordinated clause is laundered by a
different negated occurrence. I reproduced both of these passing `hle.lint`
(`hle: ok (1 entries)`):

- `secondary-source-qualified identity; not Nintendo BIOS equivalence, and Nintendo BIOS equivalence`
- `no Nintendo BIOS equivalence, equivalent to the Nintendo BIOS`

The prior WR-01 crafted case (`...; not equivalent to a stub`) is rejected, so
the fix narrowed the hole but did not close it. The primary-source rule is
sound (it counts occurrences against negated ones); the equivalence rule does
not use the same counting discipline.
**Fix:** Count equivalence occurrences and negated equivalence occurrences the
way the primary-source rule does, or split on `,`/` and ` too and require every
`Nintendo ... equivalen` clause to carry its own negation. Add controls for the
two strings above to `tests/gates/hle_case.cmake`.

### WR-02: Runner reader still accepts a smaller language than `profile.lint` for escaped or nested `bios_provider` (residual of prior WR-02)

**File:** `runner/run.c:413-455` (`gbl_runner_profile_parse_string` with
`allow_escapes=false`), `runner/run.c:457-497` (key escapes rejected),
`runner/run.c:611-618` (depth != 1 rejected); `docs/evidence-contract.md:62-64`
**Issue:** The 255-byte bound is now mirrored, but the reader remains stricter
than the strict loader in the ways the prior finding named. I copied
`profiles/agb-hle.json` and changed its provider to the valid JSON
`"hle:cpuset"`; `profile.lint.agb-hle` accepts it (`profile: ok (agb v1,
11 timing constants, 13 unmodeled)`), while `gamebloke-run --profile` refuses it
as `bad-bios-provider` because `allow_escapes=false`. A top-level
`bios_provider` plus a nested `bios_provider` key is likewise accepted by the
loader but refused by the reader (`depth != 1`). So a profile that passes the
gate can still be refused at runtime, contradicting the "accept the same
language" claim in `runner/run.c:277-280` and `docs/evidence-contract.md`.
**Fix:** Make the two boundaries agree. Either decode JSON string escapes (and
ignore, rather than reject, a nested `bios_provider`) in the reader, or make the
CMake grammar/closure reject escape-encoded providers and nested provider keys
so `profile.lint` refuses what the runner refuses. Add a control for each shape;
the current length-only control does not cover them.

### WR-03: `doc-hle-mismatch` accepts a narrative that names extra services (residual of prior WR-05)

**File:** `cmake/CheckProfile.cmake:3219-3245` (pinned-sentence `string(FIND)` at
line 3240)
**Issue:** The check requires the substring `` `hle.services` list names
`<names>` `` with no trailing boundary. With the authority naming only
`cpuset`, a narrative sentence reading `` ... `hle.services` list names
`cpuset`, `other` ... `` still passes the full `profile.lint.agb-hle` gate. I
reproduced this (`profile: ok (agb v1, ...)`), so the "names exactly that set"
guarantee the fix added does not hold for an added/extra service in the
narrative.
**Fix:** Require the pinned phrase to end at a non-name boundary (for example
follow it with `, whose` / end-of-sentence, or reject any additional
backticked name before the sentence's punctuation). Add a control that appends
an extra name and expects `doc-hle-mismatch`.

## Info

### IN-01: No runner-side negative control for the 256-byte provider bound

**File:** `tests/runner_test.c:5473-5544`; `tests/gates/runner_case.cmake:575-596`
**Issue:** The fix added a CMake-grammar control proving a 256-byte provider is
refused and a 255-byte one accepted, and a runner CLI positive at 255. There is
no control proving the runner refuses a 256-byte provider. The behavior is
correct (the reader's 256-byte buffer rejects it; I confirmed `bad-bios-provider`
with `build/ci/gamebloke-run`), but the new consistency contract is only
half-covered.
**Fix:** Add a `profile-inputs` fixture or a `runner_case.cmake` refusal case
with `hle:` + 252 name bytes expecting `bad-bios-provider`.

### IN-02: `bad-hle-service` reports non-string service entries as "empty"

**File:** `cmake/CheckProfile.cmake:3468-3472`
**Issue:** A non-string element in `hle.services` produces
`hle.services[i]: empty`, which describes the wrong defect (a wrong type, not an
empty value). The finding is correct; only the diagnostic is misleading, and it
is the message a future profile author will see.
**Fix:** Use a distinct message such as `hle.services[i]: not a non-empty
string`.

---

_Reviewed: 2026-12-09T06:26:27Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
