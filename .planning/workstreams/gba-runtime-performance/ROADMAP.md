# Roadmap: Gamebloke

## Milestones

- ✅ **v11.0 GBA Runtime Performance** — Phases 35–38 (shipped 2026-12-05)

## Phases

<details>
<summary>✅ v11.0 GBA Runtime Performance (Phases 35–38) — SHIPPED 2026-12-05</summary>

- [x] Phase 35: Matched Release Baseline (1/1 plans) — completed 2026-12-04
- [x] Phase 36: Sampled Bottleneck and Targeted Change (1/1 plans) — completed 2026-12-04
- [x] Phase 37: Verified Improvement and CI Decision (2/2 plans) — completed 2026-12-05
- [x] Phase 38: Close v11.0 Audit Gaps (3/3 plans) — completed 2026-12-05

Archive: [roadmap](milestones/v11.0-ROADMAP.md) · [requirements](milestones/v11.0-REQUIREMENTS.md) · [audit](milestones/v11.0-MILESTONE-AUDIT.md). Phase directories stay in `phases/` (not archived) because `tests/gates/phase36_profile.py` and `phase37_compare.py` read `36-CANDIDATE.json`/`36-PROFILE.json` from those fixed paths.

</details>

## Rolling Horizon

Refreshed 2026-12-05 after v11.0. Scope detail: [v12 scope](../../research/V12.0-MILESTONE-SCOPE.md). Items are recommendations until the owner confirms.

| Horizon | Option | Evidence to promote or defer |
|---|---|---|
| Immediate (v12.0, recommended) | **Arkanoid Gameplay Witness**: gate hardening (Python gate tests in CTest/CI, receipt `validate`, fresh-clone behavior), then a semantic menu-to-gameplay oracle with a no-transition control, then a matched Release remeasure of the in-game workload with stop-reason triage. | Promote now: no owner decision needed, inside BIOS-none/no-save gates. Claim stays limited to the patched fast-boot build. Escalate (not absorb) any BIOS-none SWI/IRQ stop. |
| Near term | Throughput toward real time and CI cost: re-profile on the in-game workload, measure hosted-runner cost and variance, decide on a speed threshold. | Promote a perf phase only if a leaf exceeds ~20% of sampled time and same-runner repeatability exists. PERF-04 gave 4.31 to 7.46 FPS on one fixture/host; real time is ~59.7 FPS. |
| Near term | Hardware-correctness hardening: BIOS-less SWI/IRQ handling, prefetch/WAITCNT, DMA edges; cartridge backup media. | Promote when v12 finds a SWI/IRQ stop (needs an owner BIOS/HLE decision) or when a fixture/retail target writes saves. |
| Mid term | Qualify the installed RetroArch frontend with a homebrew session: real-time ratio, host audio, input, pacing, build identity in Core Info. | Needs direct observation by the owner at the frontend boundary; promote after the in-game witness and a real-time check. |
| Mid term | License choice and release readiness (NOTICE/provenance audit, release checklist). | Owner gate; agent work is cheap once the owner chooses. |
| Long term | Bounded retail route (Drill Dozer v9 resume). | Needs owner-approved host-enforced save denial (`sandbox-exec` was refused) and a BIOS/SWI authority decision; otherwise it repeats the v9 no-launch outcome. |
| Long term | LibFuturo Player then Playstead reuse, or continue the Libretro route. | Write a contract gap spec only after a real frontend session exists and the persistence stance is settled. Adoption stays deferred. |

[v9 prelaunch audit](../../milestones/ws-drill-dozer-startup-route-2026-12-03/v9.0-MILESTONE-AUDIT.md) · [Milestone history](../../MILESTONES.md)
