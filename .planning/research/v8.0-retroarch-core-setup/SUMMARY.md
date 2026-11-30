# Project Research Summary

**Project:** Gamebloke  
**Domain:** GBA emulator Libretro integration and RetroArch first-use setup  
**Researched:** 2026-11-30  
**Confidence:** MEDIUM

## Executive Summary

Gamebloke already builds a dynamic Libretro adapter and has a generated diagnostic that exercises its ABI behavior. The v8.0 gap is packaging and selection: the module and matching `.info` metadata are not installed together, and the existing dynamic consumer does not prove RetroArch can discover the installed core. The recommended approach is to add an opt-in, relocatable CMake install component and a small setup path that uses a dedicated RetroArch config and generated diagnostic content.

Automate checks for the staged module and metadata, their names and declarations, isolated paths, explicit `.gba` core selection, and behavior through the relocated installed module. Keep those results labeled as installed-consumer evidence. They do not prove that the RetroArch application launched or presented the core. Actual app launch remains a `blocking-human` gate on a host the owner identifies as permitted; the earlier managed macOS LaunchServices denial must not be retried or bypassed. Commercial content, BIOS/profile implementation, persistent saves, and save states are outside v8.0.

## Key Findings

### Recommended Stack

Keep the existing C17/CMake stack and add no dependencies. Use CMake's `install()` rules to stage the Libretro module and exact matching `gamebloke_libretro.info` as a separate `GameblokeLibretro` component, with relative destinations under a caller-selected prefix. Provide an isolated RetroArch config and explicit `--config` plus `-L`/`--libretro` selection; do not copy into user or system RetroArch directories.

**Core technologies:**
- **CMake install component:** packages the existing module and metadata as one relocatable unit.
- **Generated project diagnostic:** supplies the only content fixture for automated selection/consumer checks; keep its bytes local and out of public CI.
- **RetroArch CLI/config:** selects the staged core and dedicated config without changing normal user settings.

Platform support must be stated by OS, architecture, and artifact suffix. Current naming is `.dylib` on Apple and `.so` everywhere else; that does not establish Windows support, where RetroArch expects a `.dll`. Do not call the install portable until each supported platform's artifact and consumer path are verified.

### Expected Features

**Must have (table stakes):**
- Stage the module with its same-basename `.info` file and make both install paths inspectable.
- Explicitly select Gamebloke for generated `.gba` content; extension metadata alone does not create a stable playlist association.
- Keep config, playlists, histories, saves, states, logs, screenshots, and other writable paths inside an isolated task-owned root.
- Disclose accurately that persistent cartridge saves and save states are unsupported; keep audio claims limited to existing diagnostic evidence.

**Should have (competitive):**
- A concise first-use guide naming the configured core and core-info locations without treating any OS path as universal.
- Optional isolated playlist association for the generated diagnostic, if the milestone requires persisted association in addition to direct CLI selection.

**Defer (v2+):**
- Commercial gameplay, ROM/BIOS/save testing, BIOS support/profile changes, save-state or persistent-save implementation, and broad compatibility claims.
- Online Updater/buildbot publication, public distribution, native installers, global RetroArch settings, or automatic ROM-library scanning.

The owner's authorization to inspect and locally use exactly `private/owner-roms/gba_bios.bin` is file-scoped. It does not put BIOS use in v8.0, authorize BIOS implementation or profile changes, or clear the separate G4 gate. This summary and the automated path use no BIOS input.

### Architecture Approach

Keep the canonical machine core independent from host configuration. Add an opt-in CMake component that installs the thin dynamic adapter and metadata; a small project-owned setup command can stage it and generate a complete, isolated RetroArch config. Point all relevant writable directories to that isolated root, disable config writeback, and use generated content with explicit core selection. Test the relocated module through the existing dynamic Libretro consumer. Treat actual RetroArch discovery, menu presentation, audio device, and input behavior as a distinct live-application boundary.

**Major components:**
1. **`GameblokeLibretro` install component** — installs the platform module and matching `.info` under relative, separately configurable core/info destinations.
2. **Isolated setup/config path** — identifies staged artifacts and directs RetroArch config and writable outputs into a disposable task root.
3. **Generated-fixture installed-consumer check** — loads the relocated module and checks its diagnostic behavior without claiming RetroArch app launch.
4. **Permitted-host RetroArch check** — human-owned confirmation of real application discovery and visible first launch, if a permitted host becomes available.

### Critical Pitfalls

1. **Staged artifacts mistaken for RetroArch discovery** — verify the exact module and matching metadata, then label relocated dynamic-consumer evidence separately from app discovery.
2. **Extension support mistaken for association or compatibility** — select the staged core explicitly; do not infer playlist binding, gameplay, or compatibility from `.gba` metadata or a generated fixture.
3. **Global RetroArch state modified by checks** — pass one isolated `--config` and direct writable paths to the task root; never edit regular playlists or user config.
4. **Unsupported-feature copy overpromises** — say cartridge persistence and save states are not implemented; separately isolate frontend logs, history, and output files.
5. **Platform and permission claims outrun evidence** — verify each claimed platform suffix/build separately, and retain the human launch gate without retrying or bypassing the managed macOS denial.

## Implications for Roadmap

Suggested sequence for v8.0:

### Phase 1: Installable Core and Metadata Contract
**Rationale:** The setup path cannot test a relocated consumer until both files are installed consistently.  
**Delivers:** An opt-in CMake component, relative install destinations, and a staged-tree/manifest check for the matching module and `.info`. State the supported OS/architecture matrix and resolve artifact suffixes only for that matrix.  
**Addresses:** Paired installation and inspectable layout.  
**Avoids:** Missing or mismatched metadata and unsupported portability claims.

### Phase 2: Isolated Selection and Installed-Consumer Proof
**Rationale:** Once staging works, verify explicit `.gba` selection and the new installed path while keeping host state contained.  
**Delivers:** A small config/setup path, generated diagnostic selection, and an automated consumer check loading the staged module. Verify metadata fields, argument/config paths, no build-tree references, and all writable directories. Include negative controls for missing/misnamed metadata, wrong extension or core selection, and paths escaping the isolated root. Reuse existing ABI checks only where they exercise this new installed boundary.  
**Addresses:** Repeatable first-use path and accurate feature disclosure.  
**Avoids:** Treating `DETECT` or metadata as association, accidental user-state writes, and conflating an installed dynamic consumer with the RetroArch app.

### Phase 3: Permitted-Host RetroArch First Launch (Human Gate)
**Rationale:** Only a real app session can establish RetroArch discovery and presentation, and the current managed host denied launch before RetroArch ran.  
**Delivers:** If the owner identifies a permitted host, confirmation that the installed core appears with its metadata and the generated `.gba` diagnostic opens in the isolated setup. Keep observed app, guest, frame/audio, and host presentation results distinct.  
**Addresses:** Live frontend proof and first-use instructions.  
**Avoids:** Retrying or bypassing the managed LaunchServices denial, or claiming the app launched from a CLI preflight.

### Phase Ordering Rationale

- Install correctness precedes relocation checks; explicit installed paths precede any live UI check.
- Keep packaging, isolated host configuration, and consumer behavior as separate evidence seams while using one generated diagnostic.
- Do not gate automated progress on the human app launch. Keep the app check visibly `blocking-human` until a permitted host is identified.
- The dynamic consumer is a machine-checkable Libretro boundary, not proof that the RetroArch application launched. A live app launch is also not commercial game compatibility evidence.

### Research Flags

Phases likely needing deeper research during planning:
- **Phase 1:** Confirm the target platform/architecture matrix and CMake module suffix behavior before committing to install claims.
- **Phase 2:** Decide whether v8 requires only direct CLI selection or also persistent generated-playlist association; they require different checks.
- **Phase 3:** Needs an identified permitted host, RetroArch build/version, and human confirmation of the visible app path; none is established by current research.

Phases with standard patterns (skip research-phase):
- **Phase 1:** CMake install components and relative-prefix staging are documented standard patterns once platform scope is explicit.
- **Phase 2:** RetroArch `--config` and `-L` selection are documented; planning should validate the project-specific output paths and evidence wording rather than repeat generic research.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | MEDIUM | Existing CMake/module state and official CMake/Libretro docs support the install approach; no live RetroArch app launch was performed. |
| Features | MEDIUM | Official Libretro docs and local adapter/metadata establish install and selection needs; actual discovery and user-facing behavior remain unverified. |
| Architecture | MEDIUM | File/config/CLI boundaries are documented and align with current project patterns; actual app integration remains a human-gated unknown. |
| Pitfalls | HIGH | Install gaps, suffix logic, fixture limits, managed launch denial, and open BIOS/G4 boundary are grounded in current project records and official docs. |

**Overall confidence:** MEDIUM

### Gaps to Address

- **Supported platform matrix and RetroArch builds:** select these before claiming portable artifacts; verify each matrix lane's suffix and install path.
- **Selection contract:** choose direct CLI selection, generated playlist association, or both; test only the behavior required by the milestone.
- **Permitted live host:** identify OS, architecture, RetroArch version/distribution, and permission before attempting a real app launch. Until then, the actual app check remains human-gated and incomplete.
- **First-use UI and sound/input behavior:** official docs do not establish Gamebloke's presentation on a specific RetroArch build; only a permitted live session can validate that boundary.
- **BIOS/G4:** BIOS implementation/profile authorization remains separate and unresolved; no BIOS work is required for this milestone.

## Sources

### Primary (HIGH confidence)
- [CMake `install()`](https://cmake.org/cmake/help/latest/command/install.html), [`GNUInstallDirs`](https://cmake.org/cmake/help/latest/module/GNUInstallDirs.html), and [`add_library()`](https://cmake.org/cmake/help/latest/command/add_library.html) — relocatable install components and loadable module targets.
- [Libretro core installation](https://docs.libretro.com/guides/download-cores/), [core development](https://docs.libretro.com/development/cores/developing-cores/), [CLI](https://docs.libretro.com/guides/cli-intro/), [playlists](https://docs.libretro.com/guides/roms-playlists-thumbnails/), and [directory configuration](https://docs.libretro.com/guides/change-directories/) — module/info naming, platform suffixes, explicit core/config selection, playlists, and writable paths.
- [Libretro core-info example](https://github.com/libretro/libretro-super/blob/master/dist/info/00_example_libretro.info) — metadata field meaning.

### Project observations (MEDIUM confidence)
- [STACK.md](STACK.md), [FEATURES.md](FEATURES.md), [ARCHITECTURE.md](ARCHITECTURE.md), and [PITFALLS.md](PITFALLS.md) — current CMake install gap, metadata declarations, prior generated-fixture evidence, managed macOS denial, and owner-scoped BIOS/G4 boundary.
- Local source observations: `CMakeLists.txt`, `adapters/libretro/gamebloke_libretro.info`, `docs/verification.md`, `.planning/milestones/v7.0-MILESTONE-AUDIT.md`, and `.planning/ROADMAP.md`.

---
*Research completed: 2026-11-30*  
*Ready for roadmap: yes*
