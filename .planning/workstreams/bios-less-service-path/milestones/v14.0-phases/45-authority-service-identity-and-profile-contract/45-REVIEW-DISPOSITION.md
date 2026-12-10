---
phase: 45
review: 45-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: open
    title: "Evidence-ceiling equivalence rule still laundered by non-`and` coordination (residual of WR-01)"
  - id: IN-01
    severity: info
    disposition: open
    title: "`doc-hle-mismatch` bounds only the pinned sentence (residual scope of WR-03)"
  - id: IN-02
    severity: info
    disposition: open
    title: "Runner structural skip accepts invalid escapes the strict loader rejects"
  - id: IN-03
    severity: info
    disposition: open
    title: "No runner-side negative control for the 256-byte provider bound (carry-over of prior IN-01)"
  - id: IN-04
    severity: info
    disposition: open
    title: "Non-string `hle.services` entry reports the wrong defect (carry-over of prior IN-02)"
open: 5
total: 5
recorded: 2026-12-09T07:00:00Z
---

# Phase 45: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | open | residual after 3 fix iterations; parser-only edge case in the evidence-ceiling validator |
| IN-01 | info | open | residual scope of WR-03; out of fix scope |
| IN-02 | info | open | pre-existing reader leniency; benign direction |
| IN-03 | info | open | test-coverage gap; behavior correct |
| IN-04 | info | open | diagnostic wording |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
