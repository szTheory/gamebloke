---
phase: 47-profile-runner-consumer-integration
plan: 01
subsystem: hle-runner-integration
tags: [hle, cpuset, runner, fixtures, cmake, ctest]
requires:
  - phase-46 HLE engine + profile->mask seam
provides:
  - owned-hle-cpuset.gba generated ARM EF0B0000 fixture
  - synthetic-control-hle-cpuset control-index row
  - hle.runner.cpuset CLI gate (ci + asan)
  - in-process gbl_test_runner_hle_cpuset case
affects:
  - tests/fixtures/instruction_image.c
  - CMakeLists.txt
  - cmake/GenerateFixtureIndex.cmake
  - tests/runner_test.c
  - tests/gates/hle_runner.cmake
  - tests/gates/timer0_guest.cmake
  - tests/core.cmake
  - tests/inventory/ci.txt
  - tests/inventory/asan.txt
tech-stack:
  added: []
  patterns:
    - build-time owned fixture generation with recorded digest
    - exact-token hle:cpuset provider -> CpuSet mask
    - conditional control-index row mirroring the timer0 pattern
key-files:
  created:
    - tests/gates/hle_runner.cmake
  modified:
    - tests/fixtures/instruction_image.c
    - CMakeLists.txt
    - cmake/GenerateFixtureIndex.cmake
    - tests/runner_test.c
    - tests/gates/timer0_guest.cmake
    - tests/core.cmake
    - tests/inventory/ci.txt
    - tests/inventory/asan.txt
decisions:
  - "Mailbox is placed first at 0xC0 and the CpuSet block after it at 0x138; the entry branch is rewritten to reach the code, which branches back to the mailbox only on verified success."
  - "A destination mismatch holds a bounded loop instead of writing a second FAIL mailbox, to keep the ARM-only image within 0x240 bytes."
metrics:
  duration: ~15m
  completed: 2026-12-09
  estimate_tokens: 42000
actuals:
  tokens: 4600
  tasks: 2
  commits: 2
plan_head_before: 7cc8a4a60d5c25c0e04c5bf1dc6a1e2e6e65d80a
plan_head_after: e1e3f120b2e05b815ef4b43bc671da697443cc89
status: complete
---

# Phase 47 Plan 01: Owned HLE CpuSet Runner Consumer Summary

Generated an owned synthetic ARM `EF0B0000` ROM that performs a 32-bit CpuSet copy and fill, verifies both destination words in-guest, and writes the five-word PASS mailbox (case id 4801), then proved it end-to-end through both the in-process runner and the `gamebloke-run-control` CLI under `profiles/agb-hle.json` — with no-HLE and unsupported-SWI negative controls.

## What Was Built

- `make_hle_cpuset_image` in `tests/fixtures/instruction_image.c` emits `owned-hle-cpuset.gba` unconditionally from `generate_all`.
- `CMakeLists.txt` lists the fixture in `GBL_OWNED_FIXTURE_NAMES`, passes `-DGBL_CONTROL_HLE_CPUSET_IMAGE` to the index generator in every non-local lane, and defines `GBL_RUNNER_TEST_AGB_HLE_PROFILE`.
- `cmake/GenerateFixtureIndex.cmake` conditionally appends `synthetic-control-hle-cpuset` (generic in-tree row, generated digest, default `local-only` / "no redistribution grant" license) and records it in `control_checks`.
- `tests/runner_test.c` adds `gbl_test_runner_hle_cpuset` (TAP count 44 -> 45): PASS + `guest-mailbox-pass` + `semantic.case_id==4801` + `bios_provider=="hle:cpuset"`, and the no-profile control stops `no-bios-swi`.
- `tests/gates/hle_runner.cmake` (new) asserts the same through the CLI plus `semantic.state=="pass"`, and the two controls (`no-bios-swi`, `unsupported-hle-swi`).
- `tests/core.cmake` registers `hle.runner.cpuset` (`gate,hle,integration,runner`); `tests/inventory/{ci,asan}.txt` carry the exact sorted rows.
- `tests/gates/timer0_guest.cmake` passes the HLE image into `run_fixture_index` so legacy/one-sided regenerations keep the `omitted optional inputs changed prior control rows` equality green.

## Verification

- `cmake --build build/ci --target runner_test gamebloke-run-control && ctest --test-dir build/ci -R '^runner\.unit$'` — 100% passed (new 45th case green).
- `cmake --build build/ci --target gamebloke-run-control && ctest --test-dir build/ci -R '^hle\.runner\.cpuset$'` — 100% passed.
- `ctest --test-dir build/local-timer0 -R '^timer0\.guest\.cli$'` — 100% passed after rebuilding both runners (initial failure was a stale `gamebloke-run` binary, not a source regression).
- ci configure succeeded with the new inventory row (configure-time inventory compare green).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Stale build artifact] Rebuilt `gamebloke-run` before trusting the timer0 trace-equality failure**
- **Found during:** Post-task verification
- **Issue:** `timer0.guest.cli` failed "production raw observation changed guest trace bytes" with guest_cycle 1 vs 8 on the first record — the production binary was stale relative to the freshly built control runner.
- **Fix:** Rebuilt `gamebloke-run` and `gamebloke-run-control`; the gate then passed.
- **Files modified:** none (build only)

## Threat Flags

None — the added surface is a generated owned C17 fixture, a read-only control-index row, and a CLI gate; no BIOS bytes, BIOS file, save access, or private content.

## Known Stubs

None.

## Self-Check: PASSED

- `tests/gates/hle_runner.cmake` exists.
- Commits `dda9411f` and `e1e3f120` are ancestors of HEAD.
