# Roadmap: Gamebloke

## Milestones

- ✅ **v1.0 Evidence Spine** — Archived 2026-11-15 with Phase 6 incomplete; `DIAG-04` and `DET-02` carried forward. See [archive](../../milestones/v1.0-ROADMAP.md) and [audit](../../milestones/v1.0-MILESTONE-AUDIT.md).
- ✅ **v2.0 Time, Interrupts, DMA, First Pixels** — Completed locally 2026-11-19; scoped Playable 0 demo accepted. No software release or hardware qualification claimed. See [archive](../../milestones/v2.0-ROADMAP.md).
- ✅ **v3.0 PPU Modes and Composition** — Completed locally 2026-11-21; deterministic modes 0–5 and composition model verified. No software release or hardware qualification claimed. See [archive](../../milestones/v3.0-ROADMAP.md) and [audit](../../milestones/v3.0-MILESTONE-AUDIT.md).
- ✅ **v4.0 Audio** — Completed locally 2026-11-23; 13/13 requirements and five integration flows verified. See [archive](../../milestones/v4.0-ROADMAP.md) and [audit](../../milestones/v4.0-MILESTONE-AUDIT.md).
- ✅ **v5.0 Deterministic Core API and Installed Consumer Proof** — Completed locally 2026-11-24; 9/9 requirements and both phases verified. See [archive](../../milestones/v5.0-ROADMAP.md) and [audit](../../milestones/v5.0-MILESTONE-AUDIT.md).
- ✅ **v6.0 Public API Host Session Readiness** — Completed locally 2026-11-25; both phases and end-to-end flows verified. See [archive](../../milestones/v6.0-ROADMAP.md) and [audit](../../milestones/v6.0-MILESTONE-AUDIT.md).
- ✅ **v7.0 Retail Route Triage and Diagnostic Libretro Foundation** — Completed locally 2026-11-30 after an approved scope change; 6/6 active requirements passed. No commercial gameplay, retail-speed, software-release, or hardware-qualification claim is made. See [archive](../../milestones/v7.0-ROADMAP.md) and [audit](../../milestones/v7.0-MILESTONE-AUDIT.md).
- ✅ **v8.0 RetroArch Core Setup and First-Launch Readiness** — Completed locally 2026-12-01; all 5 requirements and 3 phases passed verification and milestone audit. The owner confirmed the generated diagnostic's direct load and keyboard response on a permitted macOS arm64 host. No software release, commercial-game compatibility, host-audio quality, or hardware qualification is claimed. See [archive](../../milestones/v8.0-ROADMAP.md), [requirements](../../milestones/v8.0-REQUIREMENTS.md), and [audit](../../milestones/v8.0-MILESTONE-AUDIT.md).
- 🚧 **v9.0 Drill Dozer Startup Route** — Phases 28–30 proposed for roadmap review. See [requirements](REQUIREMENTS.md) and [research](../../research/v9.0-drill-dozer/SUMMARY.md).

## v9.0 — Drill Dozer Startup Route

**Milestone goal:** Reach one named, repeatable Drill Dozer checkpoint in RetroArch that responds to player input. Start with the reported black screen and let the first confirmed blocker determine the work.

## Phases

- [ ] **Phase 28: Drill Dozer Startup Diagnosis** - Identify the earliest failing boundary in a bounded, BIOS-free attempt and enforce the save-file stop.
- [ ] **Phase 29: Confirmed Blocker and Replay** - Verify the effect of each authorized fix on the same route and identify what still blocks the checkpoint.
- [ ] **Phase 30: Drill Dozer Interactive Checkpoint** - Verify the named checkpoint through the installed Gamebloke core in RetroArch with a repeatable input response.

## Phase Details

### Phase 28: Drill Dozer Startup Diagnosis

**Goal**: The developer can reproduce the startup failure and locate its earliest confirmed boundary, or identify exactly which observation is missing.
**Depends on**: Phase 27's installed-core and isolated launch evidence for the generated diagnostic.
**Requirements**: DRILL-01, DRILL-02, DRILL-03, DRILL-04, DRILL-05
**Success Criteria** (what must be TRUE):
  1. A private report binds each bounded attempt to the exact approved local Drill Dozer content, fresh state, core build, current `agb` profile and version, BIOS mode, timed logical input, and effective RetroArch core and configuration where applicable. Missing or mismatched route identity is refused before launch.
  2. The startup report distinguishes loader admission or refusal, guest progress and stop reason within the bound, complete-frame validity, Libretro callback delivery, and visible RetroArch presentation and input response. It marks each unobserved layer as missing or skipped and gives the reason.
  3. The initial profile uses BIOS mode `none`. A Drill Dozer BIOS-dependent stop includes the title's own trace and identifies the source, provider, profile, and authority decisions needed before any BIOS work. The prior Mario Kart trace remains evidence for its own route.
  4. The runner and RetroArch route enforce zero save-file reads and writes. A check with synthetic inputs verifies refusal before save-file access. If persistent backup data is required before the target, the route records a `blocking-human` gate and leaves the checkpoint requirement incomplete.
**Plans**: 3/3 plans executed

Plans:
**Wave 1**
- [x] 28-01-PLAN.md — Bind the private route, prove preflight refusal, and preserve generated runner observations.

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 28-02-PLAN.md — Verify actual adapter callbacks and prepare a confined host route with independent observations.

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 28-03-PLAN.md — Record the startup disposition and preserve the exact-attempt owner gate.

Before any commercial launch, verify the local content permission and documented rights basis for the exact input. Verify that the selected RetroArch host is authorized for that attempt. The Phase 27 host grant applies to the generated diagnostic. Any applicable unresolved authority gate stops the affected launch.

**Current disposition (2026-12-01):** The metadata-only branch stopped before launch because exact Drill Dozer content permission, rights-use authority, and the attempt-specific host grant are absent or invalid. The macOS default-deny sandbox policy could not be applied, so save denial is not proven. All six startup observations remain missing; there is no confirmed guest boundary for Phase 29 to replay. See [startup disposition](phases/28-drill-dozer-startup-diagnosis/28-STARTUP-DISPOSITION.md). Continue only after the exact content/rights and host authority are documented and save denial can be demonstrated; a separate one-attempt owner decision is still required.

### Phase 29: Confirmed Blocker and Replay

**Goal**: The developer can see whether each authorized fix advances the same Drill Dozer route and which confirmed boundary decides the next action.
**Depends on**: Phase 28's confirmed blocker or evidence that the route is ready for checkpoint verification.
**Requirements**: DRILL-07
**Success Criteria** (what must be TRUE):
  1. For each authorized material fix, a fresh bounded replay identifies the first confirmed stop or checkpoint and records exactly which build or approved route inputs changed. The report compares guest behavior and the affected output boundary against the previous attempt.
  2. Missing, stale, or mismatched replay evidence leaves the fix unverified. If the baseline already reaches the selected checkpoint candidate, the disposition cites that evidence and records that a fix was unnecessary.
  3. If the next blocker requires separate authority, the route halts at that boundary and records a `blocking-human` gate with the evidence and decision needed. The checkpoint remains incomplete until verified.
**Plans**: TBD

Limit changes to the first confirmed blocker and rerun the same route before considering further changes. If the evidence points to BIOS, authorized runtime use covers only the already identified local BIOS file under its identity and storage rules. A BIOS provider or profile implementation requires its own owner decision, and authored BIOS stub code requires G4 approval. The save-file restriction applies throughout.

### Phase 30: Drill Dozer Interactive Checkpoint

**Goal**: A player can reach the named Drill Dozer checkpoint in RetroArch and reproduce the game response to a specified input.
**Depends on**: Phase 29's route disposition showing that the checkpoint is reachable within current authority.
**Requirements**: DRILL-06
**Success Criteria** (what must be TRUE):
  1. Fresh, bounded attempts reach the same named interactive state with the exact installed Gamebloke core and authorized RetroArch configuration. Evidence of a complete frame and actual presentation accompanies the named state.
  2. The prescribed logical input produces a specified, observable game response. A neutral or changed input control distinguishes the response from a frame already presented or an unattended transition.
  3. The final disposition names the exact profile and BIOS mode and links the qualifying private evidence. A title display alone, missing presentation evidence, or an unresolved `blocking-human` gate leaves DRILL-06 incomplete.
**Plans**: TBD

Use automated evidence for distinct observations when the host permits it. Any required host action or judgment that cannot be verified automatically remains a visible `blocking-human` gate.

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 28. Drill Dozer Startup Diagnosis | 3/3 | In Progress | - |
| 29. Confirmed Blocker and Replay | 0/TBD | Not started | - |
| 30. Drill Dozer Interactive Checkpoint | 0/TBD | Not started | - |

## Rolling Horizon

Refreshed 2026-12-02 after the owner selected a broader OSS/homebrew evidence
ladder. The accepted delivery order remains Gamebloke's Libretro core in
RetroArch first, then a matching Gamebloke profile in LibFuturo Player,
followed by evaluating Playstead reuse only when both sides support that
profile.

**Owner direction (2026-12-02):** Continue with different open-source and
homebrew GBA software until additional fixtures reach diminishing returns for
closing the gap toward commercial games. This is a separate compatibility
workstream; it does not amend the v9 Drill Dozer requirements or clear its
pre-launch authority and save-denial gates.

**Evidence boundary:** The diminishing-returns decision is per named behavior
and failure class. Homebrew/test-ROM evidence can show that selected routes
work under a stated profile; it cannot estimate a small overall commercial
compatibility gap. A bounded, separately authorized commercial route remains
necessary for that claim.

### Near term

- **Advance the OSS/homebrew compatibility ladder** in
  `workstreams/oss-compatibility-ladder/`. Finish the source-built rkanoid
  guest route and add a guest-progress witness only if it observes the actual
  menu-to-gameplay transition without changing the behavior under test. Admit
  one different homebrew or one targeted external test only after its exact
  source/assets, build, result channel, BIOS profile, save/device behavior,
  and recurring-CI value are established. The recommended diminishing-returns
  rule is recorded in
  [the v10 evidence synthesis](../../research/v10-open-gba-compatibility/SUMMARY.md).
- **Keep Phase 28 blocked before launch.** The current record lacks exact
  Drill Dozer content/rights authority and an attempt-specific host grant; the
  host save-denial proof was not established. Resume only after its recorded
  gates are resolved. Preserve the BIOS-none start and stop before any save
  access.
- **Keep the prior Mario Kart route deferred.** Phase 24 traced Thumb SWI
  `0x0B` under the BIOS-free profile. `CpuSet` remains a secondary-source
  interpretation. Promote only under a separate scope selection with
  source-qualified behavior, content rights, profile authority, and permission
  for the exact route and host. See
  [Phase 24 SWI research](../../research/PHASE24-SWI-SCOPE.md).
- Keep the project-owned diagnostic and already integrated local-only
  ARM/Thumb/memory cases as supporting evidence. Add targeted timing, DMA,
  IRQ, I/O, or video cases only for a confirmed gap, and keep a commercial
  route separate. See the
  [GBA test-ROM ladder](../../research/GBA-TEST-ROM-LADDER.md).

### Mid term

- Consider Castlevania: Aria of Sorrow and Pokémon FireRed after Drill Dozer,
  with separate route selection, rights and host confirmation, and a named
  observable checkpoint. The reported black screens warrant diagnosis when
  selected. A shared cause requires independent evidence for each title.
- After the BIOS-free OSS ladder reaches its diminishing-returns stop, use the
  smallest separately authorized commercial route to measure how much
  title/profile-specific behavior remains. Do not infer the residual gap from
  the number of homebrew or test-ROM passes.
- Evaluate a LibFuturo Player route when the installed Gamebloke core and
  real consumer each demonstrate the same named GBA profile and applicable
  persistence behavior. Adopt or extend the contract only after a concrete
  consumer demonstrates the fit.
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
  local content. Separate authority applies to distribution, save files, and
  BIOS use. The identified local BIOS runtime grant does not clear G4 or
  approve profile changes.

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
