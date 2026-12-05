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
| 39. Gate Hardening | 0/? | Complete    |
| 40. Semantic Menu-to-Gameplay Witness | 0/? | Complete    |
| 41. In-Game Measurement and Stop-Reason Triage | 0/? | Complete    |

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
