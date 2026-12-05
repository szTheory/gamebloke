---
phase: 40-semantic-menu-to-gameplay-witness
verified: 2026-12-05T00:00:00Z
status: passed
score: 4/4 must-haves verified
covered_files:
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/40-semantic-menu-to-gameplay-witness/40-01-PLAN.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/40-semantic-menu-to-gameplay-witness/40-01-SUMMARY.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/40-semantic-menu-to-gameplay-witness/40-02-PLAN.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/40-semantic-menu-to-gameplay-witness/40-02-SUMMARY.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/40-semantic-menu-to-gameplay-witness/40-03-PLAN.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/40-semantic-menu-to-gameplay-witness/40-03-SUMMARY.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/40-semantic-menu-to-gameplay-witness/40-04-PLAN.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/40-semantic-menu-to-gameplay-witness/40-04-SUMMARY.md"
  - "docs/verification.md"
  - "tests/diagnostics.cmake"
  - "tests/gates/rkanoid_witness.cmake"
  - "tests/gates/rkanoid_witness_controls.cmake"
  - "tests/gates/rkanoid_witness_oracle.cmake"
  - "tests/inventory/diagnostics-arm.txt"
  - "tests/witness/rkanoid-witness-facts.txt"
  - "tests/witness/rkanoid_witness.c"
covered_digest: "v4:sha256:5f3c311a0ea997b9e1bb5a9666ac23a463d062113c8e93e5dc51e66c7b8c60ce"
behavior_unverified: 0
---

# Phase 40: Semantic Menu-to-Gameplay Witness Verification Report

**Phase Goal:** Show, with a source-grounded oracle, that timed input moves the patched fixture from menu to an in-game state, and that without it the menu stays.
**Status:** passed
**Re-verification:** No (initial verification, after code-review fixes 2f35375 and ced9632)

## Goal Achievement

| # | Truth (roadmap SC) | Status | Evidence |
|---|---|---|---|
| 1 | Oracle observable traced to pinned source (or labeled fallback) | VERIFIED | `tests/witness/rkanoid-witness-facts.txt` names source_commit, image and patch digests, `gBlocks`, `C_Entry`/`RunMainMenu`/`RunGame`, START mask 8. The gate re-derives the addresses and return words from the built ELF with the locked `nm` and `objdump` (anchored, exactly-once regexes, range checks) and refuses on any mismatch with the facts file (`witness_check_facts`). Receipt label is "direct state oracle". |
| 2 | Fresh state, timed schedule reaches IN_GAME within the cycle bound with a valid frame | VERIFIED | Real gate run: schedule `0:0,1100000:8,...` classified by `witness_evaluate_transition`: MENU observed before the press, first IN_GAME epoch at or below bound 8, at least 3 stable samples, `capture_state==2` required for every sample, per-sample deadline and cycle checked against the oracle constants (WR-01 fix). |
| 3 | No-transition control stays MENU; fresh replay reproduces oracle result and frame digest | VERIFIED | Control A (no input) and B (wrong button) must be MENU at every sample with the same sampling; replay in a fresh process must be byte-identical on stdout and per-field (ram_sha256, frame_sha256), with first IN_GAME epoch and cycle equal. |
| 4 | Both runs in CTest with oracle as pass/fail gate | VERIFIED | `homebrew.rkanoid.witness` (TIMEOUT 120) and `homebrew.rkanoid.witness-controls` (TIMEOUT 60) registered in the diagnostics-arm admitted Release group; DISABLED elsewhere (confirmed in a Debug configure). Both pass. |
| 5 | Claim ceiling respected | VERIFIED | See ceiling section. |

**Score:** 4/4 roadmap criteria (plus ceiling) verified; 0 behavior-unverified.

## Independent Runs (not taken from SUMMARY)

| Check | Result |
|---|---|
| `cmake --preset diagnostics-arm`; build `rkanoid_witness` | configure 0; target up to date |
| `ctest -R '^homebrew\.rkanoid\.witness'` | 2/2 passed (witness 15.8 s, controls 0.37 s) |
| Debug configure inventory compare (scratch binary dir) | `diagnostic-registration.txt` equals `tests/inventory/diagnostics-arm.txt` exactly; both witness tests present and DISABLED=True |
| `sh scripts/hygiene.sh --tree` | ok (886 files) |
| Owner-pinned files vs merge-base (CMakeLists.txt, contract_case.cmake, phase35_benchmark.py, phase36_profile.py, homebrew_rkanoid.cmake) | no diff |
| `cmake --workflow --preset ci` (full local, after fix commits) | exit 0, 1292/1292 passed (some environment-skipped as designed) |
| After removing only `build/diagnostics-arm` and `build/phase37-arm`: `python3 -B tests/gates/phase37_arm.py lane --receipt build/phase37-arm/arm-lane.json` | exit 0, clean rebuild, ctest 126.9 s, total 141.6 s, receipt written; the witness receipt file was produced by the lane's run |

Working tree after all runs: only the pre-existing untracked `.planning/sessions/`.

## Negative-Control Inspection

- Gate negatives (bound-one-frame-short, short-press, wrong-bit, corrupted-replay-input, wrong-state-address, corrupted-image) each require a specific reason regex through `witness_negative`; a PASS or a different reason fails the gate, so none can pass by failing for an unrelated cause. Corrupted image requires exit 1 with `image-sha-mismatch` and empty stdout. The shifted-address control is kept in IWRAM so it cannot fail on argument refusal.
- Controls A and B require the same deadlines and cycles within a documented 64-cycle tolerance, and each sample's deadline/cycle is checked against the oracle formula (guards a uniform driver drift that cross-comparison cannot see).
- Offline controls cover synthetic mutated transcripts with exact reason names, toolchain and tool-missing failures (checked to stop at the toolchain stage with source/patch/build not run), stale-receipt deletion, and a worker budget (90 s) below the supervisor limit (100 s) with a static guard against unclamped TIMEOUTs.
- Minor, non-blocking: the wrong-state-address control accepts the broad class `anomalous-sample`; it still pins a specific reason and cannot pass, so this is acceptable.

## Claim Ceiling

`docs/verification.md` section "Claim ceiling" limits the claim to the patched fast-boot build, BIOS-none, ROM-only, headless, one host, "in-game entry state observed", and explicitly disclaims compatibility, playability, original boot or splash timing, audio, real-time speed, RetroArch/controller behavior and gameplay correctness. The gate's own status line and receipt repeat the ceiling. No frame digest or transition cycle is pinned in the repo. No overclaim found.

## Leakage Check

- No home-path strings in tracked non-planning files (`scripts/hygiene.sh` pattern definitions only); hygiene tree is ok.
- Phase diff adds no upstream rkanoid source; only derived facts (names, addresses, masks, digests) are tracked in `tests/witness/rkanoid-witness-facts.txt`. Fetched source lives only in the supervised scratch deleted on exit; receipt is under the ignored build directory.

## Requirements Coverage

| Requirement | Plans | REQUIREMENTS.md | Status |
|---|---|---|---|
| WIT-01 | 40-01, 40-02, 40-04 | Complete, mapped to Phase 40 | SATISFIED |
| WIT-02 | 40-01, 40-03, 40-04 | Complete, mapped to Phase 40 | SATISFIED |
| WIT-03 | 40-02, 40-03, 40-04 | Complete, mapped to Phase 40 | SATISFIED |

No orphaned requirements: WIT-04 maps to Phase 41, MEAS-01 is later. All three IDs are accounted for.

## Anti-Patterns

No TBD/FIXME/XXX debt markers or stubs found in the phase files by inspection of the gate, oracle, driver and controls. Review findings WR-01, WR-02, WR-03, IN-01, IN-03 were fixed and re-verified by the runs above; IN-02 and IN-04 were skipped by instruction (informational).

## Residual Notes (non-blocking)

- The linux-x64 locked toolchain is assumed to ship `nm` and `objdump`; a difference fails visibly (`locked-toolchain-tool-missing`) and is documented as an open limit. Verification here ran on one macOS arm64 host.
- The witness needs the locked toolchain and network access to the pinned source host; it ran successfully here.

## Gaps Summary

None. Phase goal achieved.
