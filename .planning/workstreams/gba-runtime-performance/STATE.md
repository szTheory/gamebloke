---
gsd_state_version: "1.0"
milestone: v11.0
milestone_name: GBA Runtime Performance
current_phase: 37
current_phase_name: Verified Improvement and CI Decision
current_plan: N/A
status: planning
stopped_at: Phase 36 security closeout complete; ready to discuss Phase 37
last_updated: "2026-12-04T22:46:33.729Z"
last_activity: 2026-12-04
last_activity_desc: Phase 36 complete, transitioned to Phase 37
state_head: 06c3d0ed9148a7b8ef4baa9dfceec97386f25f4a
progress:
  total_phases: 3
  completed_phases: 2
  total_plans: 2
  completed_plans: 2
  percent: 67
---

# Project State

## Current Position

Current Plan: Not started
Total Plans in Phase: 1

Phase: 37 — Verified Improvement and CI Decision
Plan: 1 of 1
Status: Ready to plan
Last activity: 2026-12-04 — Phase 36 complete, transitioned to Phase 37
Progress: [███████░░░] 67%


## Progress

**Phases Complete:** 2
**Current Plan:** 1 of 1

## Session Continuity

**Last session:** 2026-12-04T22:38:13.678Z
**Stopped At:** Phase 36 security closeout complete; ready to discuss Phase 37
**Resume File:** None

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
