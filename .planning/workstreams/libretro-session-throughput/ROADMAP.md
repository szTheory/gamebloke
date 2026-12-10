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

Refreshed 2026-12-08 at the v13.0 close boundary. Scope detail and evidence are
in the [v14.0 scope note](../../research/V14.0-MILESTONE-SCOPE.md). Items are
recommendations until the owner confirms. Labels: [O] owner decision,
[R] recommendation, [U] unknown.

| Horizon | Option | Evidence to promote or defer |
|---|---|---|
| Immediate | **v14.0 BIOS-Less Service Path** [R] | Phase 44 named the first stop (Thumb SWI 0x0B, CpuSet, PC 0x08006864); the scope note supplies the semantics, profile, test, rights, and CI plan. G4 is the first phase gate. |
| Immediate (owner gate) | **G4 BIOS/HLE choice** [O: pending] | S1 authored `hle:cpuset` (recommended); S2 owner BIOS + profile (local-only oracle); S3 BIOS-free hardware floor (fallback); S4 stop. Nothing else promotes BIOS/HLE work. |
| Near term | BIOS-free hardware floor (S3) [R: fallback/complement] | Promote if G4 is declined, or after CpuSet as an independent conformance track. jsmolka + nba hw-test cases; local-only because of logo bytes; mGBA suite cannot run BIOS-free as shipped. |
| Near term | Post-fix performance re-profile [R] | Small parallel PR: re-profile the in-game workload after the two v13 fixes and refresh the stale 0.10–0.13x numbers; no threshold. Promote to a milestone only if the owner states a real-time target. |
| Near term | CI/validation housekeeping [R] | Separate PRs: lower `gates.phase44.trace.unit` to ~45 s; `/gsd-validate-phase 42`; review info items; docs ordering. Do not mix with HLE behavior. |
| Mid term | RetroArch presentation qualification [R] | After guest progress and a real-time target. Machine-checkable headless boundary in a pinned Linux container; owner `blocking-human` session for visible/audible/playability. |
| Mid term | License/release readiness [O] | Owner gate. The repo has no root LICENSE; publication and redistribution remain separate. |
| Long term | Bounded retail route (Golden Sun / Drill Dozer) [U] | Owner-approved host-enforced save denial and a G4 decision. |
| Long term | Save/backup media [U] | Promote only when evidence shows backup-region access. |
| Long term | Real-time performance milestone [R] | Promote when the owner states a target and the post-fix profile clears the 20% bar. |
| Long term | LibFuturo Player then Playstead [R] | After a real frontend session and settled persistence. |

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
| Hosted TIMEOUT recalibration | Recommendation, own PR | `gates.phase44.trace.unit` has TIMEOUT 60 against 27 s macOS / 8 s Linux; lower to ~45 s (1.5x observed) in a separate PR. The 585 s ARM stage cap is 1.77x the 330.5 s CTest stage and the 900 s job budget is 1.86x the 482.8 s total, so the 1.5x rule currently passes; re-measure before changing them. ASan (1.49x) and macOS build (1.39x) have little headroom. |
| Phase 42 VALIDATION.md still draft (NOT-VALIDATED) | Recommendation | Run `/gsd-validate-phase 42`; verification itself passed 4/4. |
| Open review info items (42 IN-01..04; 43 IN-01..06; 44 IN-01, IN-04, IN-05, IN-06) | Backlog | Promote individually if one causes a wrong result; none affects a verified claim. |
| Fixture-fetch network flakiness (8 s timeout on raw.githubusercontent.com) | Recommendation | Promote if a hosted run fails on it; consider fetch retry or a longer fetch-only timeout. |
| Native asan preset hangs on this host | Known; container lane used | Defer; the pinned container lane supplies the asan evidence. |
| Tooling: `state advance-plan` reports `plan_position_unreadable` | Known | STATE.md is hand-edited at close; report upstream if it persists. |
| `docs/verification.md` orders the Phase 43 section before Phase 42 | Cosmetic | Reorder in a docs pass. |
| `docs/research/NEXT-MILESTONE-COMPATIBILITY-SCOPE.md` says Libretro audio is discarded | Stale | The adapter implements audio callbacks; correct the note in the next docs pass. |
