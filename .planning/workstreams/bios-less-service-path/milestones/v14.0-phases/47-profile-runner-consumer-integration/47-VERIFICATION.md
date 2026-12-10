---
phase: 47-profile-runner-consumer-integration
verified: 2026-12-09T23:43:16Z
status: passed
score: 9/9 must-haves verified
covered_files:
  - ".planning/workstreams/bios-less-service-path/phases/47-profile-runner-consumer-integration/47-01-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/47-profile-runner-consumer-integration/47-01-SUMMARY.md"
  - ".planning/workstreams/bios-less-service-path/phases/47-profile-runner-consumer-integration/47-02-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/47-profile-runner-consumer-integration/47-02-SUMMARY.md"
  - ".planning/workstreams/bios-less-service-path/phases/47-profile-runner-consumer-integration/47-03-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/47-profile-runner-consumer-integration/47-03-SUMMARY.md"
  - "CMakeLists.txt"
  - "cmake/GenerateFixtureIndex.cmake"
  - "contracts/hle-evidence.json"
  - "profiles/agb-hle.json"
  - "profiles/agb.json"
  - "tests/ci_gates.cmake"
  - "tests/core.cmake"
  - "tests/fixtures/instruction_image.c"
  - "tests/gates/hle_runner.cmake"
  - "tests/gates/libretro_package.cmake"
  - "tests/gates/runner_relocation.cmake"
  - "tests/gates/test_hle_evidence.py"
  - "tests/gates/timer0_guest.cmake"
  - "tests/inventory/asan.txt"
  - "tests/inventory/ci.txt"
  - "tests/inventory/hygiene.txt"
  - "tests/runner_test.c"
covered_digest: "v4:sha256:11522510f0ba4f6662ecddaa43ba443d377fd34a3378a9b902e87774fcf5a8ae"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 47: Profile/Runner/Consumer Integration Verification Report

**Phase Goal:** An owned synthetic HLE-SWI ROM exercises dispatch and CpuSet through the real runner under `agb-hle`, and an installed-consumer/relocation gate proves the profile and its claim survive install — all in public CI using only owned synthetic content, with the `agb` v16 pins unchanged.
**Verified:** 2026-12-09T23:43:16Z
**Status:** passed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| #   | Truth   | Status     | Evidence       |
| --- | ------- | ---------- | -------------- |
| 1   | Generated `owned-hle-cpuset.gba` (ARM `EF0B0000`, 32-bit copy + 32-bit fill, in-guest verification, five-word PASS mailbox case 4801) runs through the real runner reporting `status=PASS`, `reason=guest-mailbox-pass`, `semantic.state=pass`, `semantic.case_id=4801`, `claim.bios_provider=hle:cpuset` | ✓ VERIFIED | Decoded ROM: SWI `EF0B0000` at 0x144/0x154, mailbox literals magic `0x47424C4B`/version 1/state 2/case `0x12C1`=4801/completion `0x434F4D50`, data words 0x55667788/0x11223344. Direct CLI run returned the exact PASS contract; `runner.unit` and `hle.runner.cpuset` pass. |
| 2   | The same ROM with no HLE profile stops at `no-bios-swi` (no mailbox PASS); `owned-arm-swi.gba` under `agb-hle` stops at `unsupported-hle-swi` | ✓ VERIFIED | Direct CLI runs: no-profile -> `GUEST_STOP`/`no-bios-swi`, `bios_provider=none`, `semantic.state=absent`; unsupported-SWI ROM under `agb-hle` -> `GUEST_STOP`/`unsupported-hle-swi`. Both asserted by `hle.runner.cpuset` (passed) and `runner.unit` (passed). |
| 3   | Control index records `synthetic-control-hle-cpuset` with generated digest under `permitted_use=[local-only]` and the synthetic-control license; `hle.runner.cpuset` is registered in ci and asan with sorted label `gate,hle,integration,runner` | ✓ VERIFIED | `build/ci/generated/control/manifest.json` row: `kind=in-tree`, `path=generated/fixtures/owned-hle-cpuset.gba`, `sha256=ce63de…ecf8b`, SPDX `LicenseRef-Gamebloke-Synthetic-Control` + "no redistribution grant", `permitted_use=[local-only]`, `bios_requirement=none`. Registration `tests/core.cmake:109-114`; exact sorted rows in `ci.txt:1004` and `asan.txt:896`. |
| 4   | `cmake --install` places `share/gamebloke/profiles/agb-hle.json` beside `bin/gamebloke-run` in the default component; both exact-layout gates assert that two-file layout | ✓ VERIFIED | `CMakeLists.txt:635-636` default-component `install(FILES ...)`. Manual install to a temp prefix produced exactly the two files. `runner_relocation.cmake:53-54` and `libretro_package.cmake:114-118` assert `bin/gamebloke-run;share/gamebloke/profiles/agb-hle.json`; both gates passed. |
| 5   | Relocated installed runner, pointed at the relocated profile via `--profile`, reads it and reports `claim.bios_provider=hle:cpuset`, `semantic.state=pass`, `semantic.case_id=4801` (with `GUEST_STOP`/`unregistered-content` shape) | ✓ VERIFIED | Manual relocated run from `/tmp`: `{"status":"GUEST_STOP","reason":"unregistered-content","provider":"hle:cpuset","semantic":{"state":"pass","case_id":"4801"}}`. `runner.relocation` gate passed with `gbl_check_relocation_hle` invoked in clean+admitted branches. |
| 6   | Installed profile bytes are SHA-256-identical to `profiles/agb-hle.json`; a `--profile` at a missing path refuses `profile-missing` (no guest run) | ✓ VERIFIED | `shasum` of source and installed profile both `abbd4673…0135e`. Missing-profile run returned `{"status":"REFUSED","reason":"profile-missing","ran":false,"termination":"refused-before-run"}`. Gate asserts SHA equality and the unrun/refused state (`runner_relocation.cmake:407-416, 499-522`). |
| 7   | `contracts/hle-evidence.json` (schema `gamebloke.hle-evidence/1`) lists the HLE check ids, and `gates.hle.evidence.unit` reconciles it against `tests/inventory/ci.txt` so a dropped check fails | ✓ VERIFIED | Manifest carries the 8-id `checks` list; gate forward+reverse reconciles against ci.txt. `test_hle_evidence` 15/15 OK including `test_dropped_check_fails` and `test_unknown_check_fails`; gate passed in ci and hygiene. |
| 8   | Gate pins `profiles/agb.json` at profile_version 16 and SHA-256 `13173b…fd12d`, and `agb-hle.json` at version 1 / contract_version 16 / `bios_provider: hle:cpuset` against the live files | ✓ VERIFIED | `shasum -a 256 profiles/agb.json` = `13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d`; `agb-hle.json` has profile_version 1, contract_version 16, bios_provider `hle:cpuset`. `check_evidence` recomputes the live digest/versions; negatives `test_changed_digest_fails`, `test_agb_version_drift_fails`, `test_agb_hle_provider_drift_fails` pass. |
| 9   | `gates.hle.evidence.unit` runs in ci and hygiene with the `records` label, and each negative control fails | ✓ VERIFIED | `tests/ci_gates.cmake:61-66` registers it in the ci+hygiene block with `LABELS gate records unit`, TIMEOUT 60; `ci.txt:972` and `hygiene.txt:44` carry `gate,records,unit`; asan.txt has no row. ctest passed in both `build/ci` (#525) and `build/hygiene` (#242). |

**Score:** 9/9 truths verified (0 present, behavior-unverified)

### Roadmap Success Criteria Coverage

| SC | Criterion | Status | Evidence |
| -- | --------- | ------ | -------- |
| 1 | Owned synthetic HLE-SWI ROM runs under `agb-hle` and reports the HLE provider with semantic CpuSet memory effects observed | ✓ SATISFIED | Truths 1-2; direct CLI PASS + `hle:cpuset` + `semantic.state=pass`/4801 |
| 2 | Installed-consumer/relocation gate proves the profile and claim survive install and relocation | ✓ SATISFIED | Truths 4-6; `runner.relocation` + `libretro.package.layout` pass; manual relocated run |
| 3 | Public CI runs the dispatch/CpuSet checks using only owned synthetic content (no BIOS bytes/file/private content) | ✓ SATISFIED | Fixture generated from in-repo C17; control row `bios_requirement=none` + synthetic license + `local-only`; `agb-hle` declares `hle:cpuset` only; no `.gba`/BIOS/private artifact added to tracked content |
| 4 | Evidence manifest and CI inventory agree, and the `agb` v16 pins remain unchanged | ✓ SATISFIED | Truths 7-9; `profiles/agb.json` absent from the phase diff and digest matches the pin |

### Required Artifacts

| Artifact | Expected    | Status | Details |
| -------- | ----------- | ------ | ------- |
| `tests/fixtures/instruction_image.c` | `make_hle_cpuset_image` + emission of `owned-hle-cpuset.gba` | ✓ VERIFIED | Producer at lines 603-674 (capacity-bounded builder, literal-pool bound vs `HLE_CPUSET_DATA_OFFSET`); emitted unconditionally at line 757. ROM bytes independently decoded. |
| `cmake/GenerateFixtureIndex.cmake` | Conditional `synthetic-control-hle-cpuset` row + digest entry | ✓ VERIFIED | Detection 67-72, append 216-217, branch 302-303, `control_checks` 484-486; generated manifest row carries digest/license/local-only. |
| `tests/gates/hle_runner.cmake` | `hle.runner.cpuset` CLI gate: PASS + no-HLE + unsupported controls | ✓ VERIFIED | 96-line gate; asserts exit/status/reason/one-JSON-line/no-host-path/empty-stderr plus `bios_provider`, `semantic.state`, `semantic.case_id`. |
| `tests/runner_test.c` | In-process `gbl_test_runner_hle_cpuset`, count 44 -> 45 | ✓ VERIFIED | `GBL_RUNNER_TEST_COUNT = 45u` (line 23); case at 5689-5728; registered at 6284-6286; `runner.unit` passes. |
| `CMakeLists.txt` | Fixture name, control-image define, test profile define, profile install | ✓ VERIFIED | Lines 416, 577, 635-636, 662. |
| `tests/gates/runner_relocation.cmake` | Two-file layout + `gbl_check_relocation_hle` | ✓ VERIFIED | Layout 53-54; helper 397-542; invoked 553-557 from clean/admitted only. |
| `tests/gates/libretro_package.cmake` | Two-file default layout | ✓ VERIFIED | Lines 114-118; sorts via `_gbl_package_files` (line 16). |
| `contracts/hle-evidence.json` | `gamebloke.hle-evidence/1` manifest | ✓ VERIFIED | 8 checks, v16 pin, agb-hle pin, profile/fixture pins. |
| `tests/gates/test_hle_evidence.py` | Hermetic `check_evidence` + negatives | ✓ VERIFIED | `loads_no_dup`, `check_evidence`, `HleEvidenceTests` 15 tests; 15/15 OK. |
| `tests/ci_gates.cmake` | Register `gates.hle.evidence.unit` | ✓ VERIFIED | Lines 61-66 in ci+hygiene block, `records` label, TIMEOUT 60. |

### Key Link Verification

| From | To  | Via | Status | Details |
| ---- | --- | --- | ------ | ------- |
| `tests/fixtures/instruction_image.c` | `CMakeLists.txt` | generated `owned-hle-cpuset.gba` in `GBL_OWNED_FIXTURE_NAMES` | ✓ WIRED | Line 416; `gbl_fixture_indexes` builds it; file exists at 576 bytes. |
| `CMakeLists.txt` | `cmake/GenerateFixtureIndex.cmake` | `-DGBL_CONTROL_HLE_CPUSET_IMAGE=...` drives the row | ✓ WIRED | Line 577 unconditional; generated manifest contains the row. |
| `tests/gates/hle_runner.cmake` | `profiles/agb-hle.json` | `--profile` + `--fixture` -> `claim.bios_provider == hle:cpuset` | ✓ WIRED | Direct CLI run confirmed; gate passed. |
| `CMakeLists.txt` | `profiles/agb-hle.json` | default-component `install(FILES ...)` | ✓ WIRED | Manual install produced `share/gamebloke/profiles/agb-hle.json`. |
| `tests/gates/runner_relocation.cmake` | relocated profile | `--profile <relocated>` -> `hle:cpuset` | ✓ WIRED | Manual relocated run confirmed provider + semantic. |
| `contracts/hle-evidence.json` | `tests/inventory/ci.txt` | forward + reverse set reconciliation | ✓ WIRED | `test_real_tree_passes` and negative controls pass. |
| `tests/gates/test_hle_evidence.py` | `profiles/agb.json` | sha256 == pinned v16 digest | ✓ WIRED | Live digest matches the pin. |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
| -------- | ------------- | ------ | ------------------ | ------ |
| `gamebloke-run-control` HLE result | `status`/`reason`/`semantic`/`claim.bios_provider` | Executed guest ROM -> runner result contract | Yes — direct run produced PASS/`guest-mailbox-pass`/pass/4801/`hle:cpuset` from real execution | ✓ FLOWING |
| Installed `gamebloke-run` relocated result | `claim.bios_provider`, `semantic` | Installed profile read from filesystem + guest execution | Yes — manual relocated run produced `hle:cpuset` + pass/4801 | ✓ FLOWING |
| Control manifest row | `source.sha256` | Generated fixture bytes | Yes — `ce63de…ecf8b` equals the SHA-256 of the emitted ROM | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| HLE happy path through control runner | `gamebloke-run-control --rom owned-hle-cpuset.gba --fixture synthetic-control-hle-cpuset --profile agb-hle.json` | exit 0; `PASS`/`guest-mailbox-pass`/`hle:cpuset`/pass/4801 | ✓ PASS |
| No-HLE control | same ROM, no `--profile` | exit 1; `GUEST_STOP`/`no-bios-swi` | ✓ PASS |
| Unsupported-SWI control | `owned-arm-swi.gba` + `--profile agb-hle.json` | exit 1; `GUEST_STOP`/`unsupported-hle-swi` | ✓ PASS |
| Installed/relocated runner | install to temp prefix, run relocated binary with relocated profile | `GUEST_STOP`/`unregistered-content`/`hle:cpuset`/pass/4801 | ✓ PASS |
| Missing-profile refusal | relocated binary `--profile /tmp/nope.json` | `REFUSED`/`profile-missing`, `ran=false`, `termination=refused-before-run` | ✓ PASS |
| Evidence gate negatives | `python3 -B -m unittest -v test_hle_evidence` (from `tests/gates`) | 15 tests, `OK` | ✓ PASS |
| Timer0 legacy/current manifest equality | `ctest -R '^timer0\.guest\.cli$'` in `build/local-timer0` | passed after reconfigure+rebuild (prior failure was a stale build tree, not source) | ✓ PASS |

### Probe Execution

No migration/tooling probe scripts (`scripts/*/tests/probe-*.sh`) are declared by this phase. The phase's executable checks are the CTest gates above, which were run directly; SUMMARY PASS claims were not relied upon.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
| ----------- | ---------- | ----------- | ------ | -------- |
| HLE-08 | 47-01, 47-02, 47-03 | Owned synthetic HLE-SWI ROM exercises dispatch/CpuSet through the runner; installed-consumer/relocation gate proves profile+claim survive install; public CI owned synthetic only | ✓ SATISFIED | Truths 1-9; all four roadmap SCs; `REQUIREMENTS.md` maps HLE-08 to Phase 47 (Complete). |

No orphaned requirements: `REQUIREMENTS.md` maps only HLE-08 to Phase 47, and all three plans declare `requirements: [HLE-08]`.

### Test Quality Audit

| Test File | Linked Req | Active | Skipped | Circular | Assertion Level | Verdict |
| --------- | ---------- | ------ | ------- | -------- | --------------- | ------- |
| `tests/runner_test.c` (`gbl_test_runner_hle_cpuset`) | HLE-08 | Yes | 0 | No | Behavioral (status+reason+provider+semantic+case) | ✓ PASS |
| `tests/gates/hle_runner.cmake` | HLE-08 | Yes | 0 | No | Behavioral (exit+status+reason+provider+semantic+leak+stderr) | ✓ PASS |
| `tests/gates/runner_relocation.cmake` (`gbl_check_relocation_hle`) | HLE-08 | Yes | 0 | No | Behavioral (install SHA identity + relocated execution + refusal) | ✓ PASS |
| `tests/gates/test_hle_evidence.py` | HLE-08 | Yes | 0 | No | Value (bidirectional set equality + live pins) + 14 negatives | ✓ PASS |

**Disabled tests on requirements:** 0. **Circular patterns detected:** 0. **Insufficient assertions:** 0.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
| ---- | ---- | ------- | -------- | ------ |
| — | — | None — no `TBD`/`FIXME`/`XXX`/`TODO`/`HACK`/`PLACEHOLDER` markers in phase-modified files; no empty-return stubs; gates and producers are substantive | — | — |

### Decision Coverage

No trackable decisions in CONTEXT.md (`check.decision-coverage-verify`: skipped, total 0). Non-blocking.

### Human Verification Required

N/A — infrastructure/foundation phase (build tooling, CI gates, generated fixtures). All phase behaviors are exercised programmatically; no user-facing UI or external-service behavior. `human_verification: []`.

### Gaps Summary

None. All 9 must-have truths are VERIFIED against the actual codebase and independently executed binaries/tests. The phase goal is achieved: the owned ARM `EF0B0000` ROM exercises CpuSet copy+fill through both the in-process runner and the `gamebloke-run-control` CLI under `agb-hle`, the two negative controls prove the provider (not the ROM) enables HLE, the installed profile survives `cmake --install` and relocation byte-identically while preserving `hle:cpuset` + semantic pass/4801, and the evidence manifest reconciles with the CI inventory while the `agb` v16 profile/digest remain unchanged. All content is owned synthetic.

Note: `timer0.guest.cli` in the pre-existing `build/local-timer0` tree failed only because the build tree was stale (generator provenance missing); after `cmake -S . -B build/local-timer0` + rebuild it passed. This is build-state, not a source regression, and is consistent with the Plan 47-01 deviation note.

---

_Verified: 2026-12-09T23:43:16Z_
_Verifier: Claude (gsd-verifier)_
