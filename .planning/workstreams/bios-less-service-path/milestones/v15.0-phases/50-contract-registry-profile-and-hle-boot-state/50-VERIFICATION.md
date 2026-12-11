---
phase: 50-contract-registry-profile-and-hle-boot-state
verified: 2026-12-10T23:04:31Z
status: passed
score: 25/25 must-haves verified
covered_files:
  - ".planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/50-01-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/50-01-SUMMARY.md"
  - ".planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/50-02-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/50-02-SUMMARY.md"
  - ".planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/50-03-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/50-03-SUMMARY.md"
  - ".planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/50-04-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/50-04-SUMMARY.md"
  - ".planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/50-05-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/50-05-SUMMARY.md"
  - ".planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/50-06-PLAN.md"
  - ".planning/workstreams/bios-less-service-path/phases/50-contract-registry-profile-and-hle-boot-state/50-06-SUMMARY.md"
  - "cmake/CheckContract.cmake"
  - "cmake/CheckHleServices.cmake"
  - "cmake/CheckProfile.cmake"
  - "contracts/hle-evidence.json"
  - "contracts/hle-services.json"
  - "docs/profile-agb-hle.md"
  - "include/gamebloke/gamebloke.h"
  - "profiles/agb-hle.json"
  - "runner/run.c"
  - "runner/run.h"
  - "src/cpu.c"
  - "src/hle_services.h"
  - "src/machine.c"
  - "tests/core.cmake"
  - "tests/cpu_test.c"
  - "tests/gates.cmake"
  - "tests/gates/hle_case.cmake"
  - "tests/gates/hle_runner.cmake"
  - "tests/gates/phase41_measure.py"
  - "tests/gates/profile_case.cmake"
  - "tests/gates/runner_case.cmake"
  - "tests/gates/runner_relocation.cmake"
  - "tests/gates/test_hle_evidence.py"
  - "tests/gates/test_hle_parity.py"
  - "tests/gates/test_phase41_measure.py"
  - "tests/inventory/ci.txt"
  - "tests/inventory/hygiene.txt"
  - "tests/runner_test.c"
covered_digest: "v4:sha256:e61ca65208e694c88a6c78ae43a9aa62980e2ed575cf2f6d1ab0a96168580f2c"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 25/25
  gaps_closed: []
  gaps_remaining: []
  regressions: []
---

# Phase 50: Contract, Registry, Profile, and HLE Boot State Verification Report

**Phase Goal:** The shared seam for the whole milestone exists and changes no runtime behavior: the closed HLE registry names each service's `kind`, the runner accepts a bounded provider list, the `agb-hle` profile declares v2 and the full service list, and the project-selected BIOS boot state is applied once after reset and ROM load — while the `agb` v16 profile, its pins, and the mask-0 no-BIOS path remain unchanged.
**Verified:** 2026-12-10T23:04:31Z
**Status:** passed
**Re-verification:** Yes — re-verified at HEAD `39fb3515` because later phases (51-55) changed shared files (`contracts/hle-evidence.json`, `contracts/hle-services.json`, `docs/profile-agb-hle.md`, `src/cpu.c`, `runner/run.c`, etc.). Scope was not re-litigated; the Phase 50 must-haves were re-checked against the current tree.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Registry declares schema `gamebloke.hle-services/2` with an explicit `kind` on every service and the tracer set `cpuset`/`cpufastset` | ✓ VERIFIED | `contracts/hle-services.json` schema `/2`; all six entries carry `kind`; `hle.lint` passes; direct validator prints `hle: ok (6 entries)` |
| 2 | An SWI for a registered-but-unimplemented service stops with `hle-service-not-implemented` and never runs CpuSet count/bit-26/r3=0x170 semantics | ✓ VERIFIED | `src/cpu.c:3239-3245` routes `GBL_HLE_PLANNER_NONE` to `GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED` and returns before any planner; `gbl_cpu_hle_service_planner` returns `NONE` for an unimplemented registered service. Note: Phases 51-53 implemented all six services, so the Phase 50 `cpufastset` tracer condition no longer occurs; the named-stop branch is preserved and the parity gate pins every planner tag (see Re-verification Notes). |
| 3 | The new stop maps through `gbl_cpu_stop_result` to `GBL_RUN_REASON_GUEST_STOP` | ✓ VERIFIED | `src/cpu.c:4859` includes the stop in the `GUEST_STOP` case; `runner.unit` classifier-matrix row (`tests/runner_test.c:173-174`) passes |
| 4 | C table, registry, and mask constants agree by name, kind, SWI, mask bit, and planner tag; parity gate fails on drift | ✓ VERIFIED | `gates.hle.parity.unit` passes on the real tree (31 unit tests); negatives for kind, SWI, mask bit, missing/extra service, malformed row, and planner-tag drift pass |
| 5 | Mask 0 and the cpuset path stay byte-identical | ✓ VERIFIED | `cpu.hle`, `cpu.hle.determinism`, and `hle.determinism` pass; `runner.profile` mask-0 differential passes |
| 6 | Closed registry declares six services (`cpuset`, `cpufastset`, `halt`, `intrwait`, `vblankintrwait`, `irq`), each with explicit `kind` | ✓ VERIFIED | `contracts/hle-services.json` six entries; `src/hle_services.h` six rows; `hle.lint` ok (6 entries) |
| 7 | `irq` has kind `irq`, no SWI, no encodings; fake SWI refused; encoding checks skipped; SWI lookup never maps it | ✓ VERIFIED | Contract `irq` entry has no `swi`/`encodings`; `GBL_HLE_NO_SWI` skips it in `gbl_cpu_hle_service_mask`; `hle.nc.irq_with_swi` and parity negatives pass |
| 8 | `swi` with no `swi` key and `irq` with a `swi` key are refused with stable codes | ✓ VERIFIED | `hle.nc.swi_missing_swi` → `swi-missing-swi`; `hle.nc.irq_with_swi` → `irq-with-swi`; both pass |
| 9 | Parity gate pins kind, planner tag, and each service's mask bit and fails on drift | ✓ VERIFIED | `tests/gates/test_hle_parity.py` pins all six planner tags and mask bits 0-5; drift negatives pass (31 tests) |
| 10 | Runner accepts a bounded comma-separated `hle:` list, maps names to mask bits, OR-ing; duplicate tokens idempotent | ✓ VERIFIED | `gbl_runner_hle_mask_from_provider` two-pass parser (`runner/run.c:503-565`); `runner.unit` asserts `hle:cpuset,cpuset` → cpuset bit and the six-name list → `MASK_ALL` |
| 11 | Unknown or malformed token refuses before execution with `GBL_RUNNER_REFUSED`, `guest-not-executed`, `refused-before-run` | ✓ VERIFIED | `runner/run.c:2466-2487`; `runner.unit`, `hle.runner.*`, `runner.profile.refusal` pass |
| 12 | A registered-but-unimplemented SWI selected by the provider surfaces through the runner as `hle-service-not-implemented`, not `bus-error` | ✓ VERIFIED | `runner/run.c:1990-1991` maps the stop to the named token; `runner.unit` classifier-matrix row passes. Note: all six services now have real planners, so the Phase 50 end-to-end `cpufastset` tracer now yields the implemented guard stop; the mapping is preserved and unit-tested (see Re-verification Notes). |
| 13 | `none`, `project-stub`, `replacement:*`, `user-official@*`, empty string, and NULL map to mask 0 with no refusal | ✓ VERIFIED | `gbl_test_hle_mask_mapping` asserts all forms return OK/mask 0; `runner.profile` positives pass |
| 14 | Mask-0 path byte-identical: same fixture with no profile and `bios_provider: none` produces identical status, reason, cycles, instructions, trace | ✓ VERIFIED | `tests/gates/runner_case.cmake:600-645` differential compares the five fields plus trace SHA-256; `runner.profile` passes |
| 15 | `agb-hle` is `profile_version: 2` with `contract_version: 16`, full six-name provider/service list, and a project-selected `bios_boot_state` labeled not Nintendo-BIOS-equivalent | ✓ VERIFIED | `profiles/agb-hle.json`; `profile.lint.agb-hle` and `profile.pos.agb_hle` pass |
| 16 | Narrative names the full provider and named-stop policy; historical Phase 48 replay still records `hle:cpuset` and is not rewritten | ✓ VERIFIED | `docs/profile-agb-hle.md:45-48,110-135`; `profile.lint.agb-hle` doc sync passes; `milestones/v14.0-phases/48-.../48-REPLAY.md:6,29` still records `hle:cpuset` |
| 17 | Every `agb-hle` pin names v2 and the full provider; `agb` v16 SHA unchanged | ✓ VERIFIED | `contracts/hle-evidence.json`, `test_hle_evidence.py`, `hle_runner.cmake`, `runner_relocation.cmake`, `runner_test.c`; `gates.hle.evidence.unit` and `gates.phase49.evidence.unit` pass; `profiles/agb.json` SHA-256 `13173b1b…fd12d` matches |
| 18 | Profile gate refuses missing/unknown/mismatched boot-state values and an unnegated Nintendo BIOS equivalence claim with stable reasons | ✓ VERIFIED | `gbl__profile_bios_boot_state` pins 13 fields and the equivalence label; `profile.nc.bad_bios_boot_state` plants wrong `sp_irq`, unnegated equivalence, removed object, and stale doc row |
| 19 | Boot-state requirement applies only to profiles declaring `hle.services`; `agb` v16 still lints cleanly | ✓ VERIFIED | Validator/doc sync gated on non-empty `hle.services`; `profiles/agb.json` has no `hle` object and `profile.lint` passes |
| 20 | Doc sync requires `## BIOS boot state` and pinned table rows; reports mismatch on drift | ✓ VERIFIED | `gbl__profile_doc_bios_boot_state_sync` exact-table compare; stale doc row in `profile.nc.bad_bios_boot_state` fails with `doc-bios-boot-state-mismatch` |
| 21 | New negative control is registered and fails each planted mutation with its expected code | ✓ VERIFIED | `profile.nc.bad_bios_boot_state` registered in `tests/gates.cmake` and both inventories; passes |
| 22 | `gbl_machine_apply_hle_boot_state` writes SP_irq/SP_svc/SP_usr and zeroes the flag word and handler pointer, refusing a non-fresh machine | ✓ VERIFIED | `src/machine.c:5985-6005`; `cpu.boot_state` apply/guard tests assert SP banks, all 8 word bytes zero, and no mutation on clocked/retired machines |
| 23 | Runner applies the boot state once immediately after a nonzero mask install; a zero mask skips it | ✓ VERIFIED | `runner/run.c:2493-2510` single call gated on `hle_mask != 0u`; `hle.runner.cpuset` passes with the real profile; no-HLE control stays green |
| 24 | `gbl_machine_reset` still clears the mask and boot state; reset, set-mask, apply restores it | ✓ VERIFIED | `gbl_machine_clear_mutable_state` zeroes `hle_service_mask` (`src/machine.c:5782`) and CPU state; `test_hle_boot_state_reset_reapply` asserts reset clears and re-apply restores |
| 25 | C boot-state constants equal the profile values, and guest mailbox bytes are unchanged | ✓ VERIFIED | `gates.hle.parity.unit` compares the five `GBL_HLE_BOOT_*` constants to `bios_boot_state` and requires both word values zero; `test_hle_boot_state_mailbox` preserves `0x03007FC0`/`0x03007FD3` |

**Score:** 25/25 truths verified (0 present, behavior-unverified)

### Re-verification Notes

Later phases changed the Phase 50 shared seam in two expected ways; neither is a regression:

- **Planner tags completed.** `src/hle_services.h` now tags `cpuset`, `cpufastset`, `halt`, `intrwait`, `vblankintrwait`, and `irq` with real planners (Phases 51-53). At Phase 50 time `cpufastset` was the registered-but-unimplemented tracer; that condition no longer occurs. The named-stop mechanism is still present (`GBL_HLE_PLANNER_NONE` branch in `src/cpu.c`), the stop-to-token mapping is still unit-tested in `runner.unit`, and the parity gate now pins every planner tag so an accidental `none` is a gate failure.
- **Evidence manifest grew.** `contracts/hle-evidence.json` now lists the checks added by Phases 51-53 (`cpu.hle.cpufastset`, `cpu.hle.irq`, `cpu.hle.wait`, `hle.runner.cpufastset`, `hle.libretro-session`) while keeping the `agb_hle_profile` pin at v2 with the full six-name provider and the `agb` v16 SHA unchanged.

### Roadmap Success Criteria

| # | Success Criterion | Status | Evidence |
|---|-------------------|--------|----------|
| 1 | Registry declares `kind` for the named services; unknown/empty/duplicate/misspelled names refused at profile time with a stable reason | ✓ VERIFIED | `hle.nc.{unknown_name,empty_name,duplicate_name}` pass; `profile.nc.bad_hle_service` exercises unknown, empty, duplicate, misspelled, removed, and duplicate-provider mutations; `profile.lint.agb-hle` runs the registry closure |
| 2 | Runner accepts a bounded list, maps to the mask, refuses unknown/malformed tokens with a stable result, mask-0 byte-identical | ✓ VERIFIED | `runner.unit`, `runner.profile`, `runner.profile.refusal`, `hle.runner.cpuset` pass; mask-0 differential in `runner.profile` |
| 3 | `agb-hle` v2 declares the full list and boot state, applied once after reset/ROM load and re-applied after every reset, labeled project-selected | ✓ VERIFIED | Profile JSON + doc sync; `cpu.boot_state`; `hle.runner.cpuset`; `gates.hle.parity.unit` |
| 4 | `agb` v16 and its pins remain unchanged; parity gate and negative controls pass | ✓ VERIFIED | `profiles/agb.json` SHA-256 matches pin; `gates.phase49.evidence.unit`; `gates.hle.parity.unit`; `hle.nc.*` |

### Deferred Items

None. All roadmap success criteria for Phase 50 are met in this phase; no Phase 50 item is deferred to a later milestone phase.

### Advisory (New Scope, Unevidenced)

None. No Step 7 new-scope blockers were found; the re-verification scan found no debt markers, stubs, or unwired artifacts in the Phase 50 surface.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `contracts/hle-services.json` | schema `/2`, six services, per-service `kind` | ✓ VERIFIED | Six entries; `irq` has no SWI/encodings; validator reports `ok (6 entries)` |
| `cmake/CheckHleServices.cmake` | Six-row pin table, kind branch, stable reason codes | ✓ VERIFIED | `GBL_PIN_HLE_ROWS`, `bad-kind`, `irq-with-swi`, `swi-missing-swi` |
| `src/hle_services.h` | Five-field `X(name, kind, swi, mask_bit, planner)` table | ✓ VERIFIED | Six rows; `irq` uses `GBL_HLE_NO_SWI`; all six planner tags present |
| `include/gamebloke/gamebloke.h` | Six mask bits, `GBL_HLE_NO_SWI`, stop reason 19, five boot constants, apply declaration | ✓ VERIFIED | Bits 0-5, `MASK_ALL`, `GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED = 19`, `GBL_HLE_BOOT_*` |
| `src/cpu.c` | Kind-aware lookup, planner-tag dispatch, stop-result mapping | ✓ VERIFIED | `none` planner takes the named stop; each implemented service has its planner |
| `src/machine.c` | `gbl_machine_apply_hle_boot_state` | ✓ VERIFIED | Fresh-machine guard; SP writes; eight zero bytes |
| `runner/run.c` | Bounded provider parser, refusal mapping, apply call, runner token | ✓ VERIFIED | Two-pass parser; `malformed-hle-provider`, `unknown-hle-service`, `too-many-hle-services`; `hle-service-not-implemented`; `hle-boot-state-refused` |
| `runner/run.h` | `gbl_runner_hle_provider_status` and two-argument declaration | ✓ VERIFIED | OK/UNKNOWN/MALFORMED/TOO_MANY |
| `profiles/agb-hle.json` | v2, full six-name list, `bios_boot_state` | ✓ VERIFIED | All 13 boot-state fields present |
| `docs/profile-agb-hle.md` | v2 narrative, full provider, `## BIOS boot state` table | ✓ VERIFIED | Exact doc sync passes |
| `contracts/hle-evidence.json` | `agb_hle_profile` v2 + full provider; `agb` pin unchanged | ✓ VERIFIED | `agb_hle_profile` v2/contract 16/full provider; `agb` SHA unchanged |
| `tests/gates/test_hle_parity.py` | Kind/planner/mask/boot parity and drift negatives | ✓ VERIFIED | 31 tests; real-tree pass |
| `tests/cpu_test.c` | named-stop control and `boot_state` selector | ✓ VERIFIED | `cpu.hle` and `cpu.boot_state` (17 assertions) pass |
| `tests/runner_test.c` | Status/mask mapping, instruction stop, classifier row | ✓ VERIFIED | `runner.unit` passes |
| `tests/gates/hle_case.cmake` | Six-entry positives and kind negatives | ✓ VERIFIED | `hle.nc.*` all pass |
| `tests/gates/profile_case.cmake` | v2 positives, boot-state negatives, doc mutations | ✓ VERIFIED | `profile.pos.agb_hle`, `profile.nc.bad_bios_boot_state` pass |
| `tests/inventory/ci.txt`, `tests/inventory/hygiene.txt` | New control/selector rows in sorted order | ✓ VERIFIED | `inventory.*` tests pass |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `contracts/hle-services.json` | `cmake/CheckHleServices.cmake` | Per-service pin table keyed by name | ✓ WIRED | `GBL_PIN_HLE_ROWS` matches all six entries by name/kind/SWI/encodings/sources |
| `src/hle_services.h` | `src/cpu.c` | `GBL_HLE_SERVICE_TABLE` planner tag consumed by `gbl_cpu_dispatch_swi` | ✓ WIRED | `gbl_cpu_hle_service_planner` and planner-tag switch |
| `include/gamebloke/gamebloke.h` | `src/hle_services.h` | Mask constants referenced by table rows | ✓ WIRED | All six `GBL_HLE_SERVICE_*` macros defined and used |
| `src/cpu.c` | `runner/run.c` | Stop-result mapping → `GBL_RUN_REASON_GUEST_STOP` → classifier token | ✓ WIRED | Stop 19 in the GUEST_STOP case; runner switch names `hle-service-not-implemented` |
| `profiles/agb-hle.json` | `runner/run.c` | `bios_provider` parsed by `gbl_runner_hle_mask_from_provider` | ✓ WIRED | Real profile run in `hle.runner.cpuset` passes |
| `runner/run.c` | `src/hle_services.h` | Name-to-mask lookup over `GBL_HLE_SERVICE_TABLE` | ✓ WIRED | `gbl_runner_hle_service_lookup` X-macro over the table |
| `runner/run.c` | `src/machine.c` | `gbl_machine_set_hle_services` + `gbl_machine_apply_hle_boot_state` | ✓ WIRED | Single install/apply site after ROM identity verification |
| `profiles/agb-hle.json` | `cmake/CheckProfile.cmake` | `bios_boot_state` pinned by `gbl__profile_bios_boot_state` | ✓ WIRED | 13 fields validated; `profile.lint.agb-hle` passes |
| `docs/profile-agb-hle.md` | `cmake/CheckProfile.cmake` | `## BIOS boot state` table pinned by `gbl__profile_doc_bios_boot_state_sync` | ✓ WIRED | Exact-table sync; stale-row negative passes |
| `contracts/hle-evidence.json` | `profiles/agb-hle.json` | Pinned version and provider identity | ✓ WIRED | `gates.hle.evidence.unit` passes |
| `profiles/agb-hle.json` | `include/gamebloke/gamebloke.h` | Boot-state values checked against `GBL_HLE_BOOT_*` | ✓ WIRED | `check_boot_state_parity` in `gates.hle.parity.unit` |
| `src/machine.c` reset | `src/machine.c` apply | Reset clears; set-mask + apply restores | ✓ WIRED | `test_hle_boot_state_reset_reapply` passes |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| `profiles/agb-hle.json` → `runner/run.c` | `bios_provider` → `hle_mask` | Parsed from the real profile string; name lookup over the closed C table | Yes | ✓ FLOWING |
| `include/gamebloke/gamebloke.h` → `src/machine.c` | `GBL_HLE_BOOT_*` | Real constants written into CPU banks and IWRAM | Yes | ✓ FLOWING |
| `contracts/hle-services.json` → `tests/gates/test_hle_parity.py` | service name/kind/SWI/mask/planner | Parsed from the authored contract and the C table | Yes | ✓ FLOWING |

### Behavioral Spot-Checks

The full `cmake --workflow --preset ci` was not re-run (per the re-verification instruction: it passed at this HEAD, 1338 expected / 1337 ran / 1 allowed skip). Targeted checks were run instead.

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Phase 50 focused CTest lane (registry, runner, profile, boot state, parity, evidence, inventory) | `ctest --test-dir build/ci -R '^(inventory\.(junit\|nc\..*\|pos\..*)\|runner\.(unit\|profile\|profile\.refusal\|relocation)\|hle\.(lint\|nc\..*\|pos\.copy\|determinism\|runner\.cpuset)\|cpu\.(hle\|hle\.determinism\|boot_state)\|profile\.(lint\|lint\.agb-hle\|pos\.agb_hle\|nc\.bad_bios_boot_state\|nc\.bad_hle_service)\|gates\.(hle\.parity\.unit\|hle\.evidence\.unit\|phase49\.evidence\.unit))$'` | 60/60 passed, exit 0 | ✓ PASS |
| Registry validator | `cmake -DSERVICES=contracts/hle-services.json -P cmake/CheckHleServices.cmake` | `hle: ok (6 entries)`, exit 0 | ✓ PASS |
| Parity unit suite | `python3 -B -m unittest tests.gates.test_hle_parity` | 31 tests OK | ✓ PASS |
| Evidence unit suite | `python3 -B -m unittest tests.gates.test_hle_evidence` | 15 tests OK | ✓ PASS |
| Phase 41 measurement unit suite | `ctest --test-dir build/ci -R '^gates\.phase41\.measure\.unit$'` | 1/1 passed (direct `unittest` needs the gate's PYTHONPATH; the registered CTest invocation passes) | ✓ PASS |
| `agb` v16 profile pin | `shasum -a 256 profiles/agb.json` | `13173b1b…fd12d` matches `contracts/hle-evidence.json` | ✓ PASS |

### Probe Execution

N/A — Phase 50 declares no `probe-*.sh` checks and is not a migration/CLI-tooling phase. Its runnable evidence is the CTest lane above.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| HLE-11 | 50-01, 50-02 | Closed registry gains explicit `kind` and the named services; unknown/empty/duplicate/misspelled names refused at profile time; `agb` v16 and pins unchanged | ✓ SATISFIED | Six-service `/2` registry; `hle.nc.*` controls; `profile.nc.bad_hle_service`; `gates.hle.parity.unit`; `profiles/agb.json` SHA unchanged |
| HLE-12 | 50-03 | Runner accepts a bounded provider list and maps it to the mask; unknown/malformed tokens refuse with a stable result; mask-0 path byte-identical | ✓ SATISFIED | `gbl_runner_hle_mask_from_provider`; `runner.unit`; `hle.runner.*`; `runner.profile.refusal`; mask-0 differential |
| HLE-13 | 50-04, 50-05, 50-06 | `agb-hle` v2 declares the full list and project-selected boot state, applied once after reset/ROM load and re-applied after every reset; labeled project-selected | ✓ SATISFIED | Profile JSON + doc sync; boot-state validator; `gbl_machine_apply_hle_boot_state`; runner apply; `cpu.boot_state`; C-to-profile parity |

No orphaned Phase 50 requirements: REQUIREMENTS.md maps only HLE-11, HLE-12, and HLE-13 to Phase 50, and every ID is declared by at least one plan.

### Test Quality Audit

| Test File | Linked Req | Active | Skipped | Circular | Assertion Level | Verdict |
|-----------|-----------|--------|---------|----------|-----------------|---------|
| `tests/gates/test_hle_parity.py` | HLE-11, HLE-13 | 31 | 0 | No | Value + cross-source parity | ✓ ADEQUATE |
| `tests/gates/test_hle_evidence.py` | HLE-13 | 15 | 0 | No | Value (SHA/version/provider) | ✓ ADEQUATE |
| `tests/cpu_test.c` (`hle`, `boot_state`) | HLE-11, HLE-13 | 2 selectors | 0 | No | Behavioral (state/memory/register) | ✓ ADEQUATE |
| `tests/runner_test.c` | HLE-12 | 1 binary | 0 | No | Value + behavioral | ✓ ADEQUATE |
| `tests/gates/hle_case.cmake` | HLE-11 | 15 cases | 0 | No | Gate exit + stable code | ✓ ADEQUATE |
| `tests/gates/profile_case.cmake` | HLE-13 | 37 cases | 0 | No | Gate exit + stable code | ✓ ADEQUATE |
| `tests/gates/runner_case.cmake`, `hle_runner.cmake` | HLE-12 | positive/negative blocks | 0 | No | Differential + exit/code | ✓ ADEQUATE |

**Disabled tests on requirements:** 0. **Circular patterns:** 0 (parity compares independently authored contract, C table, header, and profile). **Insufficient assertions:** 0.

### Decision Coverage

No trackable decisions in `50-CONTEXT.md` (gate returned `skipped: true`, `reason: no trackable decisions`, `total: 0`). The CONTEXT decisions were translated into plans and verified through the truths above.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| — | — | No `TBD`/`FIXME`/`XXX` debt markers in phase 50 implementation files | — | None |
| `runner/run.c` | 351 | `\uXXXX` in a comment matched the XXX scan | ℹ️ Info | False positive; not a debt marker |
| `cmake/CheckProfile.cmake` | 81, 370, 437, 519 | "placeholder" in policy prose | ℹ️ Info | Describes emulator policy placeholders, not a stub |

No stub implementations, hollow props, or unwired artifacts were found in the phase surface.

### Code Review Info Items (non-blocking)

The Phase 50 post-execution review (`50-REVIEW.md`) reported 0 critical and 0 warning findings. The three info-level observations remain non-blocking and were re-checked at this HEAD:

- **IN-02:** The registry `irq.handler_pointer` / `zero_handler_policy` fields are not pinned by the registry gate or cross-checked against the profile; both authorities agree today, so this is drift risk, not a present defect.
- **IN-03:** `GBL_RUNNER_HLE_PROVIDER_MAX_TOKENS = 6` is manually kept equal to the six-service registry; a seventh service would need a coordinated bump.
- **IN-04:** The `bad-hle-service` reason-code header comment does not yet list the duplicate-provider cause added by the WR-02 fix.

Intentional post-plan review changes, both re-verified here: WR-01 now clears all four flag-word bytes (`0x03007FF8`-`0x03007FFB`), and WR-02 gives `TOO_MANY` its own `too-many-hle-services` refusal code instead of the plan's `unknown-hle-service`. Both remain stable pre-run refusals and are covered by passing tests.

### Human Verification Required

N/A — infrastructure/foundation phase with no user-facing elements. Every acceptance criterion is machine-checkable and was verified programmatically. There are no behavior-unverified truths (0 `behavior_unverified`).

### Gaps Summary

No gaps. All 25 must-have truths, all required artifacts, and all key links verify in the current tree at HEAD `39fb3515`; the `agb` v16 profile and its pins are unchanged; the mask-0 no-BIOS path is byte-identical by differential; and the focused CTest lane (60/60) plus the parity, evidence, and measurement unit suites pass. The two Phase 50 named-stop truths retain their mechanism even though later phases implemented the tracer services; that supersession is recorded above and is not a regression.

---

_Verified: 2026-12-10T23:04:31Z_
_Verifier: Claude (gsd-verifier)_
