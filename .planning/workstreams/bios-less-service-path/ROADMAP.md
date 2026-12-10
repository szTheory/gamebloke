# Roadmap: Gamebloke

## Milestones

- ✅ **v14.0 BIOS-Less Service Path** — Phases 45-49 (shipped 2026-12-09)

## Phases

<details>
<summary>✅ v14.0 BIOS-Less Service Path (Phases 45-49) — SHIPPED 2026-12-09</summary>

- [x] Phase 45: Authority, Service Identity, and Profile Contract (4/4 plans) — completed 2026-12-09
- [x] Phase 46: HLE Dispatch and CpuSet (4/4 plans) — completed 2026-12-09
- [x] Phase 47: Profile/Runner/Consumer Integration (3/3 plans) — completed 2026-12-09
- [x] Phase 48: Golden Sun Route Replay (local/private) (1/1 plan) — completed 2026-12-09
- [x] Phase 49: Evidence, CI, and Close-out (3/3 plans) — completed 2026-12-09

Full detail: `milestones/v14.0-ROADMAP.md`

</details>

## Rolling Horizon

Refreshed 2026-12-09 after v14.0, incorporating verified owner-supplied
cross-project advice (see `RETROSPECTIVE.md`, "Owner-Supplied Cross-Project
Advice — 2026-12-09"). Items are recommendations until the owner confirms;
labels: [O] owner decision, [R] recommendation, [U] unknown.

| Horizon | Option | Evidence to promote or defer |
|---|---|---|
| Immediate (owner decision) | **Real-time target** [O: pending] | The owner states a target and cadence (for example 1.0x = 59.737 Hz) and a regression bar. Without it, performance stays characterization-only. |
| Immediate | **v15.0 First Visible Session** [R] | HLE batch (IRQ trampoline plus VBlankIntrWait/IntrWait, Halt, CpuFastSet) to advance Golden Sun past `no-bios-irq`; a real RetroArch session with a valid frame and input response; a post-fix re-profile; a jsmolka local lane with pass counts; a libfuturo adapter prototype. Exit: a human-visible session, not only JSON. |
| Near term | Post-fix performance re-profile + hosted variance [R] | Required before any speed gate. The measured bottleneck is `_platform_memmove`/`__bzero` in the per-operation time-preview path. |
| Near term | Process brakes [R] | Cap planning-document gates; require a behavior test with each new gate; keep STATE short; one squash PR per phase; prune branches, worktree and build. |
| Near term | libfuturo adapter prototype [R] | Host-side shim for the no-BIOS diagnostic; BGR555 to RGB24; validate against archived Phase 21 proof bytes. Filing extension requests is an owner gate. |
| Mid term | RetroArch presentation qualification [R] | After a valid frame and a real-time target; owner `blocking-human` session for visible/audible/playability. |
| Long term | Bounded retail route (Golden Sun / Drill Dozer) [U] | Owner-approved host-enforced save denial and a G4 decision. |
| Long term | Save/backup media [U] | Promote only when evidence shows backup-region access. |
| Long term | License/release readiness [O] | Owner gate. The repo has no root LICENSE; publication and redistribution remain separate. |

Open owner gates: real-time target; libfuturo extension-request filing;
presentation/playability/real-time; license/publication. See `MILESTONES.md`,
`v14.0-MILESTONE-AUDIT.md`, and `docs/v14.0-evidence-ceiling.md`.
