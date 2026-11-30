# Technology Stack — v8.0 RetroArch Core Setup

**Project:** Gamebloke
**Researched:** 2026-11-30
**Confidence:** MEDIUM — the recommendation is grounded in the current source tree and official CMake/Libretro documentation; no live RetroArch launch was performed.

## Scope

This is a milestone-specific delta for installing and selecting the existing
Libretro core. It does not revisit the established C17/CMake machine stack or
add BIOS, save-device, or commercial-game behavior.

## Observed Baseline

- The canonical core, `gamebloke_libretro` module, and existing vendored
  Libretro header are already in the tree. The module is a thin adapter over
  `gamebloke_core`.
- CMake installs the public core API and runner, but has no install rule for the
  Libretro module or `adapters/libretro/gamebloke_libretro.info`.
- The metadata basename matches the module target. It declares `.gba` support
  and reports save-state and persistent cartridge-save support as false.
- The target currently sets `.dylib` on Apple and `.so` on every other platform.
  That does not establish a Windows RetroArch module path; Libretro documents
  `.dll` for Windows, `.so` for Linux, and `.dylib` for macOS.

## Recommendation

Keep the stack dependency-free. Use the existing CMake `install()` support to
install the built module and the source metadata file as one separately
selectable `GameblokeLibretro` component. Use relative destinations and stage
with `cmake --install --prefix <fresh-prefix> --component
GameblokeLibretro`. CMake recommends relative destinations because they work
with staging prefixes and package generators. Install the module with
`install(TARGETS ...)` and the `.info` file with `install(FILES ...)`; do not
fold either into the static `gamebloke::api` component.

The staged output should keep the core and info metadata in explicit,
separately configurable directories. RetroArch has separate core and core-info
directory settings; the `.info` file is what gives the frontend the core name,
supported extensions, firmware declaration, and feature-support metadata.
Avoid hard-coded per-user or global RetroArch directories. The local helper
should take an isolated staging/config root and pass the staged core and
configuration paths explicitly.

Use the official RetroArch CLI boundary for selection: `-L` names the core and
the positional content path names the content; `--config` selects an alternate
config file. This supports a reproducible isolated launch command without
rewriting the owner's normal RetroArch settings. A generated `.gba` diagnostic
is sufficient for machine-checkable install and selection checks. Actual
RetroArch launch and visible first-run behavior remain a separate host check;
the prior managed macOS launch denial must not be retried or bypassed.

Treat platform naming as a concrete compatibility field. For the already
verified macOS/Linux build hosts, retain their expected `.dylib`/`.so` names.
If Windows is included in the milestone's supported install matrix, correct
the current suffix override to produce `.dll` and add an appropriate Windows
build/consumer check before claiming that platform. Do not silently describe a
non-Apple `.so` build as Windows-ready.

## Alternatives Considered

| Option | Decision | Reason |
|---|---|---|
| CMake install component plus isolated staging | Recommend | Uses the existing build system, supports relocatable staging, and yields deterministic files that can be inspected without touching a user's RetroArch installation. |
| CPack/native OS installers | Defer | Useful when distributing a package to users, but this milestone needs a local, verifiable install path; release packaging adds platform and publication work without improving core discovery evidence. |
| Register with RetroArch's Online Updater/buildbot | Out of scope | Libretro documents separate metadata, buildbot CI, and upstream infrastructure steps. That would publish/submit the core and is a distinct authority gate. |
| Add a packaging or configuration dependency | Reject | CMake can stage the module and metadata, and the project can use its existing shell/Python standard-library verification. A dependency adds lifetime and platform cost without filling a demonstrated gap. |

## Install/Verification Direction

1. Build the module through the existing CMake target.
2. Install only the Libretro component under a fresh task-owned prefix.
3. Assert that the expected platform module and matching
   `gamebloke_libretro.info` land in their declared paths; verify the metadata
   extension and unsupported-save disclosures against the current source.
4. Prepare an isolated RetroArch config and explicit core/content command from
   generated diagnostic content. Check paths and arguments automatically; run
   the actual application only on a host where launch is permitted.

This proves staging, metadata identity, and the selected frontend command. It
does not prove app launch, visible presentation, commercial compatibility,
normal-speed gameplay, or user playability.

## Sources

- [CMake `install()` documentation](https://cmake.org/cmake/help/latest/command/install.html) — relative destinations, install components, and module-library artifact handling. Confidence MEDIUM (official documentation cross-checked against the project CMake rules).
- [Libretro: Installing Cores in RetroArch](https://docs.libretro.com/guides/download-cores/) — platform module suffixes, separate core/core-info directories, and the function of the `.info` file. Confidence MEDIUM (official Libretro documentation).
- [Libretro: Core Development Overview](https://docs.libretro.com/development/cores/developing-cores/) — module and `.info` naming contract. Confidence MEDIUM (official Libretro documentation).
- [Libretro: RetroArch CLI](https://docs.libretro.com/guides/cli-intro/) — explicit `-L` core selection and alternate `--config` usage. Confidence MEDIUM (official Libretro documentation).
- Local observations: `CMakeLists.txt`, `adapters/libretro/gamebloke_libretro.info`, `docs/verification.md`, and `.planning/milestones/v7.0-MILESTONE-AUDIT.md`.
