---
gsd_state_version: "1.0"
milestone: v11.0
milestone_name: GBA Runtime Performance
current_phase: 37
current_phase_name: Verified Improvement and CI Decision
current_plan: 2
status: verifying
stopped_at: Phase 37 plans 1-2 executed; PERF-04 verified, PERF-05 characterization-only; awaiting phase verification
last_updated: "2026-12-05T04:51:37.404Z"
last_activity: 2026-12-04
last_activity_desc: Phase 37 execution started
state_head: 4206a67d41bbb6fa4224eb200c7df87f8ca4336f
progress:
  total_phases: 3
  completed_phases: 2
  total_plans: 4
  completed_plans: 4
  percent: 67
---

# Project State

## Current Position

Current Plan: 2
Total Plans in Phase: 2

Phase: 37 (Verified Improvement and CI Decision) — EXECUTING
Plan: 2 of 2
Status: Phase complete — ready for verification
Last activity: 2026-12-04 — Phase 37 execution started
Progress: [███████░░░] 67%


## Progress

**Phases Complete:** 2
**Current Plan:** 2

## Session Continuity

**Last session:** 2026-12-05T03:48:02.797Z
**Stopped At:** Phase 37 plans 1-2 executed; PERF-04 verified, PERF-05 characterization-only; awaiting phase verification
**Resume File:** None (run /gsd-verify-work 37 or /gsd-execute-phase 37 to resume at the verification gate)

## Performance Metrics

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 35 P01 | 120min | 2 tasks | 5 files |
| Phase 36 P01 | 141 | 2 tasks | 4 files |
| Phase 37 P01 | 112min | 2 tasks | 7 files |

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
