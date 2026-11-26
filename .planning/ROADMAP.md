# Roadmap: Gamebloke

## Milestones

- ✅ **v1.0 Evidence Spine** — Archived 2026-11-15 with Phase 6 incomplete and `DIAG-04` / `DET-02` carried forward. See [archive](milestones/v1.0-ROADMAP.md) and [audit](milestones/v1.0-MILESTONE-AUDIT.md).
- ✅ **v2.0 Time, Interrupts, DMA, First Pixels** — Completed locally 2026-11-19; scoped Playable 0 demo accepted. No software release or hardware qualification claimed. See [archive](milestones/v2.0-ROADMAP.md).
- ✅ **v3.0 PPU Modes and Composition** — Completed locally 2026-11-21; deterministic modes 0–5 and composition model verified. No software release or hardware qualification claimed. See [archive](milestones/v3.0-ROADMAP.md) and [audit](milestones/v3.0-MILESTONE-AUDIT.md).
- ✅ **v4.0 Audio** — Completed locally 2026-11-23; 13/13 requirements, four phases, and five integration flows verified. See [archive](milestones/v4.0-ROADMAP.md) and [audit](milestones/v4.0-MILESTONE-AUDIT.md).
- ✅ **v5.0 Deterministic Core API and Installed Consumer Proof** — Completed locally 2026-11-24; 9/9 requirements and both phases verified. See [archive](milestones/v5.0-ROADMAP.md) and [audit](milestones/v5.0-MILESTONE-AUDIT.md).
- ✅ **v6.0 Public API Host Session Readiness** — Completed locally 2026-11-25 with both phases and both end-to-end flows verified. Merged to `main` with required hosted CI green after the follow-up fixes. See [archive](milestones/v6.0-ROADMAP.md), [integration PR](https://github.com/szTheory/gamebloke/pull/9), and [hosted CI](https://github.com/szTheory/gamebloke/actions/runs/45755215519).

## Rolling Horizon

Refreshed on 2026-11-26 after the v6.0 merge and the v7.0 scope decision. The
owner selected RetroArch first, then LibFuturo Player, then Playstead through
LibFuturo. The v7.0 requirements and phase roadmap are pending review.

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
