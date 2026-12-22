# Feedback bundle

`scripts/feedback-bundle.sh` writes a small diagnostic bundle a player can send
with a bug report. The script is the security boundary: it collects only the
named files below, refuses everything else before writing, and redacts known
sensitive shapes. The bundle is diagnostic only. It makes no compatibility,
accuracy, playability, real-time, or presentation claim.

## Usage

```sh
sh scripts/feedback-bundle.sh --output <dir> --build-info <path> \
  [--core-info <path>] [--log <path>] \
  [--option NAME=VALUE]... [--allow-dir <dir>]...
```

For example, from the directory that holds your log:

```sh
sh scripts/feedback-bundle.sh \
  --output ~/gamebloke-feedback \
  --build-info ~/Downloads/gamebloke/BUILD-INFO.txt \
  --core-info ~/Downloads/gamebloke/gamebloke_libretro.info \
  --log ./retroarch.log \
  --option gamebloke_profile=agb-hle
```

`BUILD-INFO.txt` ships next to the release core;
`scripts/package-libretro-release.sh` writes it when packaging. The core info
file ships next to the core as `gamebloke_libretro.info`.

## What the bundle contains

The bundle is exactly this file set and nothing else:

| file | content |
|------|---------|
| `README.txt` | a short description of the bundle and this review warning |
| `manifest.txt` | every other bundle file name and byte size, never a path |
| `build-info.txt` | a redacted copy of the `BUILD-INFO.txt` you pass (version and source revision) |
| `core.txt` | only the `corename`, `display_name`, and `display_version` lines from the core info, or `core=not-provided` |
| `options.txt` | the validated `gamebloke_` options in effect, sorted, or `options=none` |
| `platform.txt` | one line with `os=` and `arch=` |
| `last-stop.txt` | the last log line containing `Gamebloke guest stopped`, redacted, or `last_stop=none` |
| `retroarch.log` | the log you pass with `--log`, redacted; present only when you pass it |

The bundle is built under `${TMPDIR:-/tmp}` with mode `0700` and moved into the
output path only after every file lands, so a refusal leaves nothing behind.

## What is excluded

The script never collects a directory tree. It refuses, before reading any
bytes:

- ROM content, including `.gba` and `.agb` files
- BIOS content, including `.bin` files
- saves and save states
- captures and images
- the core binary
- arbitrary directory trees
- any file outside the current directory, `${TMPDIR:-/tmp}`, or an explicit
  `--allow-dir`

Explicitly passed inputs must be regular files (not symlinks), must not exceed
1 MiB each, and the build info and core info must keep their exact base names.
`--log` must resolve under the current directory, `${TMPDIR:-/tmp}`, or an
`--allow-dir`; add `--allow-dir` when your log lives elsewhere.

## Refused extensions

Any explicitly passed input whose lowercased extension is one of

`.gba`, `.agb`, `.bin`, `.sav`, `.srm`, `.dsv`, `.state`, `.st`, `.png`,
`.jpg`, `.jpeg`, `.bmp`, `.webp`, `.mp4`, `.webm`

is refused with `refused-extension` before its bytes are read.

## Redaction

Every collected text file is redacted with one shared function before it lands:

- `/Users/<name>`, `/home/<name>`, and `C:\Users\<name>` become `[user]`
- email addresses become `[email]`
- AWS access keys, GitHub tokens and fine-grained tokens, Slack tokens, Google
  API keys, Anthropic keys, and assignment-shaped secret, token, and password
  values become `[redacted]`
- path-like tokens ending in a refused extension become `[content]`
- a PEM private-key header refuses the whole bundle with `refused-credential`

The matched text is never printed; a refusal prints one
`feedback-bundle: <code>: <message>` line with a stable reason code.

## Output rules

The output path must not be a symlink. When it exists it must be an empty
directory; when it does not exist the script creates it. A non-empty output
directory is refused with `output-not-empty` and left untouched.

## Progress report

Use this when the picture goes black or stops changing and you want the core to
record whether the guest was still making progress. The report is off by
default.

1. With the content running, open Quick Menu, then Core Options, and set
   "Progress report" (`gamebloke_progress`) to `enabled`.
2. Close the content and load it again. The option is read only at load.
3. Make sure RetroArch is logging to a file at Info level (Settings, then
   Logging: verbosity on, core log level Info or lower, log to file on). The
   core logs these lines at Info, so a level above Info hides them.
4. Reproduce the problem and press Start at the screen in question. Wait about
   ten seconds, or a minute for the longer report. Longer is needed if the
   content is running slowly, because the schedule counts guest frames.
5. Choose Close Content, so the closing lines are written.
6. Bundle the log with `--log` and `--option gamebloke_progress=enabled`.
7. Set the option back to `disabled`.

Each report is three log lines that start with `Gamebloke progress`. Reports are
written 600 and 3600 guest frames after a Start press, when the core reports a
stop, and at Close Content or Restart. A session writes at most 32 reports.
If the option was enabled at load but there was no Start press and no stop,
Close Content writes one line, `Gamebloke progress: class=null reason=no-start`
with zero frames, so a silent log means the option was off or the level hid
it. Each new Start press begins a new window, except after a reported stop: that report is the last until
Restart or a new load.

| field | meaning |
|-------|---------|
| `class` | `slow-progress` (new visible content in the window; after a blank, only content drawn after it counts), `guest-stall` (none, over a window of at least `sustained_blank.min_frames`; a shorter window reads `null` with `window-too-short`, and one with unreadable frames `null` with `unsampled-publications`), `named-stop` (the core reported a stop), or `null` with a `reason` |
| `window_frames`, `guest_frames`, `guest_cycles` | how much guest time the report covers |
| `published`, `unsampled`, `new_content` | frames the core produced, frames it could not read, and new pictures among them |
| `black_onset`, `final_uniform`, `final_uniform_since` | the first one-colour frame, whether the last frame was one colour, and since when; frames are counted from the Start press |
| `static_possible`, `long_load_not_excluded`, `bad_video_mode`, `invalid_mask` | things that could explain a `guest-stall`; none of them is a class |
| `sustained_blank.*` | whether a one-colour screen lasted `min_frames` (300) guest frames, when it began, and how many new pictures followed |
| `audio_tearing` | always `unmeasured` |

A class holds only within the logged window: "no change in the window" is not
"never". Audio tearing is not measured. The report makes no real-time or
presentation claim: it counts guest frames, not what reached your screen.

## Core telemetry

The core writes one telemetry line every 300 completed `retro_run` calls while
the session is open and one session line when you Close Content or when the
core reports a named stop. It is always on
at Info and has no core option. A session shorter than 300 completed
`retro_run` calls writes only the session line. A core log level above Info
hides the lines.

Each record is one line that starts with `Gamebloke telemetry` and carries
`key=value` fields in this fixed order: `schema`, `kind`, `window_frames` or
`session_frames`, `window_cycles` (window only), `window_wall_ns` or
`session_wall_ns`, `run_mean_ns`, `fps_milli`, `input_timeline_sha256` and
`qualification` (session only), then the seven session binding fields
`build_id`, `rom_sha256`, `hle_mask`, `run_nonce`, `guest_cycles`,
`guest_instructions`, and `semantic_digest` (session only), then `audio_sink`,
`audio_offered`, `audio_accepted`, `audio_shortfall`, `audio_dropped`,
`audio_status`, `audio_underrun_likely`, `audio_occupancy_min`. The last field
is always `audio_occupancy_min`.

| field | meaning |
|-------|---------|
| `schema` | format version, `2` |
| `kind` | `window` for the 300-frame record, `session` for the closing record |
| `window_frames`, `session_frames` | completed `retro_run` calls the record covers |
| `window_cycles` | `master_cycles` the guest advanced in the window; the exact cycle numerator beside the same `CLOCK_MONOTONIC` boundary, not `window_frames * 280896` |
| `window_wall_ns`, `session_wall_ns` | host wall span since the previous window boundary, or since load (or the last reset or unserialize) for the session |
| `run_mean_ns` | mean wall span per frame: `window_wall_ns / window_frames` or `session_wall_ns / session_frames` |
| `fps_milli` | guest frames per second in thousandths: `frames * 1000000 / max(1, wall_ns / 1000000)` |
| `input_timeline_sha256` | the installed `gamebloke-input-timeline-1` digest, or `null` when `gamebloke_qualification` is `off` |
| `qualification` | the effective `gamebloke_qualification` value: `off` or `canonical-v1` |
| `build_id` | the module's deterministic build identity (`library_version`), the same value the kit reads from the module bytes; never `null` on a loaded session |
| `rom_sha256` | the SHA-256 of the exact loaded cartridge bytes, computed for every session including `gamebloke_hle=none`; `null` only when the digest could not be prepared |
| `hle_mask` | the active HLE service mask as a decimal integer: `0` for `none`, `32767` for all fifteen services; `null` when not observed |
| `run_nonce` | the `GAMEBLOKE_RUN_NONCE` value the kit passed to the child environment: exactly 32 lowercase hex characters, or `null` when absent or malformed |
| `guest_cycles` | accumulated `master_cycles` since load or reset; the measured window is a subset |
| `guest_instructions` | accumulated retired guest instructions since load or reset |
| `semantic_digest` | SHA-256 over the pinned guest-visible field list with the `gamebloke-semantic-1` domain; see below |
| `audio_sink` | `batch`, `single` or `none`: the frontend callback the core offered audio to |
| `audio_offered`, `audio_accepted` | audio frames offered to the frontend and frames it consumed |
| `audio_shortfall` | `audio_offered - audio_accepted`; cumulative frames offered but not consumed, not the current queue backlog, and never an underrun |
| `audio_dropped` | audio frames the core dropped because its queue was full |
| `audio_status` | `available`, `inactive` or `unavailable`; see below |
| `audio_underrun_likely` | callbacks with `underrun_likely=true`, or `null` |
| `audio_occupancy_min` | lowest active buffer occupancy percentage, or `null` |

`audio_status=available` means the frontend offered
`RETRO_ENVIRONMENT_SET_AUDIO_BUFFER_STATUS_CALLBACK` and called it with an
active buffer, so the two audio status values are measurements.
`audio_status=inactive` means the callback was registered but the buffer was
never active, and `audio_status=unavailable` means the frontend never offered
it. Both of those print `null` for the underrun and occupancy values: an
unavailable callback is not a zero underrun count.

The semantic digest is a SHA-256 over the ASCII domain `gamebloke-semantic-1\n`
followed, in this exact order, by the machine's `initialized` flag,
`master_cycles`, the interrupt and display registers, the CPU register file and
pipeline, `retired_instructions`, `stopped`, `stop_reason`, and the EWRAM,
IWRAM, PRAM, VRAM, and OAM byte spans. It excludes ROM bytes (already
`rom_sha256`) and the presentation `video_frame`. It deliberately diverges from
the test-only `gbl_test_canonical_digest`: that digest has no domain and
includes ROM presence/bytes and `video_frame`. The session digest adds the
domain and excludes both, so a test must not "correct" it to match.

The run nonce is transported by the environment, not a core option: a core
option is an enumerated value list and cannot carry a free-form 32-hex string.
The kit generates the nonce, passes it in the child environment as
`GAMEBLOKE_RUN_NONCE`, and the core reads it once at load. An absent or
malformed value is echoed as `null`, never fabricated.

The kit summary block is the `schema=2` record. The core session line supplies
the observed inputs (`build_id`, `rom_sha256`, `hle_mask`, `run_nonce`,
`guest_cycles`, `guest_instructions`, `semantic_digest`, and
`input_timeline_sha256`); the kit appends the host-independent `workload_id`
computed from the tracked manifest. The session line itself cannot compute
`workload_id` because the core does not read the manifest.

The wall span is measured once per window boundary, not per frame, and includes
any time the frontend spent between calls. The lines are log-only: the core
never paints telemetry on screen.

The summary block also carries the measured host record: `host_os_id`,
`host_os_version`, and `kernel_release` (the host OS from
`/run/host/os-release`, not the Flatpak runtime's `/etc/os-release`), the
`psi_cpu_some_avg10`, `load_norm_min`/`load_norm_median`/`load_norm_max`/
`load_norm_spread`, and `kit_cpu_wall` signals, the `session_mode`,
`power_source`, and `refresh_hz` observations, the `flatpak_ref` and
`flatpak_commit` identity, and the read-back `audio_latency`. PSI and refresh
record `unavailable` when they cannot be measured; power source and session
mode record `unknown` when they cannot be matched. A qualification run that
fails the idle threshold is refused as `unmeasured-host-contended`, never
recorded as a `no` verdict. `steamos_version` is replaced by
`host_os_id`/`host_os_version`/`kernel_release`, so archived Phase 72 blocks no
longer validate against the new field order.

## Phase 75 measurement producers

Two hosted producers write the Phase 75 measurement receipts. Both run on the
native `ubuntu-26.04` x86_64 GitHub-hosted runner, upload only the sanitized
receipt (never raw profiler output or a log), and make no Deck, frontend,
audio-quality, presentation, or speed verdict claim.

- `profile75.yml` builds the `profile-attribution` preset
  (`-O3 -DNDEBUG -g -fno-inline`) and runs two callgrind captures of the same
  input schedule; `tests/gates/phase75_profile.py` subtracts the integer counts
  and writes the sanitized attribution receipt.
- `ab.yml` builds the `ab-*` variants, runs the identical-hash gate on the
  pinned 20-frame rkanoid workload and the 6-frame owned HALT loop, then the
  paired ABBA; `tests/gates/phase75_ab.py` writes the sanitized A/B receipt.
  The container `ab` mode refuses an unrepresentative timing host: off native
  x86_64 it prints `ab-timing-unrepresentative` and runs only the hash gate, so
  an emulated host can never write a timing factor.

The receipts are characterizations of one host class. arm64 and x86_64 numbers
are never pooled, and wall time is reported and never gates.

## Residual risk

Redaction recognizes the shapes above, not intent. A log you choose can still
contain content names, host names, or other private values the script cannot
recognize. Review the bundle before sharing it.
