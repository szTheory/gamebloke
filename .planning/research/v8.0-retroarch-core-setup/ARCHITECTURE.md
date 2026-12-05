# Architecture Patterns

**Domain:** Staged Gamebloke Libretro core setup and first-launch proof  
**Researched:** 2026-11-30  
**Confidence:** MEDIUM. Project install boundaries and the relevant RetroArch file/CLI contracts are documented; actual RetroArch discovery and presentation remain unverified on a permitted host.

## Recommended Architecture

Use a relocatable CMake install component for the core and its matching metadata, then a small project-owned setup/launch command to stage those files and generate an isolated RetroArch configuration. Keep the host config, staged core, core-info file, generated diagnostic content, and all writable outputs under a task-owned ignored build directory. Never copy into the user's configured RetroArch directories or app bundle.

```text
canonical Gamebloke core
        │
        ├── gamebloke_libretro.<platform suffix> ─┐
        └── gamebloke_libretro.info ──────────────┤ CMake component install
                                                  ▼
                              ignored staging prefix
                              ├── lib/libretro/cores/
                              └── share/libretro/info/
                                                  │
                 setup command ──────────────────┤
                    ├── isolated retroarch.cfg   │
                    ├── isolated output dirs      │
                    └── generated .gba diagnostic│
                                                  ▼
                         RetroArch --config ... --libretro ... content.gba
```

### Component Boundaries

| Component | Responsibility | Communicates With |
|-----------|---------------|-------------------|
| `gamebloke_core` | Canonical deterministic machine implementation | Libretro adapter |
| `gamebloke_libretro` | Thin dynamic frontend adapter | Canonical core; installed consumer; RetroArch |
| `GameblokeLibretro` CMake install component | Stage the module and its `.info` sidecar below a caller-selected prefix | Build tree; setup command |
| Setup/launch command | Stage or select the component, create local config/output paths, report the exact command and feature limits | CMake install; generated diagnostic; RetroArch CLI |
| Isolated RetroArch config | Direct core/info directory lookup and local save, state, system, history, screenshot, cache, and log paths | Staged prefix; generated content |
| Generated diagnostic | Rights-reviewed project-authored `.gba` input for local first-launch proof | Staged core and installed-consumer smoke |
| Installed-consumer smoke | Load the relocated module by staged path and check existing diagnostic behavior | Staged module; generated `.gba` |

### Data Flow

1. CMake installs the Libretro module and `adapters/libretro/gamebloke_libretro.info` into a relocatable staging prefix. Preserve the existing output basename: the module is `gamebloke_libretro.dylib` on macOS or `gamebloke_libretro.so` on Linux, and the info sidecar basename is `gamebloke_libretro.info`.
2. A project-owned command builds the isolated `retroarch.cfg`, pointing `libretro_directory` at the staged cores folder and `libretro_info_path` at the staged info folder. Point saves, states, system, history, screenshots, remaps, cache, playlists, and logs to siblings under the same isolated runtime root. Keep `config_save_on_exit = "false"`.
3. Launch uses the isolated config explicitly (`--config <path>`) and the staged module explicitly (`--libretro <path>` or `-L <path>`) with the project-generated `.gba` diagnostic. The project already has a local-only, source-addressed GBA diagnostic and a local Libretro verification lane; do not substitute an owner ROM or a BIOS file.
4. If a persistent in-app association is part of the walkthrough, provide a guided RetroArch playlist/core-association step for the generated diagnostic only. Keep any generated playlist in the isolated playlist directory and bind its core path to the staged module. Do not depend on database scanning to recognize arbitrary local content.
5. The automated installed-consumer smoke loads the module from the staging prefix, not the build-tree target path. This proves relocation and the ABI/diagnostic behavior. It does not prove RetroArch's UI discovery, core-info display, or presentation.

RetroArch's own documentation says the `.info` sidecar supplies the displayed name, supported extensions, firmware, and feature declarations; without it a directly loaded core may still run, but those details are unavailable. The core development docs specifically describe testing the info file through the configured `libretro_info_path` ([core development](https://docs.libretro.com/development/cores/developing-cores/), [manual core installation](https://docs.libretro.com/guides/download-cores/)). The official CLI guide documents `--config` and `--libretro`/`-L` for selecting a config and core. It warns that `--appendconfig` settings may be written back to the primary config, so the setup flow should use one dedicated `--config` instead ([CLI guide](https://docs.libretro.com/guides/cli-intro/)). RetroArch's official config template names `libretro_directory` and `libretro_info_path` ([retroarch.cfg](https://github.com/libretro/RetroArch/blob/master/retroarch.cfg)).

RetroArch's playlist guide documents per-entry core paths/names, and the start-game guide describes remembering the core associated with a playlist entry ([playlists](https://docs.libretro.com/guides/roms-playlists-thumbnails/), [starting a game](https://docs.libretro.com/guides/starting-a-game/)). This supports a generated-diagnostic association flow without adding a Gamebloke content database. The first-launch CLI path can always select the module directly, even if the user has not yet created an association.

## Patterns to Follow

### 1. Install components into an explicit prefix

**What:** Add an opt-in `GameblokeLibretro` install component. Install the `MODULE` target to a relative core destination such as `${CMAKE_INSTALL_LIBDIR}/libretro/cores` and install the `.info` file to a relative metadata destination such as `${CMAKE_INSTALL_DATADIR}/libretro/info`. Use `GNUInstallDirs`, preserve target naming/suffix behavior, and keep both rules out of the default install with `EXCLUDE_FROM_ALL`, matching the existing opt-in `GameblokeCoreApi` component pattern. Stage with `cmake --install <build> --prefix <isolated-prefix> --component GameblokeLibretro`.

**Why:** Current CMake install rules publish only the public C API; the Libretro module and its `.info` file have no install rules. Existing project install destinations are relative. CMake documents that relative destinations honor the install prefix and recommends them for relocatable staging ([`install()`](https://cmake.org/cmake/help/latest/command/install.html), [`GNUInstallDirs`](https://cmake.org/cmake/help/latest/module/GNUInstallDirs.html)).

**When:** Use for local integration, package assembly, and reproducible consumer checks. Keep this component distinct from the public C API component; it stages an adapter and frontend metadata, not the emulator's public C API.

### 2. Treat the RetroArch config as disposable host state

**What:** Generate one complete config in an isolated runtime root and pass it with `--config`. Disable config writeback, and explicitly direct file-producing directories there. Escape paths with spaces and reject roots outside the expected ignored build tree. Keep the staged core/info tree separate from writable RetroArch state.

**Why:** RetroArch has per-install/per-platform defaults, and its CLI docs show that defaults vary. The existing project launch script already establishes a precedent for isolated config and output directories. Explicit path selection avoids depending on or altering global RetroArch state.

**When:** Every setup check and any eventual permitted-host launch. Never use `--appendconfig` for this flow because RetroArch documents the possibility of saving appended values into the main config.

### 3. Associate only generated local content

**What:** The metadata declares `supported_extensions = "gba"`. Let RetroArch use that metadata for content filtering, and for persistent association use a one-entry JSON playlist for the generated diagnostic with `core_path`/`core_name` set to the staged Gamebloke core. Preserve the playlist in the isolated config tree. Avoid scanning for arbitrary or commercial content.

**Why:** A direct CLI invocation with `-L` selects the core but does not itself prove a stored playlist association. RetroArch's playlist documentation supports binding a selected core to playlist entries. A database scan is unnecessary for a known generated fixture and could introduce unrelated database/download state.

**When:** Use the playlist only if the milestone requires a repeatable in-app association. Otherwise, the guide can use direct `-L` for first launch and show the owner how to associate a playlist entry later.

### 4. Test the relocated consumer boundary separately from the UI

**What:** Reuse the existing `libretro_frontend_test` against the installed module path and generated `.gba` diagnostic. Add cheap checks for the install manifest, matching module/info basenames, supported `.gba` extension, generated config paths, and the final CLI argument vector. Include negative controls for missing metadata, wrong extension, and paths escaping the isolated root.

**Why:** The current dynamic consumer checks module ABI lifecycle, logical input, video, and audio, but its CTest path passes `$<TARGET_FILE:gamebloke_libretro>` from the build tree. A staged-path invocation adds the installed-consumer boundary without needing an app launch.

**When:** Run as the automated local verification path. Treat static config/metadata checks as setup validation, not evidence that RetroArch actually loaded the module.

## Alternatives Considered

| Approach | Assessment |
|----------|------------|
| CMake install component only | Best foundation and sufficient for a relocatable staged package. By itself it does not create an isolated RetroArch config, association, or a first-launch walkthrough. |
| Setup script copies into the user's configured core/info directories | Reject. The destination depends on RetroArch packaging and current user settings; this mutates global user state and is difficult to reverse reliably. |
| Project-owned launcher only, using the build-tree module | Insufficient. The project already has a local launch/check path, but it does not exercise CMake installation or a relocated consumer and does not include the matching info sidecar in its launch flow. |
| CPack or an OS-specific installer | Defer. It adds package format, signing, installation, and uninstall decisions without helping the bounded isolated proof; no public distribution or publication authority is in scope. |
| Direct `--libretro` launch without staged discovery | Keep as a CLI fallback and deterministic first launch. It selects the exact core but does not prove that RetroArch's configured core browser discovers the module or that a playlist association persists. |

## Anti-Patterns to Avoid

### Copying into the RetroArch app bundle or default core directories

**What:** Install the module or info file into `/Applications`, a system core directory, a package-manager location, or the default RetroArch user directory.

**Why bad:** This varies by host/install method, can require elevated permissions, can be overwritten by updates, and mutates state outside the project. It also conflicts with the existing safety stop around the managed macOS RetroArch app.

**Instead:** Point one isolated config at one project-owned staged prefix.

### Treating `supported_extensions` as proof of a saved association

**What:** Claim the user can immediately double-click or reopen any `.gba` entry based only on the `.info` declaration.

**Why bad:** The metadata declares the core's supported extension; it does not prove a playlist entry has selected that core. The historic `DETECT` playlist entries and `No Core` state show this distinction in the project evidence.

**Instead:** Verify both metadata declaration and the explicit staged core path in the generated playlist/CLI arguments; keep GUI association acceptance separate.

### Treating the generated content as redistributable

**What:** Put the current audio diagnostic into source packages or public CI artifacts.

**Why bad:** Its fixture manifest marks the content local-only and not redistributable.

**Instead:** Generate it locally under ignored build storage and preserve its provenance check. Public CI should not receive its bytes.

## Verification Seams

| Seam | Automated evidence | Limit |
|------|--------------------|-------|
| Install component | Staged tree contains exactly the platform module plus matching `.info`; install manifest reports the expected relative paths | Does not prove RetroArch loads either file |
| Relocation | Existing dynamic Libretro consumer loads the module from a moved/staged prefix and runs the generated diagnostic checks | Proves the Libretro consumer boundary, not RetroArch GUI discovery |
| Config/association generation | Parse config/playlist/argument output; verify `libretro_directory`, `libretro_info_path`, `.gba`, staged core path, `config_save_on_exit=false`, and all writable paths are isolated | Does not prove RetroArch honors the config at runtime |
| Feature disclosure | Check generated first-launch text against `.info`: experimental; audio supported on the tested path; persistent cartridge saves and save states unsupported | Does not claim broad game compatibility |
| Actual RetroArch first launch | On a permitted host only, verify core is listed with Gamebloke metadata, generated `.gba` opens with Gamebloke, valid frame appears, and no global config/save paths change | Human-gated: local evidence records macOS LaunchServices denial `kLSNoLaunchPermissionErr` before the app ran. No retry or bypass is authorized. |

## Scalability Considerations

| Concern | Local development | CI / package scale | Public distribution |
|---------|------------------|--------------------|--------------------|
| Install paths | One ignored prefix per build/task | Fresh staged prefix per job and platform; preserve CMake relative paths | Requires a separately approved package and rights review |
| RetroArch state | One isolated config root | No GUI launch required for ordinary CI; do not persist user data | User-owned config/install flow requires explicit package/update/uninstall policy |
| Content | Locally generated project diagnostic | Keep the non-redistributable diagnostic out of public CI; use rights-cleared test content only if a distinct public gate is approved | No diagnostic/game content bundled without rights review |
| Platform claims | Existing macOS/Linux naming only | Qualify exact executable/module architectures independently | Do not claim Windows until `.dll` output and runtime installation paths are implemented and checked |

## Evidence and Limits

- **[Observed, project]** `CMakeLists.txt` installs the public API component using relative `lib`/`include` destinations but has no install rule for `gamebloke_libretro` or its `.info` file. The module is a `MODULE`, has no filename prefix, and uses `.dylib` on Apple or `.so` otherwise.
- **[Observed, project]** `adapters/libretro/gamebloke_libretro.info` names the core `Gamebloke`, declares `supported_extensions = "gba"`, and marks savestates and persistent Libretro saves unsupported. Its description already discloses both limitations.
- **[Observed, project]** The current dynamic frontend test receives the build-tree target path. The generated audio diagnostic manifest says BIOS is not required, use is local-only, and redistribution is not allowed.
- **[Observed, project]** `docs/verification.md` records the prior macOS managed LaunchServices denial (`kLSNoLaunchPermissionErr`) before the app ran. It explicitly records no retry or policy bypass; treat the actual app launch as a `blocking-human` gate until a permitted host is identified.
- **[Observed, project]** The rolling roadmap records a missing core-info file, `DETECT` playlist associations, and `No Core`. It promotes an isolated install/selection path and generated-fixture checks while keeping commercial gameplay, BIOS, and broad machine work out of scope.
- **[Source, official]** RetroArch's CLI accepts an explicit config and core path; its docs warn about `--appendconfig` writeback. Core info must be placed in the configured core-info directory for display/extension/feature metadata.
- **[Inference]** A CMake component plus a thin setup command is the smallest route that tests both relocatable installation and isolated frontend configuration while avoiding package-manager and global-user state.
- **[Unknown]** No permitted RetroArch host has yet demonstrated UI discovery, Gamebloke name/extension display, playlist persistence, or first-frame presentation for this installed prefix. Keep each as unproven until its distinct seam is exercised.

## Sources

- [RetroArch CLI guide](https://docs.libretro.com/guides/cli-intro/) — `--config`, `--libretro`/`-L`, and appended-config caveat.
- [RetroArch core installation guide](https://docs.libretro.com/guides/download-cores/) — core and `.info` locations; metadata fields exposed to the frontend.
- [Libretro core development overview](https://docs.libretro.com/development/cores/developing-cores/) — matching core/info naming and use of `libretro_info_path`.
- [RetroArch directory configuration](https://docs.libretro.com/guides/change-directories/) — `libretro_directory` for the configured cores directory.
- [RetroArch configuration template](https://github.com/libretro/RetroArch/blob/master/retroarch.cfg) — `libretro_directory` and `libretro_info_path` settings.
- [RetroArch playlists guide](https://docs.libretro.com/guides/roms-playlists-thumbnails/) and [starting a game](https://docs.libretro.com/guides/starting-a-game/) — per-entry core association behavior.
- [CMake `install()`](https://cmake.org/cmake/help/latest/command/install.html) and [GNUInstallDirs](https://cmake.org/cmake/help/latest/module/GNUInstallDirs.html) — components, relative destinations, prefixes, and relocatable install layout.
