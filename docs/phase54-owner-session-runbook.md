# Phase 54 owner session runbook

This runbook prepares and records one human-observed RetroArch session of the
owned synthetic HLE input guest through the Gamebloke Libretro core. The owner
runs it on a permitted macOS host and fills `54-OWNER-SESSION.md`. The automated
lane (plan 54-03) proves machine-observable freshness and input response; this
runbook records what a human saw and nothing more.

## Host policy

| host | launch policy | action |
| --- | --- | --- |
| permitted owner macOS host | RetroArch 1.22.2 is launchable | run this runbook |
| managed development macOS host | LaunchServices denies the launch | do not launch, retry, or bypass the policy |

The managed host denial is a hard gate. `scripts/play-hle-session-local.sh`
detects `kLSNoLaunchPermissionErr` and `kLSNoExecutableErr` and stops. Do not
inject input through Accessibility or otherwise work around the policy.

## Build

From the repository root on the permitted host:

```sh
cmake -S . -B build/hle-session -DGBL_LANE=local-playable0 -DCMAKE_BUILD_TYPE=Release
cmake --build build/hle-session --target gamebloke_libretro gbl_instruction_image gbl_owned_instruction_images
```

This produces the module `build/hle-session/gamebloke_libretro.dylib` and the
owned synthetic content `build/hle-session/generated/fixtures/owned-hle-input.gba`.

## Inspect without launching

```sh
sh scripts/play-hle-session-local.sh --check
```

`--check` resolves and prints the RetroArch executable, the module, the content,
the isolated config, the core-options file, and the launch arguments
(`--config=`, `-L`, and `--log-file=` are present). It performs no launch. It
also prints the RetroArch UI fallback described below.

## Select the HLE core option

There are two supported paths. Either one is acceptable because the log marker
is the authority that the adapter read the value.

1. **Isolated core-options file.** The launcher writes
   `build/hle-session/retroarch/core-options/gamebloke.opt` containing
   `gamebloke_hle = "agb-hle"` and points the isolated config at it with
   `core_options_path`. Some frontends do not honor a custom `core_options_path`.
2. **RetroArch UI fallback.** Open `Settings > Core > Options`, set
   `HLE services = agb-hle`, and choose `Restart Content`. The option is read at
   content load, so a restart is required after changing it.

The proof that the adapter read the value is this log line:

```text
Gamebloke marker hle-option value=agb-hle mask=0x0000003f boot_state=applied
```

The launcher does not assert that the custom option file was read; it accepts
either the file or the UI selection and checks this marker instead.

## Bounded smoke

```sh
sh scripts/play-hle-session-local.sh --smoke
```

`--smoke` launches with `--max-frames=120 --max-frames-ss
--max-frames-ss-path=<png> --verbose --log-file=<log>` and requires:

- `Gamebloke local BIOS-free .gba content loaded`
- `Gamebloke marker hle-option value=agb-hle mask=0x0000003f boot_state=applied`
- at least one `Gamebloke marker frame-observation ... fresh=1 capture_state=2 captured_rows=160`

It then asserts that the task-local `saves/` and `states/` directories are
empty and contain no `.srm` or state file. If a save or state file appears, the
smoke fails; do not delete the evidence and continue, investigate instead.

## Interactive comparison

Launch without `--max-frames`:

```sh
sh scripts/play-hle-session-local.sh
```

Run once with no input and note the marker. Quit, launch again, and hold `A`
(and `Right`). The owned guest draws a neutral marker by default, turns it red
while `A` is held, and moves it while `Right` is held. Record whether the marker
visibly changed between the no-input and held-input runs. This is a human
observation, not an automated proof.

## Record the observation

Fill these fields in `54-OWNER-SESSION.md` and set `status: observed`:

| field | value to record |
| --- | --- |
| `host` | the permitted host and OS |
| `retroarch_version` | the RetroArch version (target 1.22.2) |
| `core_version` | the Gamebloke core version from Core Information |
| `frame_observation` | the observed `frame-observation` marker (`fresh=1 capture_state=2 captured_rows=160`) |
| `input_response` | that the held-input frame visibly differs from the no-input frame |
| `save_evidence` | that `saves/` and `states/` stayed empty |
| `presentation` | what the owner saw, as an observation only |

Leave `host_policy`, `core_option`, `fixture`, `fixture_class`, `save_access`,
`presentation_claim`, `playability`, `real_time`, and `claims` at their fixed
values. Do not add a screenshot, digest, private path, BIOS filename, or
commercial-content artifact.

## Evidence ceiling

This is one build/host observation of an owned synthetic guest. Presentation
and playability remain `blocking-human`; the record makes no presentation claim
and no playability claim. It makes no compatibility, accuracy, or real-time
claim, and no Nintendo BIOS equivalence claim. No screenshot, log, commercial
ROM, BIOS, save, or owner artifact is committed to the repository.
