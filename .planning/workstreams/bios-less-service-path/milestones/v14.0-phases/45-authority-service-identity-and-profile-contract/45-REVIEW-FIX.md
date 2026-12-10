---
phase: 45-authority-service-identity-and-profile-contract
fixed_at: 2026-12-09T06:41:32Z
review_path: .planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-REVIEW.md
iteration: 2
findings_in_scope: 3
fixed: 3
skipped: 0
status: all_fixed
---

# Phase 45: Code Review Fix Report

**Fixed at:** 2026-12-09T06:41:32Z
**Source review:** `.planning/workstreams/bios-less-service-path/phases/45-authority-service-identity-and-profile-contract/45-REVIEW.md`
**Iteration:** 2

**Summary:**
- Findings in scope: 3
- Fixed: 3
- Skipped: 0

## Fixed Issues

### WR-01: HLE evidence-ceiling equivalence check bypassable by a coordinated clause

**Files modified:** `cmake/CheckHleServices.cmake`, `tests/gates/hle_case.cmake`
**Commit:** `308c608`
**Status:** fixed: requires human verification (matching-condition change)
**Applied fix:** The evidence-ceiling check now splits on clause punctuation
(`;`, `.`, `,`) and the coordinating word `and` before applying the per-clause
negation test, so a negation in one comma- or `and`-coordinated clause can no
longer launder an unnegated equivalence claim in its neighbor. Added controls
for both reproduced bypass strings (`...; not Nintendo BIOS equivalence, and
Nintendo BIOS equivalence` and `no Nintendo BIOS equivalence, equivalent to the
Nintendo BIOS`) and a positive control where each coordinated clause carries its
own negation.

### WR-02: Runner reader accepts a smaller language than `profile.lint` for escaped or nested `bios_provider`

**Files modified:** `runner/run.c`, `tests/runner_test.c`, `tests/gates/runner_case.cmake`, `tests/gates/profile_case.cmake`
**Commit:** `c3f93b2`
**Status:** fixed: requires human verification (parser-condition change)
**Applied fix:** The reader now decodes JSON string escapes in the top-level
`bios_provider` value and in object keys (including `\uXXXX`, surrogate pairs,
and the simple escapes) before validating the provider grammar, and it skips a
nested `bios_provider` like any other nested member instead of refusing the
document. Genuinely malformed input still fails: an invalid escape sequence, a
decoded control byte, a duplicate top-level provider, and an escaped value whose
decoded form fails the grammar all remain `bad-bios-provider`. Added runner
positives for an escaped provider (`"hle:cpuset"`), a top-level provider
beside a nested one, and an escaped key; added a malformed-escape refusal; and
added `profile.lint.agb-hle` positives for the escaped and nested spellings so
the two boundaries are locked to the same language.

### WR-03: `doc-hle-mismatch` accepts a narrative that names extra services

**Files modified:** `cmake/CheckProfile.cmake`, `tests/gates/profile_case.cmake`
**Commit:** `0868af5`
**Status:** fixed: requires human verification (matching-condition change)
**Applied fix:** After locating the pinned `hle.services` sentence, the check now
examines the rest of that sentence (up to its terminating `.`, `!`, or `?`) and
rejects the match when any further backticked name appears. An appended extra
service (`` list names `cpuset`, `other`, whose ... ``) now reports
`doc-hle-mismatch` instead of passing on a substring hit. Added that control to
the `bad_hle_service` case.

## Out of Scope

`fix_scope` was `critical_warning`, so the Info findings were not attempted:
IN-01 (no runner-side negative control for the 256-byte bound), IN-02
(`bad-hle-service` describes a non-string service as "empty"), and IN-03
(runner scanner leniency for skipped string escapes). They remain open in
`45-REVIEW.md`.

## Verification

All verification ran in the **main checkout** (this run had
`workflow.use_worktrees` disabled, so no isolated worktree was created).

- `ctest --test-dir build/ci -L hle`: 13/13 passed.
- `ctest --test-dir build/ci -L runner`: 69/69 passed (2 unrelated skips).
- `ctest --test-dir build/ci -L profile`: 60/60 passed.
- `runner_test`, `gamebloke-run`, and `gamebloke-run-control` rebuilt cleanly
  from the modified sources.
- `profiles/agb.json` is byte-identical (untouched). The no-flag runner path
  never calls `gbl_runner_read_profile`, so its output is unchanged.

---

_Fixed: 2026-12-09T06:41:32Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 2_
