---
phase: 37-verified-improvement-and-ci-decision
fixed_at: 2026-12-05T03:27:23Z
review_path: .planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-REVIEW.md
iteration: 2
findings_in_scope: 1
fixed: 1
skipped: 0
status: all_fixed
verification_location: main checkout
---

# Phase 37: Code Review Fix Report

**Fixed at:** 2026-12-05T03:27:23Z  
**Source review:** `.planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-REVIEW.md`  
**Iteration:** 2

**Summary:**
- Findings in scope: 1
- Fixed: 1
- Skipped: 0

## Fixed Issue

### CR-01: Comparison route bypasses result-masking property validation

**Files modified:** `tests/gates/phase37_compare.py`, `tests/gates/test_phase37_compare.py`  
**Commit:** Not attempted per task instruction.  
**Applied fix:** `collect_route()` now previews the exact selected route using CTest JSON before execution, strictly validates the selected row and its properties, and retains the preview logs and hashes. `validate_route_records()` revalidates the retained preview, command, summary, and hashes. The unit tests alter retained preview properties for `WILL_FAIL`, `PASS_REGULAR_EXPRESSION`, `SKIP_REGULAR_EXPRESSION`, and `SKIP_RETURN_CODE`, update the matching digest, and confirm the production validator refuses them. Malformed and duplicate properties are also refused.

## Earlier Fixes

Iteration 1 fixed two findings that the follow-up review confirmed remain closed:

- Added `tests/gates/phase37_compare.py` to `TASK_FILES`, binding it into the after-cost overlay's exact path set and hashes.
- Hardened the ARM and CI comparison selectors against malformed properties and all four result/skip-masking properties, with production-validator negative controls.

Those changes remain in [phase37_arm.py](/Users/jon/projects/gamebloke/tests/gates/phase37_arm.py), [phase37_compare.py](/Users/jon/projects/gamebloke/tests/gates/phase37_compare.py), and [test_phase37_compare.py](/Users/jon/projects/gamebloke/tests/gates/test_phase37_compare.py).

## Verification

Ran in the main checkout:

- Python AST syntax parsing passed for `tests/gates/phase37_arm.py`, `tests/gates/phase37_compare.py`, and `tests/gates/test_phase37_compare.py`.
- `PYTHONDONTWRITEBYTECODE=1 python tests/gates/test_phase37_compare.py` passed all 8 unit tests, including the retained route-preview mutation controls.
- `PYTHONDONTWRITEBYTECODE=1 python tests/gates/phase37_arm.py self-test` passed.

No CTest, guest, benchmark, hosted workflow, or cost lane ran. The comparison CLI preflight self-test was not run because its implementation invokes Git operations, which this task prohibited. No Git command or commit was attempted.

---

_Fixed: 2026-12-05T03:27:23Z_  
_Fixer: the agent (gsd-code-fixer)_  
_Iteration: 2_

## Post-fix read-only review

Reviewed at 2026-12-05T03:31:59Z: confirmed the comparison route previews and validates the exact one-test selection before execution, and the retained validator rechecks its preview bytes, hashes, command identity, selected test, and masking/malformed properties. Both the CI selector and route selector reject all four result/skip-masking properties. No remaining issue was confirmed. No tests or other execution checks were run during this re-review.
