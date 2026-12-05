---
phase: 40-semantic-menu-to-gameplay-witness
fixed_at: 2026-12-05T00:00:00Z
review_path: .planning/workstreams/arkanoid-gameplay-witness/phases/40-semantic-menu-to-gameplay-witness/40-REVIEW.md
iteration: 1
findings_in_scope: 5
fixed: 5
skipped: 0
status: all_fixed
---

# Phase 40: Code Review Fix Report

Scope: WR-01, WR-02, WR-03, IN-01, IN-03. IN-02 and IN-04 were skipped by instruction.
Verification ran in the main checkout (no worktree), preset `diagnostics-arm`.

## Fixed

- WR-01 (2f35375, requires human verification as a logic change): both
  `witness_evaluate_transition` and `witness_evaluate_control` now call
  `witness_check_sample_point`: deadline must equal `epoch*280896+197384` and
  `0 <= cycle-deadline <= WITNESS_SAMPLE_CYCLE_TOLERANCE`, else
  `FAIL sample-point-drift:EPOCH`. Controls: uniform drift (+1, -264) in both
  judges, cycle at/past tolerance, cycle before deadline, and a case showing the
  cross-variant comparison alone cannot see a uniform drift. The real gate still
  passes, so real driver samples meet the bound.
- WR-03: `WITNESS_WORKER_BUDGET` 90 s with `witness_clamp_timeout` (oracle) and
  `witness_timeout` (gate); every worker child TIMEOUT is clamped to the
  remaining budget, exhaustion fails as `worker-budget-exhausted` with the stage
  and checks_not_run line. Supervisor stays 100 s, CTest TIMEOUT stays 120, so no
  registration or `tests/inventory/diagnostics-arm.txt` change. Controls: clamp
  arithmetic, budget below supervisor limit, and a static guard that no
  unclamped child TIMEOUT remains.
- WR-02: removed the by-construction `source` directory check. `ctl_gate` now
  requires the gate's own `stage=toolchain checks_not_run=...source,patch,build`
  line and the three cases are counted. Header no longer claims fully offline.
- IN-01: stale receipt deleted at worker start; redundant EXISTS check removed.
  Control runs the gate against a scratch BIN holding a stale receipt.
- IN-03: shift direction chosen to stay inside IWRAM, with a named
  `negative-control-address-out-of-range` failure.

Commits for WR-02, WR-03, IN-01 and IN-03 share one commit (they edit the same
two files); WR-01 and the clamp helper share the first commit.

## Measured

`ctest -R '^homebrew\.rkanoid\.witness'`: witness 16.92 s, witness-controls
0.34 s, both passed. `sh scripts/hygiene.sh --tree`: ok. Owner-pinned files:
no diff against the merge base.

## Skipped

IN-02, IN-04 (by instruction).
