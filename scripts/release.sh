#!/bin/sh
# One-command release for Gamebloke.
#
#   sh scripts/release.sh [--tag vX.Y.Z-alpha.N] [--rerun]
#
# Verifies the clean tree, the main/HEAD binding, the tag-to-version match, the
# absence of an existing release, and a green `CI required` check on the exact
# commit; then tags and pushes (or dispatches a deliberate re-run). The Release
# workflow builds, attests, publishes, and verifies the assets. The script waits
# for the run and re-verifies the published SHA256SUMS and attestation.
#
# Without --tag, the next v<PROJECT_VERSION>-alpha.N tag is chosen.
set -eu

usage() {
    cat >&2 <<'EOF'
usage: release.sh [--tag vX.Y.Z-alpha.N] [--rerun]

  --tag TAG   Release tag (default: next v<PROJECT_VERSION>-alpha.N)
  --rerun     Dispatch the workflow for an existing tag with allow_rerun=true
EOF
    exit 2
}

tag=""
rerun=false
while [ "$#" -gt 0 ]; do
    case $1 in
        --tag)
            [ "$#" -ge 2 ] || usage
            tag=$2
            shift 2
            ;;
        --rerun)
            rerun=true
            shift
            ;;
        -h|--help)
            usage
            ;;
        *)
            usage
            ;;
    esac
done

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"

[ -z "$(git status --porcelain)" ] || {
    echo "release: working tree is not clean" >&2
    exit 1
}

git fetch --quiet origin main
branch=$(git rev-parse --abbrev-ref HEAD)
[ "$branch" = "main" ] || {
    echo "release: not on main ($branch)" >&2
    exit 1
}
head=$(git rev-parse HEAD)
[ "$head" = "$(git rev-parse origin/main)" ] || {
    echo "release: HEAD is not origin/main" >&2
    exit 1
}

version=$(sed -n 's/^project(gamebloke VERSION \([0-9][0-9.]*\).*/\1/p' CMakeLists.txt)
[ -n "$version" ] || {
    echo "release: cannot read PROJECT_VERSION from CMakeLists.txt" >&2
    exit 1
}

if [ -z "$tag" ]; then
    n=0
    for t in $(git tag --list "v${version}-alpha.*"); do
        suffix=${t##*-alpha.}
        case $suffix in
            ''|*[!0-9]*) continue ;;
        esac
        [ "$suffix" -gt "$n" ] && n=$suffix
    done
    tag="v${version}-alpha.$((n + 1))"
fi

case "$tag" in
    v[0-9]*.[0-9]*.[0-9]*) ;;
    *)
        echo "release: invalid tag: $tag" >&2
        exit 1
        ;;
esac
base=${tag#v}
base=${base%%-*}
[ "$base" = "$version" ] || {
    echo "release: tag $tag does not match PROJECT_VERSION $version" >&2
    exit 1
}

if git rev-parse "$tag" >/dev/null 2>&1; then
    echo "release: tag $tag already exists" >&2
    exit 1
fi
if gh release view "$tag" >/dev/null 2>&1; then
    echo "release: release $tag already exists (use --rerun to replace)" >&2
    exit 1
fi

repo=$(gh repo view --json nameWithOwner --jq .nameWithOwner)
green=$(gh api \
    "repos/$repo/commits/$head/check-runs?check_name=CI%20required&per_page=100" \
    --jq '[.check_runs[] | select(.status == "completed" and .conclusion == "success")] | length')
[ "$green" -gt 0 ] || {
    echo "release: CI required is not green on $head" >&2
    exit 1
}

if [ "$rerun" = true ]; then
    gh workflow run release.yml --ref main -f tag="$tag" -f allow_rerun=true
else
    git tag -a "$tag" -m "Gamebloke $tag"
    git push origin "$tag"
fi

# The run can take a few seconds to appear; match the exact source commit.
run=""
i=0
while [ -z "$run" ] && [ "$i" -lt 30 ]; do
    run=$(gh run list --workflow=release.yml --limit 10 \
        --json databaseId,headSha \
        --jq "[.[] | select(.headSha == \"$head\")][0].databaseId // empty")
    [ -n "$run" ] && break
    i=$((i + 1))
    sleep 2
done
[ -n "$run" ] || {
    echo "release: could not find the Release run for $head" >&2
    exit 1
}

echo "release: $tag triggered (run $run); waiting for the published assets"
gh run watch "$run" --exit-status

verify=$(mktemp -d)
gh release download "$tag" --dir "$verify"
(cd "$verify" && sha256sum -c SHA256SUMS)
gh attestation verify "$verify/gamebloke_libretro.so" --repo "$repo"
echo "release: $tag published and verified"
