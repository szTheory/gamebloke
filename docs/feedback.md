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
`qualification` (session only), `audio_sink`, `audio_offered`, `audio_accepted`,
`audio_shortfall`, `audio_dropped`, `audio_status`, `audio_underrun_likely`,
`audio_occupancy_min`.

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

The wall span is measured once per window boundary, not per frame, and includes
any time the frontend spent between calls. The lines are log-only: the core
never paints telemetry on screen.

## Residual risk

Redaction recognizes the shapes above, not intent. A log you choose can still
contain content names, host names, or other private values the script cannot
recognize. Review the bundle before sharing it.
