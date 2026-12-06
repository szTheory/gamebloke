---
phase: 43-in-game-profile-and-bounded-fix
plan: 09
subsystem: verification-docs
tags: [prof-01, prof-02, prof-03, prof-04, docs, claim-check, phase-gate, libretro-session-throughput]
requires:
  - phase: 43-08
    provides: both promoted leaf fixes kept; final tree for the phase gate
provides:
  - docs/verification.md `## In-game profile` section (claim ceiling, method, run commands, decision record, bounded fix outcome, CI scope)
  - DocsTests: hermetic docs claim check tied to the tracked decision record, with mutation controls
  - phase gate evidence on a clean tree
affects: []
key-files:
  created: []
  modified: [docs/verification.md, tests/gates/test_phase43_profile.py]
key-decisions:
  - "Section documents compare and build-variant because the recorded verdict is promote; DocsTests requires them in that branch and refuses them in a no-cheap-win record"
  - "Claim check is a conservative guard (negation token per forbidden-claim-word sentence, verbatim claim sentence exempt), not a prose grader"
requirements-completed: [PROF-01, PROF-02, PROF-03, PROF-04]
status: complete
commits: 3
plan_head_before: 8d0520c28d8c9b6a069d483d1fba57f84ba42c1b
plan_head_after: 0f78d04fef3f8d9f23e7ad8315ed2dbe442d9c59
actuals:
  tokens: 14000
  tasks: 3
  commits: 3
---

# Phase 43 Plan 09: In-game profile docs and phase gate Summary

**The In-game profile section is documented from the tracked record (verdict promote, both leaves kept), a hermetic docs claim check ties it to 43-DECISION.md and is proven able to fail, and the phase gate passed on a clean tree.**

## Task 1: docs section (commit 925e4f2)

`## In-game profile` sits between the In-game measurement CI scope subsection and `## Libretro session report`, with the six fixed H3 headings. It states the CLAIM sentence verbatim, the window and method (epoch 190, 53,567,627 cycles, 5,963,298 retired instructions, sample(1) at 1 ms, 20 percent bar, three captures, equal guest-work digests, frame and RAM digests as repeatability only), the command forms (five always-present subcommands plus compare and build-variant, since the verdict is promote), exit codes 0, 2, 5, the `private-evidence-missing` and `stale-driver` notes, the verdict and promoted leaves (`__bzero`, `_platform_memmove`) with a top-leaf table, and the PROF-03 outcome per leaf:

- `_platform_memmove`: kept, commit 24870e5, median paired gain 8.38 s (33.07 percent), 6 pairs.
- `__bzero`: kept, commit d633eff, median paired gain 8.80 s (52.16 percent), 6 pairs, measured on top of the first fix; separate series, not additive.

Scope: this fixture, Darwin arm64, Release core profile, one dated local series each; no real-time, frontend, audio, hardware or hosted claim; CI runs only `gates.phase43.profile.unit` with no speed threshold. Only symbols, counts and digests; no home path or sample text. `docs/retroarch-first-use.md` untouched.

## Task 2: DocsTests (commits 0226eb1, 0f78d04)

15 tests: heading order, verbatim claim, CI scope, documented subcommands checked against the real parser by introspection, verdict and promoted leaves compared with the tracked record. Mutation controls (each refused with a stable code): invented subcommand, compare documented under a no-cheap-win record, unnegated "real-time playability", unnegated "Hosted runner variance", changed verdict, changed promoted leaves, deleted heading, removed claim sentence, home path, removed PROF-03 sentence; a negated forbidden word is accepted. `test_phase43_profile` plus `test_phase41_measure`: 272 tests OK.

## Task 3: phase gate (clean tree, HEAD 0f78d04)

Local wall times (local measurements only):

| step | result | local time |
| --- | --- | --- |
| unit modules `test_phase43_profile test_phase41_measure` | OK, 272 tests | 4.5 s |
| `ctest -R "gates[.]phase(37\|41\|43)"` on build/ci | 100% passed, 6 of 6 | 6.3 s |
| `cmake --workflow --preset diagnostics-arm` | pass | 108 s |
| `sh scripts/verify-phase37-fast.sh` | exit 0 (deadline 1200 s) | 144 s |
| `cmake --workflow --preset ci` | pass | 151 s |
| `sh scripts/hygiene.sh --tree` | `hygiene: ok (956 files)` | 15 s |
| asan | native not run (see Deviations); source unchanged since 43-08's container asan pass (1004 of 1004) | n/a |

Pinned-file diff against the phase base (merge-base with main): none of the owner-pinned files, CI budget or workflow files, Phase 37 task files, or the Phase 35/41 helpers (phase35_benchmark.py, phase41_measure.py, phase36/37 helpers) differ. `tests/inventory/ci.txt` has exactly one added row (`gates.phase43.profile.unit gate,unit`). Non-planning files changed in the phase: docs/verification.md, src/audio_internal.h, src/cpu.c, src/machine.c, tests/ci_gates.cmake, tests/gates/phase43_profile.py, tests/gates/test_phase41_measure.py, tests/gates/test_phase43_profile.py, tests/inventory/ci.txt, tests/witness/rkanoid_measure.c. The src changes are the two kept leaf fixes whose plan summaries (43-07, 43-08) record the identical-guest-work evidence and pair tables.

Final requirement status: PROF-01 complete (three captures, equal guest work); PROF-02 complete (verdict promote, record validated hermetically); PROF-03 triggered, both leaves kept (43-07 33.07 percent, 43-08 52.16 percent, separate series, this fixture and host only); PROF-04 complete (characterization-only CI, no threshold).

## Deviations from Plan

**1. [Rule 3 - Blocking, environmental] Transient network failures in the diagnostics-arm workflow.** Five workflow attempts failed on `homebrew.rkanoid.gameplay`, `homebrew.rkanoid.witness` or `homebrew.rkanoid.libretro-session` with `pinned-source-import-failed ... raw-read-failed`: the pinned-source import fetches from raw.githubusercontent.com with an 8 s timeout, and the host link was measured at 3 to 8 s per request during that period. Each of those tests passed when run alone once the link recovered; no code or test was changed. The sixth full run passed everything above, and its outputs are the figures reported. No retry loop was added to any gate.

**2. [Rule 1 - Bug] Home-path literal in the new test.** The first DocsTests commit (0226eb1) contained a home-path literal, which hygiene (`home-path`) and an existing source-literal test rejected. Fixed in 0f78d04 by building the pattern from fragments and reusing the module's `HOME_LIKE` fragment constant.

**3. asan not run natively.** `build/asan-clang21` exists but is a stale AppleClang configuration, and 43-07 recorded that the native asan build hangs in the sanitizer malloc init on this host. The container lane was used in 43-07 and 43-08; nothing under src/ or include/ changed after 43-08, so it was not re-run.

## Known Stubs

None.

## Threat Flags

None. T-43-15 mitigated: verbatim claim, negation rule with mutation controls, verdict and leaves tied to the tracked record, hygiene over the file, retroarch guide untouched.

## Self-Check: PASSED

- docs/verification.md section and tests/gates/test_phase43_profile.py DocsTests: FOUND
- commits 925e4f2, 0226eb1, 0f78d04: FOUND on HEAD (rev-list count from plan_head_before is 3)
- tree clean before this summary
