---
gsd_state_version: "1.0"
milestone: v11.0
milestone_name: GBA Runtime Performance
current_phase: 36
current_phase_name: Sampled Bottleneck and Targeted Change
current_plan: N/A
status: verifying
stopped_at: Completed 36-01-PLAN.md
last_updated: "2026-12-04T21:15:55.952Z"
last_activity: 2026-12-04
last_activity_desc: Phase 35 complete, transitioned to Phase 36
state_head: ff6b6d573c5a2c28db589309e60b792f466c6ec5
progress:
  total_phases: 3
  completed_phases: 1
  total_plans: 2
  completed_plans: 2
  percent: 33
---

# Project State

## Current Position

Current Plan: Not started
Total Plans in Phase: 1

Phase: 36 (Sampled Bottleneck and Targeted Change) — READY TO EXECUTE
Plan: 1 of 1
Status: Phase complete — ready for verification
Last activity: 2026-12-04 — Phase 35 complete, transitioned to Phase 36
Progress: [███░░░░░░░] 33%


## Progress

**Phases Complete:** 1
**Current Plan:** 1 of 1

## Session Continuity

**Last session:** 2026-12-04T21:14:22.087Z
**Stopped At:** Completed 36-01-PLAN.md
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

- Phase 36 metadata commit could not stage files because the sandbox denied creation of .git/index.lock (Operation not permitted); the executor did not retry per SDK staging-failure guidance.
