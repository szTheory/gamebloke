# Roadmap: Gamebloke

## Milestones

- ✅ **v1.0 Evidence Spine** — Archived 2026-11-15 with Phase 6 incomplete and `DIAG-04` / `DET-02` carried forward. See [archive](milestones/v1.0-ROADMAP.md) and [audit](milestones/v1.0-MILESTONE-AUDIT.md).
- ✅ **v2.0 Time, Interrupts, DMA, First Pixels** — Completed locally 2026-11-19; scoped Playable 0 demo accepted. No software release or hardware qualification claimed. See [archive](milestones/v2.0-ROADMAP.md).
- ✅ **v3.0 PPU Modes and Composition** — Completed locally 2026-11-21; deterministic modes 0–5 and composition model verified. No software release or hardware qualification claimed. See [archive](milestones/v3.0-ROADMAP.md) and [audit](milestones/v3.0-MILESTONE-AUDIT.md).
- ✅ **v4.0 Audio** — Completed locally 2026-11-23; 13/13 requirements, four phases, and five integration flows verified. See [archive](milestones/v4.0-ROADMAP.md) and [audit](milestones/v4.0-MILESTONE-AUDIT.md).
- ✅ **v5.0 Deterministic Core API and Installed Consumer Proof** — Completed locally 2026-11-24; 9/9 requirements and both phases verified. See [archive](milestones/v5.0-ROADMAP.md) and [audit](milestones/v5.0-MILESTONE-AUDIT.md).
- ✅ **v6.0 Public API Host Session Readiness** — Completed locally 2026-11-25 with both phases and both end-to-end flows verified. Merged to `main` with required hosted CI green after the follow-up fixes. See [archive](milestones/v6.0-ROADMAP.md), [integration PR](https://github.com/szTheory/gamebloke/pull/9), and [hosted CI](https://github.com/szTheory/gamebloke/actions/runs/45755215519).
- 🚧 **v7.0 First Commercial Gameplay in RetroArch** — Approved 2026-11-26, phases 24–26.

## v7.0 — First Commercial Gameplay in RetroArch

Complete a fresh-start Peach Circuit Time Trial in Mario Kart: Super Circuit
with the Gamebloke Libretro module in RetroArch at normal GBA speed, with
responsive controls, coherent video, and audible gameplay sound. A first-stage
clear in the original WarioWare, Inc. is the approved alternate if bounded triage
finds the primary route unsuitable. Independently probe Hamtaro: Ham-Ham
Heartbreak through new-game name entry. The owner approved the requirements
and phase sequence on 2026-11-26. Phase work starts with bounded retail triage.
[Scope and evidence](research/V7.0-MILESTONE-SCOPE.md) · [Requirements](REQUIREMENTS.md)

## Phases

- [ ] **Phase 24: Bounded Retail Triage** - Verify local inputs, select a gameplay route from bounded probes, and record the independent Hamtaro result.
- [ ] **Phase 25: Deterministic Libretro Session and Throughput** - Verify lifecycle, input, video, and audio through the module and measure its Release throughput.
- [ ] **Phase 26: Live RetroArch Gameplay** - Qualify the selected gameplay segment on a permitted RetroArch host and obtain the owner's playability decision.

## Phase Details

### Phase 24: Bounded Retail Triage

**Goal**: A developer can reproduce each admitted local probe and use its first confirmed outcome to select a viable route or identify a scope decision.

**Depends on**: Phase 23 (archived milestone baseline)

**Requirements**: FIX-02, PLAY-04, PLAY-05

**Success Criteria** (what must be TRUE):

1. A developer can preflight each approved local candidate before guest execution. The private record binds the exact core build, title and revision, image digest and source, timed input, machine profile, boot mode, backup-device status, and permitted use. Missing or changed inputs produce a named preflight result. Retail images, identifying receipts, saves, and captures stay in ignored local storage. Any public automation uses fixtures reviewed for that environment.
2. A fresh-state bounded probe starts with Mario Kart: Super Circuit under `agb` direct-start, records the nearest confirmed checkpoint and first unmet prerequisite, and supports the route decision. Switching to the original WarioWare, Inc. requires a documented primary blocker that makes Mario Kart unsuitable and evidence for the alternate. If both routes require materially broader work, the record identifies the scope decision before that work starts.
3. Independently, a fresh-state Hamtaro: Ham-Ham Heartbreak probe reproduces the scene after new-game name entry or the first blocker within a declared bound. It records the nearest confirmed checkpoint and distinguishes admission, guest stop, stalled progress, timeout, and host failure as applicable. Causal claims cite observed evidence. The historical mGBA timing report supplies the scene rationale.

**Plans**: 2/2 plans executed

- [x] 24-01-PLAN.md — Bind private admission and verify the bounded runner with generated controls.
- [x] 24-02-PLAN.md — Probe the commercial route and Hamtaro, then record the evidence or scope decision.

Run metadata checks and first-blocker probes before expensive fixes. Evidence
of a specific BIOS or backup-device prerequisite can trigger a scope review.
Any expansion requires the applicable authority, including the existing BIOS
gate. Refresh private evidence when its bound inputs change.

### Phase 25: Deterministic Libretro Session and Throughput

**Goal**: A Libretro consumer can repeat a correct input, video, and audio session through the real module, and a developer can measure the cost of that same work.

**Depends on**: Phase 24

**Requirements**: RETRO-01, RETRO-02, RETRO-03, PERF-02

**Success Criteria** (what must be TRUE):

1. A scripted Libretro consumer can load and reset valid content, unload and reload it, and get clean session state after deinit and reinit. Null, short, odd-sized, and oversized content and unsupported formats have bounded, observable refusal outcomes. A valid retry starts clean. Early guest stop is distinguishable and leaves teardown usable.
2. An original diagnostic through the real module reports the expected guest response to timed press, hold, and release, and delivers complete frames. Neutral input exposes spontaneous progress. The ABI evidence verifies all ten button mappings, pixel-format negotiation, post-load A/V information, duplicate-frame handling with and without advertised support, and reset delivery.
3. The consumer receives canonical guest-time signed 16-bit interleaved stereo at 32,768 samples per second per channel. Independent left and right sample expectations and cumulative cadence checks pass across frames. Reset and reload isolate samples, and missing callbacks and partial batch consumption have bounded observable behavior.
4. A developer can reproduce a Release module throughput measurement from fresh state with fixed input and ordinary audio and video enabled. It records emulated time, wall time, completed frames, frame-time variation, and correct machine output, with separate results for the cheaper original diagnostic and the selected retail workload. Comparisons hold workload and output constant and identify a measured bottleneck before any optimization.

**Plans**: TBD

Use the canonical machine and the Libretro ABI harness for this host-neutral
proof. Start profiling with the original diagnostic. Choose any internal change
from current measurements and retain the documented public C API contract.
If the selected workload falls below native speed, profile the measured
bottleneck and remeasure targeted fixes with equivalent output before the host
handoff. A remaining throughput gap stays visible in the handoff.

### Phase 26: Live RetroArch Gameplay

**Goal**: The owner can judge a completed fresh-start commercial gameplay segment in actual RetroArch, backed by measured normal-speed Gamebloke operation on the permitted host.

**Depends on**: Phase 25

**Requirements**: RETRO-04, PERF-03, PLAY-03

**Success Criteria** (what must be TRUE):

1. A local preflight verifies the exact RetroArch executable and Gamebloke module identities, selected content, and compatible target architecture. An isolated configuration enables gameplay audio and usable controls, and writes to isolated output paths that protect private evidence and existing RetroArch configuration and saves. The result distinguishes a host launch refusal from a guest failure.
2. On the permitted host, the Release module reaches at least 1× native GBA speed unpaced over a representative gameplay interval with audio and video enabled. The live session separately measures paced guest time against wall time and reports frame-time variation against a tolerance fixed before the run. Frameskip, fast-forward, and speed hacks are disabled. Input and build evidence are current for the accepted run.
3. Using the exact Gamebloke module in actual RetroArch, the owner accepts a fresh-start Peach Circuit Time Trial completion or, under the documented alternate decision, a first-stage clear in the original WarioWare, Inc. The session shows responsive controls, coherent video, and audible game sound. Host access and subjective playability are `blocking-human` gates. Objective checks and measurements are agent-run wherever permitted.

**Plans**: TBD

The owner identifies a permitted RetroArch host before live work begins. The
shared Mac's documented launch denial remains in force. A scripted or terminal
Libretro consumer supplies module evidence only. Live acceptance requires the
actual RetroArch session and the owner's playability decision.

## Backlog

### Phase 999.1: RetroArch installation and first-launch UX (BACKLOG)

**Goal:** On a supported host, an owner can install or select the Gamebloke
Libretro core, associate `.gba` content with it, and understand unsupported
features before launching content.
**Requirements:** TBD
**Plans:** 0 plans

Plans:
- [ ] TBD (promote with `$gsd-review-backlog` when ready)

Capture notes (2026-11-27): The installed RetroArch module existed, but the
configured core-info directory lacked `gamebloke_libretro.info`; the generated
`gameplay-test` playlist entries were associated with `DETECT`. RetroArch's
`No Core` state also requires explicitly loading a core before content when no
association resolves. Add reproducible install/packaging of the module and
matching metadata, automatic or guided `.gba` association, a clear first-launch
walkthrough, and an installed-consumer smoke path. Make missing audio,
cartridge saves, and save states clear to the owner; Phase 25 already covers
audio, so do not duplicate that implementation scope.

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
| 24. Bounded Retail Triage | 2/2 | In Progress | - |
| 25. Deterministic Libretro Session and Throughput | 0/TBD | Not started | - |
| 26. Live RetroArch Gameplay | 0/TBD | Not started | - |

## Rolling Horizon

Refreshed on 2026-11-26 after the v6.0 merge and the v7.0 scope decision. The
owner selected RetroArch first, then LibFuturo Player, then Playstead through
LibFuturo. Phases 24–26 carry the approved v7.0 scope.

### Near term

- **Commercial GBA gameplay in RetroArch.** The owner approved a normal-speed
  Peach Circuit Time Trial in Mario Kart: Super Circuit with sound and controls,
  with WarioWare, Inc.'s first-stage clear as the alternate. The bounded hard-case
  investigation is Hamtaro: Ham-Ham Heartbreak's new-game name entry. Success
  for the investigation is the next scene or a reproducible first blocker.
- The adapter discards audio callbacks and the prior diagnostic benchmark
  measured about 15 frames per second. Measure current throughput with a fixed
  workload, automate callback checks with an original diagnostic, and keep live
  RetroArch acceptance gated on a permitted host. BIOS or save-device work
  depends on evidence from the selected gameplay target and the relevant scope
  and authority decisions. [Previous Libretro evidence](../docs/verification.md#interactive-libretro-local-path)
- **LibFuturo Player follows.** Evaluate a real GBA session through the public
  SDK and Player with the profile demonstrated in RetroArch. Resolve any API,
  profile, or persistence gap from observed consumer behavior.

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
  local content. The owner approved proceeding with the existing set for v7.0.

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
- The PR projection kept the historical Phase 1–5 directories under
  `.planning/phases/`. They belong to v1.0 and the ARM diagnostic matrix cites
  the Phase 05 source note at its tracked path. A scratch run confirmed that
  blanket cleanup would misarchive them under v6.0. There are no v6.0 active
  phase directories to move. Preserve these paths during milestone startup.
  The archived Phase 22–23 working records remain on the local
  `gsd/v4.0-audio` branch.
