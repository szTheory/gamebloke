# Releasing Gamebloke

The Libretro core is packaged and published by `.github/workflows/release.yml`
on a three-component semver tag push such as `v0.2.0-alpha.1` (or by a manual
`workflow_dispatch` with a tag input). Two-component GSD milestone tags such as
`v15.0` do not trigger a core release. The
workflow builds on the `ubuntu-26.04` GitHub runner, so the artifact is a Linux
**x86_64** `gamebloke_libretro.so` suitable for a Steam Deck.

## Cut a release

From a clean `main` whose `CI required` check is green:

```sh
sh scripts/release.sh
```

The script refuses a dirty tree, a HEAD that is not `origin/main`, a tag that
does not match `PROJECT_VERSION`, an existing tag or release, or a missing green
`CI required`. It chooses the next `v<PROJECT_VERSION>-alpha.N` tag unless
`--tag` is given, pushes the tag, waits for the run, then re-downloads the
published assets, checks `SHA256SUMS`, and verifies the build attestation.

By hand, the same gate is enforced by the workflow's `preflight` job: it refuses
an invalid tag shape, a tag that does not resolve to the checked-out commit, a
tag not on `main`, a tag whose base differs from `PROJECT_VERSION`, and an
existing release. A tag push is enough:

```sh
git tag -a v0.2.0-alpha.1 -m "Gamebloke v0.2.0-alpha.1"
git push origin v0.2.0-alpha.1
```

The release workflow reuses a green `CI required` check on the exact commit and
runs the `ci` and `asan` gate only when that check is absent, so a release never
publishes an unvalidated tree and does not duplicate a green run. It builds the
core, packages `gamebloke_libretro.so`, `gamebloke_libretro.info`,
`SHA256SUMS`, and `BUILD-INFO.txt`, verifies the ELF is x86-64, attests the
assets, publishes a GitHub prerelease from `docs/release-notes-template.md`, then
downloads and verifies the published bytes.

## Local packaging

`scripts/package-libretro-release.sh` packages an existing Linux build:

```sh
cmake --preset ci
cmake --build build/ci --target gamebloke_libretro
sh scripts/package-libretro-release.sh build/ci dist v0.2.0-alpha.1
```

The script writes `gamebloke_libretro.so`, `gamebloke_libretro.info`,
`SHA256SUMS` (covering the module, metadata, and `BUILD-INFO.txt`), and
`BUILD-INFO.txt` (version + source revision). It refuses a missing module or
metadata file and never includes ROMs, BIOS, saves, or other private content.

## Re-running an existing tag

A re-run is deliberate, not the default: the publish step refuses an existing
release unless the dispatch input `allow_rerun` is true. Use `--rerun`:

```sh
sh scripts/release.sh --tag v0.2.0-alpha.1 --rerun
```

Replacing the assets rebuilds the core, which is a different checkpoint identity
from the published one, because the checkpoint identity hashes the build inputs
with a fresh random per-build nonce; states made by the earlier asset are
refused. A re-run replaces its assets under the same tag. Prefer a new alpha tag
for a fix. Never reuse a published tag as a matter of routine.

## Versioning

GSD milestone numbers (v15.0) are separate from software versions (0.2.0).
Prereleases use a semver tag with a hyphen, such as `v0.2.0-alpha.1`; GitHub
marks them as prereleases. Fixes can be released frequently by tagging the
next prerelease.

## Cadence

Release at natural boundaries, always from a clean tree:

- **Every phase:** the canonical `cmake --workflow --preset ci` lane is green
  before the phase PR.
- **Every milestone close:** audit → close out (verified or recorded override)
  → `main` merged, clean, and green → cut the release with
  `sh scripts/release.sh` (bumping the minor version and tagging
  `v<minor>.0-alpha.1` when the release line changes) → let the workflow
  publish and verify.
- **Between milestones:** each fix that lands gets the next `alpha.N` tag, so
  the Steam Deck install can be refreshed without waiting for a milestone.

A milestone is not closed until `main` is clean and green and its release is
published from that exact commit. Nothing starts the next milestone on a red or
unmerged `main`. Never tag from a red lane. Never reuse a published tag; delete
and re-tag only before the workflow has published.
