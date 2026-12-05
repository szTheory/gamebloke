---
phase: 39-gate-hardening
verified: 2026-12-05T18:00:00Z
status: passed
score: 4/4 must-haves verified
covered_files:
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/39-gate-hardening/39-01-PLAN.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/39-gate-hardening/39-01-SUMMARY.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/39-gate-hardening/39-02-PLAN.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/39-gate-hardening/39-02-SUMMARY.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/39-gate-hardening/39-03-PLAN.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/39-gate-hardening/39-03-SUMMARY.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/39-gate-hardening/39-04-PLAN.md"
  - ".planning/workstreams/arkanoid-gameplay-witness/phases/39-gate-hardening/39-04-SUMMARY.md"
  - "docs/verification.md"
  - "tests/ci_gates.cmake"
  - "tests/gates/phase37_arm.py"
  - "tests/gates/phase37_compare.py"
  - "tests/gates/python_gate_controls.py"
  - "tests/gates/test_phase37_arm.py"
  - "tests/gates/test_phase37_compare.py"
  - "tests/gates/test_phase37_fresh_clone.py"
  - "tests/gates/test_phase37_receipts.py"
  - "tests/inventory/ci.txt"
covered_digest: "v4:sha256:327362f4e4096406d368763e66457df7b7abe037933d24d89ed8d30d6cb9b62a"
behavior_unverified: 0
---

# Phase 39: Gate Hardening Verification Report

**Phase Goal:** Later gate scripts land inside CI, and gate evidence behaves predictably on a fresh clone.
**Verified:** 2026-12-05
**Status:** gaps_found
**Re-verification:** No, initial verification

## Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | SC1/GATE-01: ctest runs the Python gate unit tests, inventory lists them, broken gate fails the lane | VERIFIED | `cmake --preset ci` ok; `ctest -R '^gates\.'` runs 11 tests (4 unit, 6 nc, 1 pos) all passing; `grep -c gates\. tests/inventory/ci.txt` = 11. Negative controls (`gates.python.nc.*`) are mutation drivers that pass only if a mutated gate copy fails its named unit test. |
| 2 | SC2/GATE-02: `validate --kind fast/lane/cost` rejects malformed, stale-digest, wrong-schema receipts with negative controls | VERIFIED | `test_phase37_receipts` passes (part of 61 unit tests OK when run directly); review fixes WR-02/WR-03 (88f63d3, fba0c30) present with RED-first tests; `broken_validate_*` controls pass in ctest. |
| 3 | SC3/GATE-03: fresh clone without private/ yields exit 2 `private-evidence-missing` per dependent gate, tested | VERIFIED | `git clone --shared` probe in scratchpad (no private/, no build/): arm preflight/admitted/fast/measure-cost, compare preflight --self-test/collect/collect --smoke/ci-selector-check/validate, and `scripts/verify-phase37-fast.sh` all rc=2, stdout empty, stderr `private-evidence-missing`, "local-only" phrase present, no Traceback, no private/ or build/ created. `lane` stays guard-free (reaches its own receipt-path check, `unsafe-receipt-path`). Covered by test_phase37_fresh_clone. Scope is Phase 37 only per roadmap wording. |
| 4 | SC4: full local `cmake --workflow --preset ci` passes | FAILED | Workflow re-run: "99% tests passed, 1 tests failed out of 548"; `hygiene.tree` fails: `home-path: .../39-04-SUMMARY.md:82`. Reproduced alone with ctest. Introduced by the 39-04 SUMMARY written after the 135 s green run. |

**Score:** 3/4 truths verified

## Requirements Coverage

| Requirement | Plans | Status | Evidence |
|---|---|---|---|
| GATE-01 | 39-01, 39-04 | SATISFIED | truth 1 |
| GATE-02 | 39-03, 39-04 | SATISFIED | truth 2 |
| GATE-03 | 39-02, 39-04 | SATISFIED | truth 3; docs/verification.md documents `private-evidence-missing` |

All three IDs appear in REQUIREMENTS.md (marked Complete, Phase 39); no orphaned requirements.

## Re-run Checks

| Check | Result |
|---|---|
| `python3 -B -m unittest` arm/compare/fresh_clone/receipts | 61 tests OK |
| `cmake --preset ci` | ok |
| `ctest --test-dir build/ci -R '^gates\.'` | 11/11 pass |
| `sh scripts/verify-phase37-fast.sh` (main checkout, has private/) | completed ("canonical command completed in 157.665s"), admitted route passed |
| `cmake --workflow --preset ci` | FAIL, exit 8, hygiene.tree only |
| fresh-clone probe | as in truth 3 |

Not re-run: Phase 35/36 validators (recorded exclusion). Code review IN-01..IN-03 are untouched by design (info-level).

## Human note

39-REVIEW-FIX flags the WR-02 assumption "an empty retained-reports list is never legitimate" for a human check; non-blocking.

## Gaps Summary

One blocker, docs-only: the 39-04-SUMMARY.md deviation note quotes a home-path string that the repo's own hygiene.tree gate forbids, so the full ci workflow is red at HEAD. The code deliverables (GATE-01..03) are sound. Fix by rewording that line and re-running the workflow.

---

_Verified: 2026-12-05_
_Verifier: Claude (gsd-verifier)_


## Gap closure (orchestrator)

The single SC4 gap was a hygiene.tree home-path hit on report text (39-04-SUMMARY.md and this report). The wording was changed and `cmake --workflow --preset ci` was re-run at the fixed tree: exit 0, 137 s wall-clock, hygiene.tree passing, inventory line `expected 1292, ran 566, skipped 726 (allowed 726)`. Status updated to passed; fingerprint recomputed with `verification.fingerprint`.
