---
phase: 25-installable-libretro-core-and-relocated-module-proof
verified: 2026-12-01T04:21:23Z
status: human_needed
score: 7/7 must-haves verified; required workflow is red
covered_files:
  - .planning/phases/25-installable-libretro-core-and-relocated-module-proof/25-01-PLAN.md
  - .planning/phases/25-installable-libretro-core-and-relocated-module-proof/25-01-SUMMARY.md
  - .planning/phases/25-installable-libretro-core-and-relocated-module-proof/25-02-PLAN.md
  - .planning/phases/25-installable-libretro-core-and-relocated-module-proof/25-02-SUMMARY.md
  - CMakeLists.txt
  - tests/core.cmake
  - tests/gates/libretro_install_helpers.cmake
  - tests/gates/libretro_package.cmake
  - tests/gates/libretro_relocated_consumer.cmake
  - tests/inventory/ci.txt
  - tests/inventory/local-libretro.txt
covered_digest: "v4:sha256:1863495d24ba7dd296c76e78ad1c6b64b44c5db0353e6a7af12af92d2a5a315c"
behavior_unverified: 0
overrides_applied: 0
decision_coverage:
  honored: 0
  total: 0
  not_honored: []
human_verification:
  - test: "Inspect the single owner-authorized hosted retry with a 10-minute macOS ARM diagnostics budget."
    expected: "The required workflow jobs complete green, including both package-layout checks and admitted diagnostics; if any required job is red, stop without another retry and keep Phase 25 pending."
    why_human: "Hosted native runners and the required workflow result cannot be established by local checks. The owner authorized exactly one retry with a 10-minute diagnostics limit."
---

# Phase 25: Installable Libretro Core and Relocated Module Proof — Verification Report

**Phase Goal:** A developer can install the Gamebloke Libretro core and its matching metadata together and verify the module after moving the install.
**Verified:** 2026-12-01T04:21:23Z
**Status:** human_needed — package results pass; one authorized hosted retry pending

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | The `GameblokeLibretro` component installs the same-basename module and `.info` to the required relative destinations, while the default install omits both. | ✓ VERIFIED | [CMakeLists.txt](../../../CMakeLists.txt#L238) defines the paired, default-excluded install rules. The recorded native macOS `libretro.package.layout` run passed its default-install and package checks in `final-entrypoint.log` (0.48 s). |
| 2 | The content-free package gate checks the exact moved layout and digests, rejects missing or misnamed artifacts, and is selected by the existing CI package workflow. | ✓ VERIFIED | [libretro_install_helpers.cmake](../../../tests/gates/libretro_install_helpers.cmake#L250) checks the exact file list, regular non-symlink files, and SHA-256 identity. [libretro_package.cmake](../../../tests/gates/libretro_package.cmake#L62) exercises default exclusion, relocation, and three distinct refusal controls. [tests/core.cmake](../../../tests/core.cmake#L88), the `ci.txt` inventory row, and the workflow's Ubuntu/macOS build matrix wire the check using only build-module and metadata inputs. The local macOS run passed; hosted outcomes are recorded separately below. |
| 3 | The Phase 25 package candidate passes the required hosted Ubuntu x86_64 and macOS arm64 jobs. | ✓ VERIFIED | Corrected candidate `4e21bc9` passed `libretro.package.layout` in both native build jobs: 0.09 s on Ubuntu and 0.86 s on macOS. The full workflow's `CI required` job failed separately because the macOS ARM diagnostics job was cancelled at its 8-minute limit; details and timing are recorded below. |
| 4 | The local audio consumer loads the module from the moved install and runs the generated, BIOS-free diagnostic from an unrelated working directory. | ✓ VERIFIED | [libretro_relocated_consumer.cmake](../../../tests/gates/libretro_relocated_consumer.cmake#L28) preflights the moved package, derives its absolute module path, clears loader overrides, and invokes the consumer. The retained local `final-local.log` records the moved `.dylib` path and a passing `libretro.frontend.audio` run (44.55 s). |
| 5 | The consumer still checks guest output, content refusals, unsupported-feature state and buffer postconditions, deterministic replay, and retry/recovery behavior through the relocated module. | ✓ VERIFIED | [libretro_frontend_test.c](../../../tests/libretro_frontend_test.c#L1490) asserts malformed-content refusals; lines 1598–1632 check unsupported serialization/save-memory behavior; the reset/replay and audio/input/guest-stop contracts run in audio mode. The retained local `final-local.log` shows the `libretro.tracer`, `libretro.audio`, `libretro.input`, and `libretro.lifecycle` PASS lines and a successful child exit. |
| 6 | Missing module, missing metadata, and misnamed metadata stop before consumer launch, while an intact package reaches the launch probe. | ✓ VERIFIED | [libretro_relocated_consumer.cmake](../../../tests/gates/libretro_relocated_consumer.cmake#L134) checks the three mutated copies and the positive control. The retained local `final-local.log` records all three blocked launches with child status `not-run`, then the intact-package probe's expected child status `73`; the CTest control passed in 0.20 s. |
| 7 | Generated diagnostic bytes and guest-backed checks stay in the local-only lane and outside the content-free public package test. | ✓ VERIFIED | [CMakeLists.txt](../../../CMakeLists.txt#L675) registers guest checks only for `local-libretro`; [tests/core.cmake](../../../tests/core.cmake#L88) registers the package test only for `ci` and passes no fixture. The local driver refuses any nonempty `CI` environment before scratch or diagnostic inspection; the retained local `ci-refusal.log` confirms configure refusal before fixture generation. Neither local test appears in the CI inventory. |

**Score:** 7/7 observable truths verified. The separate required workflow gate remains red because the macOS ARM diagnostics job exceeded its configured time limit.

### Required Artifacts

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `CMakeLists.txt` | Paired, opt-in component install and local-only consumer registration | ✓ EXISTS + SUBSTANTIVE + WIRED | Install rules name `GameblokeLibretro`, use relative destinations, and exclude both files from default installation; local CTest passes the built module and generated image through the driver. |
| `tests/core.cmake` | Content-free CI package test registration | ✓ EXISTS + SUBSTANTIVE + WIRED | Registers `libretro.package.layout` only in the `ci` lane with module and metadata paths. |
| `tests/gates/libretro_install_helpers.cmake` | Checked scratch, install, move, layout, and identity helpers | ✓ EXISTS + SUBSTANTIVE + WIRED | Included by both package and relocated-consumer drivers; verifies scratch ownership/cleanup, exact paths, symlink boundaries, and digests. |
| `tests/gates/libretro_package.cmake` | Default exclusion, relocated package, and refusal checks | ✓ EXISTS + SUBSTANTIVE + WIRED | Called by `tests/core.cmake`; recorded native package test passed. |
| `tests/gates/libretro_relocated_consumer.cmake` | Local consumer driver and preflight controls | ✓ EXISTS + SUBSTANTIVE + WIRED | Called from the local lane; validates installed artifacts before invoking the consumer and checks required semantic output. |
| `tests/inventory/ci.txt` | Required CI package inventory row | ✓ EXISTS + SUBSTANTIVE + WIRED | Contains the sorted `libretro.package.layout` row; local canonical CI inventory verification passed per retained phase evidence. |
| `tests/inventory/local-libretro.txt` | Local audio and artifact-control inventory rows | ✓ EXISTS + SUBSTANTIVE + WIRED | Contains the audio and relocated-artifact checks; both are excluded from CI and ASAN inventories. |

**Artifacts:** 7/7 verified. `verify.artifacts` also reported all declared PLAN artifacts present and substantive. The generic key-link query missed connections resolved through CMake includes and the runtime `CONSUMER` variable; I traced those source paths manually and verified the links below.

### Key Link Verification

| From | To | Via | Status | Details |
|---|---|---|---|---|
| `CMakeLists.txt` | `adapters/libretro/gamebloke_libretro.info` | `install(FILES ...)` | ✓ WIRED | Both module and metadata use the same component and relative install layout. |
| `tests/core.cmake` | `tests/gates/libretro_package.cmake` | CTest `-P` command | ✓ WIRED | CI-only test passes build root, configuration, module path, and metadata path. |
| `tests/gates/libretro_package.cmake` | `tests/gates/libretro_install_helpers.cmake` | `include()` and function calls | ✓ WIRED | Shared install/move and layout functions are called before and after negative controls. |
| `tests/gates/libretro_relocated_consumer.cmake` | `tests/gates/libretro_install_helpers.cmake` | `include()` and function calls | ✓ WIRED | Shared installation, relocation, preflight, and cleanup functions are used. |
| `tests/gates/libretro_relocated_consumer.cmake` | `tests/libretro_frontend_test.c` | CMake target path passed as `CONSUMER`, then executed with moved module path | ✓ WIRED | The driver passes only the verified moved module to the audio consumer. |
| `CMakeLists.txt` | `tests/gates/libretro_audio_fixture.cmake` | target dependency | ✓ WIRED | The frontend target depends on `gbl_libretro_audio_provenance`, which validates the generated local image before test execution. |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|---|---|---|---|---|
| Installed module | `BUILD_MODULE` | Built `gamebloke_libretro` target; copied by CMake component install; checked against installed module digest | Yes | ✓ FLOWING |
| Installed metadata | `METADATA_SOURCE` | Tracked `.info` source; installed and digest-compared | Yes | ✓ FLOWING |
| Guest diagnostic | `IMAGE` | Project-authored generator in the local lane, bound to its manifest and build-tree path, then opened by the existing dynamic consumer | Yes | ✓ FLOWING |

The CI package path has no fixture input. The diagnostic is generated only under ignored build output and is not copied into the component or public CI package test.

### Behavioral Spot-Checks

| Behavior | Command/evidence | Result | Status |
|---|---|---|---|
| Install, move, validate identity, and reject package mutations | Retained local `final-entrypoint.log` | 1/1 passed on native macOS arm64; exact pair, default omission, all three refusal reasons, and cleanup marker recorded | ✓ PASS |
| Run local diagnostic through moved module | Retained local `final-local.log` | 44.55 s; four required semantic PASS lines; relocated `.dylib` path shown | ✓ PASS |
| Stop launch for missing/misnamed files and reach intact positive control | Recorded `libretro.frontend.relocated_artifacts` CTest in the same `final-local.log` | 0.20 s; three `not-run` controls and child status `73` positive control | ✓ PASS |

These local checks do not satisfy the hosted gate described in truth 3.

### Corrected Report Hygiene Preflight

`cmake --workflow --preset hygiene` passed on the sanitized candidate: all 76
tests passed, with one expected `signature.owner_local` skip. `hygiene.tree`
passed. The disposable worktree was removed; its task-local log is retained.

For the authorized timeout adjustment, the fresh `cmake --workflow --preset
hygiene` run passed all 76 tests with one expected `signature.owner_local`
skip. The direct workflow-preflight controls also passed: both the raised
11-minute policy and the previous 8-minute budget were rejected, while the
10-minute workflow row matched the exact 600-second job manifest.

## Hosted CI Gate

- Corrected head: `4e21bc9de5e59c09bdbec70480b2b8654036584e`; [PR #12](https://github.com/szTheory/gamebloke/pull/12).
- [Run 46560821707](https://github.com/szTheory/gamebloke/actions/runs/46560821707) was cancelled when a PR body edit triggered the workflow's `edited` event and superseded the in-progress `synchronize` run. The workflow deliberately reruns every lane on `edited` events.
- [Run 46560897794](https://github.com/szTheory/gamebloke/actions/runs/46560897794) passed `hygiene`, both native builds, ASan, Linux ARM/Thumb diagnostics, and macOS Thumb diagnostics. `libretro.package.layout` passed in both native build jobs. Linux CTest took 284.50 s (1278 registered, 552 run, 726 allowed skips); macOS CTest took 507.57 s with the same inventory result.
- `diagnostics (darwin-arm64, arm)` reached 551/551 passing CTests and passed its one-test inventory post-check, but the job was cancelled at its configured 8-minute limit. Its CTest portion took 344.33 s; runner setup, toolchain, configure, and build consumed the remaining budget. `CI required` failed with `diagnostics=cancelled`, so the overall workflow is not green.
- The corrected package attempt passed both platforms, while the 8-minute macOS ARM diagnostics cap prevented the required workflow from going green. The owner authorized one retry with a 10-minute cap. The workflow, exact job-budget manifest, preflight baseline, and negative controls are being synchronized; the next hosted attempt is the only authorized retry. If any required job is red, stop without another retry. The initial path leak was removed from the current head.

### Probe Execution

No standalone `probe-*.sh` probe is declared by either plan or found under `scripts/`. The launch probe is an internal child control in `libretro.frontend.relocated_artifacts` and passed as recorded above.

### Test Quality Audit

| Test File | Linked Requirement | Disabled | Circular expected data | Assertion strength | Verdict |
|---|---|---|---|---|---|
| `tests/gates/libretro_package.cmake` | PKG-01 | No | No; it mutates copied package files only for refusal controls | Value/layout and digest checks | PASS |
| `tests/gates/libretro_relocated_consumer.cmake` | SMOKE-01 | No | No; the launch probe checks preflight sequencing | Behavioral child-status and marker assertions | PASS |
| `tests/libretro_frontend_test.c` | SMOKE-01 | No | No; generated diagnostic is input, while guest outputs are asserted separately | Behavioral, semantic output and postcondition assertions | PASS |

Disabled tests on requirements: 0. Circular patterns detected: 0. Insufficient assertions: 0.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|---|---|---|---|---|
| PKG-01 | 25-01 | Opt-in paired component install and exact relative layout on Ubuntu x86_64 and macOS arm64 | ? NEEDS HUMAN | Local macOS package behavior and CI selection are verified. The required candidate results from both hosted platform jobs are missing under the active authorization stop. |
| SMOKE-01 | 25-02 | Relocated dynamic consumer runs the generated no-BIOS diagnostic and checks guest behavior, refusals, and state/buffer postconditions | ✓ SATISFIED | Native macOS local audio test plus relocated-artifact preflight controls passed; diagnostic and content stay local-only. |

No other requirement is mapped to Phase 25; no orphaned Phase 25 requirement was found.

### Decision Coverage

No trackable decisions were found in `25-CONTEXT.md` by the installed decision-coverage check (0/0). The check is non-blocking.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|---|---:|---|---|---|
| `tests/gates/libretro_install_helpers.cmake` | 75 | `XXXXXXXXXX` | ℹ️ Info | This is the `mktemp` random-suffix template, not a `XXX` debt marker. No actual `TBD`, `FIXME`, `XXX`, placeholder, or empty-implementation issue was found. |

Disabled-test scan found none. The fixture generator writes a rights-documented test input; it does not derive expected results from the core under test.

## Human Verification Required

### 1. Hosted Phase 25 package matrix

**Test:** The owner renews authorization for a hosted run and approves a method to run the current Phase 25 candidate while keeping the no-stage/no-commit restriction active. Then run the candidate's `libretro.package.layout` check in both existing hosted jobs: Ubuntu x86_64 and macOS arm64.

**Expected:** Both hosted jobs pass the package layout check for this candidate and their results are recorded. Until then, PKG-01 and Phase 25 remain pending, and Phase 26 cannot auto-advance.

**Why human:** The previous hosted authorization is exhausted and STATE.md forbids another push or hosted run without renewal. Only the owner can renew that authority and approve a candidate-running method compatible with the separate no-stage/no-commit restriction. Local macOS or container checks cannot establish the hosted results.

## Gaps Summary

No implementation gaps were found in the install component, local consumer, package refusal controls, or their wiring. The phase is not complete because the two required hosted platform results have not been produced and the authorization to run them has not been renewed. Do not advance STATE or ROADMAP while this human gate is open.

---

_Verified: 2026-12-01T01:40:47Z_
_Verifier: the agent (gsd-verifier)_
