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

| Horizon | Option | Evidence to promote or defer |
|---|---|---|
| Near term | Complete the v11 fixture-specific performance loop. Keep CI characterization by default, with a runner-specific threshold as the conditional alternative. | Promote a fix after matched Release evidence shows a gain above observed spread and guest/replay checks pass. Promote the threshold only with same-runner repeatability, a passing normal case, a failing slowdown control, and measured acceptable recurring cost. Defer speculative optimization or a noisy gate. |
| Mid term | Time a named in-game Arkanoid state, or retain the title-screen benchmark as the performance reference. | Promote gameplay measurement only after a source-grounded menu-to-gameplay transition is reproducible from fresh state under timed input, distinguishes a no-transition control, and yields a valid frame. Remeasure that exact workload before making a gameplay speed claim. Widen to sustained or additional workloads only for a distinct, evidenced performance question. |
| Long term | Qualify the installed RetroArch frontend on an authorized route, or defer frontend/retail qualification while improving headless evidence. | For presentation, hotkeys, latency or host audio, require direct observation at the installed frontend boundary. For a bounded retail route, prove OS-enforced save denial on the selected host before launch and establish a bounded executable path under the existing BIOS-none/no-save authority. Keep v9 Drill Dozer independently deferred before launch until that proof exists. BIOS work, physical qualification, and publication require their own owner decisions. |
| Long term | Evaluate LibFuturo Player and then Playstead reuse through LibFuturo, or continue with the existing Libretro route. | Follow the commercial Libretro checkpoint with a real Gamebloke GBA session in LibFuturo Player once the core and consumer support the same named profile and persistence behavior. Carry forward exact timed input, cycle bounds, raw media, and refusal evidence. Defer adoption, contract extension, and Playstead reuse until the matching consumer route demonstrates the required behavior. |

[v9 prelaunch audit](../../milestones/ws-drill-dozer-startup-route-2026-12-03/v9.0-MILESTONE-AUDIT.md) · [Milestone history](../../MILESTONES.md)
