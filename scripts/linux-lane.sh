#!/bin/sh
# Local Linux runner (developer tool; CI does not call it) in a digest-pinned
# ubuntu:26.04 container so Linux-only failures (compiler warnings, sanitizer
# runtime differences) show up before a push. Workflow presets run the full
# CMake workflow; `compile` configures and builds the `ci` preset without tests.
#
#   sh scripts/linux-lane.sh <workflow-preset|compile|runner-audio> [gcc|clang]
#   sh scripts/linux-lane.sh retain-module <out-dir> [gcc|clang]
#   sh scripts/linux-lane.sh retain-runner <out-dir> [gcc|clang]
#
# The default compiler is clang for the asan preset, gcc otherwise. The working
# Git-selected snapshot is mounted read-only at /src and copied to /work, so
# a run never writes into the source tree or into the macOS build directories.
# The container runs on the host's native architecture (no --platform) in every
# mode except retain-module and retain-runner: those modes pass --platform
# linux/amd64 and the pinned index's linux/amd64 child manifest so an arm64 host
# builds the Deck's x86-64 artifacts under Docker's QEMU/binfmt support. An
# emulated sanitizer run would be slow and unrepresentative, so every other mode
# stays native. The x86_64 Linux proof is the ubuntu-26.04 CI runner.
#
# retain-module <out-dir> configures and builds the ci preset's
# gamebloke_libretro target and copies build/ci/gamebloke_libretro.so to the
# caller's new empty output directory, which is mounted read-write at /out. It
# never mounts the checkout or a private path.
#
# retain-runner <out-dir> configures and builds the static deck-runner preset's
# gamebloke-run, builds the pinned rkanoid fixture, and writes the three
# artifacts the Deck package consumes: gamebloke-run, fixture/rkanoid-fast-smoke.bin,
# and build-binding.json (the build cache's pinned fields). A static-link
# failure exits non-zero with a named message; a dynamic binary is never
# substituted silently.
# Heavy local work retains the producer-proof bound: four CPUs and eight GiB.
# GNU Arm's verified host build needs ordinary make in addition to Ninja.
#
# Environment:
#   GBL_LINUX_IMAGE  override the pinned image reference
#
# Exit codes: the container's status; 2 for a usage error (before Docker runs).

# Pinned 2026-11-10: multi-architecture index digest of ubuntu:26.04.
GBL_LINUX_IMAGE=${GBL_LINUX_IMAGE:-ubuntu:26.04@sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c}

usage() {
    echo "linux-lane: usage: linux-lane.sh <workflow-preset|compile|runner-audio> [gcc|clang]" >&2
    echo "linux-lane:        linux-lane.sh retain-module <out-dir> [gcc|clang]" >&2
    echo "linux-lane:        linux-lane.sh retain-runner <out-dir> [gcc|clang]" >&2
    echo "linux-lane:        linux-lane.sh profile-attribution <out-dir> [gcc|clang]" >&2
    echo "linux-lane:        linux-lane.sh ab <out-dir> [gcc|clang]" >&2
    exit 2
}

[ "$#" -ge 1 ] || usage
preset=$1
case "$preset" in
    '' | *[!a-z0-9_-]*) usage ;;
esac
out_dir=
if [ "$preset" = retain-module ] || [ "$preset" = retain-runner ] || \
        [ "$preset" = profile-attribution ] || [ "$preset" = ab ]; then
    [ "$#" -ge 2 ] && [ "$#" -le 3 ] || usage
    out_dir=$2
    if [ "$#" -eq 3 ]; then
        compiler=$3
    else
        compiler=gcc
    fi
else
    [ "$#" -ge 1 ] && [ "$#" -le 2 ] || usage
    if [ "$#" -eq 2 ]; then
        compiler=$2
    elif [ "$preset" = asan ]; then
        compiler=clang
    else
        compiler=gcc
    fi
fi
case "$compiler" in
    gcc) packages="gcc"; cc_name=gcc; cc_id=GNU ;;
    clang) packages="clang-21 libclang-rt-21-dev"; cc_name=clang-21; cc_id=Clang ;;
    *) usage ;;
esac
case "$preset" in
    ci | compile | runner-audio | retain-module) packages="$packages python3" ;;
    retain-runner) packages="$packages python3 patch" ;;
    profile-attribution) packages="$packages python3 valgrind" ;;
    ab) packages="$packages python3" ;;
esac

root=$(cd "$(dirname "$0")/.." && pwd -P) || exit 1

# retain-module, retain-runner, profile-attribution, and ab mount only the
# caller's new empty output directory at /out.
platform_args=
image_ref=$GBL_LINUX_IMAGE
if [ "$preset" = retain-module ] || [ "$preset" = retain-runner ] || \
        [ "$preset" = profile-attribution ] || [ "$preset" = ab ]; then
    case "$out_dir" in
        /*) ;;
        *) echo "linux-lane: $preset output directory must be absolute" >&2; exit 2 ;;
    esac
    case "$out_dir" in
        *[!A-Za-z0-9._/-]*) echo "linux-lane: $preset output directory has an unsupported character" >&2; exit 2 ;;
    esac
    [ -d "$out_dir" ] || {
        echo "linux-lane: $preset output directory is missing" >&2
        exit 2
    }
    # Resolve symlinks before the guard so a link cannot point the read-write
    # mount at the checkout or its private/ tree.
    out_dir=$(cd "$out_dir" && pwd -P) || {
        echo "linux-lane: $preset output directory is not readable" >&2
        exit 2
    }
    case "$out_dir" in
        *[!A-Za-z0-9._/-]*) echo "linux-lane: $preset output directory has an unsupported character" >&2; exit 2 ;;
    esac
    if [ -n "$(ls -A "$out_dir" 2>/dev/null)" ]; then
        echo "linux-lane: $preset output directory must be empty" >&2
        exit 2
    fi
    case "$out_dir" in
        "$root"|"$root"/*)
            echo "linux-lane: $preset output directory is not allowed" >&2
            exit 2
            ;;
    esac
    # Check the resolved path, not only the argument: a symlink from a clean
    # argument can still land on a private directory. macOS maps /tmp, /var,
    # and /etc under /private; strip that system root before scanning the rest
    # so a normal temporary directory stays usable.
    case "$out_dir" in
        /private/tmp/*) private_rel=${out_dir#/private/tmp/} ;;
        /private/var/*) private_rel=${out_dir#/private/var/} ;;
        /private/etc/*) private_rel=${out_dir#/private/etc/} ;;
        /private/tmp|/private/var|/private/etc) private_rel= ;;
        *) private_rel=$out_dir ;;
    esac
    case "/$private_rel/" in
        *"/private/"*)
            echo "linux-lane: $preset output directory is not allowed" >&2
            exit 2
            ;;
    esac
fi
# retain-module, retain-runner, and profile-attribution resolve the pinned
# index's linux/amd64 child and run under emulation. The ab lane deliberately
# stays native: its timing factor is only representative on a native x86_64
# host, so an emulated amd64 child on an arm64 host must print
# ab-timing-unrepresentative instead.
if [ "$preset" = retain-module ] || [ "$preset" = retain-runner ] || \
        [ "$preset" = profile-attribution ]; then
    command -v python3 >/dev/null 2>&1 || {
        echo "linux-lane: $preset needs python3 to resolve the image" >&2
        exit 1
    }
    amd64_digest=$(docker buildx imagetools inspect "$GBL_LINUX_IMAGE" \
        --format '{{json .}}' 2>/dev/null | python3 -c '
import json, sys
document = json.load(sys.stdin)
for entry in document["manifest"]["manifests"]:
    platform = entry.get("platform") or {}
    if platform.get("os") == "linux" and platform.get("architecture") == "amd64":
        print(entry["digest"])
        break
')
    [ -n "$amd64_digest" ] || {
        echo "linux-lane: cannot resolve the pinned image for linux/amd64" >&2
        exit 1
    }
    image_ref="${GBL_LINUX_IMAGE%%@*}@$amd64_digest"
    platform_args="--platform linux/amd64"
fi

# Never mount the checkout: it may contain ignored owner content. Clone full
# history, overlay tracked edits/deletions, then add only unignored new files.
# Neither Git nor tar dereferences working-tree symlinks here.
set -eu
snapshot=$(mktemp -d "${TMPDIR:-/tmp}/gamebloke-linux-lane.XXXXXX")
container_name="gamebloke-linux-lane-${preset}-$$-$(date +%s)"
container_id=
cleanup() {
    if [ -n "$container_id" ]; then
        docker rm --force "$container_id" >/dev/null 2>&1 || true
    fi
    rm -rf "$snapshot"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
git clone --quiet --no-hardlinks "$root" "$snapshot/source"
git -c core.filemode=true -C "$root" diff --binary HEAD -- > "$snapshot/working.patch"
if [ -s "$snapshot/working.patch" ]; then
    git -C "$snapshot/source" apply --binary "$snapshot/working.patch"
fi
git -C "$root" ls-files --others --exclude-standard -z > "$snapshot/untracked.list"
tar -C "$root" -cf "$snapshot/untracked.tar" --null -T "$snapshot/untracked.list"
tar -C "$snapshot/source" -xf "$snapshot/untracked.tar"

out_mount=
if [ "$preset" = retain-module ] || [ "$preset" = retain-runner ] || \
        [ "$preset" = profile-attribution ] || [ "$preset" = ab ]; then
    out_mount="-v $out_dir:/out"
fi
if ! docker image inspect "$image_ref" >/dev/null 2>&1; then
    docker pull $platform_args "$image_ref"
fi
container_id=$(docker create $platform_args --name "$container_name" \
    --label gamebloke.project=gamebloke \
    --label "gamebloke.task=linux-lane-$preset" \
    --cpus 4 --memory 8g \
    -e "GBL_PRESET=$preset" \
    -e "GBL_PACKAGES=$packages" \
    -e "CC=$cc_name" \
    -e "GBL_EXPECT_C_ID=$cc_id" \
    -v "$snapshot/source":/src:ro $out_mount -w /work \
    "$image_ref" \
    sh -c '
set -eu
export DEBIAN_FRONTEND=noninteractive
echo "linux-lane: preset ${GBL_PRESET}, compiler ${CC}, arch $(uname -m)"
setup_started=$(date +%s)
apt-get update -qq
apt-get install -y -qq --no-install-recommends ca-certificates cmake curl ninja-build make git libc6-dev $GBL_PACKAGES >/dev/null
mkdir -p /work
# cp -a preserves symlinks and permissions and works on the Docker Desktop
# amd64 bind mount, where GNU tar cannot read nested bind-mounted files.
cp -a /src/. /work/
git config --global --add safe.directory /work
cmake --version | head -n 1
"$CC" --version | head -n 1
cd /work
echo "linux-lane: setup wall seconds $(($(date +%s) - setup_started))"
workflow_started=$(date +%s)
if [ "$GBL_PRESET" = compile ]; then
    echo "linux-lane: configure and build ci preset (tests not run)"
    cmake --preset ci
    cmake --build --preset ci
elif [ "$GBL_PRESET" = runner-audio ]; then
    echo "linux-lane: configure, build, and run focused audio writer controls"
    cmake --preset ci
    cmake --build --preset ci --target runner_test gamebloke-run \
        gamebloke-run-control timer_test --parallel 2
    build/ci/runner_test audio.controls build/ci/runner-audio-controls
    cmake -DSRC=/work -DBIN=/work/build/ci -DCASE=audio_cli \
        -DCONTROL_INDEX=ON -DVALIDATE_PRODUCER=ON \
        -P tests/gates/runner_case.cmake
    ctest --test-dir build/ci --output-on-failure --no-tests=error \
        -R "^(runner[.]audio[.](controls|output)|result[.]nc[.]audio_policy)$"
elif [ "$GBL_PRESET" = retain-module ]; then
    echo "linux-lane: configure and build the Deck x86_64 module"
    [ "$(uname -m)" = x86_64 ] || {
        echo "linux-lane: retain-module requires x86_64" >&2
        exit 1
    }
    cmake --preset ci
    cmake --build --preset ci --target gamebloke_libretro --parallel 2
    cp build/ci/gamebloke_libretro.so /out/
elif [ "$GBL_PRESET" = retain-runner ]; then
    echo "linux-lane: configure and build the static Deck runner"
    [ "$(uname -m)" = x86_64 ] || {
        echo "linux-lane: retain-runner requires x86_64" >&2
        exit 1
    }
    sh scripts/fetch-toolchain.sh --host linux-x64 --root build/toolchains
    cmake --preset deck-runner
    cmake --build build/deck-runner --target gamebloke-run --parallel 2
    # readelf ships with gcc; the base image has no `file`, so the container
    # asserts no dynamic dependencies and the host prints and checks `file`
    # after the container exits.
    readelf -d build/deck-runner/gamebloke-run >/dev/null 2>&1 || {
        echo "linux-lane: retain-runner: static-link-unverifiable: readelf failed" >&2
        exit 1
    }
    if readelf -d build/deck-runner/gamebloke-run 2>/dev/null | grep -q NEEDED; then
        echo "linux-lane: retain-runner: static-link-failed: the runner has dynamic dependencies" >&2
        exit 1
    fi
    cp build/deck-runner/gamebloke-run /out/
    # rkanoid_witness is a diagnostics-arm Release target, so the fixture is
    # built from the attribution lane configure (the ab mode route) while the
    # runner comes from the static deck-runner preset.
    cmake --preset profile-attribution
    cmake --build build/profile-attribution --target rkanoid_witness --parallel 2
    cmake -DBIN=build/profile-attribution \
        -DMANIFEST=tests/fixtures/manifest.json \
        -DTOOLCHAIN_ROOT="$PWD/build/toolchains/arm-none-eabi/linux-x64-15.2.1-1.1" \
        -DRETAIN_ARTIFACT_DIR=/out/fixture \
        -P tests/gates/rkanoid_witness.cmake
    python3 -B - <<PY
import json, sys
from pathlib import Path
sys.path.insert(0, "/work/tests/gates")
import phase70_measure
binding = phase70_measure.build_binding(Path("build/deck-runner"),
                                        "deck-runner")
with open("/out/build-binding.json", "w", encoding="utf-8") as stream:
    json.dump(binding, stream, indent=2, sort_keys=True)
    stream.write("\n")
PY
elif [ "$GBL_PRESET" = profile-attribution ]; then
    echo "linux-lane: configure and build the attribution profile"
    [ "$(uname -m)" = x86_64 ] || {
        echo "linux-lane: profile-attribution requires x86_64" >&2
        exit 1
    }
    sh scripts/fetch-toolchain.sh --host linux-x64 --root build/toolchains
    cmake --preset profile-attribution
    cmake --build --preset profile-attribution --target libretro_session \
        gamebloke_libretro rkanoid_witness gamebloke-run \
        gbl_owned_instruction_images --parallel 2
    cmake -DBIN=build/profile-attribution \
        -DMANIFEST=tests/fixtures/manifest.json \
        -DTOOLCHAIN_ROOT="$PWD/build/toolchains/arm-none-eabi/linux-x64-15.2.1-1.1" \
        -DRETAIN_ARTIFACT_DIR="$PWD/build/rkanoid-retain" \
        -P tests/gates/rkanoid_witness.cmake
    python3 -B tests/gates/phase75_profile.py run \
        --consumer build/profile-attribution/libretro_session \
        --module build/profile-attribution/gamebloke_libretro.so \
        --rom build/rkanoid-retain/rkanoid-fast-smoke.bin \
        --facts tests/witness/rkanoid-witness-facts.txt \
        --build-dir build/profile-attribution \
        --label rkanoid-fast-smoke \
        --fixture-sha256 b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48 \
        --runner-image ubuntu-26.04-linux-amd64 \
        --output build/profile-attribution/75-PROFILE.json
    python3 -B tests/gates/phase75_profile.py run \
        --consumer build/profile-attribution/gamebloke-run \
        --rom build/profile-attribution/generated/fixtures/owned-halt-loop.gba \
        --profile profiles/agb-hle.json \
        --build-dir build/profile-attribution \
        --label owned-halt-loop \
        --fixture-sha256 fe9e44216a4cb4ec84adcd8987451cb31025b6cd8ed3b3d1592650ac503cacbe \
        --runner-image ubuntu-26.04-linux-amd64 \
        --output build/profile-attribution/75-PROFILE-HALT.json
elif [ "$GBL_PRESET" = ab ]; then
    echo "linux-lane: configure and build the A/B variants"
    sh scripts/fetch-toolchain.sh --host linux-x64 --root build/toolchains
    for variant in ab-baseline ab-lto ab-march; do
        cmake --preset "$variant"
        cmake --build "build/$variant" --target gamebloke-run \
            gbl_owned_instruction_images --parallel 2
    done
    cmake --preset ab-pgo-generate
    cmake --build build/ab-pgo-generate --target gamebloke-run --parallel 2
    cmake --preset profile-attribution
    cmake --build build/profile-attribution --target rkanoid_witness \
        gamebloke-run phase35_rkanoid --parallel 2
    cmake -DBIN=build/profile-attribution \
        -DMANIFEST=tests/fixtures/manifest.json \
        -DTOOLCHAIN_ROOT="$PWD/build/toolchains/arm-none-eabi/linux-x64-15.2.1-1.1" \
        -DRETAIN_ARTIFACT_DIR="$PWD/build/rkanoid-retain" \
        -P tests/gates/rkanoid_witness.cmake
    build/ab-pgo-generate/gamebloke-run \
        --rom build/rkanoid-retain/rkanoid-fast-smoke.bin --frames 20 \
        >/dev/null || test $? -eq 1
    cmake --preset ab-pgo-use
    cmake --build build/ab-pgo-use --target gamebloke-run --parallel 2
    mkdir -p build/phase75-ab
    ab_args="--baseline-runner build/ab-baseline/gamebloke-run
        --baseline-build-dir build/ab-baseline
        --variant lto=build/ab-lto/gamebloke-run:build/ab-lto
        --variant march=build/ab-march/gamebloke-run:build/ab-march
        --variant pgo=build/ab-pgo-use/gamebloke-run:build/ab-pgo-use
        --rkanoid build/rkanoid-retain/rkanoid-fast-smoke.bin
        --halt build/ab-baseline/generated/fixtures/owned-halt-loop.gba"
    if [ "$(uname -m)" = x86_64 ]; then
        # shellcheck disable=SC2086
        python3 -B tests/gates/phase75_ab.py compare $ab_args \
            --pairs 5 --output build/phase75-ab/75-AB.json
    else
        echo "linux-lane: ab-timing-unrepresentative on $(uname -m); hashes only"
        # shellcheck disable=SC2086
        python3 -B tests/gates/phase75_ab.py hash $ab_args \
            --scratch build/phase75-ab
    fi
else
    cmake --workflow --preset "$GBL_PRESET"
fi
echo "linux-lane: workflow wall seconds $(($(date +%s) - workflow_started))"
')
set +e
docker start --attach "$container_id"
status=$?
set -e
if [ "$preset" = retain-runner ] && [ "$status" -eq 0 ]; then
    # The host's `file` is the binary-format probe; the container has none.
    file "$out_dir/gamebloke-run"
    case "$(file -b "$out_dir/gamebloke-run")" in
        *"ELF 64-bit LSB "*"x86-64"*) ;;
        *)
            echo "linux-lane: retain-runner: runner-arch-mismatch: not an x86-64 ELF" >&2
            exit 1
            ;;
    esac
    case "$(file -b "$out_dir/gamebloke-run")" in
        *"statically linked"*|*"static-pie linked"*) ;;
        *)
            echo "linux-lane: retain-runner: static-link-failed: the runner is dynamically linked" >&2
            exit 1
            ;;
    esac
fi
if [ "$preset" = profile-attribution ] && [ "$status" -eq 0 ]; then
    docker cp "$container_id:/work/build/profile-attribution/75-PROFILE.json" \
        "$out_dir/"
    docker cp "$container_id:/work/build/profile-attribution/75-PROFILE-HALT.json" \
        "$out_dir/"
fi
if [ "$preset" = ab ] && [ "$status" -eq 0 ]; then
    docker cp "$container_id:/work/build/phase75-ab/75-AB.json" "$out_dir/" \
        2>/dev/null || {
        echo "linux-lane: ab produced no timing receipt (hash-only host)" >&2
    }
fi
exit "$status"
