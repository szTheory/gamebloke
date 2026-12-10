---
phase: 49
review: 49-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: fixed
    title: "Overclaim detection false negatives"
  - id: WR-02
    severity: warning
    disposition: fixed
    title: "Negated non-claim falsely flagged"
  - id: WR-03
    severity: warning
    disposition: fixed
    title: "Close-out commit attribution"
  - id: IN-01
    severity: info
    disposition: fixed
    title: "ci skip count omitted"
  - id: IN-02
    severity: info
    disposition: skipped
    title: "No phase49 hygiene routing control"
  - id: IN-03
    severity: info
    disposition: fixed
    title: "--docs replaced defaults"
  - id: IN-04
    severity: info
    disposition: fixed
    title: "Missing profile schema/not-object controls"
  - id: IN-05
    severity: info
    disposition: fixed
    title: "Working-tree vs milestone-range profile check"
open: 0
total: 8
recorded: 2026-12-09T23:00:00Z
---

# Phase 49: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | fixed | tightened overclaim patterns (255eaea0) |
| WR-02 | warning | fixed | clause-scoped negation guard (255eaea0) |
| WR-03 | warning | fixed | per-workflow commits (69f972d5) |
| IN-01 | info | fixed | ci skip count (2d15dcf0) |
| IN-02 | info | skipped | needs new inventory rows and a fresh lane count; follow-up |
| IN-03 | info | fixed | additive --docs (bfa21ae8) |
| IN-04 | info | fixed | schema/not-object controls (8ff605a4) |
| IN-05 | info | fixed | milestone-range check (2df89047) |

Dispositions: `open`, `fixed`, `skipped`, `deferred`. 0 open.
