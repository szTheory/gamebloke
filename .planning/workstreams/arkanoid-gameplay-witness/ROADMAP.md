# Roadmap: Gamebloke

## Milestones

- ✅ **v11.0 GBA Runtime Performance** — Phases 35–38 (shipped 2026-12-05); [archive](../gba-runtime-performance/ROADMAP.md)
- 🚧 **v12.0 Arkanoid Gameplay Witness** — Phases 39–41 (in progress)

## Phases

- [x] **Phase 39: Gate Hardening** — gate unit tests run in CI, receipts validate, fresh clones fail clearly (completed 2026-12-05)
- [x] **Phase 40: Semantic Menu-to-Gameplay Witness** — source-grounded oracle, timed transition, no-transition control (completed 2026-12-05)
- [x] **Phase 41: In-Game Measurement and Stop-Reason Triage** — matched Release remeasure, recorded stop reasons (completed 2026-12-05)

## Phase Details

### Phase 39: Gate Hardening
**Goal**: Later gate scripts land inside CI, and gate evidence behaves predictably on a fresh clone.
**Depends on**: Nothing (v11.0 shipped)
**Requirements**: GATE-01, GATE-02, GATE-03
**Success Criteria**:
1. `ctest` runs the Python gate unit tests and the CI inventory lists them; a deliberately broken gate fails the lane.
2. Each consumed receipt kind has a `validate` subcommand that rejects malformed, stale-digest, and wrong-schema receipts (negative controls pass).
3. A fresh clone without `private/` yields the documented "local-only evidence missing" result for each dependent Phase 37 gate (arm, compare, `verify-phase37-fast.sh`), tested; Phase 35/36 validators are out of scope.
4. The full local `cmake --workflow --preset ci` passes before the PR.

### Phase 40: Semantic Menu-to-Gameplay Witness
**Goal**: Show, with a source-grounded oracle, that timed input moves the patched fixture from menu to an in-game state, and that without it the menu stays.
**Depends on**: Phase 39
**Requirements**: WIT-01, WIT-02, WIT-03
**Success Criteria**:
1. The oracle's observable is traced to the pinned `rkanoid` source (or labeled as the weaker frame-sequence fallback).
2. From fresh state the timed schedule reaches the in-game state within the cycle bound and a valid frame.
3. The no-transition control stays in the menu; a fresh replay reproduces oracle result and frame digest.
4. Both runs run in CTest with the oracle as a pass/fail gate.

### Phase 41: In-Game Measurement and Stop-Reason Triage
**Goal**: Measure the exact in-game workload and record every stop reason with its cause and ceiling.
**Depends on**: Phase 40
**Requirements**: WIT-04, MEAS-01, MEAS-02
**Success Criteria**:
1. Matched-pair Release measurement of the in-game workload reports spread, guest-work equality, and capture separation.
2. Every stop, refusal, or unsupported-behavior event on the path is recorded with its cause; a SWI/IRQ stop is surfaced as an owner decision.
3. Receipts state the ceiling (patched build, one host, no frontend/audio/hardware/real-time claim).
4. Follow-on performance work is recorded with promote-or-defer evidence and not started.

## Progress

| Phase | Plans | Status |
|---|---|---|
| 39. Gate Hardening | 4/4 | Complete |
| 40. Semantic Menu-to-Gameplay Witness | 4/4 | Complete |
| 41. In-Game Measurement and Stop-Reason Triage | 3/3 | Complete |

## Rolling Horizon

Refreshed 2026-12-05 after v11.0; scope detail in the [v12 scope note](../../research/V12.0-MILESTONE-SCOPE.md). Items are recommendations until the owner confirms.

| Horizon | Option | Evidence to promote or defer |
|---|---|---|
| Immediate (v12.0) | Arkanoid Gameplay Witness (above). | Active; claim limited to the patched fast-boot build. Escalate, don't absorb, any BIOS-none SWI/IRQ stop. |
| Near term | Throughput toward real time and CI cost: re-profile the in-game workload, measure hosted-runner cost and variance, decide on a speed threshold. | A leaf above ~20% of sampled time and same-runner repeatability. PERF-04 gave 4.31 to 7.46 FPS on one fixture; owner saw under 7 FPS in RetroArch; real time is ~59.7. |
| Near term | Hardware-correctness hardening: BIOS-less SWI/IRQ, prefetch/WAITCNT, DMA edges, backup media. | A SWI/IRQ stop found in v12 (needs an owner BIOS/HLE decision), or a fixture/retail target that needs it. Golden Sun black screen is consistent with the BIOS-none SWI stop. |
| Mid term | RetroArch homebrew session qualification: real-time ratio, host audio, input, pacing, build identity. | Owner at the frontend boundary; after the in-game witness and a real-time check. |
| Mid term | License choice and release readiness (NOTICE/provenance audit, release checklist). | Owner gate. |
| Long term | Bounded retail route (Drill Dozer v9 resume). | Owner-approved host-enforced save denial (`sandbox-exec` was refused) and a BIOS/SWI authority decision. |
| Long term | LibFuturo Player then Playstead reuse, or continue the Libretro route. | A contract gap spec only after a real frontend session exists and persistence is settled. |

### Phase 41 follow-on items and audit hardening ideas (2026-12-05)

Recommendations from Phase 41 and the v12.0 audit. None is started and none is an owner decision. Each is promoted only when its evidence appears; the common promotion bar from Phase 41 is a leaf above about 20 percent of sampled time on the in-game workload with same-runner repeatability.

| Item | Status | Promote or defer evidence |
|---|---|---|
| Re-profile the in-game workload | Recommendation, not started | Promote when a profile of the in-game workload exists with a leaf above about 20 percent of sampled time. Defer: the retained Phase 36 profile and Phase 37 comparison records cover the title workload only, and `tests/gates/phase36_profile.py` is owner-pinned to it, so this needs a new harness and a window of several seconds. |
| Hosted-runner variance study | Recommendation, not started | Promote before any speed gate is proposed. Defer: the Phase 41 characterization is one local host and no speed gate exists, so hosted variance changes no decision. |
| Real-time throughput requirement | Recommendation, not started | Promote when the owner states a real-time requirement. Evidence so far: guest runs at about 13 percent of the real-time rate on this host (context only, not a claim). Defer: a future requirement, outside v12.0. |
| Capture-path cost | Recommendation, not started | Evidence: PCM capture costs about 20 percent of plain elapsed time (all six pairs slower); video-hash capture is not separable from the plain run in the observed runs. Promote only if a profile shows capture as a leaf above the bar; otherwise defer. |
| Witness driver CPU stop reason (audit W4) | Recommendation, not started | Promote if a BIOS-none regression on the Phase 40 CI gate ever fails without a cause. Today the driver reports `guest-stopped` without the CPU stop reason. |
| Record the oracle MENU/IN_GAME verdict in the measurement receipt (audit W5) | Recommendation, not started | Promote when a consumer needs the receipt to carry the verdict itself; today the receipt records the witness cross-check digests but not the oracle verdict, and hosted CI never runs the real measure driver (local-only by design). |
