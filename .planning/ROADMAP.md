# Roadmap: Gamebloke

## Milestones

- ✅ **v14.0 BIOS-Less Service Path** — Phases 45-49 (shipped 2026-12-09)
- ✅ **v15.0 First Visible Session** — Phases 50-55 (shipped 2026-12-10; HLE-25 owner session deferred)
- 🚧 **v16.0 First Playable Boot** — scoping complete, awaiting milestone creation
  (named stops end-to-end, visible stop messages + feedback bundle, DMA-to-I/O,
  evidence-selected service batch, Deck baseline + one speed step, close-out)

## Phases

<details>
<summary>✅ v15.0 First Visible Session (Phases 50-55) — SHIPPED 2026-12-10</summary>

- [x] Phase 50: Contract, Registry, Profile, and HLE Boot State (6/6 plans)
- [x] Phase 51: IRQ Trampoline (4/4 plans)
- [x] Phase 52: Halt and IntrWait/VBlankIntrWait (4/4 plans)
- [x] Phase 53: CpuFastSet and Runner/Result/Evidence Integration (4/4 plans)
- [x] Phase 54: Visible RetroArch Session and Golden Sun Replay (6/6 plans; HLE-25 `blocking-human`)
- [x] Phase 55: Re-profile, jsmolka, libfuturo, and Close-out (6/6 plans)

Full detail: `workstreams/bios-less-service-path/milestones/v15.0-ROADMAP.md`

</details>

<details>
<summary>✅ v14.0 BIOS-Less Service Path (Phases 45-49) — SHIPPED 2026-12-09</summary>

- [x] Phase 45: Authority, Service Identity, and Profile Contract (4/4 plans)
- [x] Phase 46: HLE Dispatch and CpuSet (4/4 plans)
- [x] Phase 47: Profile/Runner/Consumer Integration (3/3 plans)
- [x] Phase 48: Golden Sun Route Replay (local/private) (1/1 plan)
- [x] Phase 49: Evidence, CI, and Close-out (3/3 plans)

Full detail: `workstreams/bios-less-service-path/milestones/v14.0-ROADMAP.md`

</details>

## Backlog (999.x)

- HLE-25 owner-run RetroArch session — carried forward; `blocking-human`.
- Remaining BIOS SWIs: LZ77/LZ77UnComp, Div, Sqrt, affine helpers.
- Save/backup media and cartridge save types — separate owner authority gate.
- Real-time target and any speed gate; RetroArch presentation qualification.
- LibFuturo Player / Playstead reuse after a real frontend session.
