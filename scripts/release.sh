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

  --tag TAG   Release tag (default: next v<version>-alpha.N from version.txt)
  --rerun     Dispatch the workflow for an existing tag to retry an unpublished
              draft (a published release is immutable)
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

release_version=$(sed -n '1p' version.txt | tr -d '[:space:]')
[ -n "$release_version" ] || {
    echo "release: cannot read version.txt" >&2
    exit 1
}
version=${release_version%%-*}

if [ -z "$tag" ]; then
    case "$release_version" in
        *-alpha.*)
            n=${release_version##*-alpha.}
            case $n in
                ''|*[!0-9]*)
                    echo "release: version.txt has a malformed alpha suffix: $release_version" >&2
                    exit 1
                    ;;
            esac
            ;;
        *)
            n=0
            ;;
    esac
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

repo=$(gh repo view --json nameWithOwner --jq .nameWithOwner)
green=$(gh api \
    "repos/$repo/commits/$head/check-runs?check_name=CI%20required&per_page=100" \
    --jq '[.check_runs[] | select(.status == "completed" and .conclusion == "success")] | length')
[ "$green" -gt 0 ] || {
    echo "release: CI required is not green on $head" >&2
    exit 1
}

if [ "$rerun" = true ]; then
    if ! git rev-parse "$tag" >/dev/null 2>&1; then
        echo "release: --rerun needs an existing tag: $tag" >&2
        exit 1
    fi
    gh workflow run release.yml --ref main -f tag="$tag"
else
    if git rev-parse "$tag" >/dev/null 2>&1; then
        echo "release: tag $tag already exists" >&2
        exit 1
    fi
    if gh release view "$tag" >/dev/null 2>&1; then
        echo "release: release $tag already exists (published releases are immutable; cut a new tag)" >&2
        exit 1
    fi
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
