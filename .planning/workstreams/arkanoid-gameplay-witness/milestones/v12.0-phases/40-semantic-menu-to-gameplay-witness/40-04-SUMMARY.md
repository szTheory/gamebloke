---
phase: 40-semantic-menu-to-gameplay-witness
plan: 04
subsystem: testing
tags: [witness, rkanoid, docs, final-gate, arm-lane, cost]
requires: [40-03]
provides:
  - docs/verification.md section "Arkanoid menu-to-game witness" (claim ceiling, oracle, constants, controls, run steps, trust note)
  - FINAL GATE evidence: full ci workflow and exact hosted arm lane command, both green
affects: [41]
tech-stack:
  added: []
  patterns: [documentation states the claim ceiling once]
key-files:
  created: []
  modified:
    - docs/verification.md
key-decisions:
  - "Cost addition about 15.6 s locally (under the 30 s guard); no work moved, no CI job or workflow file changed"
status: complete
commits: 1
plan_head_before: 2ed4cec8023da6545702f04a64d285b48fc0912a
plan_head_after: 8e4e0b2358cb6ac614df8e6ac366e04ea2cfd888
actuals:
  tokens: 5000
  tasks: 3
  commits: 1
requirements-completed: [WIT-01, WIT-02, WIT-03]
---

# Phase 40 Plan 04: Docs, acceptance checks and FINAL GATE Summary

The witness is documented with its claim ceiling ("in-game entry state observed", patched fast-boot build, BIOS-none, headless, nothing more), and the full local ci workflow and the exact hosted arm lane command both pass with the new rows in the inventory.

## Task 1: documentation (commit 8e4e0b2)

Appended `## Arkanoid menu-to-game witness` to `docs/verification.md` (seven parts: tests, claim ceiling, oracle, schedule and bound including the stability rule verbatim, controls and negatives with replay policy, how to run, trust note, open limits). All acceptance greps hit exactly once or more; no home path or email; `hygiene: ok (883 files)`.

## Task 2: cheap checks (no file change)

- `LC_ALL=C sort -c tests/inventory/diagnostics-arm.txt` ok; both witness rows present (lines 553, 554).
- Owner-pinned files (CMakeLists.txt, contract_case.cmake, phase35_benchmark.py, phase36_profile.py, homebrew_rkanoid.cmake) byte-identical to the merge-base with main.
- Debug configure of the diagnostics-arm preset exits 0 and `diagnostic-registration.txt` lists both witness names (DISABLED pattern confirmed); scratch dir removed.
- Phase 37 preflight: `phase37-arm: preflight ok; 10 owner files checked; live-unchecked: AGENTS.md live differs, tests/inventory/ci.txt live differs` (exit 0; the live-unchecked note is the existing preflight reporting, not a refusal).
- Cleanliness: zero homebrew-rkanoid / rkanoid-witness-controls / witness-spike entries under build/diagnostics-arm; guard mutation (created `build/diagnostics-arm/homebrew-rkanoid-x`) printed 1, removed, back to 0; `git status --short` shows only the pre-existing `.planning/sessions/`; no pyc or __pycache__ under tests.

### Phase 41 hand-off

`ALLOWED_POST_MEASUREMENT` in `tests/gates/phase36_profile.py` (about lines 48 to 52) lists exactly `tests/diagnostics.cmake`, `tests/gates/homebrew_rkanoid.cmake` and `tests/gates/phase35_benchmark.py`. It does NOT list `tests/inventory/diagnostics-arm.txt`, the new `tests/witness/` files or the `tests/gates/rkanoid_witness*.cmake` files, so Phase 41 must account for those paths (and the two new arm inventory rows) when it re-validates measurement receipts. This phase does not edit the owner-pinned allow-list. Note also the preflight's `tests/inventory/ci.txt live differs` observation.

### Trust note

Fetched upstream source is untrusted input. It passed only the pinned blob-id importer (size and Git blob id per file, redirects refused), lived in supervised scratch that was removed, and only derived facts (names, addresses, masks, cycle constants) were committed.

## Task 3: FINAL GATE

Preconditions: locked toolchain check exit 0 (darwin-arm64), pinned source host reachable (exit 0). Not BLOCKED.

- `cmake --workflow --preset ci`: exit 0, 142 s. Inventory line: `inventory: expected 1292, ran 566, skipped 726 (allowed 726)` (1292 = 566 + 726). No inventory finding lines.
- `python3 -B tests/gates/phase37_arm.py lane --receipt build/phase37-arm/arm-lane.json` (after removing only build/diagnostics-arm and build/phase37-arm): exit 0, 143 s wall. Printed: `phase37-arm: characterization passed; no throughput threshold enabled` and `phase37-arm timing: setup=0.044s; configure=2.126s; build=12.171s; ctest=127.663s; post=0.063s; postprocessing=0.063s; selection=0.054s; total=142.333s; guest_fps=7.258077832`.
- Post-step inventory line from the receipt (`stages.post.stdout_tail`): `arm-ok 555 555 0 0` meaning expected 555, ran 555, skipped 0 (allowed 0); exactly one line, no finding lines. Both new tests have clean junit testcases (no failure, error or skipped child).
- ci inventory guard mutation: deleted row 5 of a scratch copy of tests/inventory/ci.txt, ran scripts/check-junit.sh on the ci junit: printed `inventory: extra: api-v1-smoke`, exit 1; repo file untouched.

### Measured cost (D-06)

| test | local seconds |
|------|---------------|
| homebrew.rkanoid.witness | 15.36 |
| homebrew.rkanoid.witness-controls | 0.28 |
| sum added | 15.6 (reference: existing homebrew.rkanoid.gameplay 36.5 s this run, about 46 s earlier) |

The sum is under the 30 s guard. Dominated by the 8 driver runs plus import and cross build in the supervised scratch. Hosted estimate (2x local) = 31.3 s. Linux x64 arm job: 338 s slowest observed + 31.3 = 369.3 s against the 540 s timeout (margin 170.7 s). macOS arm ctest stage: 290 s + 31.3 = 321.3 s against the 450 s cap (margin 128.7 s). No new CI job, no workflow edit.

Assumption A1 (the linux-x64 locked toolchain archive ships nm and objdump) is NOT verified by this local run; only the hosted linux-x64 arm job verifies it, and a gap would fail visibly with `locked-toolchain-tool-missing`.

### Requirement mapping

- WIT-01: `homebrew.rkanoid.witness` (menu to in-game transition by the oracle, passing in the arm lane).
- WIT-02: `homebrew.rkanoid.witness` controls A and B stay MENU, and negatives, plus `homebrew.rkanoid.witness-controls`.
- WIT-03: `homebrew.rkanoid.witness` fresh replay (byte-identical, equal transition) and `homebrew.rkanoid.witness-controls`.

## Deviations from Plan

None - plan executed as written. Task 2 made no file change (checks only).

## Threat Flags

None.

## Self-Check: PASSED

docs/verification.md section present; commit 8e4e0b2 in HEAD; STATE.md and REQUIREMENTS.md still symlinks; `hygiene: ok`.
