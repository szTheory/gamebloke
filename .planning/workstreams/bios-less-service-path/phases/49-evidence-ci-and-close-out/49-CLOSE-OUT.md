---
schema: gamebloke.phase49-close-out/1
phase: 49
date: 2026-12-10
branch: gsd/phase-46-hle-dispatch-and-cpuset
commit: 26820c03
ci_commit: 26820c03
hygiene_commit: 26820c03
diagnostics_commit: a4395eb7
ci: pass
hygiene: pass
diagnostics: pass
agb_profile_version: 16
agb_profile_sha256: 13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d
tags: none
releases: none
owner_gates: presentation/playability/real-time remain blocking-human
---

# Phase 49 Close-out Record

This record captures the close-out checks for the v14.0 BIOS-less service path.
It is a record of commands run locally; it creates no tag and no release.

## CI workflow

- Command: `cmake --workflow --preset ci`
- Result: **pass** (exit 0)
- Details: configure + build + `ci` test preset + `ci-post` inventory all passed.
  The `ci` test preset ran 1323 tests (0 failed, 726 skipped, all allowed by
  `skip-ok`), including `gates.phase49.evidence.unit` (Passed). The `ci-post`
  inventory check passed (1/1), reporting expected/ran/skipped counts as allowed.

## Hygiene workflow

- Command: `cmake --workflow --preset hygiene`
- Result: **pass** (exit 0)
- Details: 82/82 tests passed, including `gates.phase49.evidence.unit`.
  `signature.owner_local` was skipped as an owner-local control (expected, not a
  failure).

## Diagnostics workflow

- Toolchain receipt check:
  `sh scripts/fetch-toolchain.sh --check --root build/toolchains` → exit 0
  (`toolchain-check PASSED host=darwin-arm64 release=15.2.1-1.1`). The pinned ARM
  toolchain is present, so diagnostics was required to run rather than skip.
- First run: configure failed with `inventory: configure-mismatch` because
  `diagnostics.native.hle` was registered by the diagnostics lane (the phase-46
  `CPU_TEST_GROUP("hle")`) but was absent from the diagnostics inventories. The
  missing row was added to `tests/inventory/diagnostics.txt`,
  `tests/inventory/diagnostics-arm.txt`, and `tests/inventory/diagnostics-thumb.txt`.
  Stale local determinism scratch state (`build/diagnostics/determinism-matrix`,
  generated 2026-11-15 by an older matrix generator) was cleared so the
  persistent-project check could regenerate.
- Command: `cmake --workflow --preset diagnostics`
- Result: **pass** (exit 0), not a skip.
- Commit: the passing run used a tree that includes the inventory fix committed
  as `a4395eb7`, a child of `26820c03`. The `ci` and `hygiene` runs above predate
  that fix and ran at `26820c03` (the diagnostics inventory rows are not part of
  those lanes).
- Details: configure + build + `diagnostics` test preset + `diagnostics-post`
  inventory all passed. The `diagnostics` test preset ran 796/796 tests with 0
  skipped; the `diagnostics-post` inventory check passed (1/1, expected 796, ran
  796, skipped 0).

## Tag and release state

- `git tag --list 'v14*'` → empty; no local v14 tag exists.
- `git ls-remote --tags origin 'v14*'` → empty; no remote v14 tag exists.
- `gh release view v14.0` → non-zero (`release not found`); no v14.0 release
  exists.
- `gh release list --limit 100` → no v14 release row.
- This milestone close-out creates no tag and no release.

## Preserved `agb` v16 evidence

- `profile_version`: 16 (`profiles/agb.json`).
- SHA-256: `13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d`.
- `git diff --stat 6c6a3b47..HEAD -- profiles/` is empty: no Phase 49 commit
  changed `profiles/`. `git log --oneline -- profiles/agb.json` last changed it
  at `fb017b0d` (before this milestone), and `profiles/agb-hle.json` only at
  `32f9ef03` (Phase 45), so neither changed in Phases 46–49. The `agb.json`
  SHA-256 pin above independently fixes its bytes.

## Open owner gates

Presentation, playability, and real-time behavior remain `blocking-human` owner
gates.
