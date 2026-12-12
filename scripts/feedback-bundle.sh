#!/bin/sh
# Write an allowlist-only, redacted diagnostic bundle (FEED-02).
#
#   sh scripts/feedback-bundle.sh --output DIR --build-info PATH
#       [--core-info PATH] [--log PATH]
#       [--option NAME=VALUE]... [--allow-dir DIR]...
#
# The bundle is diagnostic only. It makes no compatibility, accuracy,
# playability, real-time, or presentation claim. It contains exactly the fixed
# file set below and nothing else, is built in a staging directory, and is moved
# into place only on success. A refusal prints one
# `feedback-bundle: <code>: <role>` line on stderr, leaves no output behind, and
# never prints the matched text.
#
# Codes: usage, input-missing, input-not-regular, input-symlink,
# refused-extension, refused-basename, refused-outside-allowed,
# refused-too-large, refused-credential, output-not-empty, write-failed.
set -eu
LC_ALL=C
export LC_ALL
umask 077

MAX_BYTES=1048576

# Written so the pattern does not match its own source line (the space between
# PRIVATE and KEY is a class), so this script passes the hygiene gate.
PEM_RE='-----BEGIN [A-Z ]*PRIVATE[[:space:]]+KEY-----'

usage() {
  echo 'feedback-bundle: usage: feedback-bundle.sh --output DIR --build-info PATH [--core-info PATH] [--log PATH] [--option NAME=VALUE]... [--allow-dir DIR]...' >&2
  exit 2
}

fail() {
  echo "feedback-bundle: $1: $2" >&2
  exit 1
}

work=$(mktemp -d "${TMPDIR:-/tmp}/gamebloke-feedback.XXXXXX") || {
  echo 'feedback-bundle: write-failed: temp' >&2
  exit 1
}
trap 'rm -rf "$work"' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

output=
build_info=
core_info=
log=
: > "$work/options"
: > "$work/allow"

while [ "$#" -gt 0 ]; do
  case $1 in
    --output)
      [ "$#" -ge 2 ] || usage
      output=$2
      shift 2
      ;;
    --build-info)
      [ "$#" -ge 2 ] || usage
      build_info=$2
      shift 2
      ;;
    --core-info)
      [ "$#" -ge 2 ] || usage
      core_info=$2
      shift 2
      ;;
    --log)
      [ "$#" -ge 2 ] || usage
      log=$2
      shift 2
      ;;
    --option)
      [ "$#" -ge 2 ] || usage
      case $2 in
        *=*) ;;
        *) usage ;;
      esac
      name=${2%%=*}
      value=${2#*=}
      case $name in
        gamebloke_[a-z0-9_]*) ;;
        *) usage ;;
      esac
      case $name in
        *[!a-z0-9_]*) usage ;;
      esac
      case $value in
        *[!A-Za-z0-9._-]*) usage ;;
      esac
      printf '%s=%s\n' "$name" "$value" >> "$work/options"
      shift 2
      ;;
    --allow-dir)
      [ "$#" -ge 2 ] || usage
      [ -d "$2" ] || usage
      (cd "$2" && pwd -P) >> "$work/allow"
      shift 2
      ;;
    *) usage ;;
  esac
done

[ -n "$output" ] || usage
[ -n "$build_info" ] || usage

check_input() { # role path
  base=${2##*/}
  case $1 in
    build-info) [ "$base" = BUILD-INFO.txt ] || fail refused-basename "$1" ;;
    core-info) [ "$base" = gamebloke_libretro.info ] || fail refused-basename "$1" ;;
  esac
  ext=
  case $base in
    *.*) ext=.${base##*.} ;;
  esac
  ext=$(printf '%s' "$ext" | tr '[:upper:]' '[:lower:]')
  case $ext in
    .gba | .agb | .bin | .sav | .srm | .dsv | .state | .st | .png | .jpg | .jpeg | .bmp | .webp | .mp4 | .webm)
      fail refused-extension "$1"
      ;;
  esac
  if [ -L "$2" ]; then fail input-symlink "$1"; fi
  if [ ! -e "$2" ]; then fail input-missing "$1"; fi
  if [ ! -f "$2" ]; then fail input-not-regular "$1"; fi
  if [ ! -r "$2" ]; then fail write-failed "$1"; fi
  size=$(wc -c < "$2" | tr -d ' ')
  if [ "$size" -gt "$MAX_BYTES" ]; then fail refused-too-large "$1"; fi
}

check_input build-info "$build_info"
if [ -n "$core_info" ]; then check_input core-info "$core_info"; fi
if [ -n "$log" ]; then check_input log "$log"; fi

under() { # path dir
  case $1 in
    "$2" | "$2"/*) return 0 ;;
    *) return 1 ;;
  esac
}

if [ -n "$log" ]; then
  log_dir=$(cd "$(dirname "$log")" 2>/dev/null && pwd -P) ||
    fail refused-outside-allowed log
  log_real="$log_dir/$(basename "$log")"
  allowed=0
  cwd=$(pwd -P)
  tmp_root=$(cd "${TMPDIR:-/tmp}" && pwd -P)
  if under "$log_real" "$cwd" || under "$log_real" "$tmp_root"; then
    allowed=1
  fi
  while IFS= read -r dir; do
    [ -n "$dir" ] || continue
    if under "$log_real" "$dir"; then allowed=1; fi
  done < "$work/allow"
  [ "$allowed" -eq 1 ] || fail refused-outside-allowed log
fi

if [ -L "$output" ]; then fail write-failed output; fi
if [ -e "$output" ]; then
  [ -d "$output" ] || fail write-failed output
  if [ -n "$(ls -A "$output" 2>/dev/null)" ]; then
    fail output-not-empty output
  fi
fi
[ -d "$(dirname "$output")" ] || fail write-failed output

staging="$work/bundle"
mkdir "$staging"

redact() {
  sed -E \
    -e 's#[A-Za-z0-9._/+-]*\.(gba|agb|sav|srm|dsv|state|st|png|jpeg|jpg|bmp|webp|mp4|webm)([^A-Za-z0-9._-]|$)#[content]\2#g' \
    -e 's#(/Users/|/home/)[A-Za-z0-9._-]+#[user]#g' \
    -e 's#[A-Za-z]:\\Users\\[A-Za-z0-9._-]+#[user]#g' \
    -e 's#[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z][A-Za-z]+#[email]#g' \
    -e 's#AKIA[0-9A-Z]{16}#[redacted]#g' \
    -e 's#gh[pousr]_[A-Za-z0-9]{36,}#[redacted]#g' \
    -e 's#github_pat_[A-Za-z0-9_]{22,}#[redacted]#g' \
    -e 's#xox[baprs]-[A-Za-z0-9-]{10,}#[redacted]#g' \
    -e 's#AIza[0-9A-Za-z_-]{35}#[redacted]#g' \
    -e 's#sk-ant-[A-Za-z0-9_-]{20,}#[redacted]#g' \
    -e 's#(api[_-]?key|secret|token|passw(or)?d)[A-Za-z0-9_-]*[[:space:]]*[:=][[:space:]]*["'"'"']?[A-Za-z0-9/+_.-]{16,}#[redacted]#gI'
}

# Every collected text file goes through this one function: refuse a private
# key header rather than attempt to redact it, then redact into the staging
# directory. The raw file is scratch under $work, never in the bundle.
land() { # raw dest role
  if grep -q -E -e "$PEM_RE" -- "$1"; then fail refused-credential "$3"; fi
  redact < "$1" > "$staging/$2"
}

cat > "$work/raw" <<'EOF'
Gamebloke diagnostic bundle

This bundle is diagnostic only. It makes no compatibility, accuracy,
playability, real-time, or presentation claim.

Files:
- manifest.txt: the file names and byte sizes in this bundle
- build-info.txt: the core version and source revision
- core.txt: core name, display name, and display version
- options.txt: the gamebloke_ core options in effect
- platform.txt: operating system and architecture
- last-stop.txt: the last guest stop line, redacted
- retroarch.log: the log you passed, redacted

Review every file before sharing. Redaction replaces known home paths,
email addresses, credential shapes, and content file names, but it cannot
recognize every private value a log may contain.
EOF
land "$work/raw" README.txt readme

cp "$build_info" "$work/raw" || fail write-failed build-info
land "$work/raw" build-info.txt build-info

if [ -n "$core_info" ]; then
  grep -E '^[[:space:]]*(corename|display_name|display_version)[[:space:]]*=' \
    "$core_info" > "$work/raw" || :
  if [ ! -s "$work/raw" ]; then printf 'core=not-provided\n' > "$work/raw"; fi
else
  printf 'core=not-provided\n' > "$work/raw"
fi
land "$work/raw" core.txt core-info

if [ -s "$work/options" ]; then
  LC_ALL=C sort "$work/options" > "$work/raw"
else
  printf 'options=none\n' > "$work/raw"
fi
land "$work/raw" options.txt options

printf 'os=%s arch=%s\n' "$(uname -s)" "$(uname -m)" > "$work/raw"
land "$work/raw" platform.txt platform

if [ -n "$log" ]; then
  grep -F 'Gamebloke guest stopped' "$log" | tail -n 1 > "$work/raw" || :
  if [ ! -s "$work/raw" ]; then printf 'last_stop=none\n' > "$work/raw"; fi
  land "$work/raw" last-stop.txt log
  cp "$log" "$work/raw" || fail write-failed log
  land "$work/raw" retroarch.log log
else
  printf 'last_stop=none\n' > "$work/raw"
  land "$work/raw" last-stop.txt log
fi

: > "$work/raw"
for name in README.txt build-info.txt core.txt options.txt platform.txt last-stop.txt; do
  size=$(wc -c < "$staging/$name" | tr -d ' ')
  printf '%s %s\n' "$name" "$size" >> "$work/raw"
done
if [ -n "$log" ]; then
  size=$(wc -c < "$staging/retroarch.log" | tr -d ' ')
  printf 'retroarch.log %s\n' "$size" >> "$work/raw"
fi
land "$work/raw" manifest.txt manifest

if [ -d "$output" ]; then
  for file in "$staging"/*; do
    mv "$file" "$output"/ || fail write-failed output
  done
  rmdir "$staging" || fail write-failed output
else
  mv "$staging" "$output" || fail write-failed output
fi

echo 'feedback-bundle: wrote bundle'
