---
phase: 45-authority-service-identity-and-profile-contract
reviewed: 2026-12-09T05:50:14Z
depth: standard
files_reviewed: 22
files_reviewed_list:
  - tests/gates/phase45_records.py
  - tests/gates/test_phase45_records.py
  - tests/ci_gates.cmake
  - tests/gates.cmake
  - tests/core.cmake
  - tests/inventory/ci.txt
  - tests/inventory/hygiene.txt
  - tests/inventory/asan.txt
  - contracts/hle-services.json
  - profiles/agb-hle.json
  - docs/profile-agb-hle.md
  - cmake/CheckProfile.cmake
  - cmake/CheckHleServices.cmake
  - cmake/CheckContract.cmake
  - tests/gates/hle_case.cmake
  - tests/gates/profile_case.cmake
  - runner/run.h
  - runner/main.c
  - runner/run.c
  - runner/result.c
  - tests/gates/runner_case.cmake
  - tests/runner_test.c
findings:
  critical: 1
  warning: 7
  info: 3
  total: 11
  necessity: 1
status: issues_found
---

# Phase 45: Code Review Report

**Reviewed:** 2026-12-09T05:50:14Z
**Depth:** standard
**Files Reviewed:** 22
**Status:** issues_found

## Summary

The phase adds a closed HLE registry (`contracts/hle-services.json`), an opt-in `agb-hle` profile with a `contract_version` fallback, a `bad-hle-service` profile-time closure, a hermetic record gate for the G4 decision and SWI 0x0B identity, and a bounded runner `--profile` reader that emits `claim.bios_provider` with three stable refusals.

I ran the production validators and gates directly: `profile.lint`, `profile.lint.agb-hle`, `hle.lint`, every `hle.*` control, the `agb_hle` / `bad_hle_service` profile controls, `runner.unit` (42/42, including the new profile reader test), and `runner.profile` / `runner.profile.refusal` all pass. No-flag runner output is byte-identical to a run with a `"bios_provider":"none"` profile (verified with `cmp`). The C profile scanner is memory-safe and its refusal mapping matches the locked `profile-missing` / `profile-unreadable` / `bad-bios-provider` contract.

The substantive problems are gate effectiveness and cross-tool consistency rather than runtime crashes: the records gate never runs on a `.planning/`-only pull request (the exact change class it guards); the HLE evidence-ceiling polarity check is bypassable and over-strict; the runner's provider grammar is not the exact mirror it claims to be (a profile that passes `profile.lint.agb-hle` can be refused); the `bad-hle-service` closure skips `hle.services` shape validation for non-`hle:` providers; the `agb-hle` narrative claims current HLE execution that does not exist until Phase 46; and the new `contract_version` / HLE prose is not synchronized with the authority. The identity record gate also fails to pin three structured frontmatter values.

## Critical Issues

### CR-01: The Phase 45 record gate never runs on `.planning/`-only pull requests

**File:** `tests/ci_gates.cmake:204-210` (inside `if(GBL_LANE STREQUAL "ci")` opened at line 31); `.github/workflows/ci.yml` `build`/`asan` jobs; `scripts/classify-changes.sh`
**Issue:** The gate exists to keep the two tracked `.planning/` records honest (`45-G4-DECISION.md`, `45-SWI-0B-IDENTITY.md`), but it is registered only in the `ci` lane. `scripts/classify-changes.sh` prints `heavy=false` when every changed path is under `.planning/`, and the `build` and `asan` jobs (the only jobs that run the `ci` preset) are skipped in that case (`if: needs.changes.outputs.heavy == 'true'`). The `hygiene` job still runs, but the phase45 registration is behind the `ci` guard, and the hygiene test preset filter (`^(hygiene|signature|manifest|pins)$`) excludes it. I confirmed `ctest --test-dir build/hygiene -N` contains zero `gates.phase45` tests. A pull request that only weakens or overclaims the G4 decision or the SWI identity record therefore merges with `CI required` green without the gate ever running.
**Fix:** Make the gate hygiene-safe and register it above the `ci` guard, adding `gates.phase45.records.unit` to `tests/inventory/hygiene.txt`. The hygiene lane has no Python guarantee today (per the note at `tests/ci_gates.cmake:168-170`), so either guarantee `python3` in the hygiene lane or reimplement the check in CMake/shell. Add a control that proves a `.planning/`-only change still runs the gate.

## Warnings

### WR-01: HLE evidence-ceiling polarity check is both bypassable and over-strict

**File:** `cmake/CheckHleServices.cmake:91-104`
**Issue:** The primary-source rule (`"primary[- ]source"`) rejects any occurrence, so a safe ceiling such as `secondary-source-qualified identity; no primary-source claim` is reported as a primary-source claim. The Nintendo-equivalence rule accepts any `(no|not|never|without) ... equivalen` elsewhere in the string, so a ceiling that actually asserts equivalence passes if it also contains an unrelated negation: `Nintendo BIOS equivalence; not equivalent to a project stub` validates as `hle: ok`. I reproduced both with temporary registry copies.
**Fix:** Match negation to the specific claim (e.g., require the negation to directly precede the equivalence phrase and reject any unnegated occurrence), or pin the exact allowed `evidence_ceiling` text / add an explicit structured polarity field. Add controls for both the crafted-equivalence bypass and the safe negated primary-source phrase.

### WR-02: The runner provider grammar is not the claimed exact mirror of the CMake oracle

**File:** `runner/run.c:239, 444, 485, 791` and `runner/run.h:15`
**Issue:** `gbl_runner_bios_provider_valid` claims to mirror `gbl_bios_provider_valid` exactly, but the reader caps the provider at `GBL_RUNNER_BIOS_PROVIDER_CAPACITY` (255 stored bytes). The CMake grammar and the `bad-hle-service` closure have no length cap, and the grammar allows duplicate `hle:` names. A grammar-valid, closure-valid profile such as `hle:cpuset` repeated 40 times (283 bytes) passes `profile.lint` (verified with `-DGBL_PROFILE_REQUIRED_FIELDS_ONLY=ON -DHLE=...`) but `gamebloke-run --profile` refuses it as `bad-bios-provider` (verified). The scanner is also intentionally stricter than the strict loader in other ways (raw tabs in skipped strings, escaped/nested provider keys), so a gate-valid profile can be refused at runtime.
**Fix:** Enforce the same provider length cap (and any other intentional strictness) in `gbl_bios_provider_valid` / the profile validator so `profile.lint` and the runner accept the same language, or raise/document the runner cap and add a control proving a gate-valid profile is accepted by the runner.

### WR-03: `bad-hle-service` skips `hle.services` shape validation for non-`hle:` providers

**File:** `cmake/CheckProfile.cmake:3368-3414`
**Issue:** `gbl__profile_hle_closure` validates `hle.services` only while reading an array; when `bios_provider` is not `hle:` it returns early unless a non-empty service list was parsed. Consequently a profile with `"bios_provider":"none"` and `"hle":{"services":"cpuset"}` (string, not array) or `"hle":{"services":[]}` (empty array) passes `-DGBL_PROFILE_REQUIRED_FIELDS_ONLY=ON` with no finding, contradicting the documented reason code that `bad-hle-service` covers a missing, non-array, or empty `hle.services`. I reproduced all three cases.
**Fix:** Validate the `hle` object shape (presence/type/emptiness of `services`) before the provider-type early return, independent of the provider form; add `bad_hle_service` controls for `none` + malformed/empty `hle.services`.

### WR-04: The `agb-hle` narrative claims current HLE execution that does not exist

**File:** `docs/profile-agb-hle.md:43-44`
**Issue:** The document says "This profile selects `hle:cpuset`, so execution uses the named authored HLE service instead of a BIOS." There is no HLE dispatch or `cpuset` execution code in `src/`, `include/`, or `adapters/` (grep for `cpuset`/`hle` finds nothing), and `45-CONTEXT.md:14` and `:162` state that HLE dispatch is Phase 46. The same document still records `cpu_policy.bios_none_stop: after-entry-before-vector-fetch` and "no attached ... BIOS handler executes", so the narrative is internally inconsistent and overstates current capability.
**Fix:** Reword to "selects/declares `hle:cpuset`" and state explicitly that dispatch is not implemented until Phase 46 (or move the claim into a future-capability section).

### WR-05: The new `contract_version` and HLE prose are not synchronized with the authority

**File:** `docs/profile-agb-hle.md:20-21, 52-53`; `cmake/CheckProfile.cmake` doc sync
**Issue:** The document says "a check compares the two, so a change to the unmodeled list or the version must be made in both files together", but the validator only synchronizes `profile_version`. I changed `contract_version: 16` to `15` in the narrative and changed "names `cpuset`" to "names `other`"; both still pass the full `profile.lint.agb-hle` gate. The authority and its narrative can therefore drift on exactly the fields this phase added.
**Fix:** Add a doc-sync check for `contract_version` and the `hle.services` names (or a pinned HLE paragraph), and add a control that mutates each and requires a finding.

### WR-06: The identity record gate does not pin `swi_thumb`, `swi_arm`, or `status` values

**File:** `tests/gates/phase45_records.py:52-59`
**Issue:** `IDENTITY_KEYS` requires `swi_thumb`, `swi_arm`, and `status`, but `IDENTITY_FRONTMATTER` pins only `schema`, `service`, `identity_basis`, and `primary_source`. I changed `swi_arm: 0x0B0000` to `swi_arm: 0x0B` (the materially wrong low-byte form the record explicitly says is not the same service) and `check_identity` returned no findings. The prose phrases still pin the values indirectly, but the machine-readable frontmatter can drift while the gate stays green.
**Fix:** Add the expected `swi_thumb: 0x0B`, `swi_arm: 0x0B0000`, and `status: recorded` pairs to `IDENTITY_FRONTMATTER`, and add a unit test that mutates each value.

### WR-07: Impossible-state guard — internal parameter validation in `gbl_runner_read_profile`

**File:** `runner/run.c:734-745`
**Category:** necessity
**Issue:** `gbl_runner_read_profile` is `static` and has exactly one call site (`runner/run.c:1759`), which passes a non-NULL stack array and `sizeof provider` (256). The `provider_out == NULL || provider_capacity == 0` branch therefore cannot execute. (The `path == NULL` / empty-path checks are a separate trust-boundary guard and are not part of this finding.)
**Fix:** Drop the internal `provider_out`/capacity guard, or convert it to an assertion/comment if the function is intended to become non-static.

## Info

### IN-01: The hygiene workflow filter excludes the new HLE/profile tests

**File:** `CMakePresets.json:119-125`; `tests/inventory/hygiene.txt`; `tests/gates.cmake`
**Issue:** `hle.lint`, the `hle.nc.*` controls, and `profile.lint.agb-hle` are registered in the hygiene build and listed in `hygiene.txt`, but the hygiene test preset filters to `^(hygiene|signature|manifest|pins)$`, so `cmake --workflow --preset hygiene` runs none of them. They do run in the `ci` lane, so coverage exists on heavy pull requests; this matches the existing pattern for `contract`/`json`/`fetch`, so it is not a phase regression, but the phase summary's "hygiene lane" claim only holds for a raw `ctest --test-dir build/hygiene` invocation.
**Fix:** If the hygiene lane is meant to run these, widen the hygiene test preset filter (and add a post/inventory step); otherwise state that the gate is ci-only.

### IN-02: Policy-version diagnostics name `profile_version` when the value came from `contract_version`

**File:** `cmake/CheckProfile.cmake:1126-1129, 1221-1227, 1504-1510, 1579-1592`
**Issue:** `gbl__profile_policy_version` prefers `contract_version`, but the four minimum-version findings still say "profile_version: expected N or later". For `agb-hle` (profile_version 1, contract_version 16) a failure would name the wrong field and the wrong number, making the diagnostic misleading.
**Fix:** Report the field actually used (e.g., "contract_version ..."), or include both values in the message.

### IN-03: The runner scanner accepts invalid JSON escapes in skipped values

**File:** `runner/run.c:411-452, 712`
**Issue:** When skipping non-provider strings the scanner treats `\` plus any next byte as a two-byte escape, so `{"x":"\q","bios_provider":"none"}` is accepted even though the strict loader rejects it. Only the provider string is interpreted, so the claim is still safe, but the runner and `profile.lint` disagree on what is a valid profile document.
**Fix:** Either validate the escape set while skipping (matching the strict loader) or document the scanner's leniency and add a control that pins it.

---

_Reviewed: 2026-12-09T05:50:14Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
