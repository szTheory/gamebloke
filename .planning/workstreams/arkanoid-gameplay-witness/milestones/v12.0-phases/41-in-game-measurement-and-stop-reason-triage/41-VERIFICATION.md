---
phase: 41-in-game-measurement-and-stop-reason-triage
verified: 2026-12-05T22:30:00Z
status: passed
score: 4/4 must-haves verified
covered_files:
  - .planning/workstreams/arkanoid-gameplay-witness/phases/41-in-game-measurement-and-stop-reason-triage/41-01-PLAN.md
  - .planning/workstreams/arkanoid-gameplay-witness/phases/41-in-game-measurement-and-stop-reason-triage/41-01-SUMMARY.md
  - .planning/workstreams/arkanoid-gameplay-witness/phases/41-in-game-measurement-and-stop-reason-triage/41-02-PLAN.md
  - .planning/workstreams/arkanoid-gameplay-witness/phases/41-in-game-measurement-and-stop-reason-triage/41-02-SUMMARY.md
  - .planning/workstreams/arkanoid-gameplay-witness/phases/41-in-game-measurement-and-stop-reason-triage/41-03-PLAN.md
  - .planning/workstreams/arkanoid-gameplay-witness/phases/41-in-game-measurement-and-stop-reason-triage/41-03-SUMMARY.md
  - docs/verification.md
  - tests/gates/phase41_measure.py
  - tests/gates/test_phase41_measure.py
  - tests/witness/rkanoid_measure.c
covered_digest: "v4:sha256:8dafaa95f4a77015030779c9f9831bcf49427d9b959f7e9880e59f573df47dc1"
behavior_unverified: 0
---

# Phase 41: In-Game Measurement and Stop-Reason Triage Verification Report

**Phase Goal:** Measure the exact in-game workload and record every stop reason with its cause and ceiling.
**Status:** passed. **Re-verification:** No.

## Observable Truths

| # | Truth (roadmap SC) | Status | Evidence |
|---|---|---|---|
| 1 | Matched-pair Release measurement reports spread, guest-work equality, capture separation | VERIFIED | Latest receipt `private/phase41-measurement/evidence/run-20261205T214915Z-de901d7c/measurement.json`: `validate --kind measurement --receipt <it> --require-files` exits 0 (status=measured, retained-reports-absent=0). 6 ABBA-ordered pairs per series; per-variant min/median/max/spread for elapsed ns, guest fps, realtime ratio; `guest_work.equal` true (image, events, epoch 10, 3006347 cycles, 335358 instructions, frame and RAM digests); `separation` has core-pcm (median paired delta 270.6 ms, all pairs same sign) and core-video-hash (3.3 ms, mixed sign, so reported as not separable). Host Release (-O3 -DNDEBUG). |
| 1b | Bound to the Phase 40 schedule/image and witness cross-check | VERIFIED | `workload.schedule` 0:0,1100000:8,1942688:0; schedule_source digests equal the live sha256 of `tests/gates/rkanoid_witness_oracle.cmake` (81068f...) and `tests/witness/rkanoid-witness-facts.txt` (280965...); image sha b04e92...; `witness_crosscheck` performed=true, equal=true (cycles 3006347, frame 3f94b8...); driver override false. |
| 2 | Every stop/refusal recorded with cause; SWI/IRQ stop is an owner decision | VERIFIED | Real receipt: `stops` empty with exact statement "no stop met; ended at cycle budget"; no `OWNER-DECISION.md` anywhere under `private/` or `build/` except the control. `control-stop` against the generated SWI fixture: exit 0, `cpu_stop=GBL_CPU_STOP_SWI_NO_BIOS class=bios-none owner_decision_written=yes`; `build/phase41-control/OWNER-DECISION.md` states "Do not work around", options 1-3, "No HLE, no BIOS bytes, no profile change, no retry". `run_measure` returns 3 on owner-decision and 4 on other stops (code reviewed, `phase41_measure.py` ~L986-1000); unit tests (93, OK) exercise exit 3, the OWNER-DECISION file, stop-receipt writing and refusals. |
| 3 | Receipts state the ceiling; no speed verdict, no real-time/frontend claim | VERIFIED | Receipt `ceiling`: patched fast-boot build, one host, headless, BIOS-none, ROM-only; kind characterization; real_time/frontend/audio/adapter/hardware/hosted claims all false; speed_verdict null. Validator `check_ceiling` rejects any deviation (`receipt-ceiling-violated`). Retro-frontend series recorded under `not_measured` with reason. `docs/verification.md` (Phase 41 section) restates ceiling, "not a gate and carries no speed verdict", realtime ratio ~0.13 as context only. |
| 4 | Follow-on perf work recorded with promote-or-defer evidence, not started | VERIFIED | Receipt `followon` items each carry evidence, promote_when, defer_because and `started: false`; docs/verification.md "Follow-on, not started" section; 41-03-SUMMARY records the same. No speed gate/threshold added. |

**Score:** 4/4 (no behavior-dependent truth left unexercised; the stop-recorder behavior is exercised by the control-stop run and the unit tests).

## Requirements Coverage

| Requirement | Status | Evidence |
|---|---|---|
| WIT-04 | SATISFIED | Truth 2 (stops recorded with cause; BIOS-none stop to owner decision, exit 3; real run had none) |
| MEAS-01 | SATISFIED | Truths 1, 1b |
| MEAS-02 | SATISFIED | Truths 3, 4 |

No orphaned requirements (REQUIREMENTS.md maps WIT-04, MEAS-01, MEAS-02 only to Phase 41).

## Repository checks

| Check | Result |
|---|---|
| Owner-pinned files vs main | Unchanged. Changed non-planning files: `docs/verification.md`, `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py`, `tests/witness/rkanoid_measure.c`, `tests/ci_gates.cmake` (+8, one `gates.phase41.measure.unit` registration), `tests/diagnostics.cmake` (+5, the `rkanoid_measure` target), `tests/inventory/ci.txt` (+1 sorted row, `sort -c` passes). |
| `phase37_arm.py preflight` | ok; 10 owner files checked |
| Unit module (`python3 -B -m unittest test_phase41_measure`, in tests/gates) | 93 tests OK |
| `cmake --workflow --preset ci` (run after review fixes) | exit 0; 1293/1293 tests passed incl. `gates.phase41.measure.unit` and hygiene; inventory.junit: expected 1293, ran 567, skipped 726 (allowed 726, arm toolchain absent). Wall time 3:12 total (635.7 s user). |
| Stray files | `git status`: only untracked `.planning/sessions/`; no `tests/gates/__pycache__` |
| `.planning/STATE.md`, `REQUIREMENTS.md`, `ROADMAP.md` | symlinks into `workstreams/arkanoid-gameplay-witness/` |
| Home paths | none in this report |

## Anti-Patterns / Gaps

None blocking. Note for the reader: the 726 skipped inventory tests are arm-toolchain-dependent and allowed by the inventory; the real measurement receipt lives in ignored `private/` storage, so it is local-only evidence (documented, validated by `validate --require-files` locally and not in hosted CI).

## Human Verification

None required.

_Verifier: Claude (gsd-verifier)_
