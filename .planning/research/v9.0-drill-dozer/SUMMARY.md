# Research Summary: v9.0 Drill Dozer Startup Route

**Project:** Gamebloke  
**Domain:** Commercial Game Boy Advance compatibility through a canonical emulator core, Libretro, and RetroArch  
**Researched:** 2026-12-01  
**Confidence:** MEDIUM

## Executive Summary

Gamebloke is an accuracy-oriented GBA emulator with one canonical machine implementation and host adapters. For this milestone, the owner selected Drill Dozer as the sole primary commercial route; the black screen reported in RetroArch is an observation about presentation, not a diagnosis of loading, guest execution, frame generation, or frontend delivery. Castlevania: Aria of Sorrow and Pokémon FireRed remain follow-up candidates.

The recommendation is to reuse the existing C17 core, deterministic runner, Libretro adapter, and installed RetroArch. Establish a fresh, bounded route with separate evidence for content admission, guest progress or stop, complete-frame validity, Libretro callback delivery, and actual RetroArch presentation and input response. Advance only the first demonstrated blocker, replay the same route after each material fix, and stop at a named interactive checkpoint. The principal risks are attributing the symptom to the wrong layer, transferring Mario Kart's separate SWI result to Drill Dozer, and silently expanding into BIOS or cartridge-save support before the route demonstrates a need.

## Key Findings

### Recommended Stack

Reuse the existing toolchain and runtime path. The research found no reason to introduce another emulator framework, dependency, package manager, or compiler. The deterministic runner is the guest-diagnosis surface; the installed Gamebloke Libretro core in RetroArch is the consumer-presentation surface. Their results should be bound to the same content identity, machine profile, and core build while remaining separate executions and observations.

**Core technologies:**

- **C17 canonical Gamebloke core:** preserves one implementation of CPU, bus, cartridge, PPU, and audio behavior.
- **CMake, Ninja, and the supported host compiler:** build the existing runner and macOS Libretro module without adding a toolchain.
- **In-tree deterministic runner:** provides fresh state, bounded cycles, timed logical input, traces, and machine-readable guest/frame results.
- **Existing Libretro adapter and RetroArch:** exercise the real in-memory loading and callback path, then establish visible host presentation and input response.
- **Ignored local route receipts:** bind content, build, profile, input, bounds, frontend configuration, and outcomes without placing commercial content or private evidence in source control or public CI.

The current `agb` profile is version 16, direct-start, BIOS-free, and ROM-only. Keep it for the first diagnosis. The exact ignored `private/owner-roms/gba_bios.bin` was identity-checked and is authorized only as a local runtime input after identity verification. That identity does not establish acquisition provenance or authorize BIOS-provider/profile implementation, public CI, committing, uploading, or redistribution. Authored BIOS-stub code remains behind the separate G4 review gate.

### Expected Features

**Must have (table stakes):**

- A fresh attempt bound to the exact local `.gba`, core/build, profile/version, BIOS mode, logical input, and execution bound.
- Separate outcomes for loader admission/refusal; guest progress, cycles/instructions, and stop reason; valid complete frame; Libretro video callback; and RetroArch presentation.
- One bounded, named, input-responsive Drill Dozer checkpoint. A logo or title screen alone is not sufficient.
- A fresh replay of the same route after each material fix, with any changed route tuple recorded.
- A BIOS decision only when Drill Dozer's own trace identifies a BIOS-dependent stop and the provider/profile choice passes its applicable source and authority gates.

The approved local game inputs are regular `.gba` files directly inside `private/owner-roms/gameplay-test/`; this route does not extend to nested directories or other file extensions. Keep game and BIOS bytes, private digests, traces, and captures in ignored local storage.

**Should have (differentiators):**

- Machine-readable route disposition with explicit missing/skipped states, so a screenshot or repeated frame hash is not mistaken for a full diagnosis.
- A small original regression for a confirmed, separable blocker, after its source, license, notices, digest, BIOS needs, and permitted use are reviewed.
- A later second-title comparison only if Drill Dozer evidence suggests a shared blocker or a subsequent scope decision selects it.

**Defer (later scope):**

- Castlevania and Pokémon FireRed probing/implementation until the Drill Dozer route establishes a useful checkpoint or a shared cause.
- Generic BIOS/HLE or authored stub behavior, profile changes, backup-storage support, rumble, RTC, and broad peripheral or compatibility claims unless the selected route demonstrates the need and applicable gates are resolved.
- Commercial ROM/BIOS bytes or private content evidence in commits, shared research artifacts, or public CI.

### Architecture Approach

Use one canonical machine, with a deterministic runner for guest attribution and the Libretro adapter plus actual RetroArch for consumer behavior. Record each boundary independently in a route receipt. The runner can establish guest progress and frame-capture state, but it cannot establish Libretro callback delivery or RetroArch display. A callback cannot establish that the window displayed the new frame. Replay from fresh state after each material change and keep the final claim specific to the observed content/profile/BIOS/input route.

**Major components:**

1. **Route launcher and isolated RetroArch runtime** — selects and records the exact local content, Gamebloke module, configuration, frontend version, video driver, and relevant input mapping.
2. **Canonical machine and deterministic runner** — execute the guest under explicit profile, fresh state, cycle/frame bounds, and timed logical input; capture progress, stop reason, trace, and frame validity.
3. **Libretro adapter** — passes in-memory content to the canonical loader, advances the same machine, translates logical input, and delivers callbacks.
4. **Route receipt** — joins the exact attempt tuple to its distinct admission, guest, frame, callback, and visible-presentation results.

For the first run, the same content/profile/build identity should be used for the runner and frontend route, but their execution results must not be conflated. Current `agb` is direct-start with `bios_provider: none`; BIOS file access belongs at a host/provider boundary, never inside deterministic machine logic, and only after the route and scope gates justify it.

### Critical Pitfalls

1. **Calling a black screen a BIOS or renderer diagnosis** — first record admission, guest progress/stop, valid frame, callback, and actual frontend presentation separately; advance from the earliest confirmed failure.
2. **Transferring Mario Kart's SWI result to Drill Dozer** — Phase 24 measured Thumb SWI `0x0B` and `no-bios-swi` on a different route. The likely `CpuSet` interpretation remains secondary-source inference and is not evidence of Drill Dozer's first blocker.
3. **Missing a save-selection boundary** — the official Drill Dozer booklet documents title-screen save selection and New Game. Backup storage is unmodeled in `agb`; whether it blocks the chosen checkpoint is unknown. If it is the first confirmed blocker, stop at that boundary and review the smallest profile/persistence change. The supplied authority does not include save-file use.
4. **Testing the wrong core or inherited frontend settings** — use explicit module and isolated configuration, and record the loaded core, config, RetroArch version, video driver, and relevant remap. A default launch can hide stale modules or overrides.
5. **Expanding for rumble or broad compatibility without route evidence** — the booklet describes rumble as a game feature but does not establish it as a startup requirement. A one-title checkpoint qualifies only the recorded route, not other games or GBA compatibility generally.

## Implications for Roadmap

Based on the research, use a narrow, evidence-led sequence:

### Phase 1: Drill Dozer Route Baseline

**Rationale:** No loader result, guest trace, valid-frame result, callback result, or frontend attribution for Drill Dozer has been established. The baseline decides which layer should receive work.

**Delivers:** A fresh, bounded, private route receipt tied to the authorized local `.gba`, current `agb` v16 profile, core build, logical input, and explicit execution bounds. Reports admission/refusal, guest progress/stop, valid-frame status, callback delivery, and actual RetroArch presentation separately.

**Addresses:** Exact route binding and layered launch disposition from FEATURES; runner, adapter, frontend, and receipt components from ARCHITECTURE.

**Avoids:** Treating a black screen as diagnosis, stale core/config attribution, or transferring Mario Kart's SWI result. No ROM/BIOS bytes or private evidence enter Git or public CI.

### Phase 2: First Demonstrated Blocker

**Rationale:** A fix should follow the baseline's first confirmed failure, not a speculative compatibility wish list. The route may identify a guest exception, frame path, callback/presentation issue, or another concrete boundary.

**Delivers:** The smallest source-supported change and, when separable and rights-reviewed, a small original regression for the confirmed behavior. If the first blocker is BIOS- or backup-storage-dependent, record the stop and resolve the relevant provider/profile/source/authority gate before implementation expands.

**Uses:** Existing C17/CMake/Ninja, the deterministic runner, and canonical core. BIOS support is conditional, not an assumed deliverable; exact-file local runtime authority does not clear the profile/provider decision or G4 for authored stub code.

**Avoids:** Broad BIOS/HLE, save, rumble, timing, or renderer work without route evidence. The Nintendo booklet makes backup storage an adversarial checkpoint candidate, not a measured requirement.

### Phase 3: Same-Route Replay and Interactive Checkpoint

**Rationale:** A material fix is not sufficient until the same route is replayed from fresh state and the installed consumer path reaches the target.

**Delivers:** A repeatable, named, semantic Drill Dozer checkpoint with logical input response, valid frame and presentation evidence, exact route conditions, and the next blocker recorded if the checkpoint remains unreachable.

**Implements:** The Libretro/RetroArch consumer and route-receipt contract. Reuse prior generic adapter/frontend evidence where it covers the same boundary; add only route-specific assertions.

**Avoids:** Promoting a boot, title, screenshot, or matching hash into gameplay or hardware-accuracy evidence; claiming results for Castlevania, FireRed, or broad GBA compatibility.

### Phase Ordering Rationale

- Establish the route tuple and first failing boundary before changing the machine profile or adding device behavior.
- Use the runner to attribute guest behavior, then the installed Libretro/RetroArch path to establish callback and visible consumer results. Keep these as related but separate runs.
- Replay the same route after each material fix; do not infer later PPU, timing, audio, save, or peripheral work from an earlier stop.
- Keep follow-up titles deferred unless measured evidence supports a shared blocker or a later owner decision changes the scope.

### Research Flags

Phases likely needing deeper research during planning:

- **Phase 1:** Confirm the existing private receipt/runner fields bind all required route facts; scope only the minimal missing fields. Verify local RetroArch/core/config identities during the approved route check rather than relying on prior setup documentation.
- **Phase 2 (conditional):** If Drill Dozer evidence names a BIOS service or backup device, perform focused primary-source and profile/rights review for that behavior before planning implementation. Do not repeat generic SWI research absent such evidence.

Phases with standard patterns:

- **Phase 3:** Fresh bounded replay and the Libretro load/run/callback lifecycle are documented project patterns and official API contracts. Actual visible presentation/input remains a host observation and must be recorded distinctly.

## Confidence Assessment

| Area | Confidence | Notes |
|-------|------------|-------|
| Stack | MEDIUM | Existing Gamebloke toolchain and boundaries are documented; local RetroArch runtime identity and this title's route have not been observed. |
| Features | MEDIUM | The route and evidence needs are clear; the first blocker and useful checkpoint remain unknown. |
| Architecture | MEDIUM | Project code and Libretro contracts support the boundary design; neither establishes Drill Dozer behavior or this host's display outcome. |
| Pitfalls | MEDIUM | Strong project and official-doc basis for attribution, backup-flow, and rumble cautions; the route-specific consequences remain unmeasured. |

**Overall confidence:** MEDIUM

### Gaps to Address

- **Drill Dozer route outcome:** No game-specific loader admission, guest progress/stop, valid-frame, callback, or RetroArch-presentation evidence exists yet. Establish this in the first phase.
- **Named gameplay checkpoint:** Its exact state, input, and whether it crosses a save-selection boundary are unknown. Select it from route evidence; a title screen alone does not qualify.
- **Conditional BIOS need:** The exact local BIOS identity is supported, but acquisition provenance is unknown and the current profile/core does not provide it. Only a Drill Dozer-specific trace can trigger a focused provider/profile/source decision; authored stub code still requires G4 review.
- **Backup storage:** `agb` does not model it, and the booklet documents a save flow, but no evidence shows it blocks initial gameplay. Save-file authorization is not included.
- **Host/frontend behavior:** The correct installed module, effective configuration, callback, visible frame, and input response for this route remain to be recorded.
- **Commercial fixture automation:** Any original regression fixture needs its own rights/provenance review; the commercial game remains local and excluded from source control and public CI.

## Sources

### Project-owned evidence and decisions

- [Stack research](STACK.md), [feature research](FEATURES.md), [architecture research](ARCHITECTURE.md), and [pitfalls research](PITFALLS.md) — current project boundaries, proposed route evidence, and unresolved route questions.
- [Provisional next-milestone compatibility scope](../NEXT-MILESTONE-COMPATIBILITY-SCOPE.md) — prior route findings, scope alternatives, and exact BIOS-file authorization. The Mario Kart measurements are route-specific and are not evidence about Drill Dozer.
- [Phase 24 SWI scope](../PHASE24-SWI-SCOPE.md) — measured Mario Kart Thumb SWI `0x0B` stop and its limits: likely `CpuSet` remains a secondary-source interpretation; the route handoff remains incomplete.
- [`agb` profile](../../../profiles/agb.json), [profile documentation](../../../docs/profile-agb.md), [Libretro adapter](../../../adapters/libretro/gamebloke_libretro.c), and [runner](../../../runner/run.c) — project implementation/profile observations, not independent hardware qualification.

### Primary and official sources

- [Libretro core development overview](https://docs.libretro.com/development/cores/developing-cores/) and [Libretro ABI header](https://github.com/libretro/libretro-common/blob/master/include/libretro.h) — content loading, run lifecycle, and callback contracts; these do not prove frontend presentation.
- [RetroArch CLI guide](https://docs.libretro.com/guides/cli-intro/) and [configuration override guide](https://docs.libretro.com/guides/overrides/) — explicit core/config selection and layered settings.
- [Nintendo Drill Dozer instruction booklet](https://www.nintendo.com/eu/media/downloads/games_8/emanuals/game_boy_advance_8/Manual_GameBoyAdvance_DrillDozer_EN.pdf) — documented save-selection flow and rumble setting. It does not establish Gamebloke compatibility or that either feature blocks startup.

---
*Research completed: 2026-12-01*  
*Ready for roadmap: yes, with the route-specific unknowns above kept explicit.*
