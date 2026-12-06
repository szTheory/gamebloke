---
phase: 43-in-game-profile-and-bounded-fix
verified: 2026-12-06T05:00:00Z
status: passed
score: 4/4 must-haves verified
covered_files:
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-01-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-01-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-02-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-02-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-03-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-03-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-04-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-04-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-05-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-05-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-06-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-06-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-07-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-07-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-08-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-08-SUMMARY.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-09-PLAN.md"
  - ".planning/workstreams/libretro-session-throughput/phases/43-in-game-profile-and-bounded-fix/43-09-SUMMARY.md"
  - "docs/verification.md"
  - "src/audio_internal.h"
  - "src/cpu.c"
  - "src/machine.c"
  - "tests/ci_gates.cmake"
  - "tests/gates/phase43_profile.py"
  - "tests/gates/test_phase43_profile.py"
covered_digest: "v4:sha256:27e6776b85c395e516bc4bf6c06e4391f98458ec633d0b4c5c434c444c831193"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 43: In-Game Profile and Bounded Fix Verification Report

**Phase Goal:** The in-game workload has a retained profile, and a decision record either promotes one bounded fix on evidence or stops with an honest "no cheap win".
**Status:** passed. **Re-verification:** No.

## Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | New non-owner-pinned harness, 3 s window, 2+ captures bound to receipt and driver digest; phase36_profile.py not repurposed | VERIFIED | tests/gates/phase43_profile.py exists (1955 lines); `git diff main -- tests/gates/phase36_profile.py` empty; `validate-receipt --require-files` on private run-20261206T031308Z-f51be2b7 prints `validate ok captures=3 retained-reports-absent=0`; decision lists 3 captures, last_epoch 190, each with sample_report_sha256 and driver_record_sha256, driver_sha256 187f05c9... |
| 2 | Decision record names top leaves, promotes/stops at 20% bar, reflects repeat across captures | VERIFIED | `validate-decision --record 43-DECISION.md` prints `ok verdict=promote promoted=__bzero,_platform_memmove`; both leaves are above 20% in all 3 captures (memmove 39.8/40.1/40.6, bzero 34.1/33.7/33.2); next leaf 8.4% not promoted |
| 3 | Promote branch: bounded change per leaf, identical guest work, >=6 matched pairs with spread, claim scoped | VERIFIED | commits 24870e5 (memmove) and d633eff (bzero) exist; each touches only src/machine.c, src/cpu.c, src/audio_internal.h. Compare receipts run-20261206T035817Z-59152142 and run-20261206T042025Z-07134895 exist, 6 ABBA pairs each, result improvement-verified, equality work.equal true (same final_cycles 53567627-class digests, frame/ram/events sha) on both windows, baseline/candidate rev and driver sha bound (chain: decision driver 187f05c9 -> 3b1a8501 -> e702ce97), spread recorded, claim text names fixture, Darwin arm64, Release profile, no real-time/hosted claim. Median gain 33.07 percent and 52.16 percent |
| 4 | CI characterization-only, no speed threshold | VERIFIED | Only addition is gates.phase43.profile.unit (hermetic unittest, labels gate unit); ci.txt gained one row and test_phase41_measure ROW_AFTER pin updated; no .github changes; grep for threshold/speed verdict in harness finds only `speed_verdict: None`; unit tests include no-threshold controls |

## Scope Notes

- Diff from main under src/include: machine.c, cpu.c, audio_internal.h plus include/gamebloke/gamebloke.h, which changed comments only (documents the unspecified row-capture tail, review fix WR-01). Review fixes since 8d0520c add only _Static_assert and comments (`git diff 8d0520c..HEAD --stat -- src include`: gamebloke.h comment, machine.c +21 asserts/comment). Guest logic is unchanged since plan 09's passing workflows.
- tests/witness/rkanoid_measure.c epoch cap 31 to 255 is the planned driver change (plan 01).

## Behavioral Checks Run

| Check | Result |
|-------|--------|
| unittest test_phase43_profile + test_phase41_measure | 295 tests OK |
| `sh scripts/hygiene.sh --tree` | ok (959 files) |
| ctest -R gates.phase(37\|41\|43) in build/ci | 6/6 passed |
| diagnostics-arm build + ctest homebrew.rkanoid\|audio\|bus\|determinism | all passed except 3 tests (see below) |

## Environment Limitation (not a verified failure of the phase)

homebrew.rkanoid.gameplay, homebrew.rkanoid.witness and homebrew.rkanoid.libretro-session failed on retry (3 attempts each) at the pinned-source fetch step: `pinned-source-import-failed ... raw-read-failed` (network fetch from raw.githubusercontent.com), before any phase 43 code runs. They are not evidence about Phase 43 logic; src logic is unchanged since plan 09 where these passed. They should be re-run when the network allows.

## Requirements

PROF-01, PROF-02, PROF-03, PROF-04 satisfied per truths 1-4. No orphaned requirements found.

## Anti-Patterns

None blocking in the files reviewed; code review findings WR-01..WR-06 were fixed (43-REVIEW-FIX.md).

## Human Verification

None required.
