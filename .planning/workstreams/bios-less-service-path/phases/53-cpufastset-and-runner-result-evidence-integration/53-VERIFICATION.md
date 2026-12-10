---
phase: 53-cpufastset-and-runner-result-evidence-integration
verified: 2026-12-10T23:03:17Z
status: passed
score: 18/18 must-haves verified
covered_files: [".planning/workstreams/bios-less-service-path/phases/53-cpufastset-and-runner-result-evidence-integration/53-01-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/53-cpufastset-and-runner-result-evidence-integration/53-01-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/53-cpufastset-and-runner-result-evidence-integration/53-02-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/53-cpufastset-and-runner-result-evidence-integration/53-02-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/53-cpufastset-and-runner-result-evidence-integration/53-03-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/53-cpufastset-and-runner-result-evidence-integration/53-03-SUMMARY.md", ".planning/workstreams/bios-less-service-path/phases/53-cpufastset-and-runner-result-evidence-integration/53-04-PLAN.md", ".planning/workstreams/bios-less-service-path/phases/53-cpufastset-and-runner-result-evidence-integration/53-04-SUMMARY.md", "CMakeLists.txt", "cmake/GenerateFixtureIndex.cmake", "contracts/hle-evidence.json", "contracts/hle-services.json", "docs/evidence-contract.md", "docs/profile-agb-hle.md", "include/gamebloke/gamebloke.h", "runner/run.c", "src/cpu.c", "src/hle_services.h", "tests/core.cmake", "tests/cpu_test.c", "tests/fixtures/instruction_image.c", "tests/gates/hle_runner_cpufastset.cmake", "tests/gates/phase41_measure.py", "tests/gates/runner_relocation.cmake", "tests/gates/test_hle_parity.py", "tests/gates/test_phase41_measure.py", "tests/gates/timer0_guest.cmake", "tests/inventory/asan.txt", "tests/inventory/ci.txt", "tests/runner_test.c"]
covered_digest: "v4:sha256:da284d04e585f51842204bdc89b579516562766711c3e3098299fc4585e4294a"
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: passed
  previous_score: 18/18
  gaps_closed: []
  gaps_remaining: []
  regressions: []
---

# Phase 53: CpuFastSet and Runner/Result/Evidence Integration Verification Report

**Phase Goal:** `CpuFastSet` lands with its own decode and register policy, and the batch's evidence is integrated end to end through owned synthetic service ROMs, evidence rows, public CI, and an installed-consumer/relocation check — all with owned synthetic content only.
**Verified:** 2026-12-10T23:03:17Z
**Status:** passed
**Re-verification:** Yes — at the current HEAD (`39fb3515`), because later phases (54/55) edited shared files (`CMakeLists.txt`, `contracts/hle-evidence.json`, `docs/evidence-contract.md`, `docs/profile-agb-hle.md`, `tests/core.cmake`, `tests/inventory/ci.txt`, `src/cpu.c`, `tests/fixtures/instruction_image.c`). Each shared-file change was diffed against the prior verification commit (`bbc99cdf`); none touches the CpuFastSet decode, planner, executor, guard, fixture, evidence row, or relocation assertions.

## Goal Achievement

### Observable Truths

| #   | Truth   | Status     | Evidence       |
| --- | ------- | ---------- | -------------- |
| 1 | An ARM EF0C0000 (or Thumb DF0C) SWI under the cpufastset HLE bit executes through `GBL_HLE_PLANNER_CPUFASTSET`, never the CpuSet planner | ✓ VERIFIED | `src/hle_services.h:23` tag `cpufastset` token-pastes at `src/cpu.c:2599`; dispatch case `src/cpu.c:3183-3196`; ARM and Thumb tests in `hle.cpufastset` pass (41/41) |
| 2 | CpuFastSet always transfers 32-bit units: count = r2 & 0x001FFFFF, fill is bit 24, bit 26 is ignored, count rounds up to a multiple of 8 words | ✓ VERIFIED | `src/cpu.c:58-64,2713-2717`; tests `test_hle_cpufastset_arm_copy_rounds`, `_copy_overshoot`, `_fill_rounds`, `_bit26_ignored` assert value-level 8/16-word transfers and cycle counts |
| 3 | Count 0 and a rounded source span below 0x02000000 stop terminally with the named hle-cpufastset-guard reason, set Z, and write nothing | ✓ VERIFIED | `src/cpu.c:2729-2735`, stop reason `include/gamebloke/gamebloke.h:630`; guard commit arm `src/cpu.c:6274-6278`; tests `_count_zero_guard`, `_guard_start`, `_guard_wrapped_end` assert stop, Z, zero cycles/instructions, no write |
| 4 | On success r0/r1 advance to the rounded end (fill advances r0 by 4), r2 is preserved, and r3 is not pinned | ✓ VERIFIED | `src/cpu.c:2741-2756`; `test_hle_cpufastset_register_policy` asserts r0=0x02000030, r1=0x03000040, r2 preserved, r3 unchanged, caller flags preserved |
| 5 | The CpuSet planner, executor, and observable behavior remain byte-identical behind the dispatcher | ✓ VERIFIED | CpuSet case left textually unchanged; `build/ci/cpu_test hle` (86/86), `hle.determinism` pass; `test_hle_cpufastset_cpuset_unchanged` asserts count-exact copy, 8 cycles, r3=0x170 |
| 6 | A copy whose requested count is not a multiple of 8 writes the full rounded 8-word blocks, including the documented up-to-7-word destination overshoot | ✓ VERIFIED | `test_hle_cpufastset_copy_overshoot`: count 12 writes 16 words (destination word 15 included), 36 internal cycles |
| 7 | A fill reads one fixed word and replicates it across the rounded count; r0 advances by 4 and r1 advances by the rounded span | ✓ VERIFIED | `test_hle_cpufastset_fill_rounds`: eight copies of the fixed word, r0=0x02000014, r1=0x03000040, 20 cycles |
| 8 | A set or clear bit 26 produces the same always-32-bit transfer, proving there is no datasize bit | ✓ VERIFIED | `test_hle_cpufastset_bit26_ignored`: bit-26-set copy matches the bit-26-clear eight-word transfer and 20-cycle charge |
| 9 | A CpuSet 32-bit copy still copies exactly count words and leaves r3 at 0x170, proving the CpuFastSet decode did not leak into CpuSet | ✓ VERIFIED | `test_hle_cpufastset_cpuset_unchanged`: exactly two words, 8 cycles, r3=0x170, next word untouched |
| 10 | The contract and profile/evidence docs describe the implemented CpuFastSet behavior without claiming Nintendo BIOS equivalence | ✓ VERIFIED | `contracts/hle-services.json` cpufastset parameters/guard/return; `docs/profile-agb-hle.md:45-65` with pinned line 105 intact; `docs/evidence-contract.md:485`; `hle.lint`, `gates.hle.parity.unit`, `profile.lint.agb-hle`, `gates.phase49.evidence.unit` pass |
| 11 | An owned synthetic CpuFastSet ROM is generated by tests/fixtures/instruction_image.c; no binary .gba and no BIOS/save/private content is committed | ✓ VERIFIED | `make_hle_cpufastset_image` (`tests/fixtures/instruction_image.c:716-799`), emitted as `owned-hle-cpufastset.gba` (line 892); `git ls-files '*.gba' '*.sav'` empty |
| 12 | The fixture index publishes a synthetic-control-hle-cpufastset row with owned-synthetic provenance | ✓ VERIFIED | `build/ci/generated/control/manifest.json:456` row with `LicenseRef-Gamebloke-Synthetic-Control`, source `generated/fixtures/owned-hle-cpufastset.gba`, sha256 matching the generated file, `bios_requirement: none` |
| 13 | The control runner runs the ROM under profiles/agb-hle.json, reports PASS/guest-mailbox-pass, the full provider list, semantic state pass, and case_id 4802 | ✓ VERIFIED | `tests/gates/hle_runner_cpufastset.cmake:76-84`; `hle.runner.cpufastset` CTest passes |
| 14 | The same ROM with no HLE profile stops GUEST_STOP/no-bios-swi, proving the profile, not the ROM, enables HLE | ✓ VERIFIED | `tests/gates/hle_runner_cpufastset.cmake:88-90`; gate passes |
| 15 | The cpu.hle.cpufastset and hle.runner.cpufastset check ids are registered in tests/core.cmake, sorted in tests/inventory/ci.txt, and reconciled in contracts/hle-evidence.json | ✓ VERIFIED | `tests/core.cmake:128-132`; `tests/inventory/ci.txt:127,1018`; `tests/inventory/asan.txt:74,900`; `contracts/hle-evidence.json:21,29`; inventory compare (17/17) and `gates.hle.evidence.unit` pass |
| 16 | The installed/moved runner re-runs the owned CpuFastSet ROM under the installed agb-hle profile and reports the same full provider list, semantic state pass, and case_id 4802 | ✓ VERIFIED | `tests/gates/runner_relocation.cmake:484-524`; `runner.relocation` passes |
| 17 | The installed runner's mask-0 control on the same ROM stops GUEST_STOP/no-bios-swi, proving the installed profile and claim, not the ROM, enable HLE | ✓ VERIFIED | `tests/gates/runner_relocation.cmake:526-554`; `runner.relocation` passes |
| 18 | No private, BIOS, or unowned content enters the relocation gate; the ROM remains the generated owned fixture | ✓ VERIFIED | Relocation uses `${BIN}/generated/fixtures/owned-hle-cpufastset.gba`; no committed binaries; manifest provenance owned-synthetic |

**Score:** 18/18 truths verified (0 present, behavior-unverified)

### Deferred Items

None. No must-have is deferred to a later phase.

### Advisory (New Scope, Unevidenced)

None. No new-scope Step 7 blockers were found on this pass; the shared-file changes since the prior verification are unrelated to the phase must-haves and every relevant gate is green.

### Required Artifacts

| Artifact | Expected    | Status | Details |
| -------- | ----------- | ------ | ------- |
| `src/cpu.c` | constants, planner enum/alias, planner, dispatch case, executor, executor case, guard-commit arm | ✓ VERIFIED | Constants 58-64; enum 166; alias 175; planner 2698; dispatch 3183; executor 5717; executor case 5853; guard commit 6274-6278 |
| `src/hle_services.h` | cpufastset planner tag `cpufastset` | ✓ VERIFIED | Row 23; header vocabulary updated |
| `include/gamebloke/gamebloke.h` | `GBL_CPU_STOP_HLE_CPUFASTSET_GUARD = 27` | ✓ VERIFIED | Line 630, appended after 26 |
| `runner/run.c` | `hle-cpufastset-guard` token | ✓ VERIFIED | Lines 1987-1989 |
| `tests/cpu_test.c` | helper, 11 tests, `hle.cpufastset` selector | ✓ VERIFIED | 11 functions at 18184-18833; group at 21102; declared count 41 at 21208 |
| `tests/runner_test.c` | updated EF0C0000 stop + direct classifier row | ✓ VERIFIED | runner_test 45/45 passes |
| `tests/gates/test_hle_parity.py` | cpufastset PLANNERS entry + wrong-tag control | ✓ VERIFIED | `gates.hle.parity.unit` passes |
| `contracts/hle-services.json` | cpufastset parameters/guard/return | ✓ VERIFIED | Identity fields unchanged; implemented behavior recorded |
| `docs/profile-agb-hle.md` | implemented narrative + pinned sentence | ✓ VERIFIED | Lines 45-65; pinned sentence line 105 intact |
| `docs/evidence-contract.md` | cpuset/cpufastset copy/fill sentence | ✓ VERIFIED | Line 485; v15 ceiling link added without touching the claim |
| `tests/fixtures/instruction_image.c` | `make_hle_cpufastset_image` + emission | ✓ VERIFIED | Lines 716-799, 887-892 |
| `CMakeLists.txt` | owned fixture name + control image variable | ✓ VERIFIED | Lines 417, 596 |
| `cmake/GenerateFixtureIndex.cmake` | detect/id/branch/check pair | ✓ VERIFIED | Line 318 and control-row wiring |
| `tests/gates/hle_runner_cpufastset.cmake` | PASS + mask-0 control gate | ✓ VERIFIED | File present and passing |
| `tests/core.cmake` | selector + CTest registration | ✓ VERIFIED | Lines 128-132 |
| `tests/inventory/ci.txt` / `asan.txt` | sorted rows | ✓ VERIFIED | Present and sorted; inventory compare passes |
| `contracts/hle-evidence.json` | two check ids | ✓ VERIFIED | Lines 21, 29; reconciliation gate passes |
| `tests/gates/runner_relocation.cmake` | second installed run + mask-0 control | ✓ VERIFIED | Lines 484-554 |

### Key Link Verification

The `query verify.key-links` verb compares the literal `to` path string inside the `from` file. These links are conceptual (token-paste, generator variables, gate reconciliation), so each was verified manually against the actual wiring:

| From | To  | Via | Status | Details |
| ---- | --- | --- | ------ | ------- |
| `src/hle_services.h` | `src/cpu.c` | cpufastset row tag token-pastes to `GBL_HLE_PLANNER_cpufastset` | ✓ WIRED | `src/cpu.c:2599` `planner = GBL_HLE_PLANNER_##tag;` expands the registry row |
| `src/cpu.c` | `src/cpu.c` | dispatch plans; executor dispatches | ✓ WIRED | `src/cpu.c:3183-3196`, `5853-5854` |
| `include/gamebloke/gamebloke.h` | `runner/run.c` | stop reason maps to runner token | ✓ WIRED | `runner/run.c:1987-1989` |
| `tests/gates/test_hle_parity.py` | `src/hle_services.h` | PLANNERS pins the tag | ✓ WIRED | Gate passes |
| `tests/cpu_test.c` | `src/cpu.c` | success-path tests assert planner behavior | ✓ WIRED | Exact value assertions on rounding, overshoot, fill, bit-26, cycles |
| `contracts/hle-services.json` | `src/hle_services.h` | parity gate compares name/kind/swi/mask/tag | ✓ WIRED | `test_hle_parity.py` reads both; passes |
| `docs/profile-agb-hle.md` | `contracts/hle-services.json` | same implemented service, no overclaim | ✓ WIRED | `profile.lint.agb-hle` passes |
| `tests/fixtures/instruction_image.c` | `cmake/GenerateFixtureIndex.cmake` | `GBL_CONTROL_HLE_CPUFASTSET_IMAGE` | ✓ WIRED | `CMakeLists.txt:596` → `GenerateFixtureIndex.cmake:318` |
| `tests/gates/hle_runner_cpufastset.cmake` | `tests/fixtures/instruction_image.c` | runs the generated ROM | ✓ WIRED | Gate consumes `owned-hle-cpufastset.gba`; passes |
| `tests/core.cmake` | `tests/inventory/ci.txt` | registered rows must appear sorted | ✓ WIRED | Both rows present; inventory compare passes |
| `tests/inventory/ci.txt` | `contracts/hle-evidence.json` | evidence gate reconciles both ways | ✓ WIRED | `gates.hle.evidence.unit` passes |
| `tests/gates/runner_relocation.cmake` | `tests/fixtures/instruction_image.c` | moved runner consumes generated ROM | ✓ WIRED | `runner_relocation.cmake:484-495`; passes |
| `tests/gates/runner_relocation.cmake` | `profiles/agb-hle.json` | installed profile drives the claim | ✓ WIRED | Installed run asserts the full provider; passes |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
| -------- | ------------- | ------ | ------------------ | ------ |
| `tests/fixtures/instruction_image.c` | ARM instruction block + 8 source words | Hand-built ARM encodings, fixed literals | Yes — real SWI 0x0C copy/fill + in-guest compare | ✓ FLOWING |
| `build/ci/generated/control/manifest.json` | `synthetic-control-hle-cpufastset` row | Generated fixture index from the owned ROM | Yes — in-tree path + matching sha256 | ✓ FLOWING |
| `tests/gates/hle_runner_cpufastset.cmake` | runner JSON | Real `gamebloke-run-control` over the ROM | Yes — PASS/guest-mailbox-pass, case 4802 | ✓ FLOWING |
| `tests/gates/runner_relocation.cmake` | installed-runner JSON | Relocated runner over the installed profile | Yes — GUEST_STOP/unregistered-content, provider, case 4802 | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| CpuFastSet unit selector | `build/ci/cpu_test hle.cpufastset` | 41/41 assertions, exit 0 | ✓ PASS |
| HLE group regression | `build/ci/cpu_test hle` | 86/86 assertions, exit 0 | ✓ PASS |
| HLE determinism | `build/ci/cpu_test hle.determinism` | 1/1, exit 0 | ✓ PASS |
| Runner result tokens | `build/ci/runner_test` | 45/45 checks, exit 0 | ✓ PASS |
| Targeted phase gates | `ctest --test-dir build/ci -R '<hle.runner.cpufastset|runner.relocation|gates.hle.parity.unit|hle.lint|profile.lint.agb-hle|gates.phase49.evidence.unit|gates.hle.evidence.unit|gates.phase41.measure.unit>'` | 16/16 passed (incl. runner.relocation, runner.relocation_admitted, runner.relocation_control, hle.runner.cpufastset), exit 0 | ✓ PASS |
| Inventory reconciliation | `ctest --test-dir build/ci -R inventory` | 17/17 passed (incl. inventory.junit and negative controls), exit 0 | ✓ PASS |
| Owned ROM present and reproducible | `cmake --build build/ci --target cpu_test runner_test gamebloke-run-control gamebloke-run`; `ls build/ci/generated/fixtures/owned-hle-cpufastset.gba` | no work to do; 576-byte ROM present; manifest sha256 matches | ✓ PASS |

Note: the canonical `cmake --workflow --preset ci` lane was **not** re-run on this pass, per the verification constraints. The orchestration context reports it green at this HEAD (expected 1338, ran 1337, 1 allowed skip). The targeted checks above independently exercise every phase-53 must-have.

### Probe Execution

No probe scripts are declared by this phase and none exist under `scripts/*/tests/probe-*.sh`. Step 7c: SKIPPED (no probes).

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
| ----------- | ---------- | ----------- | ------ | -------- |
| HLE-21 | 53-01, 53-02 | CpuFastSet own decode: 32-bit units, 21-bit count, fill bit 24, no bit-26, 8-word rounding with overshoot, rounded wrapped guard, count-0 abort, recorded register policy | ✓ SATISFIED | Planner/executor + 11 selector tests + contract/docs; all pass |
| HLE-22 | 53-03, 53-04 | Owned synthetic ROMs and evidence rows in public CI; installed-consumer/relocation check; owned synthetic content only | ✓ SATISFIED | Generated ROM + fixture row + runner gate + inventory/manifest + relocation; targeted gates green |

No orphaned requirements: Phase 53 in `REQUIREMENTS.md` maps only HLE-21 and HLE-22, both claimed by plans.

### Test Quality Audit

| Test File | Linked Req | Active | Skipped | Circular | Assertion Level | Verdict |
|-----------|-----------|--------|---------|----------|-----------------|---------|
| `tests/cpu_test.c` (`hle.cpufastset`) | HLE-21 | 41 | 0 | No | Value/Behavioral | PASS |
| `tests/runner_test.c` | HLE-21 | 45 | 0 | No | Value | PASS |
| `tests/gates/test_hle_parity.py` | HLE-21 | active | 0 | No | Behavioral | PASS |
| `tests/gates/hle_runner_cpufastset.cmake` | HLE-22 | active | 0 | No | Behavioral | PASS |
| `tests/gates/runner_relocation.cmake` | HLE-22 | active | 0 | No | Behavioral | PASS |

**Disabled tests on requirements:** 0 (the skip-pattern scan produced only false positives on `_exit(...)` and `.pending` field access). **Circular patterns detected:** 0 (fixture expected values are hardcoded literals, not generated by the system under test). **Insufficient assertions:** 0.

### Decision Coverage

No trackable decisions in CONTEXT.md (`check.decision-coverage-verify`: skipped, total 0). The CONTEXT decisions are prose-form and were honored in implementation (32-bit decode, 8-word rounding, rounded wrapped guard, count-0 abort, own planner, owned synthetic evidence, relocation check).

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
| ---- | ---- | ------- | -------- | ------ |
| — | — | None | — | No stubs, no `TBD`/`FIXME`/`XXX` debt markers, no empty implementations, no orphaned artifacts. The `XXXX` in `runner/run.c` is documentation of an escape sequence, not a debt marker. |

Info-level observations from `53-REVIEW.md` (IN-01..IN-06) remain out of the review-fix scope (`critical_warning` only) and none affects a must-have: the dead count-0 branch is defensive, the duplicated guard-base constant matches the CpuSet precedent, the contract "rounded source span" wording is imprecise for fill but the implemented guard reads exactly the bytes it describes, and the aligned-down policy is inherited CpuSet behavior.

### Human Verification Required

N/A — Infrastructure/foundation phase (emulator CPU/HLE internals and CI evidence). No user-facing elements; all acceptance criteria are programmatically verifiable and every behavior-dependent truth is exercised by a passing test.

### Gaps Summary

None. All 18 must-haves verified against the current codebase at HEAD `39fb3515`. The later-phase edits to shared files were inspected individually and none affects a Phase 53 must-have: the CpuFastSet decode/planner/executor/guard, the owned ROM generator, the fixture-index control row, the runner gate, the inventory/manifest rows, and the installed-consumer relocation run are unchanged and all their targeted gates pass. The phase goal is achieved: CpuFastSet has its own decode and register policy, and the batch evidence is integrated end to end with owned synthetic content only.

---

_Verified: 2026-12-10T23:03:17Z_
_Verifier: Claude (gsd-verifier)_
