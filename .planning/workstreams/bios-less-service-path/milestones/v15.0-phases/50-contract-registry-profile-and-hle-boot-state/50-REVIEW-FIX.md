---
phase: 50-contract-registry-profile-and-hle-boot-state
fixed_at: 2026-12-10T07:36:26Z
review_path: .planning/phases/50-contract-registry-profile-and-hle-boot-state/50-REVIEW.md
iteration: 1
findings_in_scope: 2
fixed: 2
skipped: 0
status: all_fixed
---

# Phase 50: Code Review Fix Report

**Fixed at:** 2026-12-10T07:36:26Z
**Source review:** `.planning/phases/50-contract-registry-profile-and-hle-boot-state/50-REVIEW.md`
**Iteration:** 1

**Summary:**
- Findings in scope: 2
- Fixed: 2
- Skipped: 0

## Fixed Issues

### WR-01: Boot-state apply clears only half of the 32-bit flag word

**Status:** fixed: requires human verification (logic/state fix; covered by a new seeded-byte regression test)
**Files modified:** `src/machine.c`, `tests/cpu_test.c`
**Commit:** `e1194f55`
**Applied fix:** `gbl_machine_apply_hle_boot_state` now writes all four bytes of
the flag word (`0x03007FF8`-`0x03007FFB`), matching the existing four-byte
handler-pointer clear. The `cpu.boot_state` test (IN-01) now seeds all eight
bytes of both words with `0xFF` before calling the apply and asserts every byte
reads zero afterward, so a partial clear fails instead of passing on a fresh
zeroed IWRAM.

### WR-02: Profile lint accepts duplicate provider tokens the runner refuses as `TOO_MANY`

**Status:** fixed
**Files modified:** `cmake/CheckProfile.cmake`, `cmake/CheckContract.cmake`, `runner/run.c`, `tests/gates/profile_case.cmake`, `tests/gates/hle_runner.cmake`
**Commits:** `bdbd6af5` (profile lint), `c74b7d6c` (runner refusal code)
**Applied fix:** `gbl__profile_hle_closure` now reports `bad-hle-service` for a
repeated `bios_provider` token, so the profile lint and the runner agree about
duplicates. The runner maps `GBL_RUNNER_HLE_PROVIDER_TOO_MANY` to its own
`too-many-hle-services` refusal code instead of the false
`unknown-hle-service`. The parser cap comment now states that the cap counts raw
tokens. The `bad_hle_service` profile control pins the duplicate-provider
finding, and `hle.runner.cpuset` pins a 7-token all-registered provider as a
`too-many-hle-services` refusal. The grammar comment in `CheckContract.cmake`
now records that a duplicate is grammar-valid but refused by the registry
closure.

## Skipped Issues

None.

## Out-of-Scope Change

### IN-01: `cpu.boot_state` cannot detect the incomplete flag-word clear

Applied as the regression test for WR-01 (same commit `e1194f55`). Not counted
as an in-scope finding for this `critical_warning` run. The selector assertion
count moved from 16 to 17.

## Verification

Gates ran in the main checkout (`.planning/config.json` sets
`workflow.use_worktrees: false`), so the results are reproducible from this
tree. `build/ci` was already configured; only the affected targets were rebuilt.

- `cmake --build build/ci --target cpu_test` and `./build/ci/cpu_test boot_state`
  — PASS, 17/17 TAP assertions.
- `cmake --build build/ci --target gamebloke-run-control` — PASS.
- `ctest --test-dir build/ci -R '^(cpu\.boot_state|cpu\.hle|hle\.runner\.cpuset|profile\.lint\.agb-hle|profile\.nc\.bad_hle_service|profile\.pos\.agb_hle|runner\.unit|runner\.profile|runner\.profile\.refusal|gates\.hle\.parity\.unit)$' --output-on-failure`
  — 20/20 passed.
- Manual duplicate-provider control: a copy of `profiles/agb-hle.json` with
  `bios_provider` set to `hle:cpuset,cpuset,cpufastset,halt,intrwait,vblankintrwait,irq`
  now fails with exactly `profile: bad-hle-service: bios_provider: duplicate "cpuset"`
  (one finding).

The `agb` v16 profile, its SHA-256 pin, and the mask-0 runner path are
unchanged; no profile or contract data files were modified.

---

_Fixed: 2026-12-10T07:36:26Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
