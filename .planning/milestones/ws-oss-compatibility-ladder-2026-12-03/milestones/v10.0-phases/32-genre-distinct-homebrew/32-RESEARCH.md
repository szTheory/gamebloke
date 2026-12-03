# Phase 32: Genre-Distinct Homebrew — Research

**Researched:** 2026-12-02  
**Domain:** Rights-gated GBA homebrew fixture admission and headless behavior evidence  
**Confidence:** LOW overall; exact source behavior is read from the pinned tree, while packaged rights, reproducible build inputs, and profile fit remain unresolved.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

### Candidate order and fixture admission
- The owner-selected order is Solar Guard first; only if it is unsuitable may one individually selected Microjam game be assessed, and only if it adds distinct evidence and independently passes the same admission checks.
- Review the exact packaged source, assets, terms, notices, build inputs, profile fit, save behavior, and device requirements before admitting any candidate. Treat missing or unclear evidence as a failed admission prerequisite; do not fetch, build, or run a fixture before its required review.
- If neither candidate qualifies, report the reason for each assessed route, any checks excluded by the stopping rule, and the evidence that could reopen the decision. A refusal, incomplete route, or missing result counts as zero fixture passes.

### Profile and execution boundary
- Reuse the existing headless `agb` direct-start, BIOS-none, ROM-only profile with fresh machine state and deterministic bounded logical input.
- Do not use BIOS files or implementations, save files or persistence, unsupported peripherals, commercial content, owner files, or RetroArch GUI interaction in this phase.

### Checkpoint and result evidence
- Select one fixed scenario only after tracing it to the exact candidate source. Its pass condition must be a machine-readable semantic input/result checkpoint, with a negative control that distinguishes the expected action from an unchanged state.
- Record applicable raw video or other byte-level output separately from guest semantics. A digest or repeatable image alone is not a semantic oracle or a compatibility claim.
- If the guest stops before the source-confirmed checkpoint or no reliable distinguishing result is available, name the observed boundary and leave the checkpoint unverified.

### CI value and measured cost
- If a fixture qualifies, prefer the existing ARM diagnostics lane and the Phase 31 admission/evidence pattern. Retain recurring CI only when the route adds a distinct observable behavior or recurring failure class and its measured cost is justified; add no separate lane without distinct value.
- Keep setup, build, route, and full workflow measurements separate. Do not present per-test duration as marginal workflow cost or emulator throughput.

### Decided autonomously
- Reuse the existing manifest, CMake/CTest registration, pinned-source, and fail-closed admission patterns where they fit; this can be changed cheaply before implementation.
- Minimize the candidate's imported and built file set to the exact route dependencies after source and asset review; omitting unused source/assets is easy to revise before admission.
- Derive the checkpoint and its control from the selected source instead of assuming a previously proposed mission or input sequence; the scenario is cheap to adjust before it becomes a pinned fixture contract.
- Preserve named refusals and zero-pass accounting for all blocked or unverified outcomes; this is additive evidence and does not change the existing route.

### the agent's Discretion
- Choose the smallest source-grounded implementation and documentation changes that satisfy the route criteria.
- Reuse existing runner and test interfaces where they expose the needed semantic result without changing the substantive guest route; avoid adding dependencies or instrumentation that materially changes the behavior under test.

### Deferred Ideas (OUT OF SCOPE)
BIOS boot or replacement BIOS work, authored BIOS code, save support, commercial ROM testing, RetroArch GUI testing, physical hardware qualification, and any estimate of the commercial compatibility gap remain outside this phase. Selection of an external test belongs to Phase 33.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| HOME-02 | A second, genre-distinct homebrew route is admitted only if its exact packaged assets and source terms, reproducible build, no-save and device behavior, and observable result are reviewed. If no candidate passes those gates, the route records the concrete blocker and remains deferred. | Solar Guard has a source-confirmed shooter event but unresolved packaged audio terms and unpinned build inputs. [CITED: [Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile), [soundtrack README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Original%20Soundtrack/README.md)] Ghost Capture has distinct interaction and framework SRAM access. [CITED: [game source](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/ghost_capture_game.cpp), [SRAM implementation](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_sram_data.cpp)] Neither route is admitted; a deferral records blockers and zero passes. |

**Planning-time snapshot** — at the time this research was written, before the documented deferral was completed, HOME-02 was unchecked in `.planning/workstreams/oss-compatibility-ladder/REQUIREMENTS.md:32-35`:
> - [ ] **HOME-02**: A second, genre-distinct homebrew route is admitted only if
>   its exact packaged assets and source terms, reproducible build, no-save and
>   device behavior, and observable result are reviewed. If no candidate passes
>   those gates, the route records the concrete blocker and remains deferred.

The current requirements file marks HOME-02 complete through the documented deferral; this excerpt preserves its planning-time status.
</phase_requirements>

## Summary

Solar Guard is the first candidate at the pin already recorded in the candidate research. [VERIFIED: .planning/research/v10-open-gba-compatibility/HOMEBREW-CANDIDATES.md:22] The exact source record says:
> `main` resolved to `7418bdbeccbc62366e1abd57526402990973d9a8`.

Mission 1 describes a shooter event: a player laser can damage and destroy orbital junk, decrementing the remaining-object count. This is potentially distinct from Phase 31's input-to-video/replay evidence; it has not been run and is not emulator evidence. [CITED: [pinned commit](https://github.com/Deft-Spade/Solar-Guard/commit/7418bdbeccbc62366e1abd57526402990973d9a8), [mission source](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/src/missions.cpp), [Phase 31 result](../31-modern-rkanoid-route/31-RKANOID-RESULT.json)]

Admission should stop before any build: Solar Guard's Makefile selects whole graphics and audio directories; its soundtrack README says tracker files use OpenMPT example samples and/or Windows GM.DLS without recording those samples' redistribution terms. Its Makefile also points at a separate Butano checkout, with no engine revision or compiler/converter lock observed in the pinned project tree. These are missing admission evidence under the locked rule, not proof that the route can never qualify. [CITED: [Solar Guard Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile), [soundtrack README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Original%20Soundtrack/README.md), [pinned source tree](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8)]

The conditional Microjam fallback assessed was only Ghost Capture. Its moving-target grab action is distinct, and its game-specific credits declare CC0 for graphics and sound. The full framework reads SRAM at core initialization and can clear/write it; that conflicts with save=none before the microgame starts. It is not admissible without a separately reviewed no-SRAM variant and pinned build. [CITED: [Microjam README](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/README.md), [Ghost Capture source](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/ghost_capture_game.cpp), [SRAM implementation](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_sram_data.cpp), [core initialization](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_core.cpp)]

**Primary recommendation:** Plan Phase 32 as a documented deferral with zero fixture passes. Record Solar Guard's unresolved audio-sample terms and missing reproducible engine/toolchain pin, and Ghost Capture's framework SRAM read/clear/write blocker. Exclude source import, build, guest route, and CI registration. Reopen only when exact terms, build inputs, profile behavior, and a semantic result contract are documented.

**Adversarial evidence check:** The source confirms a collision-triggered target-count change, which is a plausible shooter-specific guest event. [CITED: [Mission 1 source](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/src/missions.cpp)] Inference: this can add behavior beyond Phase 31 only if a semantic guest witness distinguishes target destruction from a menu, animation, sound, or frame change. Without that witness and a same-prefix no-fire control, the evidence would still be another input-to-video route and should not be counted as genre-distinct machine behavior. The route has not been run, and no witness feasibility has been established. [CITED: [Phase 31 result](../31-modern-rkanoid-route/31-RKANOID-RESULT.json)]

## Candidate Disposition and Reopen Evidence

| Candidate | Concrete failed or unresolved gate | Checks excluded by the stop rule | Evidence required to reopen |
|-----------|------------------------------------|---------------------------------|-----------------------------|
| Solar Guard at `7418bdbeccbc62366e1abd57526402990973d9a8` | Exact mapping of the broad packaged graphics/audio directories to Mission 1 files is incomplete; redistribution terms for embedded OpenMPT ExampleSongs/Windows GM.DLS samples are not established; Butano, compiler, Python/converter versions are not pinned. Game-source search found no explicit save or named optional-device calls, but unpinned dependency behavior and exact-profile direct start are unknown. [CITED: [Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile), [soundtrack README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Original%20Soundtrack/README.md), [pinned source tree](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8)] | Do not import/materialize source, invoke Make/asset converters, generate or hash a ROM, perform clean-build reproducibility comparison, start the game under Gamebloke, select or replay an input scenario, assert semantic/byte outputs, or register CI. | Exact file-to-credit map for the selected route; terms and notice obligations for each packaged binary/sample; pinned Butano and toolchain/converter inputs; reviewed dependency call path showing no persistent storage or unsupported device use; reproducible output digest; source-preserving semantic target marker and same-prefix no-fire control; only then bounded `agb` direct-start route evidence. |
| Microjam `ghost_capture` at `26a0067d5117828f89503644740a616d9f4e73f1` | Framework initialization reads SRAM and may clear/write it before selecting the game, which conflicts with save=none. The fallback also uses framework random state and has unpinned build dependencies. [CITED: [core initialization](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_core.cpp), [SRAM implementation](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_sram_data.cpp), [game source](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/ghost_capture_game.cpp)] | Do not import, patch out SRAM, build, run, seed randomness experimentally, or include the fallback in a test lane. | Reopen only if Solar Guard is deemed unsuitable and this one game still adds distinct value, then review a single-game source/asset lock and terms, prove the entire no-SRAM path, make randomness deterministic without changing its action semantics, pin all build inputs, and specify a semantic capture marker with a no-grab negative control. |

No candidate currently qualifies; the recorded outcome is zero fixture passes. No build, import, ROM generation, or game run was performed. [CITED: Phase 32 `HOME-02` and locked admission decisions above; candidate source citations in this table]

## Solar Guard Package and Rights Inventory

The candidate Makefile selects its complete `graphics` and `audio` directories. The source tree has 14 third-party art attribution directories; their READMEs make the following declarations. These are upstream declarations, not an independent license review. The source-level art names have not been mapped one-to-one to each generated asset consumed by Mission 1, so this table does not establish the exact redistributable package. [CITED: [Solar Guard Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile), [Art Acknowledgments](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments)]

| Attribution directory / credited asset | Declaration in its pinned README | Admission note |
|-----------------------------------------|----------------------------------|----------------|
| ArthCarvalho — Planet Orbit Background | OGA-BY 3.0 | Verify exact generated files and required attribution. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/ArthCarvalho%20-%20Planet%20Orbit%20Background)] |
| Eikester — Space Ships | CC-BY 3.0 | Verify exact generated files and required attribution. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/Eikester%20-%20Space%20Ships)] |
| FunwithPixels — Brown Asteroid | CC-BY 4.0, CC-BY 3.0, CC-BY-SA 4.0, and CC-BY-SA 3.0 are listed; README says all are used simultaneously | Declaration is ambiguous; clarify applicable terms before redistribution. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/FunwithPixels%20-%20Brown%20Asteroid)] |
| Ivan Voirol — Grid HUD | CC-BY 3.0, GPL 3.0, and GPL 2.0 are listed; README selects CC-BY 3.0 | Preserve selected declaration and attribution if this asset is packaged. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/Ivan%20Voirol%20-%20Grid%20HUD)] |
| MillionthVector — Faction9 Spacestations | CC-BY 3.0 | Verify exact generated files and required attribution. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/MillionthVector%20-%20Faction9%20Spacestations)] |
| MillionthVector — Textured space station | CC-BY 3.0 | Verify exact generated files and required attribution. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/MillionthVector%20-%20Textured%20space%20station)] |
| NASA — Asteroid Belt | Original public-domain material; derivatives declared CC0 | Keep original-source and derivative scopes distinct in any notice. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/NASA%20-%20Asteroid%20Belt)] |
| NaksRifati — Space Carrier | CC0 | Verify exact generated files. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/NaksRifati%20-%20Space%20Carrier)] |
| Rawdanitsu — Some Top-down spaceships | CC0 | Verify exact generated files. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/Rawdanitsu%20-%20Some%20Top-down%20spaceships)] |
| ShinyOgre — Solar System | CC-BY-SA 3.0 | Verify exact generated files and attribution/share-alike notice obligations. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/ShinyOgre%20-%20Solar%20System)] |
| Skorpio — Top-down Space Fighters | CC-BY-SA 3.0 selected from CC-BY-SA 3.0 / GPL 3.0 declarations | Verify selected declaration and generated files. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/Skorpio%20-%20Top-down%20Space%20Fighters)] |
| Sparklin Labs — font-8x8 | CC0 | Verify exact generated files. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/Sparklin%20Labs%20-%20font-8x8)] |
| The_Scientist___ — Asteroids/Debris Set | CC0 | Verify exact generated files. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/The_Scientist___%20-%20Asteroids%20Debris%20Set)] |
| nareiK — Space Ships | CC-BY 3.0 | Verify exact generated files and required attribution. [CITED: [pinned attribution](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments/nareiK%20-%20Space%20Ships)] |

The soundtrack README says the `.it` tracker files are used by the game and names OpenMPT ExampleSongs/Samples and/or Windows GM.DLS as sample sources; terms for samples embedded in the packaged audio are not established. The build includes the whole audio directory, so this is a blocking rights question unless an exact route asset map clears the packaged files or a reviewed source variant removes them without changing the target behavior. [CITED: [soundtrack README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Original%20Soundtrack/README.md), [Solar Guard Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile)]

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Candidate source, asset, and license admission | Build/CI admission gate | Fixture evidence record | Reject incomplete scope before import/build; Phase 31 provides an admission-first pattern. [CITED: [Phase 31 fixture notice](../../../../../../tests/fixtures/rkanoid-homebrew-NOTICE.md)] |
| Reproducible source build | Build/CI toolchain | Source lock | Solar Guard delegates to an external Butano checkout and asset conversion; those inputs must be fixed before output comparison. [CITED: [Solar Guard Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile)] |
| Shooter/microgame action and result | Emulated guest | Test-only guest witness | The guest source owns asteroid destruction or ghost capture; a changed frame alone does not assert either event. [CITED: [Solar Guard mission](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/src/missions.cpp), [Ghost Capture](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/ghost_capture_game.cpp)] |
| Fresh-state input and result observation | Headless runner | CTest/ARM diagnostics lane | Keep timed input, guest/mailbox, stop reason, and raw outputs separate. [VERIFIED: include/gamebloke/gamebloke.h:972-997; runner/run.h:200-247] |

## Standard Stack

### Core

| Library / component | Version | Purpose | Why Standard |
|---------------------|---------|---------|--------------|
| Existing fixture manifest, source lock, and CMake/CTest gate | Current project implementation | Bind source scope, notices, recipe, artifact identity, and fail-closed admission | Reuse the Phase 31 importer and evidence contract rather than adding another one. [CITED: [Phase 31 notice](../../../../../../tests/fixtures/rkanoid-homebrew-NOTICE.md), [Phase 31 summary](../31-modern-rkanoid-route/31-01-SUMMARY.md)] |
| Gamebloke headless runner | Current project implementation | Replay bounded logical input and report semantic result, stop, raw video, and raw audio | Current profile and observations already exist. [VERIFIED: include/gamebloke/gamebloke.h:972-997; runner/run.h:200-247] |
| Solar Guard source | Commit recorded verbatim below | Conditional shooter candidate | Previously selected exact revision; its current asset/build scope is not admitted. |

### Candidate build inputs (not yet approved)

| Input | Version / status | Purpose | Planning direction |
|------|------------------|---------|-------------------|
| Butano | No revision recorded in the checked Solar Guard project tree | GBA C++ engine and make rules | Do not build until an exact revision is selected and recorded. Current official docs name devkitARM and Wonderful Toolchain paths but do not establish the versions used by Solar Guard. [CITED: [Solar Guard Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile), [Butano getting started](https://gvaliente.github.io/butano/getting_started.html)] |
| GNU Make | Invoked; no version pin in candidate recipe | Run candidate Makefile | Pin the exact executable in a clean build recipe. [CITED: [Solar Guard Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile)] |
| Python and Butano asset/audio converters | Makefile names generic python; exact versions not recorded | Asset conversion and build generation | Lock versions only after rights admission. No install command is recommended here. [CITED: [Solar Guard Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile), [Butano getting started](https://gvaliente.github.io/butano/getting_started.html)] |
| Microjam framework | Commit `26a0067d5117828f89503644740a616d9f4e73f1` | Conditional candidate app framework | Do not import as-is: core initialization reads/clears/writes SRAM and the Makefile includes broad source/asset directories. [CITED: [Microjam Makefile](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/Makefile), [SRAM implementation](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_sram_data.cpp)] |

[VERIFIED: profiles/agb.json:2-10] The exact profile source states:
>   "id": "agb",
>   "machine": "agb",
>   "boot": "direct-start",
>   "bios_provider": "none",
>   "cart": {
>     "kind": "rom-only"
>   }

[VERIFIED: .planning/research/v10-open-gba-compatibility/HOMEBREW-CANDIDATES.md:22] The candidate record states the exact source pin:
> [Deft-Spade/Solar-Guard](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8); `main` resolved to `7418bdbeccbc62366e1abd57526402990973d9a8`.

**Alternatives considered:** Context fixes Solar Guard as first and permits one Microjam fallback only if Solar Guard is unsuitable. Ghost Capture was the sole fallback inspected. No other title or framework was reviewed. Solar Guard currently fails evidence admission; Ghost Capture fails the save boundary.

**Installation:** None. Do not install tools or build a candidate until its source/asset and rights gates pass.

## Package Legitimacy Audit

Not applicable to the recommended plan: no package-manager packages are added or installed. Butano and the GBA toolchain are external source/toolchain inputs; record their exact origin and version before a future build rather than treating a package lookup as provenance.

## Architecture Patterns

### System Architecture Diagram

~~~mermaid
flowchart LR
    A["Pinned candidate source and asset tree"] --> B["Rights, package-scope, build-pin, and profile review"]
    B -->|gate fails| C["Named refusal, excluded checks, zero fixture passes"]
    B -->|all gates pass| D["Exact source lock and toolchain"]
    D --> E["Clean source build and output digest"]
    E --> F["Fresh Gamebloke headless machine"]
    F --> G["Timed logical input"]
    G --> H["Guest semantic result"]
    G --> I["Raw video/audio and stop observations"]
    H --> J["Positive route and negative control"]
    I --> J
    J --> K["Existing ARM diagnostics lane only if distinct value and measured cost justify it"]
~~~

### Recommended Project Structure

Keep the Phase 32 disposition in existing workstream evidence and planning files. If a candidate is later re-opened and admitted, mirror Phase 31 under the existing fixture directory: candidate notice, immutable source-file lock, manifest row, admission gate, route test, result receipt, and inventory entry. Do not create fixture files or CI registration for this deferral. [CITED: [Phase 31 notice](../../../../../../tests/fixtures/rkanoid-homebrew-NOTICE.md), [Phase 31 summary](../31-modern-rkanoid-route/31-01-SUMMARY.md)]

### Pattern 1: Gate before source build

**What:** Record exact source commit and imported file list; inspect packaged source, assets, licenses, and notices before materializing source or invoking build scripts. Then lock one engine/toolchain/converter set and compare two clean builds.

**When to use:** Every public or recurring homebrew fixture. A source commit alone does not pin an external engine or asset tools.

**Example:** Phase 31 uses a regular-file source lock and checks identities before materialization. Reuse that narrow-file pattern only after the permitted candidate package set is clear. [CITED: [Phase 31 fixture notice](../../../../../../tests/fixtures/rkanoid-homebrew-NOTICE.md)]

### Pattern 2: Semantic checkpoint plus separate bytes

**What:** Trace an in-game event to a source state change; expose only the completed event through the existing guest mailbox if a small test hook preserves the substantive game route; compare with a fresh control that omits the trigger. Keep frames and audio separate.

**When to use:** Only after rights, build, save, device, and profile admission.

**Example:** Solar Guard Mission 1 decrements its remaining-object count only after a laser collision destroys an object. A candidate test could use that change as its semantic target and a same-prefix no-fire control. No sequence has been selected or run. The twenty initial positions are fixed in source, but menu/ship-selection inputs and collision timing still require a bounded route to establish. [CITED: [mission source](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/src/missions.cpp), [player controls](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/src/player_ship.cpp)]

### Anti-Patterns to Avoid

- **Treating GPL-3.0 for original assets as a blanket license for third-party material:** Solar Guard points third-party graphics to individual license/attribution files; the soundtrack points to additional sample sources. Review the exact packaged set and terms. [CITED: [Solar Guard README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/README.md), [Art Acknowledgments](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments), [soundtrack README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Original%20Soundtrack/README.md)]
- **Assuming a microgame rule covers its framework:** Microjam core initializes persistence before game selection; inspect the whole app call path. [CITED: [Microjam core](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_core.cpp), [SRAM implementation](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_sram_data.cpp)]
- **Calling a changed frame a gameplay event:** Phase 31 has input-to-video/replay evidence but no title-to-gameplay witness. The next route needs a source-based event and meaningful negative control. [CITED: [Phase 31 result](../31-modern-rkanoid-route/31-RKANOID-RESULT.json)]
- **Calling an external Makefile path reproducible:** Solar Guard points at an outside Butano directory and generic Python; pin the complete build inputs before attempting reproducibility. [CITED: [Solar Guard Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile)]

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Fixture source admission | A second downloader or archive extractor | Existing Phase 31 source-lock/import and fail-closed CMake gate | It binds a narrow file set and refuses mismatches before materialization. [CITED: [Phase 31 notice](../../../../../../tests/fixtures/rkanoid-homebrew-NOTICE.md)] |
| Semantic/output reporting | Screenshot classifier or custom host result format | Existing Gamebloke mailbox and headless runner, if a guest-side marker can preserve the route | The project separates guest result from byte outputs and stop behavior. [VERIFIED: include/gamebloke/gamebloke.h:972-997; runner/run.h:200-247] |
| Rights inventory | A summary from the root README alone | A file-to-credit/license map for the exact built route | Solar Guard includes third-party art READMEs and separate audio sample sources. [CITED: [Art Acknowledgments](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments), [soundtrack README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Original%20Soundtrack/README.md)] |
| Another workflow lane | A new CI lane for one more visual example | Existing ARM diagnostics lane, only if a distinct failure class and measured cost justify it | Phase 31 already records one homebrew route and separates its timing. [CITED: [Phase 31 summary](../31-modern-rkanoid-route/31-01-SUMMARY.md)] |

**Key insight:** A visually different title is useful only with a source-grounded guest event and admitted exact build inputs. Solar Guard appears to add shooter behavior but lacks admission evidence; Ghost Capture is distinct but crosses the save boundary.

## Common Pitfalls

### Pitfall 1: Partial license review
**What goes wrong:** Treat the route as GPL-3.0-cleared because the root README says source and original assets use GPL-3.0.
**Why it happens:** Third-party art has separate READMEs; the music documentation identifies external sample sources.
**How to avoid:** Map the exact packaged files to terms and notices.
**Warning signs:** The Makefile adds whole graphics/audio directories; embedded samples have no terms traced. [CITED: [Solar Guard README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/README.md), [soundtrack README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Original%20Soundtrack/README.md)]

### Pitfall 2: Build inputs outside the pin
**What goes wrong:** The app source is fixed but different Butano, compiler, or converter versions produce different results.
**Why it happens:** The Makefile expects an external Butano checkout and generic Python.
**How to avoid:** Lock engine commit, compiler/toolchain archive, Make/Python/converter versions, source/assets, command, and output hash; compare two clean builds.
**Warning signs:** A build depends on a developer's sibling checkout or untracked SDK. [CITED: [Solar Guard Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile), [Butano docs](https://gvaliente.github.io/butano/getting_started.html)]

### Pitfall 3: Framework persistence hidden outside a game
**What goes wrong:** A single Microjam game is selected, but the framework reads/writes SRAM.
**Why it happens:** Microjam's README constrains microgames while the core owns persistence setup.
**How to avoid:** Audit the whole executable's storage call path before considering it under save=none.
**Warning signs:** Core initialization invokes SRAM read/clear/write before the selected game starts. [CITED: [Microjam README](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/README.md), [SRAM source](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_sram_data.cpp)]

### Pitfall 4: Calling a changed frame a gameplay event
**What goes wrong:** A frame difference is reported as target destruction, ghost capture, mission start, or victory.
**Why it happens:** Menus, animation, sound timing, and input response can change pixels without completing the target event.
**How to avoid:** Require a source-confirmed guest marker, a fresh same-prefix control, and separate raw frame/audio observations.
**Warning signs:** The only result is a non-black or different image. [VERIFIED: .planning/workstreams/oss-compatibility-ladder/phases/31-modern-rkanoid-route/31-RKANOID-RESULT.json:74-79]

## Code Examples

The Gamebloke mailbox already provides the runner's semantic-result channel. [VERIFIED: include/gamebloke/gamebloke.h:977-997]. The source states:
> /* Five little-endian words at offsets 0, 4, 8, 12, and 16: magic, version,
>  * state, case ID, and completion marker. Guest code writes the marker last. */
> typedef enum gbl_mailbox_status {
>     GBL_MAILBOX_ABSENT = 0,
>     GBL_MAILBOX_PENDING = 1,
>     GBL_MAILBOX_PASS = 2,
>     GBL_MAILBOX_FAIL = 3,
>     GBL_MAILBOX_MALFORMED = 4
> } gbl_mailbox_status;
> typedef struct gbl_mailbox_result {
>     gbl_mailbox_status status;
>     uint32_t case_id;
> } gbl_mailbox_result;

**Proposed pattern, not executed:** Instrument a source-confirmed target-destruction event to write a terminal result only after the remaining-object count changes. Run a fresh control with the same menu prefix but no firing action; require that it does not report the terminal result. Keep frame/audio bytes and stop reason separate. [ASSUMED: the mailbox can expose this state without changing the substantive guest route; confirm before adding a hook.]

## State of the Art

| Prior approach | Current phase approach | Change | Impact |
|----------------|------------------------|--------|--------|
| Phase 31's same-input replay and changed-input frame comparison | Require shooter-specific guest event and negative control | Phase 31 recorded no independent title-menu-to-gameplay mailbox witness | Do not promote another input-to-video-only route as genre-distinct evidence. [CITED: [Phase 31 result](../31-modern-rkanoid-route/31-RKANOID-RESULT.json)] |
| Reuse source commit and locally available tools | Lock app source, engine, compiler, converters, and output digest | Solar Guard's external engine/tool inputs are not pinned in the checked tree | Source revision alone is not a reproducible source-built fixture. [CITED: [Solar Guard Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile)] |

**Deprecated/outdated:**
- Do not treat the root GPL statement as proof that third-party art and embedded audio samples use the same terms. [CITED: [Solar Guard README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/README.md), [soundtrack README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Original%20Soundtrack/README.md)]

## Project Constraints (from AGENTS.md)

- Keep deterministic emulated behavior separate from host clocks/files, physical controller mapping, presentation, persistent writes, and multiplayer transport. [VERIFIED: AGENTS.md:23-25]
- Reuse the canonical Gamebloke implementation and headless runner; add dependencies only when their concrete value outweighs maintenance, platform, license, and supply-chain cost. [VERIFIED: AGENTS.md:21-31]
- Admit fixtures only with immutable source/revision and exact scope, reproducible build inputs/output digest, source and asset terms/notices, permitted use, BIOS mode, save behavior, and peripheral behavior. [VERIFIED: AGENTS.md:33-37]
- Keep commercial ROMs, BIOS bytes, private saves, credentials, and unlicensed content out of source control and public CI; do not infer permission from a download or digest. [VERIFIED: AGENTS.md:33-37]
- State the exact profile and evidence ceiling. A boot, title screen, score, image digest, or emulator agreement does not establish broad compatibility or hardware accuracy. [VERIFIED: AGENTS.md:37-42]
- Use fresh deterministic state and bounded logical input; report guest progress, emulated time, input, raw video/audio, stop reason, and presentation separately. [VERIFIED: AGENTS.md:104-114]
- Add CI only for a distinct failure class at justified measured cost; separate setup, build, route, and full workflow time. [VERIFIED: AGENTS.md:116-125]
- If a compiler or SDK is missing, check for a pinned Docker lane before adding host dependencies. Clean only task-owned container resources. [VERIFIED: AGENTS.md:108-111, 123-130]
- Validate imported lengths and extents before allocation or state mutation; document refused operation status and postconditions. [VERIFIED: AGENTS.md:46-55]
- Keep human review for rights authority that source artifacts cannot establish; retain unresolved rights as explicit gates. [VERIFIED: AGENTS.md:85-100, 106-108]

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | A guest-side mailbox hook can expose the Solar Guard destruction event without changing its substantive game behavior. | Code Examples | It may require an intrusive patch or runner change; if so, leave the checkpoint unverified and defer the route. |
| A2 | A route-minimized source/asset subset can preserve intended Solar Guard Mission 1 behavior. | Standard Stack / Architecture Patterns | Shared assets/scenes may be required; rights review could remain too costly and the route stays deferred. |

## Open Questions

Phase 32 resolves each admission decision by deferring the route. The underlying source, licensing, build, and exact-profile questions remain open pending the evidence listed below.

1. **What are redistribution terms for the samples embedded in mission music and sound effects?**
   - What we know: The source README declares GPL-3.0 for source/original assets and points to per-source art attribution files. The soundtrack docs name OpenMPT example samples and/or Windows GM.DLS; no terms for each embedded sample were found in reviewed files. [CITED: [Solar Guard README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/README.md), [soundtrack README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Original%20Soundtrack/README.md)]
   - What's unclear: Whether actual embedded samples permit the intended fixture distribution and notices.
   - **Phase 32 disposition — RESOLVED FOR THIS PHASE:** Solar Guard is blocked at rights admission. Sample rights remain unresolved. Reopen this gate only after mapping the exact packaged samples to their terms and attribution obligations, or documenting a reviewed removal of unresolved audio that preserves the route's semantic behavior.

2. **Which Butano and build-tool revisions reproduce the app source?**
   - What we know: The Makefile points to an external Butano directory, names generic Python, and includes Butano make rules. Current official docs describe supported toolchain families, not the versions used by the pinned game revision. [CITED: [Solar Guard Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile), [Butano getting started](https://gvaliente.github.io/butano/getting_started.html)]
   - What's unclear: Engine commit, compiler archive/version, Python and converter versions, and reproducible output.
   - **Phase 32 disposition — RESOLVED FOR THIS PHASE:** Solar Guard is blocked at build admission. Reproducibility is unverified. After rights admission, pin the Butano revision, compiler/toolchain, Python and converters in the documented build recipe and require two clean builds with matching output digests.

3. **Does Solar Guard fit the exact BIOS-none, save-none, peripheral-none profile?**
   - What we know: Source inspection across 52 project C++ headers/implementations found no explicit SRAM/save API or named nonstandard peripheral calls in Solar Guard's own code. [CITED: [pinned source tree](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard)]
   - What's unclear: Unpinned Butano/Maxmod startup calls and direct-start behavior under the exact Gamebloke runner.
   - **Phase 32 disposition — RESOLVED FOR THIS PHASE:** Exact-profile fit remains unknown and Solar Guard stays blocked. After the earlier admission gates, review the pinned Butano/Maxmod startup, no-save and device call paths and verify direct-start behavior under the exact BIOS-none, save-none, peripheral-none profile.

4. **Can Ghost Capture be deterministic and no-SRAM without changing its intended route?**
   - What we know: Ghost Capture uses framework random state for initial ghost placement and sound timing. The core initializes SRAM and may clear/write it before the game is selected. [CITED: [Ghost Capture source](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/ghost_capture_game.cpp), [Microjam core](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_core.cpp), [SRAM source](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_sram_data.cpp)]
   - What's unclear: Whether one-game build can bypass every persistence call, fix random state, and omit unrelated assets while retaining source semantics.
   - **Phase 32 disposition — RESOLVED FOR THIS PHASE:** Ghost Capture stays blocked because the framework reads and may clear/write SRAM before selection and the route depends on randomness. Reopen only if Solar Guard is unsuitable, a reviewed single-game path proves no SRAM access, deterministic setup preserves grab semantics, and the exact source, assets and build inputs pass admission with reviewed terms and notices.

### Phase 32 execution record

The phase outcome is a documented deferral, recorded in [the machine-readable decision](32-HOMEBREW-DECISION.json). Pinned source review is the last observed boundary: neither candidate was materialized, built, converted, or run. The guest checkpoint, input response, raw video/audio, and candidate setup/build/route/workflow costs remain unverified or unmeasured. The positive scenario, semantic marker, no-trigger control, separate byte assertions, source/build work, and CI registration were excluded by the admission stop rule. This record does not estimate Solar Guard or Ghost Capture cost from Phase 31 measurements.

## Environment Availability

| Dependency | Required by | Available | Version | Fallback |
|-----------|------------|-----------|---------|----------|
| GNU Make | Solar Guard Makefile | ✓ | 3.81 | None for a reproducible build until pinned |
| Python | Solar Guard/Butano asset generation | ✓ | Python 3.15.2 | Candidate version is unpinned; compatibility unknown |
| ARM GCC | Candidate build path | ✓ | GNU Arm Embedded GCC 16.2.0 | Installed identity is not pinned for this candidate |
| devkitARM / Wonderful Toolchain | Butano documented paths | Not verified installed | — | Select and lock a documented path after rights admission |
| Butano checkout | Solar Guard external dependency | Not found in project workspace | — | No safe build fallback until source revision and terms are recorded |
| CMake | Existing Gamebloke integration | ✓ | 4.4.3 | Existing diagnostics workflow |
| Docker | Possible isolated build path | ✓ | 29.5.2 | No Butano-specific pinned container recipe found in project build files; verify a lane before use |

**Missing dependencies with no fallback:**
- A pinned Butano source revision, compiler/toolchain identity, and asset/audio converter versions.
- Complete terms for any packaged external samples.

**Missing dependencies with fallback:**
- The ARM compiler is present, but support for this app/engine revision is unknown. A future build can select and pin a Butano-documented toolchain. No candidate build was attempted.

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | CMake + CTest; Gamebloke diagnostics ARM workflow [VERIFIED: CMakePresets.json:57-63, 88-90] |
| Config file | CMakePresets.json |
| Quick run command | No Phase 32 target exists; add a focused CTest gate only if a candidate passes admission |
| Full suite command | `cmake --workflow --preset diagnostics-arm` [VERIFIED: tests/fixtures/rkanoid-homebrew-NOTICE.md:70-74] |
| Baseline timing | Phase 31 full workflow: 114.87 s; targeted route 20.7739 s and admission controls 5.27279 s. Not Solar Guard cost estimates. [CITED: [Phase 31 summary](../31-modern-rkanoid-route/31-01-SUMMARY.md), [receipt](../31-modern-rkanoid-route/31-RKANOID-RESULT.json)] |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| HOME-02 | Refuse admission until exact source/assets/terms/build/profile/device evidence exists | Admission integration test with fail-closed negative controls, only if rights pass | Existing ARM diagnostics workflow; new narrow target not yet defined | No Phase 32 gate |
| HOME-02 | For an admitted route, require fresh-state semantic marker, separate byte outputs, bounded stop, and no-trigger control | Headless guest integration | Existing ARM workflow only after all gates pass | No Phase 32 route |
| HOME-02 | If no candidate clears admission, record blockers, excluded checks, reopening evidence, zero passes | Planning/evidence review; source terms are not machine-verifiable | Planning artifact validation; no game command | Not applicable |

### Sampling Rate

- **Per task commit:** Focused CTest admission/route target only after a route is admitted; no new target is justified for this deferral.
- **Per wave merge:** Existing ARM diagnostics workflow if code or fixture registration changes.
- **Phase gate:** Review source/license/build/profile decision record; keep game runs and fixture pass count at zero unless every gate clears.

### Wave 0 Gaps

- None for the recommended deferral: add no source import, build, route, dependency, or CI lane.
- If a rights-clean reproducible candidate is later admitted, add its file lock/notices and a focused admission test before building or running it.

## Security Domain

This phase has no web authentication, session, or user access-control surface. ASVS 5.0.0 describes security requirements for modern web applications and services; V2 authentication, V3 session management, and V4 access control do not apply to this local fixture route. V5 input validation applies to fixture/source admission. V6 cryptography is not a phase feature. Digests establish byte identity, not rights or provenance. [CITED: [OWASP ASVS overview](https://asvs.owasp.org/), [AGENTS.md](../../../../../../AGENTS.md)]

### Applicable ASVS Categories

| ASVS Category | Applies | Standard control |
|---------------|---------|-----------------|
| V2 Authentication | No | No user authentication path in local headless fixture |
| V3 Session Management | No | No web/session state |
| V4 Access Control | No | No user/tenant authorization path; preserve CI workspace permissions |
| V5 Input Validation | Yes | Pin and allowlist files; validate path, size, and digest before writing or compiling |
| V6 Cryptography | No | Add no cryptography; a hash is identity evidence, not permission evidence |

### Known Threat Patterns

| Pattern | STRIDE | Standard mitigation |
|---------|--------|---------------------|
| Changed or malicious source/build inputs | Tampering / Supply chain | Immutable commit, exact file lock, reviewed Makefile, pinned engine/toolchain, fail closed before materialization/build |
| Path traversal or oversized content | Tampering / Denial of service | Reuse raw-file importer safeguards; validate paths and sizes before file creation |
| Accidental unlicensed/private data inclusion | Information disclosure / rights violation | Exact package list, terms/notice record, no owner/private files, no public CI until terms clear |
| Unexpected save/peripheral use | Tampering / persistence | Inspect full source and dependency path; enforce profile boundary before guest execution |

## Sources

### Primary local sources (HIGH confidence for project-owned contracts)
- [AGENTS.md](../../../../../../AGENTS.md) — project constraints and rights boundary.
- [profiles/agb.json](../../../../../../profiles/agb.json) — profile values quoted above.
- [include/gamebloke/gamebloke.h](../../../../../../include/gamebloke/gamebloke.h) — mailbox format/status values quoted above.
- [Phase 31 fixture notice](../../../../../../tests/fixtures/rkanoid-homebrew-NOTICE.md) — source-lock, admission, and run pattern.
- [Phase 31 result](../31-modern-rkanoid-route/31-RKANOID-RESULT.json) — measured route and evidence ceiling.
- [HOMEBREW-CANDIDATES.md](../../../../../research/v10-open-gba-compatibility/HOMEBREW-CANDIDATES.md) — previously recorded candidate revisions.

### Primary external sources (LOW confidence tier from GSD GitHub provider; author declarations, not legal clearance)
- [Solar Guard pinned README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/README.md) — genre, GPL-3.0 declaration, third-party art pointers.
- [Solar Guard pinned LICENSE](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/LICENSE) — GPL-3.0 license copy.
- [Solar Guard Makefile](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/Makefile) — external Butano path and build directories.
- [Solar Guard Mission 1 source](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Solar_Guard/src/missions.cpp) — action/collision/target state.
- [Solar Guard soundtrack README](https://github.com/Deft-Spade/Solar-Guard/blob/7418bdbeccbc62366e1abd57526402990973d9a8/Original%20Soundtrack/README.md) — tracker and sample-source statements.
- [Solar Guard Art Acknowledgments tree](https://github.com/Deft-Spade/Solar-Guard/tree/7418bdbeccbc62366e1abd57526402990973d9a8/Art%20Acknowledgments) — third-party art declarations/derivatives.
- [Microjam pinned README](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/README.md) — microgame rules and SRAM statement.
- [Ghost Capture source](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/ghost_capture_game.cpp), [graphics credits](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/graphics/ghost_capture_credits.txt), [audio credits](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/audio/ghost_capture_credits.txt) — selected fallback mechanics and asset notes.
- [Microjam core](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_core.cpp), [SRAM implementation](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_sram_data.cpp), [game scene](https://github.com/gbadev-org/microjam23/blob/26a0067d5117828f89503644740a616d9f4e73f1/src/mj/mj_game_scene.cpp) — framework persistence paths.

### Official documentation (MEDIUM confidence after source cross-check)
- [Butano getting started](https://gvaliente.github.io/butano/getting_started.html) — current documented toolchain families.
- [OWASP ASVS](https://asvs.owasp.org/) — current standard scope/version 5.0.0.

### Research-provider limitations
The GSD Brave-backed websearch seam returned unavailable because BRAVE_API_KEY was not set. Exact candidate facts were checked against pinned GitHub source through the GitHub connector; Butano and OWASP official pages were opened separately. The GSD classifier rates the GitHub provider LOW, so external license declarations are cited as upstream claims, not independent legal confirmation.

## Metadata

**Confidence breakdown:**
- Standard stack: LOW — engine/tool versions are not pinned; current docs do not establish versions used by the pinned game.
- Architecture: MEDIUM — Gamebloke profile/mailbox and Phase 31 pattern are directly read; candidate guest events are source-traced but unrun.
- Pitfalls: LOW — music sample terms and full package mapping remain unresolved; Microjam SRAM behavior is source-visible.

**Research date:** 2026-12-02  
**Valid until:** 2027-01-01 for pinned-source observations; refresh external toolchain documentation before any build.

