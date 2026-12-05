---
phase: 41-in-game-measurement-and-stop-reason-triage
plan: 03
subsystem: testing
tags: [measurement, validate, ceiling, ci-registration, documentation, characterization]

requires:
  - phase: 41-in-game-measurement-and-stop-reason-triage
    provides: measure series, stop recorder, owner decision and witness cross-check (plans 01 and 02)
provides:
  - validate subcommand and validate_receipt with stable refusal codes and paired negative controls
  - gates.phase41.measure.unit registered in the ci lane with one sorted inventory row
  - In-game measurement section in docs/verification.md with the dated characterization
  - a real 24-launch measurement that ends measured and validates with --require-files
affects: [milestone-close]

actuals:
  tokens: 11200
  tasks: 3
  commits: 3
plan_head_before: 4ca53234d681a785bfeddb860c2592c3e4ec4b04
plan_head_after: 1f4cb5ac2594aaad8f89b8f39a2257138ed368a8
commits: 3

tech-stack:
  added: []
  patterns:
    - "validate follows the Phase 37 check order so each negative has exactly one possible reason"
    - "writer and validator are tied by validating the stub-run writer output after patching one field"

key-files:
  created: []
  modified:
    - tests/gates/phase41_measure.py
    - tests/gates/test_phase41_measure.py
    - tests/ci_gates.cmake
    - tests/inventory/ci.txt
    - docs/verification.md

key-decisions:
  - "MEAS-01, MEAS-02 and WIT-04 are complete: real measurement, validate --require-files and documentation all exist end to end."
  - "A receipt is bound to the driver binary digest and the script digest; re-measure after a rebuild that changes the driver bytes."

patterns-established:
  - "Retained paths are repository-root-relative and must sit under private/, build/, tests/gates or tests/witness before anything is hashed."

requirements-completed: [WIT-04, MEAS-01, MEAS-02]

status: complete
---

# Phase 41 Plan 03: Validate, CI Registration, Documentation and Final Gate Summary

The measurement now ends the way the phase promised: a real 24-launch matched-pair run of the in-game workload ended measured with an empty stops list, a witness cross-check equal and a receipt that `validate --require-files` accepts. The receipt validator enforces the claim ceiling, and the ceiling, stops rule, dated characterization and not-started follow-on items are documented.

## Tasks

| Task | Name | Commit |
| ---- | ---- | ------ |
| 1 | validate subcommand: ceiling, schema, stale driver, retained digests, containment, paired negatives | 743f557 |
| 2 | Register gates.phase41.measure.unit in the ci lane with one inventory row | ac89502 |
| 3 | FINAL GATE: real measurement, validation, documentation, ci workflow, hosted arm lane | 1f4cb5a |

## Real measurement (2026-12-05, this host)

- Receipt (ignored, repository-relative): `private/phase41-measurement/evidence/run-20261205T223514Z-dd749276/measurement.json`, sha256 `37d083435c461d46a781ca5a35b4eb1619f350306f15809ecb64cc8d969ef5e9` (re-pointed in the v12.0 audit cleanup: the receipt first cited here, `run-20261205T212906Z-baa56163`, no longer passes `validate --require-files`, and the intermediate `run-20261205T214915Z-de901d7c` went stale when `tests/gates/phase41_measure.py` changed the script digest; this run validates at the cleanup HEAD).
- `measure` exit 0 in about 38 s: `phase41-measure: measured receipt=... samples=24 unique_guest_work=1 witness_crosscheck=equal`.
- Validate line: `phase41-measure: validate ok path=private/phase41-measurement/evidence/run-20261205T223514Z-dd749276/measurement.json sha256=37d08343...f5e9 kind=measurement status=measured retained-reports-absent=0`.
- Stops: empty list with the statement `no stop met; ended at cycle budget`. No `OWNER-DECISION.md` exists under `private/phase41-measurement` (count 0). Witness cross-check: performed true, equal true, final cycles 3006347, RAM digest `08bea45a...3e46` (same as the plan 01 and 02 values).
- Guest work: 3006347 cycles, 335358 retired instructions, one frame digest, one RAM digest across all 24 launches.

Dated characterization (2026-12-05, Darwin arm64, Release `-O3 -DNDEBUG`, one host, one run; this workload on this host, not a performance claim). The same table is in docs/verification.md:

| Series and variant | Elapsed median (s) | Min to max (s) | Spread (s) | Guest FPS median |
| --- | --- | --- | --- | --- |
| core-pcm, core | 1.710 | 1.390 to 2.320 | 0.929 | 6.29 |
| core-pcm, core-pcm | 1.952 | 1.660 to 2.769 | 1.109 | 5.49 |
| core-video-hash, core | 1.388 | 1.377 to 2.116 | 0.739 | 7.71 |
| core-video-hash, core-video-hash | 1.391 | 1.375 to 1.526 | 0.151 | 7.69 |

Paired signs: core-pcm all six `+`, median delta +296.2 ms (about 17 percent of the plain median in this noisy run, about 20 percent in earlier runs), 23484 PCM bytes. core-video-hash `+ + - + - -`, median delta -1.4 ms, 11 frame hashes; the video-hash series is not separable (median paired delta across the three runs of the day: -15.4, +3.3 and -1.4 ms, so the observed range is -15.4 to +3.3 ms; no verdict and no cause is claimed). Real-time ratio about 0.13 (video-hash plain variant), context only. Run id `run-20261205T223514Z-dd749276`.

## FINAL GATE results

- Order followed: measurement and validate first, then docs, hygiene, preflight (`preflight ok; 10 owner files checked; live-unchecked: AGENTS.md live differs, tests/inventory/ci.txt live differs`), full ci workflow, then the hosted arm lane after removing only `build/diagnostics-arm` and `build/phase37-arm`.
- `cmake --workflow --preset ci`: exit 0. Inventory line `inventory: expected 1293, ran 567, skipped 726 (allowed 726)`. The post summary in the lane receipt `inventory: expected 555, ran 555, skipped 0 (allowed 0)`.
- Arm lane command `python3 -B tests/gates/phase37_arm.py lane --receipt build/phase37-arm/arm-lane.json`: exit 0, `phase37-arm: characterization passed; no throughput threshold enabled` (total 150.3 s); receipt status passed, post exit 0.
- `gates.phase41.measure.unit` in the ci junit: clean, 15.18 s measured (under TIMEOUT 60).
- Final check script: `final-gate-ok 1 555 555 0 0 15.1793`.
- The real receipt still validated with --require-files after the lane rebuild because the rebuilt `rkanoid_measure` is byte-identical here. That is an observation, not a guarantee: a receipt is bound to the driver digest and must be re-measured if the driver bytes change.
- Test totals: `cd tests/gates && python3 -B -m unittest test_phase41_measure` is 76 tests OK (53 before this plan).

## Guard mutations observed (scratch copies only)

Plan 03: ceiling comparison reduced to key presence, so CeilingTests failed (9 failures); stale-driver comparison disabled, so ValidateNegativeTests failed (1 failure, the table case); a removeprefix call planted in a scratch copy, so CompatTests failed (1 failure). Plans 01 and 02 mutations are recorded in their summaries (header oracle, no silent skip, escalation, three-field cross-check, pair gap). Owner-pinned files: `git diff` against the merge base over the owner-pinned list exits 0; `tests/inventory/ci.txt` numstat is `1 0`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Stray bytecode cache failed `signature.tree` once**
- **Found during:** Task 3 first `cmake --workflow --preset ci`
- **Issue:** an unguarded `python3 -I -c "import phase35_benchmark"` I ran (without `-B`) wrote `tests/gates/__pycache__/`, and `signature.tree` refused it (`binary-not-allowlisted`). The only failure of the first ci run (1 of 1293).
- **Fix:** removed that directory (my own untracked artifact), re-ran the full ci workflow: exit 0. No tracked file changed.
- **Commit:** none needed

### Notes

- The stub-run receipt needs its driver under `build/` and its run directory under `private/` to satisfy path containment, so ValidateCase builds that layout in a temp root rather than reusing `StubRoot.finish`. Only `driver.override` is patched; the witness cross-check is genuinely performed by the witness stub, which is stricter than the planned second patch.
- The missing-receipt refusal reports `report-malformed` with the repository-relative path (no home path in the line).
- RegistrationTests counts two registrations of the name in the cmake text (NAME and set_tests_properties); the plan prose implied the check by name only.
- No HLE, BIOS bytes, retry, schedule change or workaround was added anywhere; no BIOS-none stop appeared.

## Skipped or unavailable checks

- `python3.8` is not installed on this host: only `ast` parsing with `feature_version=(3, 8)` and the CompatTests pattern scan ran (as in plans 01 and 02). Unit tests ran under Python 3.15.2.
- The `planted-home-path-in-scratch-file`, `owner-pinned-edit`, `unsorted-row` and `owner-file-drift` guard mutations were not executed as separate mutations; their positive checks pass (`hygiene: ok (898 files)`, pinned list clean, `sort -c` clean, preflight ok).
- Only one measurement run was taken; no repeatability across runs or hosts is claimed.

## Follow-on items (recorded, not started)

| Id | Promote when | Defer because |
| --- | --- | --- |
| reprofile-in-game | a leaf above about 20 percent of sampled time with same-runner repeatability | Phase 36 profile covers the title workload and `phase36_profile.py` is owner-pinned and hard-wired to it; a new harness with a multi-second window is needed |
| hosted-runner-variance | before any speed gate is proposed | no speed gate exists; hosted variance changes no decision |
| real-time-throughput | a future requirement exists | guest runs at about 13 percent of real time here; outside this phase |
| capture-path-cost | PCM is the largest leaf in a profile (it adds about 20 percent here) | reported as a characterization, not a target |

## Rolling-horizon items for milestone close

- A re-profile harness is needed for the in-game workload (owner-pinned profile gate cannot be reused).
- Hosted-runner variance must be studied before any speed gate or CI threshold is considered.
- Real-time throughput needs an owner requirement before any optimization is chartered.
- Capture-path cost reading: PCM about 20 percent, video hash not separable on this host.
- Hardware-correctness hardening is promoted only if a BIOS-none stop appears; none appeared on this path.

## Known Stubs

None.

## Threat Flags

None. T-41-08 to T-41-11 are covered by ValidateNegativeTests, CeilingTests and RegistrationTests, the dated-table-only rule (hygiene ok, `git ls-files private build` empty) and the ceiling text in the docs section.

## Self-Check: PASSED

Commits 743f557, ac89502 and 1f4cb5a are ancestors of HEAD; the five modified files exist; `.planning/STATE.md` and `.planning/REQUIREMENTS.md` remain symlinks.
