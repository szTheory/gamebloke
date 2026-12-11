#!/bin/sh
# Package the pinned MIT rkanoid fast-start fixture for a public release.
#
#   sh scripts/package-rkanoid-fixture.sh <artifact-dir> <output-dir>
#
# The artifact dir must contain rkanoid-fast-smoke.bin, built by
# tests/gates/rkanoid_witness.cmake with -DRETAIN_ARTIFACT_DIR. This script
# verifies its digest, renames it to a .gba content file, copies the notice and
# the MIT license beside it, and appends all three to the release SHA256SUMS.
# The fixture is MIT-licensed homebrew source, not a commercial ROM; no BIOS,
# save, or private content is read.
set -eu

usage() {
    echo "usage: package-rkanoid-fixture.sh <artifact-dir> <output-dir>" >&2
    exit 2
}

[ "$#" -eq 2 ] || usage
artifact_dir=$1
out_dir=$2

expected_sha=b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48
source="$artifact_dir/rkanoid-fast-smoke.bin"
notice="tests/fixtures/rkanoid-homebrew-NOTICE.md"
license="tests/fixtures/rkanoid-MIT-LICENSE.txt"

[ -f "$source" ] || {
    echo "package-rkanoid-fixture: missing built fixture: $source" >&2
    exit 1
}
[ -f "$notice" ] || {
    echo "package-rkanoid-fixture: missing notice: $notice" >&2
    exit 1
}
[ -f "$license" ] || {
    echo "package-rkanoid-fixture: missing license: $license" >&2
    exit 1
}

if command -v sha256sum >/dev/null 2>&1; then
    actual_sha=$(sha256sum "$source" | cut -d' ' -f1)
else
    actual_sha=$(shasum -a 256 "$source" | cut -d' ' -f1)
fi
[ "$actual_sha" = "$expected_sha" ] || {
    echo "package-rkanoid-fixture: digest mismatch: $actual_sha" >&2
    exit 1
}

mkdir -p "$out_dir"
cp "$source" "$out_dir/rkanoid-fast-smoke.gba"
cp "$notice" "$out_dir/rkanoid-fast-smoke-NOTICE.md"
cp "$license" "$out_dir/rkanoid-fast-smoke-LICENSE.txt"

if command -v sha256sum >/dev/null 2>&1; then
    (cd "$out_dir" && sha256sum rkanoid-fast-smoke.gba \
        rkanoid-fast-smoke-NOTICE.md rkanoid-fast-smoke-LICENSE.txt >> SHA256SUMS)
else
    (cd "$out_dir" && shasum -a 256 rkanoid-fast-smoke.gba \
        rkanoid-fast-smoke-NOTICE.md rkanoid-fast-smoke-LICENSE.txt >> SHA256SUMS)
fi

echo "package-rkanoid-fixture: wrote $out_dir (image $actual_sha)"
