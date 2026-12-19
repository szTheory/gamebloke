# First RetroArch Use (Preparation Only)

This guide builds and installs Gamebloke's optional Libretro component, creates
the project-authored BIOS-free diagnostic in ignored build storage, and asks the
preparation helper to print an isolated direct-load command. It never runs
RetroArch. The supported native layouts checked for this setup are:

| Host | Installed module | Installed metadata |
| --- | --- | --- |
| Linux x86_64 | `lib/libretro/gamebloke_libretro.so` | `share/libretro/info/gamebloke_libretro.info` |
| macOS arm64 | `lib/libretro/gamebloke_libretro.dylib` | `share/libretro/info/gamebloke_libretro.info` |

The build requires CMake 3.25 or newer, a C17 compiler supported by the
project, Ninja, Python 3.8 or newer, and a POSIX shell. Python is used to read
the checked-in fixture manifest and run `scripts/prepare-retroarch.py`; no
package download is needed. The evaluated host matrix covers Linux x86_64 and
macOS arm64 only.

## Build and install

Run this from the checkout root. It creates a unique build workspace under the
ignored `build/` directory and builds one `local-libretro` configuration. The
provenance target generates the existing project-authored diagnostic and
verifies its manifest, source, image, and toolchain records. The diagnostic
requires no BIOS and stays in the local build directory; do not copy it into
Git, upload it, package it, or use it in public CI.
The diagnostic's source, digest, and local-only use restrictions are listed in
the [fixture notice](../tests/fixtures/libretro-audio-NOTICE.md).

```sh
set -eu
repo=$(pwd -P)
mkdir -p "$repo/build"
git check-ignore -q build
phase26_run=$(mktemp -d "$repo/build/gamebloke-retroarch.XXXXXXXXXX")

cmake -S "$repo" -B "$phase26_run/local-build" \
  -DGBL_LANE=local-libretro -DCMAKE_BUILD_TYPE=Release
cmake --build "$phase26_run/local-build" \
  --target gamebloke_libretro gbl_libretro_audio_provenance
cmake --install "$phase26_run/local-build" \
  --prefix "$phase26_run/install" --component GameblokeLibretro

phase26_fixture=$(python3 -B -c '
import json
import pathlib

manifest = json.loads(pathlib.Path("tests/fixtures/libretro-audio-manifest.json").read_text(encoding="utf-8"))
row = next(row for row in manifest["fixtures"] if row["id"] == "libretro-audio-diagnostic")
print(row["build"]["artifact"]["path"])
')
phase26_diagnostic="$phase26_run/local-build/$phase26_fixture"
```

The image path comes from the exact `libretro-audio-diagnostic` manifest row;
the example does not glob for an arbitrary `.gba` file. The component install
contains the module and matching `.info` metadata at the relative paths in the
table above.

## Identify the loaded core build and its checkpoint identity

Gamebloke reports the public API version `0.3.0` for this public prerelease, so
that value alone cannot distinguish local builds. The Libretro core reports a
build identity in RetroArch's Core Information:
`0.3.0+g<revision>.s<fingerprint>`. The revision identifies the checkout; the
fingerprint changes when the core, adapter, Libretro declarations, selected GBA
profile, or their build rules change.

That Core Information string is not the checkpoint identity. The checkpoint
identity hashes the build inputs together with a random per-build nonce, so two
builds of identical source have different checkpoint identities and refuse each
other's states. Restoring a checkpoint requires the exact same core build, the
exact same cartridge, and the same profile. The CI identity check loads the
built module and verifies the reported Core Information value, with a negative
control that rejects a stale expected identity.

## Prepare and inspect the command

Choose the executable for an already installed RetroArch without starting it.
On Linux, resolve the installed command to its executable path:

```sh
phase26_retroarch=$(python3 -B -c 'import pathlib, shutil, sys; path = shutil.which("retroarch"); sys.exit("retroarch was not found on PATH") if path is None else print(pathlib.Path(path).resolve())')
test -x "$phase26_retroarch"
```

On macOS, the usual app-bundle executable is
`/Applications/RetroArch.app/Contents/MacOS/RetroArch`. Set
`phase26_retroarch` to that path, or to the equivalent path where the app is
already installed, then check it without opening the app:

```sh
phase26_retroarch="/Applications/RetroArch.app/Contents/MacOS/RetroArch"
test -x "$phase26_retroarch"
```

The helper requires a real executable path and does not follow a symlinked
executable path. The preparation helper never launches RetroArch; it only writes
a task-local config and prints a command for inspection. On this managed Mac,
host policy still denies a RetroArch launch, so the preparation command below
remains a headless check. The separate Deck path later in this guide was
exercised in the Phase 68 rehearsal for one scene, one setup, and one build,
with the results recovered from retained evidence after an outer watchdog cut
the run short; that is not broad Deck qualification.

Create a fresh empty task directory, then invoke the helper with its supported
options:

```sh
mkdir "$phase26_run/task"
python3 -B scripts/prepare-retroarch.py \
  --prefix "$phase26_run/install" \
  --diagnostic "$phase26_diagnostic" \
  --task-root "$phase26_run/task" \
  --retroarch "$phase26_retroarch"
```

The helper writes `task/retroarch.cfg` and prints the direct command as shell
text for inspection. It includes the task-local `--config` path, the installed
module selected with `-L`, the exact manifest-selected diagnostic, and task-local
`XDG_CONFIG_HOME` and `TMPDIR` values. Inspect those arguments and the config's
mutable paths; do not execute the printed command in this preparation step. A
nonempty-root refusal leaves existing files alone. Keep that directory intact
and retry with a new empty task directory.

When finished reviewing the generated files, remove only the workspace created
by this walkthrough:

```sh
rm -rf "$phase26_run"
```

## Launch from ES-DE on a Steam Deck

This is a separate manual path from the preparation helper above. The helper
never launches RetroArch; it only writes a task-local config and prints a
command for inspection. This section instead covers installing the release
core into the RetroArch Flatpak and selecting Gamebloke from ES-DE. Run these
steps on the Deck, not on the managed Mac used for the preparation steps.

The ES-DE and RetroArch Flatpak locations are:

| Item | Exact path |
| --- | --- |
| ES-DE custom systems file | `~/ES-DE/custom_systems/es_systems.xml` |
| System-wide RetroArch Flatpak executable | `/var/lib/flatpak/exports/bin/org.libretro.RetroArch` |
| Per-user RetroArch Flatpak executable | `~/.local/share/flatpak/exports/bin/org.libretro.RetroArch` |
| RetroArch Flatpak core directory | `~/.var/app/org.libretro.RetroArch/config/retroarch/cores/` |
| Core module | `~/.var/app/org.libretro.RetroArch/config/retroarch/cores/gamebloke_libretro.so` |
| Core metadata | `~/.var/app/org.libretro.RetroArch/config/retroarch/cores/gamebloke_libretro.info` |
| RetroArch log | `~/.var/app/org.libretro.RetroArch/config/retroarch/logs/retroarch.log` |

Copy the release `gamebloke_libretro.so` module and its matching
`gamebloke_libretro.info` metadata from the release archive into the core
directory above. Then place the ES-DE custom system:

1. Create the custom systems directory if it does not exist:
   `mkdir -p ~/ES-DE/custom_systems`
2. Copy the single `<system>` block from
   `docs/es-de-gamebloke-es_systems.xml` into
   `~/ES-DE/custom_systems/es_systems.xml`, inside its `<systemList>` element.
   If that file does not exist yet, copy the whole snippet.
3. Restart ES-DE and confirm that the Nintendo Game Boy Advance system appears
   in the system list.
4. Launch a `.gba` image from ES-DE.

ES-DE supplies `%EMULATOR_RETROARCH%` (the RetroArch executable) and
`%CORE_RETROARCH%` (RetroArch's core directory), and the snippet supplies the
Gamebloke core file and the ROM argument. The equivalent explicit Flatpak
command for manual shell use is:

```sh
flatpak run org.libretro.RetroArch \
  -L ~/.var/app/org.libretro.RetroArch/config/retroarch/cores/gamebloke_libretro.so \
  %ROM%
```

ES-DE replaces `%ROM%` with the selected image; in a shell, replace `%ROM%`
with the ROM path.

Verify the install and the load with two checks:

```sh
test -f ~/.var/app/org.libretro.RetroArch/config/retroarch/cores/gamebloke_libretro.so
grep -F "Gamebloke guest stopped" ~/.var/app/org.libretro.RetroArch/config/retroarch/logs/retroarch.log
```

Either the on-screen message beginning `Gamebloke stopped:` or the matching
`Gamebloke guest stopped` log line confirms that the core loaded and that a
stop was visible. This path does not establish compatibility, accuracy,
playability, real-time behavior, or presentation quality, and it does not
replace the owner Deck session.

## What this evidence establishes

The core metadata declares `savestate = true`, `savestate_features = basic`
and `libretro_saves = false`. RetroArch owns checkpoint files and slots. A
checkpoint captures an `agb-hle` session at a frame boundary. Restoring it
requires the exact same core build, the exact same cartridge, and the same
profile. Checkpoint compatibility across builds and cartridge save files are
outside this support.

Phase 24.1's scripted dynamic Libretro consumer captured the expected deterministic
signed-16 stereo software PCM at 32,768 samples per second. That is evidence at
the Libretro consumer callback boundary, not evidence of RetroArch host audio
or audible correctness. Phase 25 verified the relocated installed module and
its matching metadata with a dynamic installed consumer. The Phase 24.1 and
Phase 25 verification reports are kept in the project's private planning
repository.

Phase 26 checks command preparation, the config paths written by the helper,
and preservation of synthetic profile sentinels. It does not establish how a
particular RetroArch version starts, discovers the core, presents a frame,
produces host audio, or applies every profile setting at runtime. macOS may
select default directories through operating-system APIs even when environment
variables are supplied. Actual application discovery, visible presentation,
and profile effects require the separate Phase 27 check on a permitted host.
That check remains a `blocking-human` gate; this guide does not authorize a
launch on the managed Mac.

For the documented CLI shape, see the upstream
[RetroArch command-line guide](https://docs.libretro.com/guides/cli-intro/)
and [RetroArch configuration](https://github.com/libretro/RetroArch/blob/master/retroarch.cfg).
