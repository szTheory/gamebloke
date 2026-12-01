# Phase 26: Isolated RetroArch Setup and First-Use Guide - Context

**Gathered:** 2026-11-30
**Status:** Ready for planning

<domain>
## Phase Boundary

Prepare a direct RetroArch command for the installed Gamebloke Libretro module
and the project-generated, BIOS-free `.gba` diagnostic. Generate a dedicated
RetroArch config and keep every writable frontend path under a fresh task root;
identify the installed core-info directory and leave the ordinary user config
and playlists untouched. Automate positive and refusal checks without invoking
RetroArch. Document the Linux x86_64 and macOS arm64 install/preparation steps,
unsupported saves and save states, the bounded Phase 24.1 audio evidence, and
the separate owner-gated application discovery/presentation step in Phase 27.

Do not use commercial content, BIOS bytes, persistent user settings, or the
RetroArch GUI in this phase. The generated diagnostic remains local-only; Phase
27 retains the `blocking-human` gate and the prior managed-macOS launch denial.
</domain>

<decisions>
## Implementation Decisions

### Prepared direct launch
- Use a standard-library Python helper that accepts the installed prefix, diagnostic path, a fresh task root, and the RetroArch executable path; print the shell-quoted command and stop without starting the application.
- Derive the expected platform module from the Phase 25 relative install layout. If an explicit module override is accepted, require it to resolve to that exact installed module. Set RetroArch's core-info directory to the matching installed metadata directory.
- Use RetroArch's documented `--config` and `-L` command-line options with the generated diagnostic as the content argument. Do not add a persistent playlist or library scan.

### Writable-path isolation
- Write the dedicated config and its mutable directories only under the caller's task root. Refuse unsafe roots, escaping paths, symlinked inputs, and non-empty output roots rather than overwriting or following them.
- Set config save-on-exit and content history off; point save, state, playlist, cache, screenshot, remap, and other supported writable paths at task-root subdirectories. The installed core and info paths are read-only inputs outside that root.
- Capture the generated config and command in automated preflight checks. Use synthetic module, metadata, and `.gba` stand-ins so public CI needs no local-only diagnostic bytes. Include negative controls for wrong core, wrong content/extension, and out-of-root or symlinked paths, plus a check that a sentinel user config/playlist remains unchanged.

### First-use guide and evidence boundary
- Add a focused guide under `docs/` that proceeds from component install, to local diagnostic generation, to isolated command preparation. Show the supported Linux x86_64 and macOS arm64 matrix.
- State that persistent cartridge saves and save states are unsupported. Bound audio evidence to the scripted real-module Phase 24.1 Libretro consumer; it does not establish RetroArch audio presentation or audible correctness.
- Explain that Phase 26 proves command/config preparation and preflight only. Actual RetroArch core discovery and visible presentation remain a separate Phase 27 check on an owner-identified permitted host.

### Decided autonomously
- [Prepared direct launch] Q: "What interface should prepare and display the direct-launch command?" → Selected: "A standard-library Python helper accepts the installed prefix, diagnostic, task root, and RetroArch executable, writes the isolated config, prints a shell-quoted command, and never executes it." — The new local helper is private to this milestone and can be changed before the guide is relied on.
- [Prepared direct launch] Q: "How should the installed module and metadata paths be selected?" → Selected: "Derive the expected module suffix and relative path from the supported host and prefix, reject a mismatched override, and point `libretro_info_path` to the installed metadata directory." — These checks are local to the helper and can be adjusted before the first-use guide is established.
- [Writable-path isolation] Q: "How should the config prevent writes to ordinary RetroArch state?" → Selected: "Write a dedicated config and all mutable directories below a fresh task root, disable config save-on-exit and content history, and refuse unsafe or non-empty roots." — The task-local layout is disposable and can be revised without migrating user data.
- [Writable-path isolation] Q: "What should the automated negative controls exercise?" → Selected: "Use synthetic stand-ins to reject wrong core/content/extension and escaping or symlinked paths, while checking an external user-config sentinel is unchanged." — The test seam is content-free and can be extended without touching a real RetroArch profile.
- [First-use guide and evidence boundary] Q: "Where and how should the developer guide be organized?" → Selected: "Add one focused guide under `docs/`, covering install, local diagnostic generation, command preparation, supported platforms, and evidence limits." — The new guide can be moved or reorganized while the same content remains linked from the repository.
- [First-use guide and evidence boundary] Q: "What may Phase 26 claim about launch and audio?" → Selected: "Claim only isolated config/command preflight; describe Phase 24.1's scripted PCM evidence narrowly and keep actual application discovery/presentation in Phase 27." — This follows the already approved roadmap boundary and changes no product scope.

### the agent's Discretion
Use small CMake/CTest wiring that keeps the preflight test content-free and in the canonical CI inventory. Preserve a clear distinction between read-only installed inputs and writable task-root paths.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- Phase 25 installs `gamebloke_libretro.<suffix>` at `lib/libretro/` and `gamebloke_libretro.info` at `share/libretro/info/` through the opt-in `GameblokeLibretro` component.
- The local `local-libretro` lane generates a source/toolchain-addressed, no-BIOS diagnostic under ignored build output and verifies its local-only provenance before use.
- The metadata already declares `.gba` support, `savestate = "false"`, `libretro_saves = "false"`, and deterministic software audio output.
- `cmake/PathContainment.cmake` has path resolution and containment helpers; Phase 25's install-gate helpers demonstrate refusal-first artifact checks.

### Established Patterns
- Register recurring content-free tests through `gbl_add_test` and the sorted `tests/inventory/ci.txt` manifest; run them in both existing native platform jobs.
- Keep local generated diagnostic execution separate from public CI. Existing CMake and Python helpers use temporary roots, explicit refusal reasons, and negative controls.
- Use repository documentation under `docs/` for developer-facing workflows; distinguish source observations from tested behavior and evidence limits.

### Integration Points
- Add the command-preparation helper near the existing developer scripts and its content-free test beside the Phase 25 package preflight.
- Register the test in the CI test inventory without invoking RetroArch or opening a window.
- Add the first-use guide under `docs/`, linking to Phase 25's component path and the existing local diagnostic workflow.

</code_context>

<specifics>
## Specific Ideas

The command should visibly include the dedicated config path, explicit installed
module path, and generated `.gba` diagnostic. The helper should print that it
prepared the command only and did not run RetroArch.

</specifics>

<deferred>
## Deferred Ideas

Actual RetroArch discovery and visible launch on a permitted host (Phase 27);
persistent playlists or library scanning; Windows packaging; commercial ROMs,
BIOS support, persistent saves/save states, broader compatibility, and release.

</deferred>
