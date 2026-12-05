# Phase 38 source coverage audit

Sources: GOAL and success criteria (ROADMAP Phase 38), REQ (PERF-04, PERF-05), RESEARCH (none exists for Phase 38; the audit and 38-CONTEXT supersede it), CONTEXT (D-01..D-09; deferred list excluded).

| Source | Item | Covered by |
|---|---|---|
| GOAL | Canonical PERF-05 command runs regardless of unrelated owner edits to AGENTS.md | 38-01 T1, 38-03 T2 |
| GOAL | Verified PERF-04 candidate landed in tracked source | 38-02 T1, T3 |
| GOAL | Receipts and review cover the final driver | 38-03 T1, T2 |
| SC1 | verify-phase37-fast.sh passes on dirty tree, AGENTS.md drift recorded, CMakeLists.txt perturbation still refuses | 38-01 T1, T2 (negative control), 38-03 T2 (real run) |
| SC1 | "in a clean worktree of HEAD" | PARTIAL by design: 38-01 T3 shows the preflight refuses fast with clear messages; a clean checkout cannot run the route under D-01/D-03 (private/ gitignored, other owner build files are uncommitted edits). Flagged to the orchestrator. |
| SC2 | Seconds-fast preflight | 38-01 T1, T3 |
| SC3 | Patch applied, in place, refusal-postcondition test, full diagnostics-arm CTest | 38-02 T1-T3 |
| SC4 | Receipts record committed driver sha; 37-COMPARISON and 37-CI-DISPOSITION digests and wording; 37-REVIEW refreshed or superseded | 38-03 T1-T3 |
| SC5 | Path-scoped commits, owner files never staged or reverted | constraint in all three plans, acceptance criteria in each task |
| REQ | PERF-04 | 38-02, 38-03 |
| REQ | PERF-05 | 38-01, 38-03 |
| D-01 | Narrow, not re-pin; LIVE_UNCHECKED = {AGENTS.md}; receipt key set unchanged; owner_live_unchecked | 38-01 T1, T2 |
| D-02 | measure-cost AGENTS.md check | 38-01 T3 |
| D-03 | Preflight first in the script, clear messages | 38-01 T1, T3 |
| D-04 | Negative control, pure Python, not wired into CTest | 38-01 T2 |
| D-05 | Land patch, in-place advance, refusal test, reconstruct_pair still works | 38-02 T1-T3 |
| D-06 | Re-run fast after all driver edits; update digests and wording; full diagnostics-arm CTest | 38-03 T2, T3; CTest in 38-02 T3 |
| D-07 | One focused review of the final driver; supersede 37-REVIEW | 38-03 T1 |
| D-08 | Trust note; STATE.md body fix | 38-03 T3 |
| D-09 | Git hygiene | all plans |
| Deferred | CTest/ci.txt wiring, validate subcommand, hosted ARM run, fresh-clone private/, full VALIDATION/SECURITY | not planned; recorded as debt in 38-TRUST-NOTE (38-03 T3) |

Ordering note: 38-CONTEXT D-06/D-07 list receipts before review; the plans run the review first because a review fix to the driver would otherwise invalidate the regenerated receipt.

No unplanned items.
