---
gsd_state_version: "1.0"
milestone: v13.0
milestone_name: Session Measurement and In-Game Throughput
current_phase: 44
current_phase_name: Golden Sun Stop Attribution
current_plan: 13
status: Awaiting next milestone
stopped_at: Milestone v13.0 completed and archived
last_updated: "2026-12-06T19:00:00.000Z"
last_activity: 2026-12-06
last_activity_desc: Milestone v13.0 completed and archived
state_head: a4ace7df019915b3bf7c113b5c8cc617b77bd473
progress:
  total_phases: 3
  completed_phases: 3
  total_plans: 28
  completed_plans: 28
  percent: 100
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-12-05)

**Core value:** Deterministic, observable, evidence-backed machine behavior where every result says exactly what it proves and what it does not.
**Current focus:** Awaiting next milestone (v13.0 shipped 2026-12-06)

## Current Position

Phase: Milestone v13.0 complete
Plan: —
Status: Awaiting next milestone
Last activity: 2026-12-06 — Milestone v13.0 completed and archived

Progress: [██████████] 100% (phase 44: 13 of 13 plans; phase 43: 9 of 9; phase 42: 6 of 6)

## Progress

**Phases Complete:** 3 of 3
**Current Plan:** N/A

## Performance Metrics

**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 42 P01 | 25min | 2 tasks | 3 files |
| Phase 42 P02 | 20min | 2 tasks | 3 files |
| Phase 42 P04 | 30min | 2 tasks | 4 files |
| Phase 42 P05 | 25min | 1 tasks | 2 files |
| Phase 42 P06 | 20min | 2 tasks | 4 files |
| Phase 43 P01 | 40min | 2 tasks | 2 files |
| Phase 43 P02 | 45min | 3 tasks | 2 files |
| Phase 43 P03 | 20min | 2 tasks | 4 files |
| Phase 43 P04 | 40min | 2 tasks | 2 files |
| Phase 43 P06 | 30min | 3 tasks | 2 files |
| Phase 43 P07 | 90min | 3 tasks | 3 files |
| Phase 43 P08 | 60min | 3 tasks | 3 files |
| Phase 43 P09 | 45min | 3 tasks | 2 files |
| Phase 44 P01 | 25min | 2 tasks | 2 files |
| Phase 44 P02 | 40min | 3 tasks | 2 files |
| Phase 44 P03 | 15min | 2 tasks | 4 files |
| Phase 44 P04 | 35min | 3 tasks | 3 files |
| Phase 44 P05 | 55min | 3 tasks | 6 files |
| Phase 44 P06 | 70min | 2 tasks | 4 files |
| Phase 44 P07 | 75min | 2 tasks | 4 files |
| Phase 44 P09 | 10min | 2 tasks | 0 files |
| Phase 44 P13 | 20min | 2 tasks | 1 files |

## Accumulated Context

### Decisions

- [Owner 2026-12-05]: v13.0 is Libretro session metrics, an in-game profile with one bounded fix, and Golden Sun stop attribution.
- [Owner 2026-12-05]: BIOS/HLE authority (G4) stays deferred until the Golden Sun trace names the first SWI or stop.
- [Roadmap]: Three phases, 11/11 requirements mapped. Phase 43 stops with a recorded "no cheap win" if no leaf clears 20%; PROF-03 is conditional.
- [Roadmap]: Phase 43 depends on Phase 42 (session ratio is the baseline); Phase 44 is independent and local-only.
- [Phase 43-07]: memmove leaf fixed by copying only the live ppu_row_captures prefix when publishing a prepared time preview; kept on a verified gain (6 of 6 pairs, median 33.07 percent, this fixture, Darwin arm64 host class, Release core profile only).
- [Phase 43-08]: bzero leaf fixed by no longer zeroing the ignored ppu_row_captures tail of the time-preview candidate where it leaves through the assign helper (events and input_events tails stay zeroed); kept on a verified gain (6 of 6 pairs, median 52.16 percent, this fixture, Darwin arm64 host class, Release core profile only).
- [Phase 42]: [42-02] video_frame_ok maps to oracle capture_state 2/0: frame delivery, not capture completeness
- [Phase 42]: [42-04] offered_total counts frames offered for the first time (batch length minus carried backlog) so queued_end is the real queue backlog
- [Phase 43]: [43-06] PROF-03 triggered with only the planned leaves; compare result is a local characterization rule (median gain above baseline spread), no CI constant

- [Phase 43-09]: In-game profile documented in docs/verification.md from the tracked record (verdict promote, both leaves kept); hermetic DocsTests tie the section to 43-DECISION.md; phase gate green on a clean tree (diagnostics-arm, fast script, ci, hygiene; asan via the 43-08 container pass). Local-network flakiness in the pinned-source fetch caused transient witness failures, not a code issue.
- [Phase 44]: 44-02: render-record validates its own output before writing; Observations table is a pure function of the header
- [Phase 44]: 44-04: blocked record with rom_sha256 not-run renders the digest as omitted; header missing decision/status/gate refused as options-status
- [Phase 44]: 44-07: inspect-mismatch blocked records keep binary digest and toolchain not-run (container never started); validator relaxed accordingly

### Pending Todos

None.

### Blockers/Concerns

- G4 BIOS/HLE choice is a `blocking-human` owner gate (44-G4-OPTIONS.md, owner-pending); no BIOS or HLE code exists.
- Real-time target is unstated by the owner.
- Non-blocking v13.0 tech debt is listed in ROADMAP.md ("Open items carried from v13.0").

## Session Continuity

**Last session:** 2026-12-06T17:24:43.283Z
**Stopped At:** Milestone v13.0 completed and archived
**Resume File:** None

## Operator Next Steps

- Owner: read `phases/44-golden-sun-stop-attribution/44-G4-OPTIONS.md` and make the G4 BIOS/HLE decision (`blocking-human`).
- Start the next milestone with /gsd-new-milestone (refresh the rolling roadmap first).
- Optional housekeeping: /gsd-cleanup to archive phase directories 42-44.
