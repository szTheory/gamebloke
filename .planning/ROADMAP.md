# Roadmap: Gamebloke

## Milestones

- ✅ **v1.0 Evidence Spine** — Archived 2026-11-15 with Phase 6 incomplete; `DIAG-04` and `DET-02` carried forward. See [archive](milestones/v1.0-ROADMAP.md) and [audit](milestones/v1.0-MILESTONE-AUDIT.md).
- ✅ **v2.0 Time, Interrupts, DMA, First Pixels** — Completed locally 2026-11-19; scoped Playable 0 demo accepted. No software release or hardware qualification claimed. See [archive](milestones/v2.0-ROADMAP.md).
- ✅ **v3.0 PPU Modes and Composition** — Completed locally 2026-11-21; deterministic modes 0–5 and composition model verified. No software release or hardware qualification claimed. See [archive](milestones/v3.0-ROADMAP.md) and [audit](milestones/v3.0-MILESTONE-AUDIT.md).
- ✅ **v4.0 Audio** — Completed locally 2026-11-23; 13/13 requirements and five integration flows verified. See [archive](milestones/v4.0-ROADMAP.md) and [audit](milestones/v4.0-MILESTONE-AUDIT.md).
- ✅ **v5.0 Deterministic Core API and Installed Consumer Proof** — Completed locally 2026-11-24; 9/9 requirements and both phases verified. See [archive](milestones/v5.0-ROADMAP.md) and [audit](milestones/v5.0-MILESTONE-AUDIT.md).
- ✅ **v6.0 Public API Host Session Readiness** — Completed locally 2026-11-25; both phases and end-to-end flows verified. See [archive](milestones/v6.0-ROADMAP.md) and [audit](milestones/v6.0-MILESTONE-AUDIT.md).
- ✅ **v7.0 Retail Route Triage and Diagnostic Libretro Foundation** — Completed locally 2026-11-30 after an approved scope change; 6/6 active requirements passed. No commercial gameplay, retail-speed, software-release, or hardware-qualification claim is made. See [archive](milestones/v7.0-ROADMAP.md) and [audit](milestones/v7.0-MILESTONE-AUDIT.md).
- ✅ **v8.0 RetroArch Core Setup and First-Launch Readiness** — Completed locally 2026-12-01; all 5 requirements and 3 phases passed verification and milestone audit. The owner confirmed the generated diagnostic's direct load and keyboard response on a permitted macOS arm64 host. No software release, commercial-game compatibility, host-audio quality, or hardware qualification is claimed. See [archive](milestones/v8.0-ROADMAP.md), [requirements](milestones/v8.0-REQUIREMENTS.md), and [audit](milestones/v8.0-MILESTONE-AUDIT.md).

## Rolling Horizon

Refreshed 2026-12-01 after v8.0 closeout. The accepted delivery order remains
Gamebloke's Libretro core in RetroArch first, then a matching Gamebloke profile
in LibFuturo Player, followed by evaluating Playstead reuse only when both
sides support that profile. No successor milestone has been selected.

### Near term candidates

- **Advance one commercial startup route.** The Mario Kart route's first
  observed stop is Thumb SWI `0x0B` under the current BIOS-none profile. The
  available `CpuSet` interpretation is secondary-source inference; Nintendo's
  per-call reference was not located. Promote a bounded route only after the
  SWI behavior is source-qualified, BIOS/profile authority is resolved, the
  selected content has a documented rights basis and explicit local-use
  authority, and the owner confirms the host is permitted for that exact route.
  The Phase 27 host permission covers only the generated diagnostic. If any
  prerequisite remains open, defer commercial implementation. Start at the
  first confirmed blocker and stop at the next named guest checkpoint.
- **Evaluate a LibFuturo Player route.** Promote after the installed Gamebloke
  core and real consumer each demonstrate the same named GBA profile and
  persistence behavior. Defer dependency adoption or contract changes until a
  concrete consumer demonstrates the fit.
- Keep the rights-reviewed test ladder small: the original Gamebloke diagnostic
  for the core/Libretro boundary; already integrated local-only ARM/Thumb and
  memory cases; targeted timing, DMA, IRQ, I/O, or video tests only for a
  confirmed gap; then a bounded commercial route for compatibility evidence.
  Test-ROM passes alone do not establish game compatibility or hardware
  accuracy. See [GBA test-ROM ladder](research/GBA-TEST-ROM-LADDER.md).

### Mid term

- Evaluate Playstead reuse through LibFuturo once both sides qualify the same
  GBA profile and applicable persistence behavior. Keep managed mGBA as the
  default pending a route decision supported by Playstead evidence.
- Add a save adapter only for a selected backup device and consumer result;
  keep persistent writes out of the deterministic core.
- Expand commercial playtests by distinct behavior only after rights and route
  authority are settled. Select observable scenes and efficient access paths;
  turn reproducible failures into small original regression fixtures.
- Expand CPU, cartridge, and timing support from named evidence needs. Keep
  project-selected behavior distinct from hardware facts and compatibility
  claims.

### Long term

- Package or release an exact tested artifact only after licensing, fixture
  rights, package readiness, claim scope, and publication authority are
  resolved. Physical hardware qualification remains a separate owner gate.
- Broader compatibility claims require exact profiles, BIOS modes, cartridge
  and save devices, optional peripherals, and independent evidence.
- Accessory and unusual cartridge work needs a named scenario and suitable
  local content. Current local-content authority does not imply distribution
  rights, save-file authority, or BIOS authority.

### Historical planning files retained in place

The Phase 1–5 directories under `.planning/phases/` belong to v1.0. Keep them
at their current paths while current diagnostics metadata and documentation
reference Phase 4–5 source files there. Do not misarchive these paths under
v7.0 or v8.0. The 999.1 and 999.2 directories are backlog records, not completed
milestone phases.

## Backlog

### Promoted: RetroArch installation and first-launch setup

Former backlog item 999.1 is covered by Phases 25–27. In the 2026-11-27
capture, the installed module existed, the configured core-info directory
lacked `gamebloke_libretro.info`, and the generated `gameplay-test` playlist
entries used `DETECT`. RetroArch showed `No Core` when no association
resolved. The owner selected explicit core loading for v8.0.

### Phase 999.2: Broader RetroArch compatibility and startup diagnostics (BACKLOG)

**Goal:** Developers can explain no-frame launches in a separately selected,
rights-reviewed GBA title set by distinguishing guest startup/stops, frame
production, and host presentation.
**Requirements:** TBD
**Plans:** 0 plans

Plans:
- [ ] TBD (promote with `$gsd-review-backlog` when ready)

Capture notes (2026-11-27): The owner reports black screens in RetroArch for
Hamtaro: Ham-Ham Heartbreak, F-Zero, and Castlevania after assigning the
playlist to Gamebloke. This is a user-observed presentation result; no
per-content RetroArch log is available (`log_to_file` is disabled), so it does
not identify a guest or video cause. Prior Phase 24 evidence independently
records a first blocker for Hamtaro under its BIOS-none profile, without
claiming a scene. F-Zero and Castlevania are outside the three Phase 24
candidate roles. Keep this as future scope; it does not reopen Phase 24 or
clear its D-06 owner decision gate.
