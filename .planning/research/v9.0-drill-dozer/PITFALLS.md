# Domain Pitfalls: Drill Dozer Startup Route

**Domain:** Evidence-backed commercial GBA startup through Gamebloke Libretro and RetroArch  
**Project:** Gamebloke v9.0  
**Researched:** 2026-12-01  
**Overall confidence:** MEDIUM — the profile and boundary contracts are documented, but Drill Dozer has not been traced under this route.

## Evidence Labels

- **Owner decision:** Drill Dozer is the primary route; Castlevania: Aria of Sorrow and Pokémon FireRed are deferred candidates. The requested outcome is one named, repeatable interactive checkpoint.
- **Owner report:** The games show a black screen in RetroArch. This describes the visible result only.
- **Project observation:** `agb` is direct-start, BIOS-free, and ROM-only; backup storage is unmodeled. The current adapter, runner, and local evidence contracts define separate admission, guest, frame, and host observations.
- **Source observation:** Libretro and Nintendo documentation below describe their API and game-manual contracts; neither diagnoses this local run.
- **Inference:** A route may encounter an unmodeled BIOS or cartridge behavior before reaching the requested checkpoint. The route has not established that either is required.
- **Unknown:** Drill Dozer's first guest stop, its first valid frame, and the first checkpoint that requires no unsupported or unauthorized state.

## Critical Pitfalls

### 1. Collapsing the black screen into a machine diagnosis

**What goes wrong:** A frontend image is treated as proof of a loader, BIOS, renderer, or timing failure. This can send implementation toward the wrong layer. **Owner report:** only a black screen is established for the three reported games.

**Why it happens:** Loading content, running the guest, producing a complete frame, invoking the Libretro video callback, and displaying that frame are separate boundaries. Libretro documents that `retro_load_game()` loads content and that `retro_run()` is called repeatedly after a successful load; its API contract does not establish that a valid new machine frame was presented by RetroArch ([core development guide](https://docs.libretro.com/development/cores/developing-cores/)).

**Prevention:** Bind one fresh attempt to the authorized local `.gba` file, core build, `agb` profile/version, BIOS mode, input schedule, and bound. Report loader admission/refusal, guest cycles/instructions and stop/progress, complete-frame validity, callback delivery, and actual RetroArch presentation separately. Advance from the first confirmed failure only; use a runner result to diagnose guest behavior and the frontend run to establish visible presentation.

**Detection:** A receipt says only “launch succeeded,” a screenshot is the only result, or the visible image is called a guest stop without a guest trace.

### 2. Transferring Mario Kart's BIOS stop to Drill Dozer

**What goes wrong:** A BIOS provider, HLE service, or authored stub is added because another title stopped at a BIOS-related SWI, or because Drill Dozer shows a black screen. The prior Mario Kart trace is route-specific; it does not identify this title's first blocker.

**Project observation:** Phase 24 records Thumb SWI `0x0B` and `no-bios-swi` for the Mario Kart route under the current profile. The service-name/semantics mapping remains secondary-source inference; the Nintendo programming manual refers to a separate per-call system-call reference that has not been located ([Phase 24 scope](../PHASE24-SWI-SCOPE.md)).

**Prevention:** Keep the v9.0 baseline on the current `agb` profile and use BIOS only after a Drill Dozer-bound trace establishes the exact BIOS-dependent stop. Do not reuse the Mario Kart SWI interpretation as a Drill Dozer result. The owner-authorized local BIOS file permits only that exact file as a runtime input after identity verification; it does not implement a provider, change the profile, establish acquisition provenance, or clear G4 for authored BIOS-stub code ([project state](../../workstreams/drill-dozer-startup-route/STATE.md), [project scope](../../PROJECT.md)). If BIOS execution is demonstrated to be necessary, a profile/provider and source decision is a real milestone gate before implementation.

**Detection:** The plan says “add BIOS support” before any Drill Dozer guest stop, treats the BIOS file's identity hash as rights evidence, or describes a project stub as official BIOS behavior.

### 3. Choosing a checkpoint that silently requires unsupported backup storage

**What goes wrong:** A title screen or successful start is counted as the requested playable checkpoint, or a first-game route reaches a save-selection/new-game boundary that the ROM-only profile cannot represent. The `agb` profile marks cartridge backup storage unmodeled ([profile](../../../profiles/agb.json)).

**Source observation:** Nintendo's Drill Dozer booklet describes pressing START from the title screen to enter save selection and selecting New Game on first play. It also describes saving progress ([Nintendo instruction booklet](https://www.nintendo.com/eu/media/downloads/games_8/emanuals/game_boy_advance_8/Manual_GameBoyAdvance_DrillDozer_EN.pdf)). The manual does not establish whether the first interactive gameplay checkpoint is reachable without backup support.

**Prevention:** Name the target checkpoint in terms of a guest-visible scene and an input response; do not use a logo/title alone as evidence of playability. Trace whether the route reaches it before any backup access. Do not inspect or create an owner save file: save-file authorization is not part of the supplied local ROM/BIOS permission. If backup behavior is the first confirmed blocker, stop at that named boundary and review the smallest profile and persistence change needed.

**Detection:** A new-game route is claimed without recording save-device behavior, or a save artifact appears in a result, build, or repository.

## Moderate Pitfalls

### 4. Exercising a stale core or inherited RetroArch configuration

**What goes wrong:** The test appears to use Gamebloke but loads another or older module, or settings/remaps from a different RetroArch profile change video, content, or input behavior.

**Source observation:** RetroArch supports explicit core-path selection (`-L`) and explicit config selection (`--config`); its documented configuration layers global settings with core, directory, and game overrides, while input remaps are handled separately ([CLI guide](https://docs.libretro.com/guides/cli-intro/), [override guide](https://docs.libretro.com/guides/overrides/)).

**Prevention:** Use the prepared isolated configuration and explicit path to the intended Gamebloke module. Record RetroArch version, loaded module identity, effective config identity, video driver, and the relevant remap/input path. Use verbose logging for the bounded run. Do not “fix” emulator behavior until the consumer under test is identified.

**Detection:** The launch relies on automatic core association, the default user configuration, an unrecorded core directory, or only the file name shown in a menu.

### 5. Treating Drill Dozer's rumble feature as a startup dependency

**What goes wrong:** The cartridge's rumble feature is used to justify a peripheral implementation before evidence shows that it affects guest progress. That broadens the milestone and distracts from the black-screen attribution.

**Source observation:** Nintendo's booklet says Drill Dozer includes a built-in Rumble Pak feature and presents it as an on/off game setting. It documents rumble feedback during play, but does not say rumble is required to load the game or reach gameplay ([Nintendo instruction booklet](https://www.nintendo.com/eu/media/downloads/games_8/emanuals/game_boy_advance_8/Manual_GameBoyAdvance_DrillDozer_EN.pdf)).

**Inference (MEDIUM):** Rumble is a separate feature candidate, not a demonstrated startup prerequisite. Keep it deferred unless a route trace shows cartridge accesses that block or alter the named checkpoint. A missing rumble effect alone is not a black-screen explanation.

### 6. Letting the tested tuple drift or treating content as trusted

**What goes wrong:** A replay changes content revision, profile version, BIOS mode, fresh-state policy, input timing, or bound without recording the change; alternatively, the ROM header or digest is treated as permission or safe extents.

**Prevention:** Bind each attempt to the exact direct `.gba` file admitted by the owner-authorized manifest/receipt, its digest, the core/source build, profile ID/version, BIOS provider, fresh-state rule, logical inputs, and cycle/frame bound. Keep regular `.gba` files directly in the authorized `gameplay-test/` directory only; do not inspect nested directories or other extensions. Hashes bind identity, not rights. Treat ROM and BIOS bytes as untrusted: validate declared lengths/extents before allocation or mutation and preserve documented refusal status/postconditions. Keep ROM, BIOS, private traces, saves, and raw captures out of Git, public CI, and shared research artifacts.

**Detection:** A result omits part of the tuple, reads an unauthorized save or BIOS, includes private content-derived data publicly, or cannot be replayed from a fresh state.

### 7. Turning one route into a broad compatibility claim

**What goes wrong:** One boot, title screen, frame hash, or one-title checkpoint is promoted to “GBA compatible,” or the same claim is inferred for Castlevania and FireRed.

**Prevention:** State only the exact Drill Dozer content/profile/BIOS/cartridge/input route and the checkpoint actually evidenced. A repeated hash establishes repeatability, not an independent correctness oracle. Do not add follow-up titles unless Drill Dozer yields evidence that a blocker is shared or the owner selects a later route.

**Detection:** Claims omit BIOS/profile or cartridge conditions, imply hardware accuracy, or cite Mario Kart/other-emulator behavior as proof for this route.

## Adversarial Feasibility Review

The milestone goal is **not yet proven feasible** under the current machine profile. The approved local `.gba` input and existing RetroArch path permit a bounded diagnosis, but the game route has no observed loader result or guest trace. The current profile has no BIOS provider and no backup storage; either could stop progress, but neither is established by the reported black screen. A first gameplay checkpoint may require crossing the manual's save-selection/new-game flow. If the first confirmed blocker requires a new BIOS provider, backup device, or profile change beyond the approved conditional scope, preserve the exact stop and bring that scope decision forward instead of silently changing the profile.

The strongest early falsifier is a fresh, route-bound run that shows one of these outcomes: content is refused; a specific guest exception/stop occurs before a valid frame; guest progress continues but no complete frame is published; or a valid frame reaches Libretro but RetroArch does not present/respond to it. The layer that first fails determines the next scope. Stop speculative BIOS, rumble, save-device, renderer, timing, or input work when an earlier layer explains the symptom.

## Phase-Specific Warnings

| Topic | Likely pitfall | Mitigation |
|---|---|---|
| Route baseline | Wrong/stale content, core, profile, or config is blamed on the emulator | Bind exact local tuple; explicit core and isolated config |
| BIOS decision | Mario Kart SWI or a black screen is transferred to Drill Dozer | Require Drill Dozer trace and reviewed source/provider scope; retain G4 |
| Checkpoint | Title presentation is called playable or a save boundary is skipped | Name a semantic input-responsive gameplay checkpoint and trace first backup access |
| RetroArch acceptance | Callback is mistaken for displayed pixels or user input | Record valid raw frame, callback, actual presentation, and input response separately |
| Cartridge feature | Rumble is treated as the cause of startup failure | Defer unless route evidence shows it blocks the checkpoint |
| Compatibility claim | One title/profile result is generalized | Bind claim to exact content, profile, BIOS mode, and observed checkpoint |

## Sources and Confidence

- **HIGH, project observation/owner decision:** [Project scope](../../PROJECT.md), [provisional compatibility scope](../NEXT-MILESTONE-COMPATIBILITY-SCOPE.md), [Phase 24 SWI scope](../PHASE24-SWI-SCOPE.md), [`agb` profile](../../../profiles/agb.json), and [profile documentation](../../../docs/profile-agb.md).
- **MEDIUM, official API guidance:** [Libretro core development](https://docs.libretro.com/development/cores/developing-cores/), [RetroArch CLI](https://docs.libretro.com/guides/cli-intro/), and [configuration overrides](https://docs.libretro.com/guides/overrides/). These explain API/launch boundaries; they do not establish the actual loaded module or local display behavior.
- **MEDIUM, Nintendo-authored game documentation hosted on Nintendo's site:** [Drill Dozer instruction booklet](https://www.nintendo.com/eu/media/downloads/games_8/emanuals/game_boy_advance_8/Manual_GameBoyAdvance_DrillDozer_EN.pdf). It establishes documented controls, save flow, and rumble feature; it does not establish Gamebloke compatibility or hardware access details.
- **UNKNOWN:** First Drill Dozer blocker, first complete frame, backup-device requirement for the selected checkpoint, BIOS dependence, and exact RetroArch presentation/input result on the host.
