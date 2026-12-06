# Roadmap: Gamebloke

## Milestones

- ✅ **v12.0 Arkanoid Gameplay Witness** — Phases 39–41 (shipped 2026-12-05); [archive](../arkanoid-gameplay-witness/milestones/v12.0-ROADMAP.md)
- ✅ **v13.0 Session Measurement and In-Game Throughput** — Phases 42–44 (shipped 2026-12-06); [archive](milestones/v13.0-ROADMAP.md), [requirements](milestones/v13.0-REQUIREMENTS.md), [audit](milestones/v13.0-MILESTONE-AUDIT.md)

## Phases

<details>
<summary>✅ v13.0 Session Measurement and In-Game Throughput (Phases 42–44) — SHIPPED 2026-12-06</summary>

- [x] Phase 42: Libretro Session Instrumentation (6/6 plans) — completed 2026-12-05
- [x] Phase 43: In-Game Profile and Bounded Fix (9/9 plans) — completed 2026-12-06
- [x] Phase 44: Golden Sun Stop Attribution (13/13 plans) — completed 2026-12-06

</details>

## Rolling Horizon

Refreshed 2026-12-06 at v13.0 close (from the 2026-12-05 kickoff table); scope detail in the [v13 scope note](../../research/V13.0-MILESTONE-SCOPE.md). Items are recommendations until the owner confirms. Labels: [O] owner decision, [R] recommendation, [U] unknown.

| Horizon | Option | Evidence to promote or defer |
|---|---|---|
| Immediate | Next milestone selection (v13.0 shipped; refresh this table at kickoff). [R] | The v13.0 audit and the open owner items below. Claims so far are limited to the patched Arkanoid fixture, one host, BIOS-none, and the named Golden Sun trace; no playability, frontend, audio-quality, or hardware claim. |
| Immediate (owner gate) | G4 BIOS/HLE choice, `blocking-human`: read `44-G4-OPTIONS.md` (outcome class swi-stop, options S1-S4) and choose. [O: pending] | Phase 44 named the first stop: Thumb SWI 0x0b at 0x08006864, no backup-region access observed before it. Nothing else promotes BIOS/HLE work. |
| Near term | Real-time target and CI cost: hosted-runner variance study, then a speed threshold. [R] | Promote when Phase 42 reports a real-time ratio and Phase 43 either lands a fix or records "no cheap win", and the owner states a real-time requirement. Defer: no hosted variance evidence exists, so a threshold would be unfounded (PROF-04 keeps CI characterization-only). |
| Near term | BIOS-less SWI/HLE (G4) and backup media. [O: deferred] | Promote only after Phase 44 names the first SWI or stop and the owner chooses among the options in its decision note. Defer: the trace may show the stop is not a SWI, or that a save device is needed first. |
| Near term | BIOS-free test-ROM hardware floor (mGBA timer/DMA/IRQ suites, prefetch). [R: next candidate] | Promote if Phase 44 shows BIOS authority is not the next blocker, or the owner prefers rights-clean hardware evidence before BIOS work. Defer: needs rights review for each suite. |
| Mid term | RetroArch homebrew session qualification: host audio, input, pacing, build identity. [R] | Promote after Phase 42 shows the core's real-time ratio and Phase 43 closes. Audible output and playability are a `blocking-human` gate; the owner must be at the frontend boundary. |
| Mid term | License choice and release readiness (NOTICE/provenance audit, release checklist). [R] | Owner gate. Promote when the owner selects a license or a release target. |
| Long term | Bounded retail route (Drill Dozer v9 resume or Golden Sun). [U] | Owner-approved host-enforced save denial (`sandbox-exec` was refused) and a G4 decision. |
| Long term | LibFuturo Player then Playstead reuse, or continue the Libretro route. [R] | A contract gap spec only after a real frontend session exists and persistence is settled. |

### Carried follow-on items from v12.0 (2026-12-05)

Recommendations; none is started. Common bar: a leaf above about 20 percent of sampled time with same-runner repeatability.

| Item | Status | Promote or defer evidence |
|---|---|---|
| Capture-path cost | Superseded in part by Phase 43 | PCM capture costs about 17-20 percent of plain elapsed time; video hash capture is not separable. Promote only if the Phase 43 profile shows capture as a leaf above the bar. |
| Witness driver CPU stop reason (audit W4) | Recommendation, not started | Promote if a BIOS-none regression on the Phase 40 CI gate fails without a cause; Phase 44 may expose a reusable stop-reason path. |
| Oracle verdict in the measurement receipt (audit W5) | Recommendation, not started | Promote when a consumer needs the receipt to carry the verdict; Phase 42 validator already consumes the oracle for the session report. |

### Open items carried from v13.0 (2026-12-06)

Non-blocking tech debt from the [v13.0 audit](milestones/v13.0-MILESTONE-AUDIT.md); none is started.

| Item | Status | Promote or defer evidence |
|---|---|---|
| Hosted TIMEOUT and ARM job budget recalibration | Recommendation, own PR | `gates.phase44.trace.unit` has TIMEOUT 60 against about 20.8 s local; diagnostics ARM jobs ran 6m48s to 8m14s against the 585 s cap. Promote on the next hosted CI run; apply the 1.5x-observed rule. |
| Phase 42 VALIDATION.md still draft (NOT-VALIDATED) | Recommendation | Run `/gsd-validate-phase 42`; verification itself passed 4/4. |
| Open review info items (42 IN-01..04; 43 IN-01..06; 44 IN-01, IN-04, IN-05, IN-06) | Backlog | Promote individually if one causes a wrong result; none affects a verified claim. |
| Fixture-fetch network flakiness (8 s timeout on raw.githubusercontent.com) | Recommendation | Promote if a hosted run fails on it; consider fetch retry or a longer fetch-only timeout. |
| Native asan preset hangs on this host | Known; container lane used | Defer; the pinned container lane supplies the asan evidence. |
| Tooling: `state advance-plan` reports `plan_position_unreadable` | Known | STATE.md is hand-edited at close; report upstream if it persists. |
| `docs/verification.md` orders the Phase 43 section before Phase 42 | Cosmetic | Reorder in a docs pass. |
