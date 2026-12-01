# Phase 25: Installable Libretro Core and Relocated Module Proof - Context

**Gathered:** 2026-11-30
**Status:** Ready for planning

<domain>
## Phase Boundary

Install the existing Libretro module and its matching `.info` metadata through
one opt-in, relocatable CMake component. Verify the relative install layout on
Ubuntu x86_64 and macOS arm64 without local content, then load the relocated
module in the existing dynamic consumer with the project's generated BIOS-free
diagnostic in the local-only lane. Keep the canonical machine, Libretro
behavior, RetroArch configuration, commercial content, BIOS use, saves, and
publication outside this phase.

</domain>

<decisions>
## Implementation Decisions

### Install contract
- Name the opt-in CMake component `GameblokeLibretro`; keep its destinations relative to the caller's prefix — **Reversibility:** reversible — this local install contract is new and unpublished, so its name and layout can be adjusted before the first-use guide depends on it.
- Install the module at `lib/libretro/gamebloke_libretro.<platform suffix>` and metadata at `share/libretro/info/gamebloke_libretro.info`; keep the metadata filename's stem identical to the module's — **Reversibility:** reversible — no external package or stable binary-release contract exists.
- Exclude both artifacts from the default full install; installing the component is an explicit developer action.

### Package verification
- Exercise CMake component installation, relocation, and expected relative paths on the existing Ubuntu x86_64 and macOS arm64 CI jobs without any ROM, BIOS, or generated fixture bytes.
- Add negative controls proving the package check refuses missing and misnamed metadata.
- Use a unique build-tree task directory for package scratch output and remove it after the check.

### Installed consumer proof
- Reuse the existing `local-libretro` lane, its source/toolchain-addressed project-authored diagnostic, and `libretro_frontend_test`'s `audio` mode; run it against the module loaded from the moved install prefix.
- Preserve the existing consumer checks for valid guest behavior, malformed-content refusal, unsupported-feature state, deterministic output, and clean retry. Keep all generated diagnostic bytes out of CI and source control.
- Verify required installed artifacts before calling the consumer so a missing module or metadata file fails before loading.

### Decided autonomously
- [Install contract] Q: "What opt-in component and relative destinations should identify the paired core and metadata?" → Selected: "GameblokeLibretro; lib/libretro for the module and share/libretro/info for metadata, with a matching basename." — The local contract is unpublished and can be changed before Phase 26 documents it.
- [Package verification] Q: "How should platform layout and metadata refusal be checked?" → Selected: "Install and move a clean prefix on both existing CI platforms, then exercise missing and misnamed metadata controls." — The checker and its scratch directory are private to the test and can be revised cheaply.
- [Installed consumer proof] Q: "Which guest and frontend seam should exercise the relocated module?" → Selected: "Reuse the local-only generated Phase 24.1 diagnostic and existing dynamic consumer in audio mode." — This uses the existing rights-bounded fixture and can be replaced without changing the installed module contract.

### the agent's Discretion
- Choose the smallest CMake gate structure that makes positive, relocation, and negative package behavior observable while preserving the existing test inventory rules.
- Reuse existing fixture provenance checks and consumer assertions; do not add another fixture or dependency.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `gamebloke_libretro` is already a `MODULE` target with platform-specific `.so` and `.dylib` suffixes.
- `adapters/libretro/gamebloke_libretro.info` is the matching RetroArch metadata source.
- `libretro_frontend_test audio` loads a module by path and verifies the project's source-addressed diagnostic, content refusals, guest output, audio behavior, and session recovery.
- The `local-libretro` lane generates and verifies its rights-documented diagnostic under ignored build output and is excluded from public CI.

### Established Patterns
- `install(TARGETS ...)` already uses CMake components and `EXCLUDE_FROM_ALL` for the public C API package.
- `tests/gates/runner_relocation.cmake` installs to a caller prefix, moves it, and checks installed behavior.
- `gbl_add_test` plus a sorted `tests/inventory/<lane>.txt` row keeps CI test selection explicit and auditable.
- Local generated fixture gates use unique scratch names and re-check path/provenance boundaries before filesystem mutations.

### Integration Points
- Add Libretro install rules beside the existing module target in `CMakeLists.txt`.
- Register a content-free package layout gate in the CI inventory and run it in both existing platform jobs.
- Register the relocated dynamic-consumer proof only in the `local-libretro` branch and inventory.
- Phase 26 will consume the installed relative paths for explicit selection; this phase does not change RetroArch settings or launch the application.

</code_context>

<specifics>
## Specific Ideas

Keep CI and local guest execution separate: CI verifies only the module/metadata
package contract, while the locally generated diagnostic crosses the relocated
module boundary through the existing dynamic consumer.

</specifics>

<deferred>
## Deferred Ideas

RetroArch isolated configuration and first-use guide (Phase 26); actual RetroArch
core discovery and visible launch on a permitted host (Phase 27); persistent
playlist associations; Windows packaging; BIOS, save, commercial-content,
release, and hardware support.

</deferred>
