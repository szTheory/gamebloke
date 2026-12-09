---
gsd_state_version: "1.0"
milestone: v14.0
milestone_name: BIOS-Less Service Path
current_phase: 45
current_phase_name: Authority, Service Identity, and Profile Contract
status: "Ready to plan (gate: G4 owner decision, blocking-human)"
stopped_at: Roadmap created; awaiting the G4 owner decision to gate Phase 45.
last_updated: "2026-12-09T00:30:25.157Z"
last_activity: 2026-12-08
state_head: 46136dbeaf11e46b7fcdc8639dfabda0aa99eb1b
progress:
  total_phases: 5
  completed_phases: 0
  total_plans: 0
  completed_plans: 0
  percent: 0
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-12-08)

**Core value:** A fresh Gamebloke instance, given a named GBA profile, content, and
timed logical input, produces deterministic, observable, evidence-backed machine
behavior — and every result says exactly what it proves and what it does not.
**Current focus:** v14.0 BIOS-Less Service Path — Phase 45 (Authority, Service
Identity, and Profile Contract)

## Current Position

Phase: 45 (1 of 5) — Authority, Service Identity, and Profile Contract
Plan: —
Status: Ready to plan (gate: G4 owner decision, blocking-human)
Last activity: 2026-12-08

Progress: [░░░░░░░░░░] 0%

## Performance Metrics

**Velocity:** No plans completed yet (milestone starting).

## Blockers/Concerns

- **G4 owner gate (Phase 45, `blocking-human`):** authorize authored `hle:cpuset`
  HLE and the `agb-hle` profile. No implementation may start before the decision
  is recorded.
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

### Pending Todos

None yet.

## Session Continuity

Last session: 2026-12-08
Stopped at: Roadmap created; awaiting the G4 owner decision to gate Phase 45.
Resume file: None
