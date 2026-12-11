---
schema: gamebloke.phase55-close-out/1
phase: 55
date: 2026-12-10
branch: gsd/phase-55-re-profile-jsmolka-libfuturo-and-close-out
commit: 3a3c4d74
ci_commit: 3a3c4d74
hygiene_commit: 3a3c4d74
diagnostics_commit: 3a3c4d74
ci: pass
hygiene: pass
diagnostics: pass
agb_profile_version: 16
agb_profile_sha256: 13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d
tags: none
releases: none
owner_gates: HLE-25 session; real-time target; libfuturo extension-request filing; license/publication
---

# Phase 55 Close-out Record

This record captures the close-out checks for the v15.0 First Visible Session
milestone. It is a record of commands run locally; it creates no tag and no
release, and it does not declare the milestone complete while HLE-25 is open.

## CI workflow

- Command: `cmake --workflow --preset ci`
- Result: **pass** (exit 0)
- Details: configure + build + the `ci` test preset + the `ci-post` inventory
  check all passed. The `ci` preset scheduled 1338 tests; 100 percent passed,
  with `signature.owner_local` as the single allowed skip. `ci-post` reported
  expected 1338, ran 1337, skipped 1 (allowed 1) and passed 1/1. Total test time
  was 264.00 s. The run included `gates.phase55.evidence.unit` and
  `libfuturo.rgb24`.

## Hygiene workflow

- Command: `cmake --workflow --preset hygiene`
- Result: **pass** (exit 0)
- Details: 100 percent of the 85 scheduled tests passed, with
  `signature.owner_local` as the single allowed skip. Total test time was
  50.60 s. The run included `gates.phase55.evidence.unit`.

## Diagnostics workflow

- Toolchain receipt check:
  `sh scripts/fetch-toolchain.sh --check --root build/toolchains` → exit 0
  (`toolchain-check PASSED host=darwin-arm64 release=15.2.1-1.1`). The pinned ARM
  toolchain is present, so diagnostics was required to run rather than skip.
- Command: `cmake --workflow --preset diagnostics`
- Result: **pass** (exit 0), not a skip.
- Details: configure + build + the `diagnostics` test preset + the
  `diagnostics-post` inventory check all passed. The `diagnostics` preset ran
  797/797 tests with 0 skipped; `diagnostics-post` reported expected 797, ran
  797, skipped 0 and passed 1/1. The admitted-proof reviewed head `3a3c4d74`.

## Tag and release state

- `git tag --list 'v15*'` → empty; no local v15 tag exists.
- `git ls-remote --tags origin 'v15*'` → empty; no remote v15 tag exists.
- `gh release view v15.0` → exit 1 (`release not found`); no v15.0 release
  exists.
- `gh release list --limit 100` → empty; no v15 release row exists.
- This milestone close-out creates no tag and no release. A later,
  owner-authorized commit (`9bea4302`) published the separate software
  prerelease `v0.1.0-alpha.1`; no `v15*` tag or v15.0 release exists.

## Preserved `agb` v16 evidence

- `profile_version`: 16 (`profiles/agb.json`).
- SHA-256: `13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d`.
- `git diff --stat d8acaabf..3a3c4d74 -- profiles/` is empty: no Phase 55
  commit changed `profiles/`. `git log --oneline -- profiles/agb.json` last
  changed it at `fb017b0d` (before this milestone). The `agb` v16 profile and
  its evidence are unchanged.

## Phase 54 replay state

The Phase 54 local/private Golden Sun replay under `agb-hle` v2 is recorded
exactly as observed in `54-REPLAY.md`: the loader admitted the file; the run
then terminated at `759,909` cycles with `HARNESS_FAIL` and `cpu-time-refused`,
a harness-level refusal and not a guest next stop; no next stop was recorded
(`next_stop_pc: not-recorded`); a valid Gamebloke capture frame was observed at
epoch 2 (`frame_state: valid`, `frame_reason: none`); save access was
none-observed; and presentation was not observed (headless run, no frontend).
There is no visible-session claim, no guest-stop claim, and no compatibility,
accuracy, playability, real-time, or presentation claim from this record.

`54-REPLAY.md` names a commercial title in its `rom_file` field. Publishing that
filename is recorded here as an explicit open policy question. The record and
its pinned values are not modified by this close-out, and no ROM bytes, digest,
or private path are tracked.

## Open owner gates

- The HLE-25 owner-run RetroArch session remains `blocking-human`; the milestone
  is not complete until that session runs and `/gsd-verify-work 54` passes.
- The real-time target and regression bar remain an open owner gate.
- Filing the libfuturo extension request remains an open owner gate (external
  publication).
- The license and publication gate was resolved by the owner after this
  close-out: the repository now carries the Apache-2.0 root `LICENSE` and the
  `v0.1.0-alpha.1` core prerelease (commit `9bea4302`).
- The Phase 54 replay commercial-title filename policy remains an open question.

## Scope

No tag, release, package publication, libfuturo extension-request filing, or
other external publication was made. The three Phase 55 local lanes are
characterization-only: the post-fix re-profile sets no speed threshold, the
jsmolka counts are passed before a named profile stop and not a full-suite pass,
and the libfuturo RGB24 prototype is a format-fit proof with no adoption. The
exact evidence ceiling is stated in `docs/v15.0-evidence-ceiling.md`.
