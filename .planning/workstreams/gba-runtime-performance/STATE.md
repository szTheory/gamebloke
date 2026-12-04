---
gsd_state_version: "1.0"
milestone: v11.0
milestone_name: GBA Runtime Performance
current_phase: 37
current_phase_name: Verified Improvement and CI Decision
current_plan: N/A
status: executing
stopped_at: Phase 37 plans passed independent checker; ready to execute
last_updated: "2026-12-04T23:31:45.271Z"
last_activity: 2026-12-04
last_activity_desc: Phase 36 complete, transitioned to Phase 37
state_head: 5ebfbe726f7b48cd49538d1e5a3c44ea16100793
progress:
  total_phases: 3
  completed_phases: 2
  total_plans: 4
  completed_plans: 2
  percent: 50
---

# Project State

## Current Position

Current Plan: Not started
Total Plans in Phase: 2

Phase: 37 (Verified Improvement and CI Decision) — READY TO EXECUTE
Plan: 1 of 1
Status: Ready to execute
Last activity: 2026-12-04 — Phase 36 complete, transitioned to Phase 37
Progress: [█████░░░░░] 50%


## Progress

**Phases Complete:** 2
**Current Plan:** 1 of 1

## Session Continuity

**Last session:** 2026-12-04T23:31:45.239Z
**Stopped At:** Phase 37 plans passed independent checker; ready to execute
**Resume File:** .planning/workstreams/gba-runtime-performance/phases/37-verified-improvement-and-ci-decision/37-01-PLAN.md

## Performance Metrics

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 35 P01 | 120min | 2 tasks | 5 files |
| Phase 36 P01 | 141 | 2 tasks | 4 files |

## Decisions

- [Phase 35]: Keep mask 0 from initialization through warm-up and every measured operation; changed-input checks remain untimed correctness evidence.
- [Phase 35]: Select core/neutral as the Phase 36 profiling baseline and keep adapter/audio/video costs as separate measured boundaries.
- [Phase 35]: Preserve the full matrix and report the lost outer worker duration as unavailable instead of inferring it.
- [Phase 36]: Keep _platform_memmove as an external leaf and attribute it through named Gamebloke caller stacks.
- [Phase 36]: Remove only gbl_preview_advance_to helper-local copy; preserve caller-owned candidate atomicity on refusal.
- [Phase 36]: Use the admitted timed gameplay route as the changed-frame witness because the untimed core RIGHT/no-RIGHT checkpoints share a frame hash.

### Blockers
None
