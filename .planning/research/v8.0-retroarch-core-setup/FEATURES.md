# Feature Landscape: RetroArch Core Setup and First-Launch Proof

**Project:** Gamebloke  
**Researched:** 2026-11-30  
**Confidence:** MEDIUM overall. Official Libretro documentation describes core installation, core-info metadata, direct launch, and playlist association. Local source inspection establishes what Gamebloke builds and declares, but no live RetroArch launch was performed.

## Evidence Labels

- **[OWNER]** The selected v8.0 direction and project boundaries in `AGENTS.md`, `PROJECT.md`, and `ROADMAP.md`.
- **[OBS]** Current Gamebloke source and archived verification records.
- **[SRC]** Official Libretro documentation or the official `libretro-super` example metadata.
- **[INF]** A product recommendation inferred from those observations and sources.
- **[UNK]** Not established by the available evidence.

## Existing Capability and Gap

- **[OBS]** `gamebloke_libretro` is a dynamic module over the canonical core. The repository also has `adapters/libretro/gamebloke_libretro.info`, with `supported_extensions = "gba"`, `needs_fullpath = "false"`, `savestate = "false"`, and `libretro_saves = "false"`. Its description says persistent cartridge saves and save states are unsupported.
- **[OBS]** The v7.0 dynamic frontend check already covers module lifecycle, input, video, duplicate-frame behavior, and audio with a generated project diagnostic. It proves Libretro ABI behavior; it does not prove that RetroArch discovers the installed module, reads the matching info file, or associates `.gba` content with Gamebloke.
- **[OBS]** `CMakeLists.txt` installs the public C API component and runner, but not the Libretro module or core-info file. There is no Gamebloke install/selection path for a user-configured RetroArch core directory.
- **[SRC]** Libretro's manual-install guide requires both the platform module and its matching `<name>_libretro.info` file. A module can still load without the info file, but the frontend then lacks its display name, extensions, firmware, and feature declarations. The guide directs users to their configured Cores and Core Info directories and says to restart after installation.
- **[SRC]** RetroArch can launch content directly and use a compatible core based on its extension; when multiple cores support the same extension, it asks which one to use. A playlist can carry a default core or an entry-specific core. `DETECT` can leave the core undecided. Strict playlist scanning also depends on a database match, so `.gba` support in core metadata alone does not establish that arbitrary content will be scanned into a named playlist.
- **[INF]** The v8.0 gap is the handoff from the already-tested module to a discoverable, explicitly selected core in an isolated RetroArch setup. It is not another test of core ABI behavior or a generic ROM-loading claim.

## Table Stakes

| Feature | Why users need it | Complexity | Scope note |
|---|---|---:|---|
| Install or stage the module and the exact matching `.info` file together | RetroArch expects a core module and uses its info file to name the core and describe extensions and features. | Medium | Use a caller-selected prefix or directories; do not guess or mutate the global RetroArch configuration. |
| Select Gamebloke for `.gba` content | Extension-based selection is ambiguous when another installed core also supports `.gba`. A playlist `DETECT` entry may ask the user or rely on a default association. | Low–Medium | Provide an explicit selection or association path and state its effect. Do not depend on strict database scanning. |
| Explain implemented and unsupported frontend features before launch | The current metadata already declares no save states and no Libretro persistent-save interface. Users need to know that saves and state features are unavailable before starting content. | Low | Preserve truthful metadata; explain that guest PCM audio is delivered, but cartridge persistence and save states are not. |
| Make the installation result inspectable and repeatable | Users and automation need to identify which module and info file were staged and where. | Medium | Bind checks to file names, destinations, and metadata fields; generated content is sufficient for automated selection checks. |
| Keep the first-use path isolated from normal RetroArch data | Core setup should not rewrite normal playlists, global config, save directories, or history. | Medium | Use a temporary or caller-provided RetroArch config/root for any launch-capable check. |

## Differentiators

| Feature | Value | Complexity | Scope note |
|---|---|---:|---|
| One reproducible package/install layout for the module and metadata | Prevents the common split state where a module exists but its frontend metadata does not. | Medium | Prefer CMake install components or a small standard-library helper over a new package framework. |
| A first-launch checklist that names the configured Cores and Core Info locations | Makes manual installation understandable across RetroArch builds whose directories differ. | Low | Document how to confirm selection in RetroArch; avoid platform paths presented as universal. |
| A generated-content installed-path preflight | Proves the staged artifact set, `.gba` metadata, and explicit core association without commercial content. | Medium | This is not equivalent to live application presentation or gameplay. |

## Anti-Features

| Do not build | Why | Safer alternative |
|---|---|---|
| Online Updater/Core Downloader publication, buildbot onboarding, or public release packaging | These require publication, rights, release qualification, and authority outside this milestone. | Produce a local installable/staged layout and keep publication as an owner gate. |
| Global RetroArch config or playlist editing | It can alter existing user settings and paths, and those files are outside the project boundary. | Require explicit user-selected destinations; use an isolated config for checks. |
| Recursive scanning or auto-import of a user's ROM library | It introduces content-rights and destructive-playlist risks and is not needed to select one core. | Demonstrate selection with generated project content and a documented manual association path. |
| Commercial ROM, BIOS, or save-file checks | v8.0 is a core-installation milestone, while the commercial route and BIOS G4/D-06 gates remain unresolved. | Use only the original generated diagnostic for any automated consumer path. |
| Save-state, rewind, persistent cartridge-save, or BIOS support | These are machine/product capabilities outside this selection and are currently unsupported. | State the limitation accurately in metadata and first-launch guidance. |
| Retrying or bypassing the managed macOS RetroArch launch denial | The prior app launch was denied by LaunchServices before RetroArch ran. | Keep live RetroArch proof as a `blocking-human` gate for an identified permitted host. |

## Feature Dependencies

```text
Platform module build
    → staged module + matching core-info file
    → explicit `.gba` core selection or playlist association
    → isolated generated-content path check
    → live RetroArch host check (only on an identified permitted host)
```

The existing dynamic ABI tests cover the module boundary before this chain. They do not replace the installation, metadata, or frontend-selection steps.

## MVP Recommendation

Prioritize:

1. Add a dependency-free install/staging path that places the platform module and matching `gamebloke_libretro.info` together under caller-selected paths.
2. Provide concise first-launch guidance for selecting Gamebloke and associating `.gba` content, with truthful audio/save/state disclosures.
3. Add automated checks for staged file presence, matching names, expected `.gba` and feature metadata, isolated paths, and an explicit Gamebloke association using generated project content.
4. Record an actual RetroArch launch as a human gate on a permitted host; do not retry the prior denied launch in the current managed environment.

Defer commercial gameplay, throughput, BIOS/profile changes, save support, broad playlist database integration, system-wide installation, online distribution, and public release. A passing generated-content path establishes the local install/selection contract only; it does not establish commercial compatibility, a live frontend result, or hardware accuracy.

## Verification Direction

Use distinct evidence for each boundary:

- **Package contract:** inspect the staged install tree and prove that the module filename maps to the matching `.info` filename for each supported build host.
- **Metadata contract:** verify `.gba` support and the truthful save/state/audio declarations from the actual installed info file, with negative controls for missing, renamed, or contradictory metadata.
- **Selection contract:** prove the isolated launch/playlist input names the Gamebloke core rather than `DETECT`, using generated project content only.
- **Consumer contract:** retain the existing dynamic frontend test as the ABI/lifecycle/input/A/V check; do not duplicate it as proof of RetroArch discovery.
- **Live frontend:** leave actual application launch and visible menu confirmation as `blocking-human` if no permitted host is available. Do not claim this from a CLI preflight or a virtual frontend.

## Sources

Official Libretro sources checked 2026-11-30:

- [Installing Cores in RetroArch](https://docs.libretro.com/guides/download-cores/) — manual core and info-file placement; what metadata contributes.
- [Launching Content](https://docs.libretro.com/guides/launch-content/) — extension-based selection and ambiguity when multiple cores accept an extension.
- [ROMs, Playlists, and Thumbnails](https://docs.libretro.com/guides/roms-playlists-thumbnails/) — core installation prerequisites, `DETECT`, default/per-entry core association, and strict database scanning.
- [Libretro core-info example](https://github.com/libretro/libretro-super/blob/master/dist/info/00_example_libretro.info) — field semantics for extensions, save states, save interface, experimental status, and description.
- [Core Development Overview](https://docs.libretro.com/development/cores/developing-cores/) — module naming, matching info-file naming, and upstream publication steps deliberately excluded here.

Local observations checked in the current tree:

- `CMakeLists.txt` — the module target exists; current install rules do not include it or the core-info file.
- `adapters/libretro/gamebloke_libretro.info` — current `.gba`, save, savestate, and experimental declarations.
- `docs/verification.md` and `.planning/milestones/v7.0-MILESTONE-AUDIT.md` — dynamic consumer evidence and the prior managed RetroArch launch denial.

## Unknowns and Limits

- The exact RetroArch version and configured core/core-info directories for a future permitted host are not established by this research.
- A live RetroArch application has not loaded the current Gamebloke module in this milestone setup review. Core discovery, playlist behavior, visible labels, and user comprehension remain unverified until that separate host gate is met.
- Official guides document frontend behavior generally; they do not prove Gamebloke's core-info file is accepted by any specific RetroArch build.
- This research makes no claim about commercial game support, ROM rights, BIOS use, persistent saves, or hardware accuracy.
