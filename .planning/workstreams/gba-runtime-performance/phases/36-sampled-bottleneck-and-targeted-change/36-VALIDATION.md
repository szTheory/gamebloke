---
phase: "36"
slug: "sampled-bottleneck-and-targeted-change"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-04"
---

# Phase 36 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CMake + CTest; C17 project |
| **Config file** | `CMakeLists.txt`, `CMakePresets.json` |
| **Quick run command** | `ctest --test-dir "$PHASE36_FOCUSED_BUILD" -R "$PHASE36_FOCUSED_TEST_RE" --output-on-failure --no-tests=error --output-junit "$PHASE36_FOCUSED_BUILD/phase36-focused.xml"`. Resolve the test after profiling and run it on the base and candidate before the slower fixture route. |
| **Full suite command** | `sh scripts/verify-phase12-fast.sh` only if the change spans beyond the selected boundary |
| **Estimated runtime** | Measure the focused command after selecting the affected boundary. Phase 35 measured 58.161 seconds for the ARM fixture check and oracle, so reserve that route and the longer replays for candidate acceptance. |

## Sampling Rate

- **After each candidate edit:** Run the focused behavior, timing, or refusal check for the path selected by the profile. Resolve failures before running the fixture and replay suite.
- **After candidate verification:** Run the exact admitted fixture route with fresh state, replay, changed-input control, and valid-frame checks.
- **Before `$gsd-verify-work`:** Retain the Phase 35 receipt binding, profile-binary identity, sampler settings, repeated/focused attribution, candidate source identity, and focused replay evidence.
- **Feedback latency:** Use the measured duration of the focused command; do not derive emulator throughput from the profile run or CTest duration.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 36-01-01 | 01 | 1 | PERF-03 | T-36-01/02/03/05/06 | Validate the final Phase 35 receipt and completed gate. Reject unsafe input/output paths, foreign or stale PIDs, unusable window evidence, and uncorroborated stacks. | Receipt and path/process controls + bounded native sampling + attribution check | `python3 -B tests/gates/phase35_benchmark.py validate --receipt "$PHASE36_BASELINE_RECEIPT"`<br>`python3 -B tests/gates/phase36_profile.py preflight --receipt "$PHASE36_BASELINE_RECEIPT" --source-dir "$PHASE36_BASE_SRC" --self-test`<br>`python3 -B tests/gates/phase36_profile.py attribution --receipt "$PHASE36_BASELINE_RECEIPT" --profile "$PHASE36_PHASE_DIR/36-PROFILE.json" --capture-dir "$PHASE36_CAPTURE_DIR" --self-test` | Phase 35 validator exists. Task adds the capture and profile checker. | ✅ passed |
| 36-01-02 | 01 | 1 | PERF-03 | T-36-03/04/06 | Preserve fixed guest work, outputs, and changed-input distinction. Reject altered candidate/source, stale or invalid JUnit, and missing, unselected, or skipped tests. | Isolated Release replay + CTest/JUnit + candidate consistency | `(cd "$PHASE36_CANDIDATE_SRC" && ctest --test-dir build/diagnostics-arm -R '^homebrew\.rkanoid\.gameplay$' --output-failure --no-tests=error --output-junit build/diagnostics-arm/phase36-rkanoid.xml)`<br>`ctest --test-dir "$PHASE36_FOCUSED_BUILD" -R "$PHASE36_FOCUSED_TEST_RE" --output-failure --no-tests=error --output-junit "$PHASE36_FOCUSED_BUILD/phase36-focused.xml"`<br>`python3 -B tests/gates/phase36_profile.py candidate --receipt "$PHASE36_BASELINE_RECEIPT" --profile "$PHASE36_PHASE_DIR/36-PROFILE.json" --candidate "$PHASE36_PHASE_DIR/36-CANDIDATE.json" --source-dir "$PHASE36_BASE_SRC" --candidate-src "$PHASE36_CANDIDATE_SRC" --patch "$PHASE36_CANDIDATE_PATCH" --self-test` | Fixture route exists. Task extends the checker and selects a focused test from attribution. | ✅ passed |

## Wave 0 Requirements

The final Phase 35 receipt, ARM result, selected `core/neutral` replay, source reconstruction and changed-input controls passed before profiling. Phase 36's receipt, source, capture and candidate checks passed below.

- [x] Require the completed Phase 35 verification and strictly validate the final receipt, its ARM gate and its selected `core/neutral` replay before launching.
- [x] Add the local consistency and negative controls for receipt/build/workload identity, unsafe inputs and outputs, foreign/stale processes, and out-of-window capture. Use the existing `--window-markers` and require sampler start/end to lie within the final guest JSON's `CLOCK_MONOTONIC` window.
- [x] Choose any subsystem regression command only after the profile identifies the affected path.

## Manual-Only Verifications

Automated checks cover receipt scope, approved paths, target process identity, measured-window containment, output, replay and candidate reconstruction. The executor reviews the observed named stacks and their attribution limits. If the stacks fail to resolve or corroboration leaves the dominant path ambiguous, record the blocker and stop before target selection. No owner UAT is planned.

## Validation Sign-Off

- [x] All tasks have an automated verify command or a Wave 0 dependency.
- [x] Sampling continuity: no three consecutive tasks without automated verification.
- [x] Wave 0 covers all missing report checks and Phase 35 prerequisites.
- [x] No watch-mode flags.
- [x] `nyquist_compliant: true` set after plan and verification commands are finalized.

**Approval:** verified by passing receipt, profile, candidate, replay, ARM and focused test gates; no owner UAT is required.
