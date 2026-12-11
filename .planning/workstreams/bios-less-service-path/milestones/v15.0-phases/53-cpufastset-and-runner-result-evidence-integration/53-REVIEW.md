---
phase: 53-cpufastset-and-runner-result-evidence-integration
reviewed: 2026-12-10T15:04:09Z
depth: standard
files_reviewed: 18
files_reviewed_list:
  - CMakeLists.txt
  - cmake/GenerateFixtureIndex.cmake
  - contracts/hle-evidence.json
  - contracts/hle-services.json
  - docs/evidence-contract.md
  - docs/profile-agb-hle.md
  - include/gamebloke/gamebloke.h
  - runner/run.c
  - src/cpu.c
  - src/hle_services.h
  - tests/core.cmake
  - tests/cpu_test.c
  - tests/fixtures/instruction_image.c
  - tests/gates/hle_runner_cpufastset.cmake
  - tests/gates/runner_relocation.cmake
  - tests/gates/test_hle_parity.py
  - tests/inventory/ci.txt
  - tests/runner_test.c
findings:
  critical: 4
  warning: 1
  info: 6
  total: 11
  necessity: 1
status: issues_found
---

# Phase 53: Code Review Report

**Reviewed:** 2026-12-10T15:04:09Z
**Depth:** standard
**Files Reviewed:** 18
**Status:** issues_found

## Summary

The in-scope C implementation is semantically sound. `gbl_cpu_hle_plan_cpufastset`
uses its own decode (21-bit count, bit 24 fill, bit 26 ignored), rounds to
eight-word blocks, applies the documented guard and Z-flag terminal stop, and
advances `r0`/`r1` correctly; the executor writes through the existing
byte-lane projector and does not touch the CpuSet planner or executor. The
`agb` v16 profile, the mask-0 no-BIOS path, and CpuSet behavior are unchanged.
No BIOS bytes, save access, or unowned content were introduced. The targeted
tests (`cpu.hle.cpufastset`, `hle.runner.cpufastset`, `runner.relocation`,
`hle.lint`, `gates.hle.parity.unit`, `gates.hle.evidence.unit`) pass locally.

However, the phase does not leave the tree green. Running the project's gates
proves four regressions:

- `cmake --preset asan` (public CI `asan` job) fails at configure because
  `tests/inventory/asan.txt` was not updated for the two new tests.
- `gates.phase41.measure.unit` (public CI `build` job) fails because the new
  `gbl_cpu_stop_reason` value 27 was not added to `phase41_measure.CPU_STOP`.
- `hygiene.tree` (public CI `hygiene` job) fails on two lines of the phase's own
  `53-RESEARCH.md`.
- `timer0.guest.cli` (local-timer0 lane) fails because the new
  `synthetic-control-hle-cpufastset` control row changed the main control
  manifest while `timer0_guest.cmake`'s legacy-index comparison still omits it.

The remaining findings are quality/documentation gaps. `necessity` was assessed
per `$HOME/.claude/gsd-core/references/necessity-review.md`; one Info finding
carries the `Category: necessity` marker.

## Critical Issues

### CR-01: `asan` lane configure fails — new tests missing from `tests/inventory/asan.txt`

**File:** `tests/inventory/asan.txt:73,899`
**Issue:** Phase 53 registers `cpu.hle.cpufastset` and `hle.runner.cpufastset`
in `tests/core.cmake`, which is included by both the `ci` and `asan` lanes. Only
`tests/inventory/ci.txt` was updated. Configuring the asan preset fails the
configure-time inventory compare:

```text
CMake Error at cmake/InventoryCompare.cmake:57 (message):
  inventory: configure-mismatch (tests/inventory/asan.txt)
    registered but not listed: cpu.hle.cpufastset core,cpu,unit
    registered but not listed: hle.runner.cpufastset gate,hle,integration,runner
```

The public CI `asan` job runs `cmake --workflow --preset asan`, so this is a
required-check failure.
**Fix:** Add the two rows in sorted order:
`cpu.hle.cpufastset core,cpu,unit` after `cpu.hle` (line 73), and
`hle.runner.cpufastset gate,hle,integration,runner` before
`hle.runner.cpuset` (line 899).

### CR-02: `gates.phase41.measure.unit` fails — stop-reason table not extended

**File:** `tests/gates/phase41_measure.py:59-86`
**Issue:** `include/gamebloke/gamebloke.h` appends
`GBL_CPU_STOP_HLE_CPUFASTSET_GUARD = 27`, but the numeric stop-name mirror in
`tests/gates/phase41_measure.py` still ends at 26. The hermetic gate
`tests/gates/test_phase41_measure.py::test_cpu_stop_table_equals_header`
asserts the table equals the header enum and that the enum has 27 members; it
now sees 28:

```text
FAIL: test_cpu_stop_table_equals_header
AssertionError: 28 != 27
```

`gates.phase41.measure.unit` is in `tests/inventory/ci.txt`, so the CI `build`
job fails. The same map is used by `classify_sample`/`name_of`, so a real
measurement that hits stop 27 would be recorded as `unknown-27`.
**Fix:** Add `27: "GBL_CPU_STOP_HLE_CPUFASTSET_GUARD",` to `CPU_STOP` and
change the expected member count in `test_phase41_measure.py` from `27` to
`28`.

### CR-03: `timer0.guest.cli` fails — new control row breaks the legacy-index comparison

**File:** `tests/gates/timer0_guest.cmake:202-222,329`
**Issue:** `CMakeLists.txt` now passes
`-DGBL_CONTROL_HLE_CPUFASTSET_IMAGE` to the main fixture-index command, so
`${BIN}/generated/control/manifest.json` gains the
`synthetic-control-hle-cpufastset` row. `run_fixture_index()` in the timer0
gate builds its own "legacy" index from a fixed argument list that passes the
CpuSet image but not the CpuFastSet image. The comparison at line 328 therefore
sees one extra id in the current manifest and fails:

```text
CMake Error at tests/gates/timer0_guest.cmake:329 (message):
  timer0-guest: omitted optional inputs changed prior control rows
```

Reproduced by configuring/building the local-timer0 lane and running
`cmake -DSRC=... -DBIN=... -P tests/gates/timer0_guest.cmake`; adding the
missing `-DGBL_CONTROL_HLE_CPUFASTSET_IMAGE` to the `command_arguments` list
makes the gate pass. This is a regression in an existing project verification
lane, not a new-test gap.
**Fix:** Add
`"-DGBL_CONTROL_HLE_CPUFASTSET_IMAGE=${fixtures}/owned-hle-cpufastset.gba"`
next to the existing `GBL_CONTROL_HLE_CPUSET_IMAGE` argument in
`run_fixture_index`.

### CR-04: `hygiene.tree` fails on the phase's own research document

**File:** `.planning/workstreams/bios-less-service-path/phases/53-cpufastset-and-runner-result-evidence-integration/53-RESEARCH.md:87,221`
**Issue:** This file is outside the listed source scope, but the phase
introduced it and the public CI `hygiene` job (which always runs
`cmake --workflow --preset hygiene`) fails on it:

```text
hygiene: home-path: .../53-RESEARCH.md:87
hygiene: credential: .../53-RESEARCH.md:221
```

Line 87 contains an absolute home-directory path to the project's
`.claude/CLAUDE.md`. Line 221 (the stop-reason line that names
`hle-cpufastset-guard`) matches the credential-assignment heuristic (a
credential word, a colon, then 16+ characters), a false positive but still a
gate failure. `hygiene.tree` is in both the ci and hygiene
inventories.
**Fix:** Reword line 87 without an absolute home path (for example,
"the project `.claude/CLAUDE.md`") and reword line 221 (for example,
"new stop-reason string: hle-cpufastset-guard" or break the `token:`/value
pattern). Verify with `sh scripts/hygiene.sh --tree`.

## Warnings

### WR-01: New stop-reason token missing from the direct runner classifier matrix

**File:** `tests/runner_test.c:145-191`
**Issue:** Phase 53 adds the `hle-cpufastset-guard` classifier case in
`runner/run.c` and updates the instruction-stop table, but does not add the
matching row to `gbl_test_guest_stop_json_matrix`. That matrix is the direct
unit test for `gbl_runner_classify_guest_stop` and the project's established
place for a new stop token (the Phase 46 precedent added both new tokens there).
The token is covered indirectly by the instruction-table row, so this is a
coverage gap rather than a functional failure, but a future change to the
classifier could regress the direct path unnoticed.
**Fix:** Add
`{ GBL_EXCEPTION_NONE, GBL_CPU_STOP_HLE_CPUFASTSET_GUARD, "hle-cpufastset-guard", true },`
to the `cases[]` table and rerun `runner.unit`.

## Info

### IN-01: Unreachable `plan->count == 0` early return in the CpuFastSet executor

**File:** `src/cpu.c:5732-5737`
**Issue:** For CpuFastSet, a zero count is converted to
`GBL_CPU_UNIT_HLE_STOP` in `gbl_cpu_hle_plan_cpufastset` (line 2729), so the
executor is only reached for `kind == GBL_CPU_UNIT_HLE_SWI`, where
`plan->count` is the rounded count (`>= 8`). The early return is dead for this
planner (unlike CpuSet, where count 0 is a continuing no-op and the executor is
reached). The comment above it already states the count-0 case is a stop.
**Fix:** Remove the branch, or keep it only if it is made a shared
executor precondition documented as defensive.

### IN-02: Redundant null checks in the CpuFastSet executor (necessity)

**File:** `src/cpu.c:5728-5730`
**Category:** necessity
**Issue:** The only caller, `gbl_cpu_hle_swi_execute` (lines 5846-5848),
already returns `false` when `machine`, `unit`, or `time_preview` is NULL before
dispatching to this static function, so the guarded state cannot occur. This is
an impossible-state guard copied from the CpuSet executor.
**Fix:** Drop the three-way NULL check, or keep it as an explicit local
invariant if the project prefers defensive static-function preambles; record the
choice rather than duplicating the caller's contract.

### IN-03: Duplicated guard-base constant

**File:** `src/cpu.c:64`
**Issue:** `GBL_HLE_CPUFASTSET_GUARD_BASE` is a second definition of the same
`0x02000000` value as `GBL_HLE_CPUSET_GUARD_BASE` (line 48). Two constants for
one architectural boundary can drift independently.
**Fix:** Define one `GBL_HLE_GUARD_BASE` (or reuse the CpuSet constant) and
reference it from both planners.

### IN-04: "Rounded source span" wording is inaccurate for a fill

**File:** `contracts/hle-services.json:44`, `docs/profile-agb-hle.md:59-61`
**Issue:** The contract and narrative say the guard evaluates the "rounded
32-bit-wrapped source end", but for a fill the implementation checks
`source + 4` (one fixed word), not the rounded copy span. The behavior is
reasonable; the wording is not exact.
**Fix:** Say the guard evaluates the fixed source word for a fill and the
rounded copy span for a transfer, or state the rule as "source start and the
32-bit-wrapped source end of the bytes actually read".

### IN-05: Aligned-down source/destination policy is undocumented in the new contract

**File:** `contracts/hle-services.json:44-45`, `docs/profile-agb-hle.md:53-65`
**Issue:** The executor aligns both source and destination down to a 4-byte
boundary (`source_base`/`destination_base`, `src/cpu.c:5738-5740`). For an
unaligned destination, the first write can therefore land up to three bytes
*before* `r1`, which the contract's "up to seven words of destination overshoot"
does not describe. This mirrors the existing CpuSet project-selected alignment
policy, but the new CpuFastSet contract should record it so a consumer does not
treat the overshoot language as the complete write extent.
**Fix:** Add one sentence to the contract/profile: source and destination
addresses are aligned down to the 32-bit unit before the transfer, matching the
CpuSet project policy.

### IN-06: New CLI gate asserts only a few result fields

**File:** `tests/gates/hle_runner_cpufastset.cmake:76-84`
**Issue:** The happy path checks `status`, `reason`, `claim.bios_provider`,
`semantic.state`, and `semantic.case_id`, but does not assert
`claim.cart.rom_sha256`, the disputed-control `disputes`/`labels`, or run
`cmake/CheckResult.cmake` over the emitted document. A malformed result could
pass this gate as long as those five fields match. The existing CpuSet gate has
the same shape, so this is an inherited weakness rather than a new one.
**Fix:** Feed the captured JSON to `cmake/CheckResult.cmake` (as the
producer/checker tests do) or assert the claim digest and dispute disclosure
explicitly.

---

_Reviewed: 2026-12-10T15:04:09Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
