---
phase: 26-isolated-retroarch-setup-and-first-use-guide
verified: "2026-12-01T08:33:35Z"
status: passed
score: "4/4 must-haves verified"
covered_files:
  - .planning/phases/26-isolated-retroarch-setup-and-first-use-guide/26-01-PLAN.md
  - .planning/phases/26-isolated-retroarch-setup-and-first-use-guide/26-01-SUMMARY.md
  - .planning/phases/26-isolated-retroarch-setup-and-first-use-guide/26-02-PLAN.md
  - .planning/phases/26-isolated-retroarch-setup-and-first-use-guide/26-02-SUMMARY.md
  - docs/retroarch-first-use.md
  - docs/verify.md
  - scripts/linux-lane.sh
  - scripts/prepare-retroarch.py
  - tests/core.cmake
  - tests/gates/linux_snapshot_docker.sh
  - tests/inventory/ci.txt
  - tests/retroarch_preflight_test.py
covered_digest: "v4:sha256:8a0cae27675d480b69c05e19cce27360b9cbfcba6e62bf3fc582a8310abc5e54"
behavior_unverified: 0
overrides_applied: 0
decision_coverage:
  honored: 0
  total: 0
  not_honored: []
human_verification: []
---

# Phase 26: Isolated RetroArch Setup and First-Use Guide Verification

**Phase Goal:** A developer can prepare and inspect a direct RetroArch launch for the installed Gamebloke core and generated diagnostic, and see what the evidence supports.
**Verified:** 2026-12-01T08:33:35Z
**Status:** passed
**Re-verification:** No — initial verification; no prior VERIFICATION.md existed.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | A developer can prepare and inspect a command that names the installed Gamebloke module, generated .gba diagnostic, dedicated config, and installed metadata path, without creating a persistent playlist association. | ✓ VERIFIED | The production helper validates the installed module and matching metadata, binds the diagnostic to its source-addressed manifest entry and digest, writes the task config, and prints argv containing env, task-local XDG_CONFIG_HOME/TMPDIR, --config, -L, and the exact diagnostic. The real macOS arm64 producer rehearsal built and installed the real component, generated the manifest-selected diagnostic, and matched the exact emitted argv and config paths; its executable stub marker remained absent. Synthetic tests also check the Linux .so and macOS .dylib layouts. See [helper](../../../../scripts/prepare-retroarch.py#L290) and [positive preflight](../../../../tests/retroarch_preflight_test.py#L277). |
| 2 | Every configured writable path stays under the fresh task root, normal profile and playlist sentinels remain unchanged, and wrong or unsafe inputs refuse before config creation; the required checks exercise both layouts without launching RetroArch. | ✓ VERIFIED | The helper validates inputs before writing, rejects a mismatched module, metadata, diagnostic path/extension/digest, symlink or escaping paths, and non-empty roots, then directs all 17 writable config keys under the task root. The preflight's positive and refusal cases assert exact paths, unchanged profile/playlist/install sentinels, empty stdout on refusal, fresh-root recovery, and an absent launch marker. The targeted CTest passed 1/1 in 0.39 seconds after the WR-01 fix; the final canonical local workflow evidence reports 553 tests run, 726 allowed skips, and zero failures. See [preflight test](../../../../tests/retroarch_preflight_test.py#L336), [CTest wiring](../../../../tests/core.cmake#L89), and [CI inventory](../../../../tests/inventory/ci.txt#L1220). |
| 3 | A developer can find and follow the guide through install, local diagnostic generation and verification, and command preparation for the supported platform matrix. | ✓ VERIFIED | The guide is linked from [developer verification](../../../../docs/verify.md#L112). It lists Linux x86_64 and macOS arm64 module/metadata layouts and gives copyable configure, build, component-install, exact manifest selection, and helper invocations. Its checked-in target names match [CMake install rules and provenance target](../../../../CMakeLists.txt#L237) and the manifest-backed generator. The focused guide contract test checks both platform rows, flags, link resolution, and target names. The real local rehearsal passed on macOS arm64. See [guide](../../../../docs/retroarch-first-use.md#L1). |
| 4 | The guide limits claims to the tested evidence, states persistent cartridge saves and save states are unsupported, bounds audio evidence to the scripted Libretro callback, and keeps actual RetroArch discovery/presentation as a separate Phase 27 gate. | ✓ VERIFIED | The guide matches the checked-in metadata's false save/state declarations and the [Phase 24.1 verification](../../../../.planning/milestones/v7.0-phases/24.1-diagnostic-libretro-session-foundation/24.1-VERIFICATION.md#L31) and [Phase 25 verification](../25-installable-libretro-core-and-relocated-module-proof/25-VERIFICATION.md#L38). It explicitly says Phase 26 prepares and checks the command/config only; actual startup, discovery, presentation, host audio, and profile effects were separate runtime evidence. The owner subsequently completed Phase 27's permitted-host gate, recorded in its launch receipt and verification. The preflight verifies these guide claims and resolved links. |

**Score:** 4/4 observable truths verified; 0 present-but-behavior-unverified.

Roadmap success criteria 1–3 are covered by Truths 1, 2, and 3–4 respectively. Plan 26-01's four must-have truths are covered by Truths 1–2. Plan 26-02's four must-have truths are covered by Truths 3–4. The plan details are consolidated where they restate roadmap criteria; each detail is evidenced above.

### Required Artifacts

| Artifact | Expected | Status | Details |
|---|---|---|---|
| scripts/prepare-retroarch.py | Validate inputs, write a contained config, and print a direct command without launching RetroArch | ✓ VERIFIED | Substantive implementation; manifest, source, digest, exact module/info paths, output containment, and POSIX argv rendering traced to the actual CTest and local producer path. |
| tests/retroarch_preflight_test.py | Synthetic positive, refusal, guide, and no-launch contract tests | ✓ VERIFIED | Substantive five-test unittest file. Checks both platform layouts, 8 fixture-authority mutations, additional refusal controls, preservation/recovery, and guide claims. |
| tests/core.cmake | Register a required bounded preflight in the CI lane | ✓ VERIFIED | CI-only Python 3.8+ registration with -B and a 5-second timeout. |
| tests/inventory/ci.txt | Required canonical inventory entry | ✓ VERIFIED | Contains retroarch.setup.preflight with matching sorted labels at line 1220. |
| docs/retroarch-first-use.md | Supported matrix, actionable preparation instructions, and evidence boundaries | ✓ VERIFIED | Complete guide; link and claims are checked by the preflight. |
| docs/verify.md | Discoverable link to the first-use guide | ✓ VERIFIED | Relative link resolves to docs/retroarch-first-use.md and the test asserts the resolved target. |
| scripts/linux-lane.sh | Install Python for lanes that configure the CI test lane | ✓ VERIFIED | The ci, compile, and runner-audio package path includes python3. |
| tests/gates/linux_snapshot_docker.sh | Keep the synthetic Linux lane witness aligned with its package arguments | ✓ VERIFIED | The expected package string is gcc python3; tests/gates/linux_snapshot.cmake copies and invokes this script. |

All declared PLAN artifacts passed the GSD artifact query: 7/7 entries across both plans, including the shared test file. CMake and docs wiring was manually traced for the connections the generic key-link query did not resolve.

### Key Link Verification

| From | To | Via | Status | Details |
|---|---|---|---|---|
| scripts/prepare-retroarch.py | tests/fixtures/libretro-audio-manifest.json | Reads and validates fixture authority, artifact path, and digest | ✓ WIRED | Source references the fixed manifest and refuses mismatched authority/source/image data before writing. |
| scripts/prepare-retroarch.py | adapters/libretro/gamebloke_libretro.info | Compares installed info bytes with checkout metadata | ✓ WIRED | The selected installed info directory is also written to libretro_info_path. |
| tests/core.cmake | tests/retroarch_preflight_test.py | CI-only CTest invocation through Python | ✓ WIRED | Uses the found host interpreter with -B and a bounded timeout; inventory entry matches. |
| docs/retroarch-first-use.md | scripts/prepare-retroarch.py | Documented options match actual CLI | ✓ WIRED | Guide options are exercised against the production entry point by the synthetic CTest. |
| docs/retroarch-first-use.md | CMakeLists.txt | Install component and diagnostic provenance target named in copyable commands | ✓ WIRED | CMake declares GameblokeLibretro and gbl_libretro_audio_provenance; the guide test checks both names against CMake. |
| docs/verify.md | docs/retroarch-first-use.md | Relative developer-guide link | ✓ WIRED | Link resolves to the checked-in guide and is asserted by the preflight. |
| tests/gates/linux_snapshot.cmake | tests/gates/linux_snapshot_docker.sh | Copies and invokes the synthetic Docker witness | ✓ WIRED | The witness expects the exact CI package set supplied by scripts/linux-lane.sh. |

The generic key-link query confirmed all three Plan 26-01 links and the guide-to-helper link. It did not recognize the copyable CMake target names or Markdown relative link as path references; those connections were confirmed directly in source and by the guide test.

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Produces real data | Status |
|---|---|---|---|---|
| Prepared command | Installed module and diagnostic argv | Validated installed component and manifest-bound local generated image | Yes | ✓ FLOWING |
| retroarch.cfg | core/info directories and mutable path values | Validated installed paths and task-root path map | Yes | ✓ FLOWING |
| First-use guide | Platform layout, targets, manifest path, evidence scope | CMake install/generator targets, fixture manifest, metadata, and prior phase reports | Yes; checked against source contracts | ✓ FLOWING |

The command and config are generated from validated paths, not static fallback data. This phase has no application UI or database-backed rendering path.

### Behavioral Spot-Checks

| Behavior | Command/evidence | Result | Status |
|---|---|---|---|
| Synthetic preparation, refusal, recovery, profile preservation, and guide contract | Configure a disposable CI lane and run CTest selector retroarch.setup.preflight | 1/1 passed in 0.39 seconds; no RetroArch launch marker; temporary build tree removed. | ✓ PASS |
| Real installed component and generated diagnostic flow | Configure local-libretro; build gamebloke_libretro and gbl_libretro_audio_provenance; install GameblokeLibretro; run prepare-retroarch.py with a task-owned executable stub; inspect argv/config | Passed on macOS arm64. Exact command and installed paths matched; all 17 writable paths were task-local; stub marker absent; task tree removed. | ✓ PASS |
| Canonical local CI workflow on final committed test set | cmake --workflow --preset ci | Supplied final-run evidence: 553 tests run, 726 allowed skips, zero failures. Not repeated during this verification. | ✓ PASS |

### Probe Execution

Not applicable — the phase plans and success criteria declare no probe scripts or probe markers.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|---|---|---|---|---|
| SETUP-01 | 26-01-PLAN.md | Prepare a direct launch using the installed core and generated diagnostic, with task-root writable paths and no persistent playlist association | ✓ SATISFIED | Truths 1–2; real producer rehearsal and passing synthetic preflight establish preparation and its boundaries. |
| DOC-01 | 26-02-PLAN.md | Provide supported platform/install guidance and precise save, audio, consumer, and live-app evidence limits | ✓ SATISFIED | Truths 3–4; guide contract test plus source cross-checks against metadata and prior verification reports. |

Each requirement ID declared in the plans appears above. REQUIREMENTS.md maps no additional requirement to Phase 26; APP-01 remains Phase 27's separate pending blocking-human requirement.

### Test Quality Audit

| Test File | Linked Requirement | Active | Skipped | Circular | Assertion Level | Verdict |
|---|---|---:|---:|---:|---|---|
| tests/retroarch_preflight_test.py | SETUP-01, DOC-01 | 5 test methods; all ran through the selected CTest | 0 disabled | 0 detected | Exact values, command/config contracts, refusal state and recovery | PASS |

No linked tests are disabled. Synthetic files provide test inputs; expected command/config values are asserted independently, and no fixture is generated by running RetroArch or the helper. No test-quality blocker was found.

### Review and Security

The review's single WR-01 warning was closed by adding eight independent fixture-authority mutation controls; the [disposition ledger](26-REVIEW-DISPOSITION.md) records the reviewer follow-up and passing targeted preflight. The [security audit](26-SECURITY.md) reports threats_open: 0. The new authority-refusal cases are present in the verified preflight source.

### Decision Coverage

No trackable decisions in CONTEXT.md (0/0).

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|---|---:|---|---|---|
| — | — | None | — | No unresolved debt markers, placeholders, empty user-visible implementations, or disabled requirement tests found. The X characters in mktemp templates are temporary-name patterns, not XXX debt markers. |

### Human Verification Required

N/A for Phase 26. All phase-specific preparation, refusal, config, guide, and evidence-scope checks are machine-checkable and passed. No RetroArch process was launched. Actual application discovery, visible presentation, and runtime profile effects remain APP-01's Phase 27 blocking-human gate on a permitted host; they are not Phase 26 UAT.

### Gaps Summary

No Phase 26 goal gaps remain. The helper and guide enable a developer to inspect a direct command for the installed module and manifest-bound diagnostic, with isolated task-root settings and an explicit limit on what the evidence proves. The report does not claim actual RetroArch startup, core discovery, visible output, host audio, or runtime profile behavior; Phase 27 remains responsible for those observations.

---

_Verified: 2026-12-01T08:33:35Z_
_Verifier: the agent (gsd-verifier)_
