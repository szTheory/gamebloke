---
phase: 43-in-game-profile-and-bounded-fix
plan: 04
subsystem: profiling
tags: [decision-record, validate-decision, decide, libretro-session-throughput, mutation-controls]
requires:
  - phase: 43-02
    provides: validate_receipt, capture receipt vocabulary
  - phase: 43-03
    provides: CTest registration of the hermetic module
provides:
  - validate-decision subcommand (hermetic, private-free) with recompute_verdict
  - decide subcommand (private-dependent) rendering the record from a validated receipt
  - CLAIM, LIMITATIONS, FORBIDDEN_CLAIM_WORDS constants fixing the record wording
affects: [43-05]
tech-stack:
  added: []
  patterns: [one shared pure verdict function used by generator and validator, render_record layout shared by tests]
key-files:
  created: []
  modified: [tests/gates/phase43_profile.py, tests/gates/test_phase43_profile.py]
key-decisions:
  - "Leaf reference in the record is 'symbol (in image)', not symbol@image"
  - "Forbidden claim words are scanned in every line except the claim line and table rows"
requirements-completed: [PROF-02]
status: complete
duration: 40min
completed: 2026-12-05
commits: 1
plan_head_before: 7a17a02a4033ac31fbf2bf6ef89e1103f40393aa
plan_head_after: 942b560
actuals:
  tokens: 14000
  tasks: 2
  commits: 1
---

# Phase 43 Plan 04: Decision record validator and generator Summary

The promote-or-stop decision is now a recomputed gate: `validate-decision` re-derives every percentage, the verdict, the promoted-leaf list and the prof03 status from the counts in the tracked record, and `decide` renders that record from a validated capture receipt.

## Tasks

| Task | Commit | Result |
|------|--------|--------|
| 1 validate-decision with mutation controls | 942b560 | 23 ValidateDecisionTests, 14 stable refusal codes exercised |
| 2 decide generator | 942b560 | 7 DecideTests: promote and no-cheap-win round trips, top-8 union grid, overwrite and path refusals, content scan |

Both tasks landed in one commit because the shared validator constants and the test helper layer are interleaved in the same two files.

## Record format (fixed here; plan 05 must not change it)

Front matter keys in order: schema, verdict, bar_percent, captures, last_epoch, window, image_sha256, driver_sha256, macho_uuid, events_sha256, final_cycles, retired_instructions, frame_sha256, ram_sha256, promoted_leaves, prof03, claim. Then `## Captures`, `## Leaves`, `## Nearest callers`, `## Limitations` (pipe tables with a `---` separator row; limitations are bullets). `promoted_leaves` is a comma-separated sorted list of `symbol (in image)` or `none`. The window rule reads the tracked oracle (bound IN_GAME epoch) plus 3 s of guest time, checked against `final_cycles`.

Refusal codes: decision-malformed, -captures-too-few, -image-mismatch, -window-short, -percent-mismatch, -leaf-grid, -verdict-mismatch, -prof03-mismatch, -claim-missing, -claim-overreach, -hygiene, -caller-count; decide adds -already-exists and -path-unsafe.

## Verification

- Full module 112 tests OK in about 3 s (also clean with `-W error::ResourceWarning`); Phase 41 module 94 OK.
- `scripts/hygiene.sh --tree` ok; `def recompute_verdict` occurs once.
- Only the two files in files_modified changed.

## Deviations from Plan

**1. [Rule 1 - Bug] Leaf reference uses `symbol (in image)` instead of an at-sign joined form.** The repository hygiene email pattern matches an at-sign joined symbol and image name, so a real record naming such an image would fail `hygiene.sh --tree` in CI and plan 05 could not fix it without editing the validator. The `(in image)` form mirrors sample(1) output and cannot form an email.

**2. [Rule 2 - Missing] Claim-word scan skips table rows.** The plan scans every line except the claim line. Symbol names are data and a real symbol containing a claim word (for example a hardware-register helper in the core) would make the real record unvalidatable. Header, headings and bullets are still scanned.

**3. Added checks beyond the plan:** listed leaf counts per capture may not exceed the capture total (`decision-percent-mismatch`); a caller row naming an unlisted leaf or capture is `decision-caller-count`; a removed claim line is `decision-claim-missing` rather than a missing-key malformed.

**4. Single commit for both tasks** (see above).

## Notes for plan 05

- A leaf exactly at 20.0 percent in every capture promotes (count * 100 >= 20 * total); in the stub receipt this includes a driver-image leaf (gbl_a), so promoted leaves can be driver functions, not only libc.
- The record lists the top 8 leaves of every capture (union) so any leaf at or above 20 percent is always present.
- Run `decide` with a repository-relative `--out` into the phase directory; it refuses an existing file.

## Known Stubs

None.

## Threat Flags

None. T-43-07 and T-43-08 mitigated: hygiene scan, in-process validation before any write, verbatim claim, recomputed verdict, 20 mutation controls.

## Self-Check: PASSED
