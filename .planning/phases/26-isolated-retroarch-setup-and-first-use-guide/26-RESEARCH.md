# Phase 26 Research: Isolated RetroArch Setup

**Researched:** 2026-12-01
**Scope:** Direct RetroArch command preparation, isolated configuration, and content-free preflight. No application launch was performed.

## Recommendation

Use a small standard-library Python helper to validate the Phase 25 installed
pair and the exact project-generated diagnostic, create a dedicated RetroArch
config under a fresh task root, and print a POSIX-shell-quoted command. Keep
RetroArch execution out of the helper and tests. A CTest preflight can use a
synthetic component install, synthetic `.gba` stand-in, and fake executable
whose marker proves it was never called.

## Source observations

### RetroArch CLI and configuration

- The official Libretro CLI guide documents `retroarch --config custom.cfg`
  for selecting a custom config and `retroarch -L <core> <content>` for an
  explicit core and content. It also lists the macOS application CLI path and
  the Linux/macOS default config search locations. The guide says direct
  content loading does not require `--menu`.
- RetroArch's upstream `retroarch.cfg` identifies `libretro_directory` as the
  core directory and `libretro_info_path` as the core-info directory. It also
  defines mutable directory/file settings for playlists, saves, states,
  screenshots, input remaps, cache, history, core options, recording, and
  config save-on-exit. The `history_list_enable` option controls whether
  loaded content is recorded in history.
- The installed Phase 25 layout already fixes the read-only inputs:
  `lib/libretro/gamebloke_libretro.so` or `.dylib`, and
  `share/libretro/info/gamebloke_libretro.info`.

### Command quoting and paths

- Python's `shlex.join()` shell-escapes an argument list for POSIX shells and
  has been available since Python 3.8. Python explicitly warns that `shlex`
  quoting is for Unix shells, not Windows shells. That matches the only two
  supported Phase 26 hosts: Linux x86_64 and macOS arm64. Keep the argument
  list as data until output and never pass the rendered string to a shell.
- `pathlib.Path.resolve()` resolves symlinks and removes `..` components for
  an existing path. That is useful for containment comparisons, but it does
  not by itself reject a caller-supplied symlink. Refuse symlinked task roots,
  module, metadata, and diagnostic inputs before writing; resolve candidate
  write paths and check they remain under the resolved task root.

## Implementation guidance

1. Require the installed prefix, local diagnostic/build location, fresh task
   root, and RetroArch executable path. Derive the module and info paths from
   the supported platform and Phase 25 layout. If accepting an explicit core
   override, require canonical equality with the derived module path.
2. Validate the diagnostic against the project-owned local-only fixture's
   source-addressed path and manifest digest before preparing a launch. The
   generated diagnostic remains outside source control and public CI.
3. Place the config file and every writable RetroArch path used by this flow
   below the task root. Point `libretro_info_path` and `libretro_directory` at
   the installed, read-only component. Disable config save-on-exit and content
   history, and still direct their associated paths under the task root.
4. Generate the command as an argv list with `--config`, `-L`, the core, and
   the exact diagnostic. Render with `shlex.join()` for display only; do not
   call `subprocess`, `os.system`, a shell, or RetroArch.
5. Use negative controls for a wrong module, a different `.gba`, an incorrect
   extension, a symlinked input/root, and a path that escapes the task root.
   Assert config paths stay contained, the printed arguments round-trip with
   `shlex.split()`, and a fake RetroArch executable's marker remains absent.
   Keep an external user-config/playlist sentinel unchanged.

## Validation Architecture

| Requirement | Smallest trustworthy seam | Recurring check |
|---|---|---|
| SETUP-01 | Run the helper's preparation path against a synthetic component pair, synthetic manifest-bound diagnostic, isolated task root, and fake executable. Assert the generated `--config`/`-L`/content arguments and all writable config paths; exercise wrong core/content/extension, symlink, and path-escape refusals. Assert the fake executable and user-profile sentinels are unchanged. | Register `retroarch.setup.preflight` in CTest and `tests/inventory/ci.txt`; run in both current native CI jobs. The test never invokes RetroArch and contains no real diagnostic bytes. |
| DOC-01 | Check the guide's platform matrix, install/preparation sequence, save/state limits, audio evidence boundary, and separate Phase 27 discovery/presentation gate against the approved requirement and source. | Add bounded guide assertions to the same content-free preflight test, then review prose claims and links against the phase sources. No owner UAT is needed for these objective claims. |

No Phase 26 behavior requires the GUI to be launched for automated verification;
actual core discovery, visible presentation, and RetroArch runtime writes remain
outside this phase's evidence.

## Adversarial pass

The main escape risks are a symlink in the output root, a path containing
`..`, hostile shell characters in a filename, an unrelated `.gba` selected in
place of the permitted diagnostic, and an accidental launch during test.
Canonical containment alone can follow symlinks, so reject symlinked inputs
and roots and re-check output paths immediately before writes. Use argv-based
quoting for the displayed POSIX command, but do not execute it. A CI pass proves
only preparation and preflight; it cannot prove RetroArch reads every setting
or leaves its user profile untouched at runtime. Actual discovery and visible
presentation remain Phase 27's owner-gated check.

## Limits and open points

- RetroArch's upstream config file tracks `master`; exact directory defaults
  can change between application versions. The guide should describe the
  settings written by the helper and avoid claiming compatibility with every
  RetroArch build.
- Phase 26 does not launch RetroArch, verify actual core discovery, prove
  audible output, or test persistent save/state behavior. Gamebloke's metadata
  declares persistent cartridge saves and save states unsupported.
- The audio evidence is the scripted Phase 24.1 dynamic Libretro consumer; it
  is not evidence of RetroArch host audio presentation.

## References

- [Libretro Docs: RetroArch CLI](https://docs.libretro.com/guides/cli-intro/) — accessed 2026-12-01.
- [RetroArch upstream `retroarch.cfg`](https://github.com/libretro/RetroArch/blob/master/retroarch.cfg) — accessed 2026-12-01.
- [Python `shlex` documentation](https://docs.python.org/3/library/shlex.html) — accessed 2026-12-01.
- [Python `pathlib` documentation](https://docs.python.org/3/library/pathlib.html) — accessed 2026-12-01.

