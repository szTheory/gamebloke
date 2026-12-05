# Domain Pitfalls: RetroArch Core Setup and First-Launch Proof

**Project:** Gamebloke
**Researched:** 2026-11-30
**Scope:** v8.0 candidate; installation, core metadata/discovery, `.gba` selection, isolated configuration, generated-fixture consumer proof, and host launch gates.

## Critical Pitfalls

### 1. Treating a staged module as a discovered RetroArch core

**What goes wrong:** A build-tree module can pass the existing dynamic Libretro consumer while the install omits the module or matching `gamebloke_libretro.info`. The current CMake rules install the C API package and runner, but not this module or its info file [OBS]. RetroArch can load a core without the info file, but then it lacks the core name, supported extensions, firmware, and advertised feature data [SRC]. Matching module and info basenames matter for core identification [SRC].

**Why it happens:** Build success, ABI success, install success, info-file presence, and RetroArch discovery are separate boundaries. A smoke check that loads from the build tree skips the packaging boundary entirely.

**Prevention:** Install the module and `.info` as one explicit, inspectable component. Stage into a fresh temporary prefix and run the generated diagnostic through the installed module path, not the build-tree path. Add cheap manifest checks for both exact filenames, expected metadata fields, and absence of build-tree paths. A rename or omission should make the check fail. Keep actual RetroArch discovery as a separate claim and gate.

**Detection:** The staged tree has only one of the two files; basename/core name differs; the test log names a build-tree library; or the check passes after one installed artifact is removed.

**Confidence:** HIGH — directly observed in CMake and corroborated by Libretro's core-install and core-development documentation.

### 2. Advertising extensions and features the core does not deliver

**What goes wrong:** RetroArch uses `.info` data to describe supported extensions and features, but those declarations can drift from the adapter. A frontend may present an unsupported capability or a user may infer that saves, save states, audio, or general game compatibility work because metadata says so [SRC]. The current info file advertises `.gba`, marks save states and Libretro saves unsupported, and calls the core experimental [OBS].

**Why it happens:** Metadata is descriptive input to the frontend, not proof that the runtime implements the advertised behavior.

**Prevention:** Check every relevant `.info` value against the adapter's implemented behavior and current evidence. Preserve explicit copy that persistent cartridge saves and save states are unavailable. Describe audio only as the diagnostic evidence supports it; do not turn the file description into a compatibility claim. Recheck the metadata whenever adapter capabilities change.

**Detection:** A metadata change has no corresponding consumer or API evidence; the info file claims a format/capability absent from the adapter; or setup instructions imply saves/states are supported.

**Confidence:** HIGH for the current metadata values [OBS]; MEDIUM for the risk of user inference, which depends on the final UI and copy [INFERENCE].

### 3. Equating `.gba` recognition or a generated session with game compatibility

**What goes wrong:** Seeing `.gba` in metadata, selecting a `.gba` file, or loading an original generated diagnostic can be reported as proof that commercial GBA content works. These observations establish different things: metadata advertises an extension; loading establishes content admission; guest progress and valid frames establish machine outputs; a live frontend establishes presentation. The v7 audit says the Libretro diagnostic proves lifecycle, input, video, and audio through a generated fixture, not commercial gameplay [OBS].

**Why it happens:** “Load” and “launch” blur frontend selection, content admission, guest execution, frame production, and host presentation.

**Prevention:** Name each boundary in results. For the automated smoke, use only a project-generated diagnostic and report installed-module loading, guest semantic result, raw frame/audio assertions, and teardown separately. Do not include a commercial image, private save, or BIOS in source control or public CI. Keep any future commercial claim behind the named route, profile, rights, host, and playability evidence already preserved in v7 requirements and roadmap.

**Detection:** A passing generated fixture is described as “game playable,” “commercial-compatible,” or “first RetroArch launch” without actual frontend evidence.

**Confidence:** HIGH — project audit, requirements, and roadmap state the evidence boundary explicitly.

### 4. Assuming file-extension metadata creates a stable `.gba` association

**What goes wrong:** A playlist entry with `core_path: "DETECT"` may use a playlist default or prompt the user; a missing core path/name or absent core can leave content unassigned. RetroArch playlist portability rewrites content paths but not core paths, and core matching depends on the installed core filename [SRC]. The existing roadmap records `DETECT` entries and a “No Core” state in the previous setup [OBS].

**Why it happens:** Extension support, automatic core detection, playlist association, and explicit core selection are distinct mechanisms.

**Prevention:** For a generated isolated smoke, select the installed core explicitly (`-L` for CLI selection, or a generated JSON playlist entry with explicit `core_path` and `core_name`). If the requirement is specifically association, inspect the generated playlist/config input rather than inferring association from extension acceptance. Use only temporary content and playlists; never rewrite the owner's regular playlists. Report that explicit selection does not prove the ordinary UI's automatic association behavior.

**Detection:** Test fixture contains `DETECT`; installed core is renamed without updating references; a test passes only because another default core is present; or a playlist points at content outside its task temp directory.

**Confidence:** HIGH — official playlist documentation defines `DETECT`, default core fields, and the distinct path portability behavior.

## Moderate Pitfalls

### 5. Calling an install portable without a supported platform matrix

**What goes wrong:** The current CMake target explicitly sets `.dylib` on Apple and `.so` for every other platform [OBS]. If Windows is included in the package matrix, RetroArch expects a `.dll`; a `.so` module may not be found or loadable. CMake treats a `MODULE` target as a loadable plugin and has platform-specific library naming/install behavior [SRC].

**Prevention:** Name the supported OS/architecture/build configurations before calling the package portable. Use CMake's module naming defaults or explicit, platform-aware output properties; install the `.info` beside the selected core-info root with the exact matching basename. Test each supported package lane separately. A macOS staged package alone must not be called portable across platforms.

**Detection:** Artifact suffix or architecture does not match the target RetroArch build; install tests pass on one OS only while documentation uses “portable” without qualification.

**Confidence:** HIGH for the source-code observation and documented platform extensions; UNKNOWN for the v8 support matrix.

### 6. Leaking state from a default RetroArch configuration

**What goes wrong:** RetroArch reads default user configuration paths if no isolated config is supplied. Directory values can direct save files, save states, screenshots, logs, and other writes outside the test sandbox [SRC]. Even a generated content file can accidentally update normal history or playlists if the test launches with user settings.

**Prevention:** Make the smoke's config and relevant core, playlist, content, save, state, screenshot, history, and log paths explicit under one task-owned temp root. Use `--config <isolated-file>` and explicit installed core/content paths. Before and after a check, assert the expected paths and inspect only the task-owned tree. Never use an owner profile to test setup behavior.

**Detection:** Any argument/config path resolves under the user's normal RetroArch profile or owner content directories; the test modifies existing playlists/settings; or output appears outside the temporary root.

**Confidence:** HIGH — official CLI and directory docs describe default config lookup and configurable save/content/system directories.

### 7. Reading “unsupported” copy as a promise that there are no side effects

**What goes wrong:** Saying save states or cartridge persistence are unsupported can be mistaken for a guarantee that RetroArch or the adapter will never create related files. Frontend output directories remain configurable, and “unsupported” may mean only that restoring/writing guest state is not implemented.

**Prevention:** State the exact product capability (“Gamebloke does not implement persistent cartridge saves or save states”) and separately isolate host output directories. Do not imply that RetroArch itself will create no history, logs, screenshots, or frontend-managed output.

**Detection:** User-facing text says “nothing is saved” without specifying which save behavior, or checks only the core while leaving host output paths at defaults.

**Confidence:** MEDIUM — the core's unsupported features are documented locally; exact RetroArch side effects depend on selected build/configuration.

### 8. Treating the generated-fixture consumer as a RetroArch UI test

**What goes wrong:** The existing C dynamic frontend is an independent Libretro ABI consumer; it proves the module boundary, not RetroArch's discovery menu, playlist selection, display, sound device, or input mapping [OBS]. A generated-fixture test can establish an installed consumer path while still saying nothing about the actual application launching.

**Prevention:** Keep reports explicit: “installed module accepted by the generated Libretro consumer” is machine-checkable evidence; “RetroArch discovered the core” or “RetroArch launched content” requires the actual frontend. Include negative controls for missing module/info and validate selection data independently. Do not add a redundant copy of the already-passing v7 ABI matrix unless it exercises a new installed-path boundary.

**Detection:** The test uses `libretro_frontend_test` but its result is labeled “RetroArch smoke” or claims frontend presentation.

**Confidence:** HIGH — v7 audit and verification docs identify the consumer as a dynamic frontend test, and the official CLI docs show RetroArch is a separate application.

## Phase-Specific Warnings

| Phase topic | Likely pitfall | Mitigation |
|---|---|---|
| CMake install and metadata | Module `.info` omitted, mismatched, or only present in the build tree | Stage to a temporary prefix; verify exact platform artifact + matching `.info`; exercise the installed path. |
| Core discovery and `.gba` association | Metadata extension mistaken for actual core discovery or playlist binding | Use explicit core selection for fixture smoke; separately label any actual RetroArch discovery evidence. |
| Isolated setup | Default config or playlist causes writes to normal user state | Pass a task-local config and direct every relevant output directory to the task root. |
| Unsupported-feature copy | “No saves” sounds broader than the core's actual limitation | Say cartridge persistence and save states are unsupported; keep frontend output isolation as its own guarantee. |
| Generated consumer smoke | ABI success becomes a claim of RetroArch launch or commercial play | Keep generated diagnostic results at the ABI/installed-consumer boundary; preserve guest, frame/audio, and host observations separately. |
| Live RetroArch application | Prior managed macOS LaunchServices denial is treated as a flaky test to retry or bypass | Preserve the existing stop; actual launch remains `blocking-human` until the owner identifies a permitted host. Do not retry or bypass the managed denial. |
| BIOS scope | Local BIOS-file permission is confused with approval to implement BIOS behavior | BIOS bytes are outside this smoke; the owner has authorized local use of the exact ignored file, but that input permission does not authorize a project-authored BIOS stub or profile change. G4 remains open. |

## App Permission and Human Gate

**[OBS]** The last bounded RetroArch app smoke was denied by managed macOS LaunchServices before RetroArch ran (`kLSNoLaunchPermissionErr`). The verification record explicitly says it was not retried or bypassed. This is historical host evidence, not evidence of a core or guest failure.

**[REC]** Preserve a `blocking-human` gate for actual RetroArch app launch on a host the owner identifies as permitted. Automated install, metadata, playlist, and generated-consumer checks can continue independently. No source, generated-fixture, or module test clears the application permission gate or proves UI presentation. Do not retry the managed macOS denial through a different invocation path.

**[UNK]** A permitted RetroArch host/build, architecture, version, UI driver, and owner acceptance of live controls/audio are not established by the current records. Actual playability remains a separate subjective human judgment.

## Adversarial Scope Check

This milestone can credibly prove that a staged Gamebloke module and matching metadata are present, that `.gba` selection is configured in an isolated fixture, and that an original generated diagnostic passes through the installed module using a machine-checkable Libretro consumer. It **cannot** claim the RetroArch application launched, RetroArch discovered/presented the core, commercial games work, or commercial compatibility/playability has been established unless those separately gated observations occur on a permitted host with rights-reviewed commercial content. The v7.0 first blocker, open D-06/G4 gates, and deferred RETRO-04/PERF-03/PLAY-03 requirements remain in force [OBS].

The owner's new authorization is limited to local use/inspection of exactly `private/owner-roms/gba_bios.bin` under the stated ignored local path. This research did not access its bytes. That runtime-input permission neither makes BIOS use part of this first-launch scope nor authorizes writing a BIOS stub, changing the boot/profile contract, committing, uploading, or using BIOS content in public CI. BIOS input authority and BIOS implementation authority are separate decisions [OWNER].

## Sources

### Project observations

- [CMakeLists.txt](../../../CMakeLists.txt) — current `gamebloke_libretro` module naming and suffix logic; install rules currently cover the API package, not the module or `.info` [OBS].
- [Libretro metadata](../../../adapters/libretro/gamebloke_libretro.info) — current advertised extension/features and unsupported-save wording [OBS].
- [v7.0 milestone audit](../../milestones/v7.0-MILESTONE-AUDIT.md) — generated diagnostic proves the Libretro boundary; no RetroArch gameplay or commercial compatibility claim [OBS].
- [v7.0 requirements](../../milestones/v7.0-REQUIREMENTS.md) — RETRO-04, PERF-03, PLAY-03 deferred and human gates retained [OBS].
- [Verification record](../../../docs/verification.md#interactive-libretro-local-path) — previous managed macOS app denial and no-retry/no-bypass stop [OBS].
- [Rolling roadmap](../../ROADMAP.md) — current core-info/`DETECT` observations, D-06/G4 status, and first-launch candidate boundary [OBS].

### Official ecosystem documentation

- [Libretro: Installing Cores in RetroArch](https://docs.libretro.com/guides/download-cores/) — platform core extensions, core/info directories, and what RetroArch loses when the info file is absent [HIGH].
- [Libretro: Core Development Overview](https://docs.libretro.com/development/cores/developing-cores/) — `<name>_libretro` artifact and matching info-file naming [HIGH].
- [Libretro: Playlists and Thumbnails](https://docs.libretro.com/guides/roms-playlists-thumbnails/) — explicit playlist core fields, `DETECT`, defaults, and content-path portability limits [HIGH].
- [Libretro: Command-Line Interface](https://docs.libretro.com/guides/cli-intro/) — explicit `-L` core selection, `--config`, platform path differences, and the `--menu` behavior for no-content invocation [HIGH].
- [Libretro: Directory Configuration](https://docs.libretro.com/guides/change-directories/) — separate core, BIOS/system, file-browser, save-file, and save-state directory settings [HIGH].
- [CMake `add_library`](https://cmake.org/cmake/help/latest/command/add_library.html) and [CMake `install`](https://cmake.org/cmake/help/latest/command/install.html) — `MODULE` is a dynamically loaded plugin target and installation destination/component rules [HIGH].
- [Libretro core-info example](https://github.com/libretro/libretro-super/blob/master/dist/info/00_example_libretro.info) — meanings of feature declarations such as `savestate`, `libretro_saves`, and `supported_extensions` [HIGH].

## Remaining Unknowns

- Which OS/architecture/RetroArch build versions v8 will support; this determines artifact naming and install destinations.
- Whether v8's automated success phrase is limited to an installed generated-fixture consumer or a real RetroArch app session. A real app session is still blocked on a permitted host.
- Whether the intended `.gba` association is a generated playlist binding, an explicit CLI core selection, or interactive menu behavior. These require different evidence and should not be conflated.
- The behavior of final user-facing setup instructions with the chosen RetroArch distribution/package manager and UI driver.
- BIOS use or stub implementation is not needed to prove module installation/selection; any later need requires its own scope and authority decision. G4 remains open.
