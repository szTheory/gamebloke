---
gsd_state_version: "1.0"
milestone: v14.0
milestone_name: BIOS-Less Service Path
current_phase: 45
current_phase_name: Authority, Service Identity, and Profile Contract
status: "Ready to execute (G4 authorized S1 by owner 2026-12-08)"
stopped_at: Phase 45 planned; ready to execute 4 plans.
last_updated: "2026-12-09T04:24:22.935Z"
last_activity: 2026-12-08
last_activity_desc: Phase 45 planning complete
state_head: e667187d59c008b40e08ef6b32edcfb8cbe116e5
progress:
  total_phases: 5
  completed_phases: 0
  total_plans: 4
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

Phase: 45 (Authority, Service Identity, and Profile Contract) — READY TO EXECUTE
Plan: 4 plans across 4 waves
Status: Ready to execute (G4 authorized S1 by owner 2026-12-08)
Last activity: 2026-12-08 — Phase 45 planning complete

Progress: [░░░░░░░░░░] 0%

## Performance Metrics

**Velocity:** No plans completed yet (milestone starting).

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

### Pending Todos

None yet.

## Session Continuity

Last session: 2026-12-08
Stopped at: Phase 45 planned; ready to execute 4 plans.
Resume file: None
