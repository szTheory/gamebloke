# Phase 25: Installable Libretro Core and Relocated Module Proof - Research

**Researched:** 2026-11-30
**Scope:** CMake component install, paired Libretro module/metadata layout, and relocation evidence

## Recommendation

Add an opt-in `GameblokeLibretro` component with relative destinations:

- Module: `lib/libretro/gamebloke_libretro.so` on the existing Linux lane and
  `lib/libretro/gamebloke_libretro.dylib` on the existing macOS lane.
- Metadata: `share/libretro/info/gamebloke_libretro.info`.

Use `EXCLUDE_FROM_ALL` on both install rules so the pair is installed only when
the developer requests the component. In CI, install and relocate the
component, verify the exact two-file layout and matching content, and require
missing or misnamed metadata to fail. Keep the generated diagnostic out of this
gate. In the existing local-only lane, run the existing dynamic consumer
against the moved module and its generated BIOS-free diagnostic.

## Source observations

- The [CMake 3.25 `install()` documentation](https://cmake.org/cmake/help/v3.25/command/install.html)
  defines `COMPONENT` selection and says `EXCLUDE_FROM_ALL` removes a rule from
  full installs while retaining component-specific installation. It states
  that relative destinations resolve under the install prefix and recommends
  them for package portability. `EXCLUDE_FROM_ALL` was added in CMake 3.6, so
  it is supported above this project's CMake 3.25 minimum.
- The same CMake 3.25 documentation identifies `LIBRARY` as the artifact kind
  for shared libraries and requires an explicit destination for module
  libraries. This matches the existing `gamebloke_libretro` `MODULE` target.
- The [CMake 3.25 `cmake --install` manual](https://cmake.org/cmake/help/v3.25/manual/cmake.1.html#install-a-project)
  documents `--component` to install one component and `--prefix` to override
  the configured install prefix. Both are available at the project's declared
  minimum version.
- `CMakeLists.txt` already sets the target filename to
  `gamebloke_libretro.so` on Linux and `gamebloke_libretro.dylib` on Apple
  platforms. `adapters/libretro/gamebloke_libretro.info` is already the
  same-stem metadata source.
- `install(TARGETS ...)` in `CMakeLists.txt` already uses a named component,
  relative destinations, and `EXCLUDE_FROM_ALL` for the separate static C API
  package. `tests/gates/runner_relocation.cmake` establishes the local pattern
  for installing under a caller prefix, moving it, and checking installed
  behavior.
- `libretro_frontend_test audio` accepts an explicit module path. In the
  `local-libretro` lane it verifies the source-addressed project diagnostic,
  content refusal behavior, guest output, deterministic audio, unsupported
  features, and fresh retry. The fixture manifest limits that generated image
  to local use; it is not appropriate for public CI or packaging.

## Options and tradeoffs

| Option | Benefit | Cost or limitation | Assessment |
|---|---|---|---|
| One opt-in component for module and metadata | Keeps the pair selectable and avoids a module without its metadata | Requires a stable local component name and two relative paths | Recommended; directly matches PKG-01 |
| Put both artifacts under one directory | Simple enumeration | Separates metadata from the conventional `info` subdirectory and complicates explicit Phase 26 configuration | Not selected |
| Install by default | Makes a general full install immediately usable | Adds an unsolicited adapter and metadata to ordinary installs | Excluded; roadmap requires an opt-in component |
| Run the generated guest diagnostic in CI | Exercises the module on CI hosts | The current fixture is explicitly local-only and its bytes must stay out of public CI | Rejected; use content-free package checks in CI and the existing consumer locally |

## Failure modes the checks should expose

- Component omitted from CMake install rules, or accidentally included in the
  default full install.
- Module or metadata omitted, placed at an unexpected relative path, or
  installed with a mismatched basename.
- Install rules refer to a fixed build/source path instead of the caller's
  prefix, so the moved artifacts disappear or the consumer loads the original
  build-tree module.
- Metadata contents drift from the checked-in `.info` source.
- Relocated module cannot load or does not satisfy the current dynamic
  consumer's content refusal, state, output, and clean-retry assertions.
- A local diagnostic or BIOS file accidentally becomes an input to the public
  package layout test.

## Limits and unknowns

- The chosen directories are this project's local install contract. They do not
  establish default discovery paths for every RetroArch package or host.
- A relocated dynamic-consumer pass proves module loading and the named
  diagnostic behavior through the Libretro ABI; it does not establish actual
  RetroArch discovery or visible presentation. Those remain Phase 27's
  `blocking-human` check on an owner-permitted host.
- Windows remains outside the approved matrix because this target currently
  emits `.so` for non-Apple hosts and no Windows verification lane is approved.

## Verification direction

1. In each existing CI platform job, prove a plain install omits the component;
   install `GameblokeLibretro` under a temporary caller prefix; verify exactly
   the module and same-stem `.info` at relative destinations; move the prefix;
   and check installed hashes against the built module and source metadata.
2. Use negative controls for a missing module, missing `.info`, and misnamed
   `.info`, requiring the layout checker to refuse each for the expected
   reason.
3. Only in `local-libretro`, use the same install-and-move path, then pass the
   moved module and generated diagnostic to `libretro_frontend_test audio`.
   Assert semantic PASS lines from the existing consumer; do not copy fixture
   bytes into CI or public package staging.
