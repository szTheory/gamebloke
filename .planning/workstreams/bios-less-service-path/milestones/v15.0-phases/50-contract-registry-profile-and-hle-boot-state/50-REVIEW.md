---
phase: 50-contract-registry-profile-and-hle-boot-state
reviewed: 2026-12-10T07:44:04Z
depth: standard
files_reviewed: 27
files_reviewed_list:
  - cmake/CheckHleServices.cmake
  - cmake/CheckProfile.cmake
  - contracts/hle-evidence.json
  - contracts/hle-services.json
  - docs/profile-agb-hle.md
  - include/gamebloke/gamebloke.h
  - profiles/agb-hle.json
  - runner/run.c
  - runner/run.h
  - src/cpu.c
  - src/hle_services.h
  - src/machine.c
  - tests/core.cmake
  - tests/cpu_test.c
  - tests/gates.cmake
  - tests/gates/hle_case.cmake
  - tests/gates/hle_runner.cmake
  - tests/gates/phase41_measure.py
  - tests/gates/profile_case.cmake
  - tests/gates/runner_case.cmake
  - tests/gates/runner_relocation.cmake
  - tests/gates/test_hle_evidence.py
  - tests/gates/test_hle_parity.py
  - tests/gates/test_phase41_measure.py
  - tests/inventory/ci.txt
  - tests/inventory/hygiene.txt
  - tests/runner_test.c
findings:
  critical: 0
  warning: 0
  info: 3
  total: 3
  necessity: 0
status: issues_found
---

# Phase 50: Code Review Report (re-review after WR-01/WR-02 fixes)

**Reviewed:** 2026-12-10T07:44:04Z
**Depth:** standard
**Files Reviewed:** 27
**Status:** issues_found

## Summary

This is the re-review of the phase after the fixes for WR-01 and WR-02. Both
warnings are verified fixed at the source and by a regression test, and the
prior IN-01 is fixed as the WR-01 regression test. No critical or warning defect
remains. Three Info-level items remain: two carried forward unfixed from the
first review (IN-02, IN-03) and one documentation gap introduced by the WR-02
fix (IN-04).

Verification performed against the current tree (`build/ci` is current; the only
uncommitted files are this report and a `tests/gates/__pycache__/` directory):

- **WR-01 fixed.** `gbl_machine_apply_hle_boot_state`
  (`src/machine.c:5982-5989`) now writes all four bytes of the flag word
  (`0x03007FF8`-`0x03007FFB`) as well as the four handler-pointer bytes, matching
  the profile `bios_boot_state` zero policy. `test_hle_boot_state_apply`
  (`tests/cpu_test.c:17846-17891`) seeds all eight word bytes with `0xFF` before
  the apply and asserts every byte reads zero afterward, so the old two-byte
  clear would now fail. The selector assertion count moved 16 -> 17 and the
  group count matches the five `test_case` calls in the apply function.
- **WR-02 fixed (profile side).** `gbl__profile_hle_closure`
  (`cmake/CheckProfile.cmake:3534-3545`) reports `bad-hle-service` for a repeated
  `bios_provider` token. The grammar still accepts duplicates
  (`cmake/CheckContract.cmake:114-117`), and the `bad_hle_service` control now
  pins the duplicate-provider case (`tests/gates/profile_case.cmake:2330-2338`).
- **WR-02 fixed (runner side).** `gbl_runner_execute`
  (`runner/run.c:2447-2455`) maps `GBL_RUNNER_HLE_PROVIDER_TOO_MANY` to its own
  `too-many-hle-services` refusal code, and `hle.runner.cpuset` pins a 7-token,
  all-registered provider as that refusal (`tests/gates/hle_runner.cmake:109-119`).
  The parser comment now states that the cap counts raw tokens.
- **Tests run:** `cpu.boot_state`, `cpu.hle`, `hle.runner.cpuset`,
  `hle.nc.*`, `hle.pos.copy`, `profile.lint`, `profile.lint.agb-hle`,
  `profile.nc.bad_hle_service`, `profile.nc.bad_bios_boot_state`,
  `profile.pos.agb_hle`, `runner.profile`, `runner.profile.refusal`,
  `runner.relocation*`, `inventory.junit`, `gates.hle.parity.unit`,
  `gates.hle.evidence.unit`, `gates.phase41.measure.unit` -- all pass
  (`runner.relocation_admitted` and `diagnostics.execute` skip on their fixture
  requirement, unchanged from before).

No new bug, security issue, or regression was found in either fix. I read
`$HOME/.claude/gsd-core/references/necessity-review.md`; the duplicate-provider
branch and the `TOO_MANY` mapping are reachable (the grammar admits duplicates
and the runner API can receive a non-linted profile), so neither is an
impossible-state guard and the frontmatter `necessity:` count is 0.

## Info

### IN-02: Registry `irq` handler fields are still unpinned and uncross-checked

**File:** `contracts/hle-services.json:98-99`, `cmake/CheckHleServices.cmake:229-285`, `tests/gates/test_hle_parity.py:48-55,261-314`
**Issue:** Carried forward from the first review, still valid. The `irq` entry's
`handler_pointer` (`0x03007FFC`) and `zero_handler_policy`
(`no-handler-installed-named-stop; never jump to 0x0`) are the registry's copy of
the boot-state contract, but `gbl_hle_services_read` never reads or validates
either field, and `check_boot_state_parity` only compares the `GBL_HLE_BOOT_*`
constants to the profile. A change to the registry's `irq.handler_pointer` or
`irq.zero_handler_policy` would pass every gate. The two authorities agree
today, so this is drift risk, not a present defect.
**Fix:** Pin both `irq` fields in `cmake/CheckHleServices.cmake` (extend
`GBL_PIN_HLE_ROWS`/`gbl__hle_pin_row` with the handler pointer and policy, or add
a dedicated pin), and add a parity assertion in `tests/gates/test_hle_parity.py`
that the registry `irq.handler_pointer` equals
`profiles/agb-hle.json bios_boot_state.handler_pointer_address` and that
`irq.zero_handler_policy` equals `bios_boot_state.zero_handler_policy`.

### IN-03: Runner token cap is a hard-coded duplicate of the registry size

**File:** `runner/run.c:15`
**Issue:** Carried forward from the first review, still valid.
`GBL_RUNNER_HLE_PROVIDER_MAX_TOKENS = 6u` is manually kept equal to the
six-service registry. Adding a seventh service requires bumping this constant in
the same change; nothing at the point of adding a service enforces the coupling.
The `hle.runner.cpuset` gate would fail indirectly once `profiles/agb-hle.json`
grows a seventh token (it expects a PASS), but the failure would surface as a
confusing `too-many-hle-services` refusal rather than as a cap-drift finding.
**Fix:** Derive the cap from `GBL_HLE_SERVICE_TABLE` (e.g. a counter enum over the
`X(` rows) or add a parity assertion in `tests/gates/test_hle_parity.py` that
`GBL_RUNNER_HLE_PROVIDER_MAX_TOKENS` equals the table row count.

### IN-04: `bad-hle-service` reason-code header omits the new duplicate-provider cause

**File:** `cmake/CheckProfile.cmake:29-32`
**Issue:** The WR-02 fix added a repeated `bios_provider` token as a
`bad-hle-service` cause, but the header's canonical reason-code description still
reads "hle.services is missing, not an array, empty, duplicate, or unknown to
contracts/hle-services.json, or does not exactly match the hle: names in a
grammar-valid bios_provider". A duplicate provider token's *set* does match, so
the description no longer lists every condition the code reports. The grammar
comment in `cmake/CheckContract.cmake` was updated; this header was not.
**Fix:** Add the duplicate-provider cause to the `bad-hle-service` line, e.g.
"...or a repeated name in a grammar-valid `bios_provider`...".

---

_Reviewed: 2026-12-10T07:44:04Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
