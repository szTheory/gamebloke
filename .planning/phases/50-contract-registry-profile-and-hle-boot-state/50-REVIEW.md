---
phase: 50-contract-registry-profile-and-hle-boot-state
reviewed: 2026-12-10T07:29:22Z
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
  warning: 2
  info: 3
  total: 5
  necessity: 0
status: issues_found
---

# Phase 50: Code Review Report

**Reviewed:** 2026-12-10T07:29:22Z
**Depth:** standard
**Files Reviewed:** 27
**Status:** issues_found

## Summary

Phase 50 closes the HLE service registry at six services, adds the bounded
provider parser and the named `hle-service-not-implemented` stop, bumps
`agb-hle` to v2 with a `bios_boot_state`, and adds the explicit boot-state apply
seam. I read all 27 scoped files, traced the runner parser through
`gbl_runner_hle_mask_from_provider` into `gbl_machine_set_hle_services` and
`gbl_machine_apply_hle_boot_state`, traced the SWI dispatcher through the
registry table, and ran the affected C, CMake, and Python gates locally (all
pass, including `cpu.boot_state`, `cpu.hle`, `hle.runner.cpuset`,
`gates.hle.parity.unit`, `profile.lint.agb-hle`, `runner.profile*`,
`runner.relocation*`, and the three Python gate modules: 133 tests OK).

The `agb` v16 profile, its SHA-256 pin, and the mask-0 path are unchanged, and
the mask-0 differential trace control confirms it. No critical defect was found.
Two real defects remain: the boot-state apply does not actually clear the full
32-bit flag word it claims to clear, and the profile validator and the runner
disagree about duplicate provider tokens, so a profile that lints cleanly can be
refused at run time with a misleading reason.

I read `$HOME/.claude/gsd-core/references/necessity-review.md`; no qualifying
necessity finding was identified (the defensive parser branches and the
`hle-boot-state-refused`/`hle-service-mask-refused` paths are trust-boundary or
defense-in-depth checks, not guards against an impossible state), so the
frontmatter `necessity:` count is 0.

## Warnings

### WR-01: Boot-state apply clears only half of the 32-bit flag word

**File:** `src/machine.c:5980-5981`
**Issue:** `gbl_machine_apply_hle_boot_state` is documented (profile
`bios_boot_state.flag_word_address = 0x03007FF8`, `flag_word_value = 0`, and
`50-06-SUMMARY.md` "zeroes IWRAM `0x03007FF8`-`0x03007FFF`") as zeroing the
32-bit flag word at `0x03007FF8` and the 32-bit handler pointer at `0x03007FFC`.
It writes `iwram[0x7FF8]` and `iwram[0x7FF9]` only, leaving `iwram[0x7FFA]` and
`iwram[0x7FFB]` untouched, while correctly writing all four bytes
`0x7FFC`-`0x7FFF` for the handler pointer. The guard (`retired_instructions == 0`
and `master_cycles == 0`) does not establish that IWRAM is zero, so the
postcondition is not enforced by the function itself. This is reproducible with
a direct API call (not just reasoning): seed the four flag-word bytes, call the
apply, and the word reads `0xBBAA0000`, not `0`:

```
apply=0
flag_word=00 00 AA BB
handler=00 00 00 00
```

The current runner path is masked because `gbl_load_rom` calls
`gbl_machine_reset`, which zeroes IWRAM first, so this is not guest-observable
today; it becomes observable as soon as the "reapply after every reset" adapter
applies the state to a reset path that does not clear IWRAM.
**Fix:**
```c
/* 32-bit flag word at 0x03007FF8 and 32-bit handler pointer at 0x03007FFC. */
machine->iwram[0x7FF8] = 0u;
machine->iwram[0x7FF9] = 0u;
machine->iwram[0x7FFA] = 0u;
machine->iwram[0x7FFB] = 0u;
```
or write the whole `0x7FF8`-`0x7FFF` span in a loop.

### WR-02: Profile lint accepts duplicate provider tokens the runner refuses as `TOO_MANY`

**File:** `cmake/CheckProfile.cmake:3510-3521` (set comparison), `runner/run.c:546-547` (token cap), `runner/run.c:2442-2446` (status mapping)
**Issue:** `gbl__profile_hle_same_set` removes duplicates before comparing the
provider names to `hle.services`, and `gbl_bios_provider_valid` allows duplicate
tokens, so a provider such as
`hle:cpuset,cpuset,cpufastset,halt,intrwait,vblankintrwait,irq` passes
`profile.lint` (verified locally: `profile: ok (agb v2, ...)`). The runner counts
raw tokens, so the same provider is 7 tokens and returns
`GBL_RUNNER_HLE_PROVIDER_TOO_MANY`; `gbl_runner_execute` then reports it as
`unknown-hle-service`, which is false — every name is registered. The parser's
own comment ("Duplicate tokens are idempotent") also does not hold once the
duplicate pushes the list past the cap.
**Fix:** Reject duplicate provider tokens in `gbl__profile_hle_closure` (e.g.,
compare the raw token count to the de-duplicated set, or report a
`bad-hle-service` finding for a repeated name), and give `TOO_MANY` its own
runner refusal code (for example `too-many-hle-services`) instead of folding it
into `unknown-hle-service`.

## Info

### IN-01: `cpu.boot_state` cannot detect the incomplete flag-word clear

**File:** `tests/cpu_test.c:17845-17883`
**Issue:** `test_hle_boot_state_apply` loads a fresh machine (IWRAM already zero)
and then peeks only `GBL_HLE_BOOT_FLAG_WORD_ADDRESS`/`+1` and
`GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS`/`+1`, so it passes whether or not the
apply writes anything, and it never checks the upper two bytes of either 32-bit
word. This is why WR-01 is not caught.
**Fix:** Write `0xFF` to IWRAM `0x7FF8`-`0x7FFF` before calling the apply, then
peek four bytes per word and assert all eight are zero (and assert the SP
registers separately).

### IN-02: Registry `irq` handler fields are not pinned or cross-checked

**File:** `contracts/hle-services.json:98-99`, `cmake/CheckHleServices.cmake:55-61`
**Issue:** The `irq` entry's `handler_pointer` (`0x03007FFC`) and
`zero_handler_policy` are never validated by `gbl_hle_services_read` and are not
compared to the profile's `bios_boot_state.handler_pointer_address` /
`zero_handler_policy` by `test_hle_parity.py`. The two authorities currently
agree, but a drift in the registry's IRQ contract would pass every gate.
**Fix:** Pin both `irq` fields in `GBL_PIN_HLE_ROWS` (or a dedicated pin) and add
a boot-state parity assertion that the registry `irq` values equal the profile
`bios_boot_state` values.

### IN-03: Runner token cap is a hard-coded duplicate of the registry size

**File:** `runner/run.c:15`
**Issue:** `GBL_RUNNER_HLE_PROVIDER_MAX_TOKENS = 6u` is manually kept equal to
the six-service registry. Adding a seventh service in a later phase would make a
valid seven-token provider return `TOO_MANY` with no gate failing at the point
the service is added; the parity gate pins per-service mask bits but not this
cap.
**Fix:** Derive the cap from `GBL_HLE_SERVICE_TABLE` (e.g., an enum that counts
the `X(` rows) or add a parity assertion that the cap equals the table row
count.

---

_Reviewed: 2026-12-10T07:29:22Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
