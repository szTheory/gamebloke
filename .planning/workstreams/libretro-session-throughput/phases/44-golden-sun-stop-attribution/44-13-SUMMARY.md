---
phase: 44-golden-sun-stop-attribution
plan: 13
subsystem: testing
tags: [phase-gate, boundary-diffs, rights-audit, docker-residue, validation-signoff]
requires: ["44-12"]
provides:
  - "Phase 44 final local gate evidence on a clean tree"
  - "Signed-off 44-VALIDATION.md (status approved, wave_0_complete true)"
affects: []
key-files:
  modified:
    - .planning/workstreams/libretro-session-throughput/phases/44-golden-sun-stop-attribution/44-VALIDATION.md
key-decisions:
  - "TIMEOUT for gates.phase44.trace.unit stays at 60: local wall 10.94 s and 16.51 s, times two is at most 33 s."
requirements-completed: [TRACE-01, TRACE-02, TRACE-03]
duration: 20min
completed: 2026-12-06
status: complete
actuals:
  tokens: 6000
  tasks: 2
  commits: 1
plan_head_before: f61d3ba8494a40f96b638351205a456b7b7b2275
plan_head_after: 1a59c35
---

# Phase 44 Plan 13: Final Phase Gate Summary

Every local gate passed on a clean tree, the code and pinned-file boundaries hold, no rights-bearing content is tracked, no task-owned Docker resource remains, and 44-VALIDATION.md is signed off. The owner file and `private/owner-roms` were not touched or re-run.

## Gate results (all timings are local measurements, not hosted times)

| Step | Result | Local wall |
|------|--------|-----------|
| unittest test_phase44_trace, test_phase43_profile, test_phase41_measure | 646 tests OK | 20.7 s |
| `cmake --preset ci` | configure ok | 2.4 s |
| `ctest -R "gates[.]phase(37\|41\|43\|44)"` | 7 of 7 passed | 17.6 s |
| `sh scripts/verify-phase37-fast.sh` | exit 0, canonical total 157.7 s (inherited selectors 60.2 s, admitted route 97.5 s) | 158 s |
| `cmake --workflow --preset ci` | 1295 of 1295 passed (726 allowed skips, arm-toolchain-absent) and inventory.junit passed | 145 s |
| `scripts/hygiene.sh --tree` | ok (999 files) | n/a |

No tracked file was edited while the fast script or the workflow ran. The homebrew network tests did not flake in this run.

## Timeout bound

`gates.phase44.trace.unit` alone: 10.94 s in the group run and 16.51 s when run alone later (machine load differs). Worst case times 2 is 33.0 s, at most the registered TIMEOUT of 60, so the TIMEOUT stays 60 and no `tests/ci_gates.cmake` change was made. These are local measurements. The hosted duration of the same test must be read later with `gh run view` on the first hosted run, and the TIMEOUT recalibrated then within 60, 90 or 120 only. act was not used: the workflow files are unchanged and the ci workflow was run locally.

## Boundary diffs against the merge-base with main

- `src include runner adapters`: empty diff (TRACE-03: no BIOS or HLE code).
- Pinned, Phase 37 task, helper, CMake, workflow and linux-lane files: empty diff.
- `tests/inventory/ci.txt`: exactly one added gates row. `tests/gates/test_phase43_profile.py`: exactly the one ROW_AFTER line (one removed, one added).
- CI budget, preflight and `docs/verify.md`: empty diff; no CI budget, workflow or timeout-calibration file changed.
- Numstat deletions: docs/verification.md 87 added / 0 deleted; tests/ci_gates.cmake 8 added / 0 deleted.

## Rights and Docker audit

- No tracked path with `.gba`, `.agb`, `.sav`, `.srm` or `.ss*` extension; nothing tracked under `private/`. The only tracked paths containing "bios" are research notes and `tests/signatures/bios.sha256` (digest text), not BIOS bytes.
- `private/phase44-golden-sun` is ignored (git check-ignore).
- No `gamebloke-golden-sun-*` container and no golden-sun image remain.
- Kept resource: the shared pinned base image `ubuntu:26.04@sha256:6a06111c...` only.

## Final requirement status

- Recorded outcome: executed (44-TRACE.md: loader admitted, stop reason no-bios-swi, Thumb SWI 0x0b at 0x08006864, frame incomplete, presentation not observed; this run only, one local file, profile agb direct-start BIOS none rom-only).
- TRACE-01: complete. TRACE-02: complete. TRACE-03: complete (options note only, no code).

## Open items

- G4 BIOS/HLE choice among the options in 44-G4-OPTIONS.md: `blocking-human`. Owner: the project owner. Next action: read the note after the milestone. Nothing in this phase decides it.
- Hosted TIMEOUT recalibration of `gates.phase44.trace.unit` after the first hosted run (within 60, 90, 120).

## Deviations from Plan

None - plan executed as written. (`state advance-plan` was handled by hand-editing STATE.md, a known tooling issue.)

## Self-Check: PASSED
