# Requirements: Gamebloke v8.0

**Defined:** 2026-11-30
**Status:** Scope approved
**Milestone:** RetroArch Core Setup and First-Launch Readiness
**Core Value:** A fresh Gamebloke instance, given a named GBA profile, content, and timed logical input, produces deterministic, observable, evidence-backed machine behavior, and every result says exactly what it proves and what it does not.

Make the existing Libretro module and its matching metadata installable, explicitly select it for generated `.gba` content through an isolated RetroArch setup, and distinguish automated installed-consumer evidence from actual RetroArch application behavior.

## v1 Requirements

### Install and direct launch

- [x] **PKG-01**: A developer can install the Gamebloke Libretro module and its exact same-basename `.info` file together through an opt-in, relocatable CMake component under a caller-selected prefix. The installed layout uses relative destinations and is verified on the existing Ubuntu x86_64 and macOS arm64 CI platforms.
- [x] **SETUP-01**: A developer can launch the generated Gamebloke `.gba` diagnostic with the installed core explicitly selected through a dedicated RetroArch configuration. All writable RetroArch paths used by the flow remain under the isolated task root; the setup does not modify normal user configuration or create persistent playlist associations.

### Installed-consumer proof and guidance

- [x] **SMOKE-01**: An automated dynamic consumer can load the relocated installed module, run the generated no-BIOS diagnostic, and check its expected guest behavior plus relevant content-refusal and state/buffer postconditions without using commercial content or BIOS input.
- [x] **DOC-01**: A developer can follow a first-use guide that names the supported platform matrix and install/direct-launch steps, explains that persistent cartridge saves and save states are unsupported, bounds audio claims to the existing Libretro evidence, and distinguishes installed-consumer proof from live RetroArch discovery and presentation.

### Live RetroArch application gate

- [ ] **APP-01** (**blocking-human**): On a host the owner identifies as permitted, the owner can confirm that the actual RetroArch application discovers the installed Gamebloke core and visibly opens the generated `.gba` diagnostic through the isolated setup. Keep the gate open until that host is available; do not retry or bypass the prior managed macOS launch denial.

## v2 Requirements

Deferred until a later scope decision and supporting evidence.

- Persisted `.gba` playlist association or library scanning, if a demonstrated owner workflow needs it.
- Windows packaging after the module suffix and a Windows verification lane support the required `.dll` artifact.
- Commercial-game startup and gameplay, after the SWI/BIOS/profile, rights, and permitted-host gates are resolved.
- BIOS loading/support, persistent cartridge saves, and save states, each under a separate profile, authority, and verification decision.

## Out of Scope

| Feature | Reason |
|---------|--------|
| Persistent playlist association, automatic library scanning, or changes to global RetroArch settings | v8 uses direct explicit core selection and an isolated configuration. |
| Windows packages | The current build names non-Apple modules `.so`; Windows expects a `.dll`, and no Windows CI lane is established. |
| Commercial ROMs, commercial gameplay, compatibility claims, or throughput claims | The commercial route remains blocked at a BIOS-dependent SWI and is separately gated by source evidence, rights, profile authority, and permitted-host access. |
| BIOS support, provider/profile changes, or an authored BIOS stub | The current `agb` profile has no BIOS loader; the separate G4 gate remains open. This milestone's generated diagnostic does not use BIOS input. |
| Persistent cartridge saves, save states, rewind, and special cartridges | These need separately selected machine profiles, consumer requirements, and evidence. |
| Online updater, native installers, public package distribution, or release publication | Package and publication authority are separate decisions; this milestone proves local install layout and setup only. |
| Hardware qualification or physical controller qualification | These require a separate physical setup and owner authority. |

The owner authorized local runtime use of exactly `private/owner-roms/gba_bios.bin`. Keep its bytes out of Git, uploads, public CI, and redistribution. Its identity does not establish acquisition provenance; the file is not used by v8.0's generated diagnostic and does not change the current profile or clear G4.

## Traceability

Each v1 requirement maps to one roadmap phase.

| Requirement | Phase | Status |
|-------------|-------|--------|
| PKG-01 | Phase 25 | Complete |
| SETUP-01 | Phase 26 | Complete |
| SMOKE-01 | Phase 25 | Complete |
| DOC-01 | Phase 26 | Complete |
| APP-01 | Phase 27 | Pending (`blocking-human`, permitted host required) |

**Coverage:**
- v1 requirements: 5 total
- Mapped to phases: 5
- Unmapped: 0

---
*Requirements defined: 2026-11-30*
*Last updated: 2026-11-30 after Phase 25 hosted verification*
