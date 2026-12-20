#!/bin/sh
# Package a Linux x86_64 Libretro core build for a GitHub release.
#
#   sh scripts/package-libretro-release.sh <build-dir> <output-dir> [version]
#
# Writes gamebloke_libretro.so, gamebloke_libretro.info, SHA256SUMS, and
# BUILD-INFO.txt. Refuses a missing module or metadata file. The build dir must
# be a Linux build (the module is .so); the release workflow builds it on the
# ubuntu-26.04 x86_64 runner. Never includes ROMs, BIOS, saves, or private
# content.
set -eu

usage() {
    echo "usage: package-libretro-release.sh <build-dir> <output-dir> [version]" >&2
    exit 2
}

[ "$#" -ge 2 ] && [ "$#" -le 3 ] || usage
build_dir=$1
out_dir=$2
version=${3:-${GBL_RELEASE_VERSION:-0.0.0-dev}}

module="$build_dir/gamebloke_libretro.so"
info="adapters/libretro/gamebloke_libretro.info"

[ -f "$module" ] || {
    echo "package-libretro-release: missing module: $module (build on Linux first)" >&2
    exit 1
}
[ -f "$info" ] || {
    echo "package-libretro-release: missing metadata: $info" >&2
    exit 1
}

mkdir -p "$out_dir"
cp "$module" "$out_dir/gamebloke_libretro.so"
cp "$info" "$out_dir/gamebloke_libretro.info"

revision=$(git rev-parse HEAD 2>/dev/null || echo unknown)
{
    printf 'version=%s\n' "$version"
    printf 'source_revision=%s\n' "$revision"
} > "$out_dir/BUILD-INFO.txt"

if command -v sha256sum >/dev/null 2>&1; then
    (cd "$out_dir" && sha256sum gamebloke_libretro.so gamebloke_libretro.info BUILD-INFO.txt > SHA256SUMS)
else
    (cd "$out_dir" && shasum -a 256 gamebloke_libretro.so gamebloke_libretro.info BUILD-INFO.txt > SHA256SUMS)
fi

echo "package-libretro-release: wrote $out_dir (version $version, revision $revision)"
