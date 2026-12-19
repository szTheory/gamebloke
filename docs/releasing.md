# Releasing Gamebloke

The Libretro core is packaged and published by `.github/workflows/release.yml`
on a three-component semver tag push such as `v0.2.0-alpha.1` (or by a manual
`workflow_dispatch` with a tag input). Two-component GSD milestone tags such as
`v15.0` do not trigger a core release. The
workflow builds on the `ubuntu-26.04` GitHub runner, so the artifact is a Linux
**x86_64** `gamebloke_libretro.so` suitable for a Steam Deck.

## Cut a release

1. Make sure the branch is green (`cmake --workflow --preset ci`).
2. Bump `PROJECT_VERSION` in `CMakeLists.txt` and `tests/version_test.c` when
   the release line changes.
3. Commit, then tag and push:

   ```sh
   git tag v0.2.0-alpha.1
   git push origin v0.2.0-alpha.1
   ```

4. The release workflow builds the core, packages
   `gamebloke_libretro.so`, `gamebloke_libretro.info`, `SHA256SUMS`, and
   `BUILD-INFO.txt`, verifies the ELF is x86-64, and publishes a GitHub
   prerelease with the source revision and known limitations in the notes.

## Local packaging

`scripts/package-libretro-release.sh` packages an existing Linux build:

```sh
cmake --preset ci
cmake --build build/ci --target gamebloke_libretro
sh scripts/package-libretro-release.sh build/ci dist v0.2.0-alpha.1
```

The script writes `gamebloke_libretro.so`, `gamebloke_libretro.info`,
`SHA256SUMS`, and `BUILD-INFO.txt` (version + source revision). It refuses a
missing module or metadata file and never includes ROMs, BIOS, saves, or other
private content.

## Re-running an existing tag

Re-running the release workflow for a tag that already has a published release
replaces its assets: the publish step uploads with `gh release upload
--clobber`. The rebuilt core is a different checkpoint identity from the
published one, because the checkpoint identity hashes the build inputs with a
fresh random per-build nonce; states made by the earlier asset are refused.
Use a new alpha tag for a fix. The rule against reusing a published tag still
stands.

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
  → bump the minor version → tag `v<minor>.0-alpha.1` → let the workflow
  publish.
- **Between milestones:** each fix that lands gets the next `alpha.N` tag, so
  the Steam Deck install can be refreshed without waiting for a milestone.

Never tag from a red lane. Never reuse a published tag; delete and re-tag only
before the workflow has published.
