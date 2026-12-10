---
phase: 47-profile-runner-consumer-integration
plan: 02
subsystem: hle-installed-consumer
tags: [hle, cpuset, profile, install, relocation, cmake, ctest]
requires:
  - 47-01 owned-hle-cpuset.gba fixture
  - phase-45 --profile reader and claim.bios_provider emission
provides:
  - default-component profile install (share/gamebloke/profiles/agb-hle.json)
  - two-file exact-install-layout assertions in runner.relocation and libretro.package.layout
  - gbl_check_relocation_hle in runner_relocation.cmake
affects:
  - CMakeLists.txt
  - tests/gates/runner_relocation.cmake
  - tests/gates/libretro_package.cmake
tech-stack:
  added: []
  patterns:
    - install(FILES ...) joins the default package component beside gamebloke-run
    - SHA-256 install-vs-source identity for a relocated profile
    - function-local clean env in a cmake -P gate helper
key-files:
  created: []
  modified:
    - CMakeLists.txt
    - tests/gates/runner_relocation.cmake
    - tests/gates/libretro_package.cmake
decisions:
  - "The profile ships in the default component (no COMPONENT/EXCLUDE_FROM_ALL) so both exact-layout gates and the relocated runner see it."
  - "gbl_check_relocation_hle rebuilds its own clean-env list and re-runs the installed --help because the caller's clean_env and installed_help are function-local."
  - "The production runner has no HLE control manifest row, so the installed check expects GUEST_STOP/unregistered-content with semantic pass and case 4801, never status PASS."
metrics:
  duration: ~10m
  completed: 2026-12-09
  estimate_tokens: 26000
actuals:
  tokens: 1955
  tasks: 2
  commits: 2
plan_head_before: 4014a60bb4caafcfff55364a84feb74189ae2efb
plan_head_after: 423dc71d2e9fe6f4cf4ed1f43aba19ea4112fb18
status: complete
---

# Phase 47 Plan 02: Installed Profile and Relocated Runner Summary

Installed `profiles/agb-hle.json` into the default package at `share/gamebloke/profiles/`, updated both exact-install-layout gates to the two-file default, and extended `runner.relocation` so the relocated installed runner reads the relocated profile and still reports `claim.bios_provider == "hle:cpuset"` with `semantic.state == "pass"` and `case_id 4801`, plus a `profile-missing` refusal control.

## What Was Built

- `CMakeLists.txt` adds `install(FILES "${CMAKE_SOURCE_DIR}/profiles/agb-hle.json" DESTINATION share/gamebloke/profiles)` directly after the `gamebloke-run` runtime install, in the default component and without rewriting the profile bytes.
- `tests/gates/runner_relocation.cmake` sorts the globbed install assets before asserting `bin/gamebloke-run;share/gamebloke/profiles/agb-hle.json`.
- `tests/gates/libretro_package.cmake` asserts the same two-file default layout (the helper already sorts) and reports the new expected string in its detail.
- New `gbl_check_relocation_hle(prefix out_ok out_reason out_detail)` helper:
  - requires the installed profile to exist and be SHA-256-identical to `${SRC}/profiles/agb-hle.json` (source root, not script-mode `CMAKE_SOURCE_DIR`);
  - rebuilds its own function-local `clean_env` (unsetting `GBL_FIXTURE_INDEX`, `GBL_CONTROL_INDEX`, `GBL_MANIFEST`, `GBL_SOURCE_DIR`, `GBL_PRODUCTION_INDEX`);
  - re-runs the relocated installed runner `--help` and requires `--profile PATH`;
  - runs `--rom <BIN>/generated/fixtures/owned-hle-cpuset.gba --profile <relocated> --cycles 1000` and requires `status == GUEST_STOP`, `reason == unregistered-content`, `claim.bios_provider == hle:cpuset`, `semantic.state == pass`, `semantic.case_id == 4801`;
  - runs the same runner with a missing `--profile` and requires `REFUSED` / `profile-missing`.
- The helper is invoked from the `clean` and `admitted` branches only; the `missing-executable` control branch is untouched.

## Verification

- `cmake --build build/ci --target gamebloke-run gamebloke_libretro && ctest --test-dir build/ci -R '^(runner\.relocation$|libretro\.package\.layout)$'` — 100% passed (7/7 including prerequisites).
- `cmake --build build/ci --target gamebloke-run && ctest --test-dir build/ci -R '^runner\.relocation$'` — passed.
- Verbose status confirms the helper executed: `runner-relocation: hle-pass: GUEST_STOP/unregistered-content; provider=hle:cpuset; semantic=pass/4801; missing-profile=profile-missing`.
- `runner.relocation_control` (missing-executable) passed without invoking the HLE path.
- `runner.relocation_admitted` SKIPPED (diagnostics toolchain absent), as expected for the optional lane.
- `profiles/agb.json` unchanged (not in the diff).

## Deviations from Plan

None — plan executed exactly as written.

## Threat Flags

None beyond the plan's threat register. T-47-03 (installed profile integrity) is mitigated by the SHA-256 install-vs-source equality; T-47-04 (install-path integrity) by both exact-layout gates plus the `profile-missing` refusal control.

## Known Stubs

None.

## Self-Check: PASSED

- `tests/gates/runner_relocation.cmake` contains `gbl_check_relocation_hle`.
- Commits `6bfffba6` and `423dc71d` are ancestors of HEAD.
