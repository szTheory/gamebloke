# Phase 27 Owner Launch Receipt

**Recorded:** 2026-12-01
**Host identified by owner:** permitted macOS arm64
**Host evidence:** macOS 26.6.2, build 25G83, arm64 (local system metadata)
**Application:** RetroArch 1.22.2, bundle version 1 (installed app bundle metadata)

## Launch route

The owner ran the prepared direct-load command in the actual RetroArch app. It
used the task-local configuration, explicitly selected the installed
`gamebloke_libretro.dylib`, and opened the manifest-selected generated
`libretro-audio-diagnostic-<source-sha256>.gba`. The command also set
`XDG_CONFIG_HOME` and `TMPDIR` to the task root.

The config's `libretro_directory` and `libretro_info_path` resolve into the
task-local component install. The module and same-basename `.info` are installed
together. The installed `.info` matches the tracked
`adapters/libretro/gamebloke_libretro.info` byte for byte. Mutable config paths
such as save and state directories resolve below the task root; no owner save
or system BIOS was used.

## Bound artifacts

| Artifact | Role | SHA-256 |
| --- | --- | --- |
| `install/lib/libretro/gamebloke_libretro.dylib` | Explicitly selected arm64 Libretro module | `179b1010f1ea38d2f8bdd4357b7d0bfa7b07311d9f805353fe95a5e91d61d342` |
| `install/share/libretro/info/gamebloke_libretro.info` | Matching installed core metadata; byte-equal to tracked metadata | `1d95c340581a7a7f5efdd19e99b2a8a043472d8064193b87bb15b2a5c0bd96ea` |
| `task/retroarch.cfg` | Isolated configuration used for launch; measured after the app normalized its paths | `4d0296837514d3db7a21821177f05afa7dfa82e0de4de05c001b083643bb38f2` |
| `local-build/generated/fixtures/libretro-audio-diagnostic-<source-sha256>.gba` | Manifest-selected diagnostic content | `24d8ba2497dbf765f179ad1474a1c496e4175ee4d2a43f86225cd92f283dae98` |

Manifest identity: `libretro-audio-diagnostic`, source
`tests/fixtures/libretro_audio_diagnostic.c`, source revision
`sha256:9ec630eb02184fcec9325b46685bee11f8859c41c126efb6dcff5c7ad8297527`,
BIOS requirement `none`, permitted use `local-only`. The generated image remains
in ignored build storage and is not included in this receipt.

The config's installed metadata fields are `display_name = "Gamebloke"` and
`corename = "Gamebloke"`. The app's live window title was `RetroArch Gamebloke
0.0.0`; the adapter independently supplies `Gamebloke` and version `0.0.0`
through `retro_get_system_info`. The title therefore corroborates the direct
route's core identity, but does not establish whether RetroArch sourced the
title from the `.info` file or the Libretro API. Core-menu enumeration and
`.info`-only fields were not observed.

## Owner observation

The owner supplied a screenshot in the conversation showing the diagnostic's
green marker against a dark screen. The owner reports that holding Right Arrow
moves the marker right and releasing the key returns it to its starting
position. Read-only inspection of the same running RetroArch window confirmed
the title above and the visible marker. The screenshot itself is not copied
into the repository.

The owner also heard a low-pitched repeating tone and estimated its pace at
about 120 BPM. This is a qualitative host observation only; no host-audio
measurement or audio-quality claim is made.

## Scope

This receipt records one owner-performed direct launch and one read-only
inspection of that running window. No second launch, agent-controlled launch,
commercial ROM, BIOS, save file, public upload, or hosted CI run was performed.
The evidence covers the generated BIOS-free diagnostic on this identified
macOS arm64 host. It does not establish commercial compatibility, hardware
accuracy, physical-controller behavior, core-menu enumeration, host-audio
quality, or the source of the displayed core title.
