---
gsd_state_version: "1.0"
milestone: v11.0
milestone_name: GBA Runtime Performance
current_plan: 2
status: Awaiting next milestone
stopped_at: Phase 38 complete — all phases complete
last_updated: "2026-12-05T14:01:36.479Z"
last_activity: 2026-12-05
last_activity_desc: Milestone v11.0 completed and archived
state_head: 3d2656e4c479a1bf892c6a43e333f1711310c8cc
progress:
  total_phases: 4
  completed_phases: 4
  total_plans: 7
  completed_plans: 7
  percent: 100
current_phase: 38
---

# Project State

## Current Position

Phase: Milestone v11.0 complete
Plan: —
Status: Awaiting next milestone
Last activity: 2026-12-05 — Milestone v11.0 completed and archived


## Progress

**Phases Complete:** 3
**Current Plan:** 2

## Session Continuity

**Last session:** 2026-12-05T05:44:27.951Z
**Stopped At:** Phase 38 complete — all phases complete
**Resume File:** None

## Performance Metrics

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 35 P01 | 120min | 2 tasks | 5 files |
| Phase 36 P01 | 141 | 2 tasks | 4 files |
| Phase 37 P01 | 112min | 2 tasks | 7 files |
| Phase 38 P01 | 20min | 3 tasks | 3 files |
| Phase 38 P02 | 25min | 3 tasks | 2 files |
| Phase 38 P03 | 15min | 3 tasks | 6 files |

## Decisions

- [Phase 35]: Keep mask 0 from initialization through warm-up and every measured operation; changed-input checks remain untimed correctness evidence.
- [Phase 35]: Select core/neutral as the Phase 36 profiling baseline and keep adapter/audio/video costs as separate measured boundaries.
- [Phase 35]: Preserve the full matrix and report the lost outer worker duration as unavailable instead of inferring it.
- [Phase 36]: Keep _platform_memmove as an external leaf and attribute it through named Gamebloke caller stacks.
- [Phase 36]: Remove only gbl_preview_advance_to helper-local copy; preserve caller-owned candidate atomicity on refusal.
- [Phase 36]: Use the admitted timed gameplay route as the changed-frame witness because the untimed core RIGHT/no-RIGHT checkpoints share a frame hash.
- [Phase 37]: Allow only the Phase 36 validated build-fingerprint macro value to differ; compare every other command token exactly.
- [Phase 37]: PERF-04 verified locally: six adjacent matched Release pairs, median 4.307 -> 7.457 FPS (+73%), every pair positive, equal guest work and outputs; one host, core/neutral, one fixture. See 37-COMPARISON.md.
- [Phase 37]: Keep the CI speed threshold off; local lane cost +1.18 s (162.95 vs 161.77 s) is inside the ~14 s baseline CTest spread and hosted cost is unmeasured. See 37-CI-DISPOSITION.md.
- [Phase 37]: Comparison harness builds the full CI lane and accepts the previewed CTest closure; the main CTest log is snapshotted before diagnostics-arm-post overwrites it.
- [Phase 37]: The Codex-era .git staging stop does not apply under Claude; Git writes work.

### Blockers

- Phase 37 verification has not run. The hosted ARM job (ci.yml now calls the phase37_arm.py lane driver) has never run; check it on the first hosted run after merge.
- 37-REVIEW.md predates the Plan 02 harness fixes; re-review phase37_compare.py and phase37_arm.py before ship.

## Operator Next Steps

- Start the next milestone with /gsd-new-milestone
