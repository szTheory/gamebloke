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

## Residual risk

Redaction recognizes the shapes above, not intent. A log you choose can still
contain content names, host names, or other private values the script cannot
recognize. Review the bundle before sharing it.
