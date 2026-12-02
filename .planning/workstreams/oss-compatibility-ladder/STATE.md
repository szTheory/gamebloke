---
gsd_state_version: "1.0"
milestone: v10.0
milestone_name: OSS and Homebrew Compatibility Ladder
current_phase: 33
current_phase_name: Targeted External Test Decision
current_plan: Not started
status: planning
stopped_at: Phase 32 verified and complete; ready to plan Phase 33
last_updated: "2026-12-02T23:52:24.674Z"
last_activity: 2026-12-02
last_activity_desc: Phase 32 recovery gates passed; Phase 33 is ready to plan.
state_head: 8377ea53f6dae97f291769b0ee92b3defb5c21e4
progress:
  total_phases: 4
  completed_phases: 2
  total_plans: 2
  completed_plans: 2
  percent: 50
---

# Project State

## Project Reference

See [Gamebloke's project record](../../PROJECT.md) (updated 2026-12-02) and the [v10.0 milestone context](MILESTONE-CONTEXT.md).

**Core value:** A fresh instance with a named GBA profile, content, and timed logical input produces deterministic, observable machine behavior with evidence for each claim.
**Current focus:** Plan Phase 33 — Targeted External Test Decision

## Current Position

Phase: 33 — Targeted External Test Decision
Current Plan: Not started
Total Plans in Phase: TBD
Status: Ready to plan
Last activity: 2026-12-02 — Phase 32 recovery gates passed; Phase 33 is ready to plan.

Progress: [█████░░░░░] 50%

## Performance Metrics

Plans completed: 2
Execution time: 29 minutes
Per-phase timings: [Phase 31 measured receipt](phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json)
**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 31 P01 | 13min | 3 tasks | 10 files |
| Phase 32 P01 | 16min | 2 tasks | 8 files |

## Accumulated Context

### Decisions

- On 2026-12-02 the owner selected source-built OSS/homebrew evidence until more cases reach diminishing returns. Each case must add distinct observable behavior or a distinct recurring failure class.
- Use the existing headless `agb` direct-start, BIOS-none, ROM-only profile. Commercial content, BIOS files and implementation, save access, and RetroArch GUI are outside this workstream.
- Start with modern rkanoid at its measured evidence ceiling. Solar Guard is the first conditional second title. An individually selected Microjam game is the fallback. A new external test needs a named, uncovered behavior.
- Judge fixture value against measured setup, build and test cost. Keep missing results, refusals and deferrals visible with zero fixture passes.
- [Phase 31]: Retain pinned modern rkanoid and its offline admission control in the existing ARM lane. Claim patched input-to-video and replay only.
- [Phase 32 documented deferral](phases/32-genre-distinct-homebrew/32-HOMEBREW-DECISION.json): Solar Guard remains deferred because of unresolved sample terms and unpinned build inputs; Ghost Capture remains deferred because its framework accesses SRAM before game selection. No source import, build, ROM generation, guest run or scenario, semantic control or byte output check was performed. Reopen Solar Guard only after sample terms are resolved or a route-preserving removal is reviewed, pinned inputs are recorded and matching clean builds are produced. Reopen Ghost Capture only with a reviewed no-SRAM proof and deterministic setup that preserves grab semantics. The receipt records zero fixture passes and no CI registration.

### Pending Todos

None recorded.

### Blockers/Concerns

- rkanoid's title-menu-to-gameplay witness is absent. Phase 32 records the second homebrew route as deferred; Phase 33 remains conditional on a named uncovered behavior and useful evidence.
- Phase 32 verification passed (4/4 must-haves); Phase 33 is ready to plan. The [v9.0 Drill Dozer route](../drill-dozer-startup-route/ROADMAP.md) is independently blocked before launch. BIOS-stub authoring and replacement-BIOS use remain behind their separate owner gates.

## Deferred Items

See the [v2 requirements and scope boundaries](REQUIREMENTS.md).

## Session Continuity

Last session: 2026-12-02T23:24:12.973Z
Stopped at: Phase 32 verified and complete; ready to plan Phase 33
Resume file: None
Next: Plan Phase 33 within the `oss-compatibility-ladder` workstream.
