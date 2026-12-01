# Roadmap: Gamebloke

## Milestones

- ✅ **v1.0 Evidence Spine** — Archived 2026-11-15 with Phase 6 incomplete; `DIAG-04` and `DET-02` carried forward. See [archive](milestones/v1.0-ROADMAP.md) and [audit](milestones/v1.0-MILESTONE-AUDIT.md).
- ✅ **v2.0 Time, Interrupts, DMA, First Pixels** — Completed locally 2026-11-19; scoped Playable 0 demo accepted. No software release or hardware qualification claimed. See [archive](milestones/v2.0-ROADMAP.md).
- ✅ **v3.0 PPU Modes and Composition** — Completed locally 2026-11-21; deterministic modes 0–5 and composition model verified. No software release or hardware qualification claimed. See [archive](milestones/v3.0-ROADMAP.md) and [audit](milestones/v3.0-MILESTONE-AUDIT.md).
- ✅ **v4.0 Audio** — Completed locally 2026-11-23; 13/13 requirements and five integration flows verified. See [archive](milestones/v4.0-ROADMAP.md) and [audit](milestones/v4.0-MILESTONE-AUDIT.md).
- ✅ **v5.0 Deterministic Core API and Installed Consumer Proof** — Completed locally 2026-11-24; 9/9 requirements and both phases verified. See [archive](milestones/v5.0-ROADMAP.md) and [audit](milestones/v5.0-MILESTONE-AUDIT.md).
- ✅ **v6.0 Public API Host Session Readiness** — Completed locally 2026-11-25; both phases and end-to-end flows verified. See [archive](milestones/v6.0-ROADMAP.md) and [audit](milestones/v6.0-MILESTONE-AUDIT.md).
- ✅ **v7.0 Retail Route Triage and Diagnostic Libretro Foundation** — Completed locally 2026-11-30 after an approved scope change; 6/6 active requirements passed. No commercial gameplay, retail-speed, software-release, or hardware-qualification claim is made. See [archive](milestones/v7.0-ROADMAP.md) and [audit](milestones/v7.0-MILESTONE-AUDIT.md).
- 🚧 **v8.0 RetroArch Core Setup and First-Launch Readiness** — Phases 25–27. Requirements and roadmap approved on 2026-11-30; Phase 25 is complete.

## v8.0 — RetroArch Core Setup and First-Launch Readiness

Developers can locally install the Gamebloke Libretro core with its metadata,
verify the relocated module, and explicitly select it for the generated
no-BIOS GBA diagnostic through an isolated RetroArch setup. The owner
approved direct selection on 2026-11-30. Actual RetroArch discovery and
visible first launch require owner confirmation on a permitted host.
[Approved requirements](REQUIREMENTS.md) ·
[Research and sources](research/v8.0-retroarch-core-setup/SUMMARY.md)

Outside v8.0 scope are persistent playlist association, automatic library
scanning, changes to global RetroArch settings, Windows until the `.dll`
suffix and verification lane are supported, commercial content and
compatibility or performance claims, BIOS support and profile changes,
persistent saves and save states, online distribution, and release. The
authorized local BIOS file is outside v8.0 and G4 remains open.

## Phases

- [x] **Phase 25: Installable Libretro Core and Relocated Module Proof** - Install the paired core and metadata and verify the relocated module with the generated diagnostic. (completed 2026-11-30)
- [x] **Phase 26: Isolated RetroArch Setup and First-Use Guide** - Prepare and check direct core selection and document the supported setup and evidence. (completed 2026-12-01)
- [ ] **Phase 27: Permitted-Host RetroArch First Launch** - Confirm actual core discovery and visible diagnostic launch on a permitted host (`blocking-human`).

## Phase Details

### Phase 25: Installable Libretro Core and Relocated Module Proof

**Goal**: A developer can install the Gamebloke Libretro core and its matching metadata together and verify the module after moving the install.

**Depends on**: Phase 24.1 (archived v7.0 diagnostic Libretro baseline)

**Requirements**: PKG-01, SMOKE-01

**Success Criteria** (what must be TRUE):

1. A developer can opt into the Libretro CMake install component under a prefix they choose and locate both the platform module and exact same-basename `.info` file in inspectable relative destinations.
2. The package check passes on Ubuntu x86_64 (`.so`) and macOS arm64 (`.dylib`), including after relocating the prefix. Missing or misnamed metadata fails the check. The layout checks use no local-only content.
3. The existing dynamic consumer loads the module from the relocated install and gets the expected guest behavior from the locally generated no-BIOS diagnostic. The check refuses missing installed artifacts and verifies the relevant content refusals, state and buffer postconditions, and clean retry through the installed module. Generated diagnostic bytes stay outside public CI.

**Plans**: 2/2 plans complete
- [x] 25-01-PLAN.md
- [x] 25-02-PLAN.md

**Hosted evidence:** Run [46575650653](https://github.com/szTheory/gamebloke/actions/runs/46575650653)
passed the required workflow for candidate `7f48f134e20d5fd0a2c08742bb65077d7cbb2b68`,
including the Ubuntu x86_64 and macOS arm64 package checks and the macOS ARM
diagnostics lane. Phase 25 is complete; no human gate remains for this phase.

### Phase 26: Isolated RetroArch Setup and First-Use Guide

**Goal**: A developer can prepare and inspect a direct RetroArch launch for the installed Gamebloke core and generated diagnostic, and see what the evidence supports.

**Depends on**: Phase 25

**Requirements**: SETUP-01, DOC-01

**Success Criteria** (what must be TRUE):

1. A developer can prepare a launch command with a dedicated RetroArch configuration, the explicit installed Gamebloke module path, and the generated `.gba` diagnostic. The setup identifies the installed metadata location and creates no persistent playlist association.
2. Automated checks verify the selected core and content, that all writable RetroArch paths used by the flow stay under the task root, and that the normal user configuration and playlists are untouched. Wrong core or content selection, a wrong extension, and escaping writable paths fail preflight. The checks run without opening RetroArch.
3. A developer can follow the guide from install through direct selection for the supported platform matrix. The guide states that persistent cartridge saves and save states are unsupported, describes audio evidence at the Phase 24.1 Libretro boundary, and identifies actual RetroArch discovery and presentation as a separate pending check.

**Plans**: 2/2 plans complete
- [x] 26-01-PLAN.md — Prepare and preflight the isolated RetroArch command and config
- [x] 26-02-PLAN.md — Document and check the first-use workflow and evidence limits

### Phase 27: Permitted-Host RetroArch First Launch

**Goal**: On a permitted host, the owner can confirm that RetroArch discovers the installed Gamebloke core and visibly opens the generated diagnostic using the isolated setup.

**Depends on**: Phase 26

**Requirements**: APP-01

**Gate**: `blocking-human`. The owner identifies a permitted host and confirms
the visible result. Host availability is unconfirmed. The prior managed macOS
launch denial remains in force, with no retry or bypass. This gate follows the
automated phases and leaves their work independent of host availability.

**Success Criteria** (what must be TRUE):

1. In the actual application on the permitted host, the owner can discover the installed Gamebloke core and see its matching metadata through the isolated configuration.
2. The owner can explicitly open the generated `.gba` diagnostic with that installed core and observe its visible output. The record identifies the host and RetroArch version, ties the observation to the installed artifacts, and reports application discovery and presentation separately from the automated consumer result.

**Plans**: TBD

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

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 25. Installable Libretro Core and Relocated Module Proof | 2/2 | Complete    | 2026-11-30 |
| 26. Isolated RetroArch Setup and First-Use Guide | 2/2 | Complete    | 2026-12-01 |
| 27. Permitted-Host RetroArch First Launch | 0/TBD | Blocked pending a permitted host (`blocking-human`) | — |

## Rolling Horizon

Refreshed on 2026-11-30 after the v7.0 closeout and a source/route review. The
selected integration order remains RetroArch, then LibFuturo Player, then
Playstead through LibFuturo. Phases 24 and 24.1 define the completed v7.0
scope. The owner authorized research into the exact SWI/BIOS blocker and a
one-purpose primary-route R0-R2 and candidate-extent capture. Neither
authorization included a BIOS handler/provider or profile expansion. On
2026-11-30 the owner separately authorized local use of the exact ignored BIOS
file after identity verification; this does not authorize support/profile code,
a BIOS stub, public CI, or redistribution.

### Immediate

- **Confirmed:** Under the current `agb` direct-start/no-BIOS, ROM-only profile,
  the selected Mario Kart route stops at Thumb SWI `0x0B` with `no-bios-swi`.
  This is the first confirmed blocker for that route, not a diagnosis of the
  whole game. The captured register and candidate-extent interpretation as
  `CpuSet` remains conditional; the available Nintendo-authored AGB Programming
  Manual points to a separate per-call reference that was not located. A
  targeted public-source search on 2026-11-30 still found no official-hosted
  per-call reference; secondary SWI tables do not qualify the service meaning.
- **Still unknown:** What the SWI requires under Nintendo's definition, what
  the route needs after this stop, whether WarioWare reaches a named endpoint,
  and whether Hamtaro reaches its proposed scene. No retail workload speed or
  completed commercial gameplay was established. RetroArch black screens do
  not distinguish a guest stop from missing frame production or presentation.
- **Owner gate:** D-06 allows research and scope definition only. It does not
  authorize a BIOS handler/provider, profile expansion, a BIOS stub, probes
  outside the three approved roles, public CI, or redistribution. The owner
  later authorized local runtime use of exactly
  `private/owner-roms/gba_bios.bin`. Its size and published fingerprint match
  the GBA BIOS record in [libretro-database](https://github.com/libretro/libretro-database/blob/master/dat/System.dat).
  This confirms identity, not provenance or broader rights. G4 remains open
  for authored BIOS-stub code.
- **Current machine limit:** `agb` still declares `bios_provider: none`; the
  core has no path to load this BIOS file. The file authorization does not
  implement a provider, change the profile, identify the route's next
  checkpoint, or authorize another title probe. Keep BIOS runtime/profile
  support as a separately scoped future decision.
- **Next evidence:** Define an authorized BIOS-aware runtime/profile path and
  obtain a permitted RetroArch host before advancing the commercial route. If
  a direct SWI implementation is proposed, first source-qualify the per-call
  behavior. Until these boundaries are scoped, keep commercial-route
  implementation stopped.

### Near term

- **Selected v8.0 scope: RetroArch installation and first-launch readiness.**
  The module and `gamebloke_libretro.info` exist, but
  CMake does not install either; the current dynamic consumer proves the
  Libretro ABI, not RetroArch core discovery or `.gba` association. Add a
  reproducible paired install and isolated explicit-selection path, clear
  unsupported-feature guidance, and generated-fixture checks. Verify the
  relocated install layout on the existing Ubuntu x86_64 and macOS arm64 CI
  platforms and use the generated diagnostic only in the permitted local
  consumer check. Windows remains deferred until its expected `.dll` suffix
  and verification lane are supported. The first frontend route remains
  limited to the generated no-BIOS diagnostic and explicit selection. Keep
  actual RetroArch app discovery and launch as a
  `blocking-human` gate on a permitted host; the prior managed macOS launch
  denial remains in force and must not be retried or bypassed.
- **Deferred candidate: unblock one commercial startup route.** Promote only
  when the SWI meaning is source-qualified, the owner resolves any BIOS/profile
  authority needed, the selected local content has a documented rights basis,
  and a permitted RetroArch host is identified. Start from the first observed
  blocker and stop at the next named checkpoint; do not promise broad
  compatibility.
- Keep the test ladder small and staged: the original Gamebloke diagnostic for
  the core/Libretro boundary; the already integrated local-only jsmolka
  ARM/Thumb/memory cases; targeted mGBA timing, DMA, IRQ, I/O, or video cases
  only when a confirmed gap makes one relevant; then a bounded commercial route
  for compatibility evidence. Test-ROM passes do not establish title
  compatibility or hardware accuracy. See
  [GBA test-ROM ladder](research/GBA-TEST-ROM-LADDER.md).
- The original v7.0 requirements PERF-02, RETRO-04, PERF-03, and PLAY-03 remain
  deferred. If a commercial route becomes viable, measure the exact Release
  workload first, then qualify the exact module in actual RetroArch on a
  permitted host. The owner's playability decision remains a human gate.
  [Previous Libretro evidence](../docs/verification.md#interactive-libretro-local-path)

### Later candidate: Retail Startup and First Playable Route (not approved)

- A possible goal is to advance one selected commercial title from the
  confirmed startup stop to a named interactive checkpoint, then measure and
  try that exact route in RetroArch. The four deferred requirements are
  recorded in the archived v7.0 `REQUIREMENTS.md`; they are not approved
  successor-milestone scope.
- **Promote when:** the SWI behavior has an authoritative interpretation, the
  owner has resolved any BIOS/boot-profile authority, a candidate has a
  rights-cleared local basis, and a permitted RetroArch host is identified.
  Until then, keep commercial-route implementation deferred and work on the
  independent first-launch boundary.
- Do not expand into broad video, timing, save-device, or peripheral work
  unless a new named checkpoint or a targeted test identifies that need.
  See [next-milestone compatibility scope](research/NEXT-MILESTONE-COMPATIBILITY-SCOPE.md).
- **LibFuturo Player follows.** Test a real GBA session only after Gamebloke
  has a demonstrated profile in RetroArch; consider Playstead reuse only when
  both sides support that same profile and persistence behavior.

### Mid term

- Evaluate Playstead reuse through LibFuturo once both sides qualify the same
  GBA profile and applicable persistence behavior. Keep managed mGBA as the
  default pending a route decision supported by Playstead evidence.
- Add a save adapter only for a selected backup device and consumer result;
  keep persistent writes out of the deterministic core.
- Expand the commercial playtest list by distinct behaviors. Drill Dozer's
  Area 4-2 miniboss is a sprite-budget candidate, Mother 3's rhythm combos a
  pacing candidate, and Pokémon Emerald a Flash and clock candidate. Select a
  scene with an observable outcome and an efficient access route. Turn
  reproducible core failures into small original regression fixtures.
  [Drill Dozer report](https://github.com/mgba-emu/mgba/issues/2391) ·
  [Mother 3 report](https://github.com/mgba-emu/mgba/issues/822) ·
  [Emerald cartridge configuration](https://github.com/mgba-emu/mgba/blob/master/src/gba/overrides.c#L107)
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

### Decision notes

- v6.0 satisfied all six committed requirements locally. The full canonical
  CMake workflow and optional diagnostics passed; its audit records measured
  critical-path timings and explicit skips.
- A cheap hygiene check now blocks expensive CI jobs when repository
  consistency fails. The existing full test selection and required-check
  visibility remain intact; focused workflow mutation controls passed.
- The first two post-merge pushes were superseded. The final push passed all
  required jobs in about ten minutes. Ubuntu GCC's canonical CMake workflow
  took about nine minutes and was the critical path. Hygiene took 36 seconds,
  diagnostics and sanitizers finished in parallel, and the final status check
  took a few seconds. Retain the prepared-build reuse from the CI follow-up.
  [CI reuse PR](https://github.com/szTheory/gamebloke/pull/10) ·
  [Hosted CI](https://github.com/szTheory/gamebloke/actions/runs/45755215519)
- The Playstead source snapshot changed after capture. The fit report remains
  bound to its recorded snapshot; current fit is unknown until a clean baseline
  is selected.
- Phase 6 `DIAG-04` and `DET-02`, hardware timing disputes, publication,
  licensing, and physical qualification remain separate evidence or owner
  gates. No result in v6.0 closes them.

### OpenGSD handoff

- The installed launcher returned `unknown` for the closeout status
  `Awaiting next milestone`. The new-milestone reader also looked for a
  `Shipped:` heading. The state and milestone index now use recognized labels
  for the verified v6.0 closeout.
- The historical Phase 1–5 directories under `.planning/phases/` belong to
  v1.0, and the ARM diagnostic matrix cites the Phase 05 source note at its
  tracked path. At v8.0 startup, GSD reports five phase directories and would
  misarchive these v1 paths under v7.0; preserve them. The v7.0 phase records
  are already in `.planning/milestones/v7.0-phases/`, so there are no v7.0
  active phase directories to move. The archived Phase 22–23 working records
  remain on the local `gsd/v4.0-audio` branch.
- GSD's milestone initializer recognized only the `Shipped:` status label in
  `.planning/MILESTONES.md`; v7.0 was already locally closed but used
  `Completed locally:`. The v7.0 index now uses the recognized label, while its
  closeout text continues to state that no software release occurred.
