---
gsd_state_version: "1.0"
milestone: v14.0
milestone_name: BIOS-Less Service Path
current_phase: 45
current_phase_name: Authority, Service Identity, and Profile Contract
status: executing
stopped_at: Completed 45-01-PLAN.md
last_updated: "2026-12-09T04:31:57.992Z"
last_activity: 2026-12-08
last_activity_desc: Phase 45 execution started
state_head: c6cdf48e8e5ce3e29b40eba72229066467432dd8
progress:
  total_phases: 5
  completed_phases: 0
  total_plans: 4
  completed_plans: 1
  percent: 0
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-12-08)

**Core value:** A fresh Gamebloke instance, given a named GBA profile, content, and
timed logical input, produces deterministic, observable, evidence-backed machine
behavior — and every result says exactly what it proves and what it does not.
**Current focus:** Phase 45 — Authority, Service Identity, and Profile Contract

## Current Position

Phase: 45 (Authority, Service Identity, and Profile Contract) — EXECUTING
Plan: 2 of 4
Status: Ready to execute
Last activity: 2026-12-08 — Phase 45 execution started

Progress: [░░░░░░░░░░] 0%

## Performance Metrics

**Velocity:** No plans completed yet (milestone starting).
**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 45 P01 | 2min | 3 tasks | 6 files |

## Blockers/Concerns

- **G4 owner gate — RESOLVED 2026-12-08:** the owner authorized S1 (original,
  specification-based HLE for `cpuset` and the `agb-hle` profile). The gate was
  `blocking-human`; the decision record is committed before implementation.
- **SWI 0x0B identity** is secondary-source-qualified (GBATEK + GBA BIOS
  Reference); the primary AGB System Call Reference remains unlocated. Label the
  identity as such, not primary-source-confirmed.
- **Rights:** no Nintendo BIOS bytes, no BIOS file, no save access, and no
  private content in public CI. The Golden Sun replay stays local/private.

## Accumulated Context

### Decisions

- v14.0 scope: opt-in `agb-hle` profile, closed specification-based HLE registry
  (`cpuset` first), semantic and refusal tests in public CI, one owner-authorized
  local Golden Sun replay advancing past SWI 0x0B. See
  `.planning/research/V14.0-MILESTONE-SCOPE.md`.
- [Phase 45]: Phase 45 records use phase-specific schemas and an ordered-key hermetic gate (gates.phase45.records.unit); the G4 record is committed before the identity record and the gate.

### Pending Todos

None yet.

## Session Continuity

Last session: 2026-12-09T04:31:57.977Z
Stopped at: Completed 45-01-PLAN.md
Resume file: None
