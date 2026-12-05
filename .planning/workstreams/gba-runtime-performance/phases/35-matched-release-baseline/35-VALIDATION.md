---
phase: "35"
slug: "matched-release-baseline"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-04"
---

# Phase 35 — Validation Strategy

> Per-phase validation contract for the matched Release benchmark and its CI characterization.

## Test Infrastructure

| Property | Value |
|---|---|
| **Framework** | C17, CMake/CTest, Python standard library |
| **Config file** | `CMakePresets.json`, `tests/diagnostics.cmake` |
| **Quick run command** | `ctest --test-dir "$PHASE35_BUILD" -R '^homebrew\.rkanoid\.gameplay$' --output-on-failure --no-tests=error --output-junit "$PHASE35_BUILD/phase35-junit.xml" && python3 tests/gates/phase35_benchmark.py validate-arm --junit "$PHASE35_BUILD/phase35-junit.xml"` |
| **Full suite command** | `python3 tests/gates/phase35_benchmark.py run --source "$PHASE35_SOURCE" --toolchain-root "$PHASE35_TOOLCHAIN_ROOT" --receipt "$PHASE35_RECEIPT"` (the retained 25-sample run is validated below; this audit did not repeat it) |
| **Estimated runtime** | The retained matrix recorded 1,089.997 seconds of collection, plus 58.161 seconds for ARM CTest, 1.813 seconds for configure, and 0.278 seconds for build. The unavailable outer worker duration is not inferred. |

## Sampling Rate

- After task 35-01-01, run the exact ARM CTest selector, emit JUnit, and validate that it contains exactly one passing required row. The final canonical run completed in 58.161 seconds.
- After task 35-01-02, collect five fresh Release samples in each of five modes, then validate the retained receipt and its negative controls. The retained guest collection interval is 1,089.997 seconds.
- Before phase verification, validate the selected `core/neutral` replay and source/build handoff. Keep configure, build, CTest, guest elapsed time, and throughput separate.
- Final hardening reran the bounded canonical build/CTest/receipt path, reusing the retained 25-sample matrix. Standalone receipt, JUnit, replay, and negative-control checks provide separate replayable evidence.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---|---|---:|---|---|---|---|---|---|---|
| 35-01-01 | 01 | 1 | PERF-01, PERF-02 | T-35-01/02 | Keep fixture admission, exact test selection, missing/skipped results, and the real short-work refusal visible | ARM CTest integration + negative control + JUnit validation | `ctest --test-dir "$PHASE35_BUILD" -R '^homebrew\.rkanoid\.gameplay$' --output-on-failure --no-tests=error --output-junit "$PHASE35_BUILD/phase35-junit.xml" && python3 tests/gates/phase35_benchmark.py validate-arm --junit "$PHASE35_BUILD/phase35-junit.xml"` | ✅ | ✅ passed |
| 35-01-02 | 01 | 1 | PERF-01, PERF-02 | T-35-01/02/03 | Reject stale source/build/fixture identity, missing samples, early stop, invalid frame, and mismatched guest work | Receipt consistency + five-mode fresh-state benchmark | `python3 tests/gates/phase35_benchmark.py validate --receipt "$PHASE35_RECEIPT" --self-test` | ✅ | ✅ passed |

## Wave 0 Requirements

- [x] Add the dedicated benchmark entry point, strict receipt validator, and bounded negative controls as part of task 35-01-01.
- [x] Existing CMake/CTest and Python infrastructure covers the phase; no new framework or package was needed.
- [x] Run fixture admission and timing while the existing worker owns the generated `.bin`; retain a separately checked replay image for Phase 36.

## Manual-Only Verifications

All Phase 35 behavior is objectively machine-checkable. No owner UAT is planned.

## Audit Evidence

- The final Release receipt is `private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json`, SHA-256 `870724701c424d4c7cf2dd7072103a0b3187025acc0179861814454e6ddf5b5b`. It contains 25 accepted samples: five per required mode. Its effective source-manifest digest is `f9a4e0c1e539d0afe3904eb48baad4a5118938cdde4f71c6463e832bfe85c409`.
- The final canonical run reran configure/build and the exact ARM CTest selector, reused and validated the retained 25-sample matrix, and wrote `private/phase35-matched-release-baseline/evidence/phase35-arm-single.xml`. The receipt binds that JUnit by SHA-256 `bda0888368ce21496ce45ca9c8edf4c275bbabac17b4942a14703ec7f2137e86`; the XML contains exactly one executed `homebrew.rkanoid.gameplay` testcase with no skip, failure, or error. The route's real short-work process was refused as `invalid-guest-work`.
- The standalone receipt command `python3 -B tests/gates/phase35_benchmark.py validate --receipt private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json --self-test` exited 0 with `phase35: release receipt ok`. Self-tests cover fixture/source/build identity, unsafe receipt paths and fixture authority, altered source/build/replay handoff and build-command arrays, source-manifest changes including a non-string path entry, missing/skipped/duplicate samples, invalid timing, insufficient work with and without positive audio/video callbacks, invalid frame, nonneutral timed input, duplicate JSON keys, nonfinite JSON, invalid replay/collection timeouts, cleanup of a timed-out process group whose child ignores SIGTERM, delayed process creation, an absolute outer deadline, and selector setup failure after launch. The new build-command controls mutate the receipt's compile and Ninja command arrays while leaving their evidence digests unchanged and require `wrong-build-identity`.
- The standalone JUnit command `python3 -B tests/gates/phase35_benchmark.py validate-arm --junit private/phase35-matched-release-baseline/evidence/phase35-arm-single.xml` exited 0 with `phase35: arm JUnit ok test=homebrew.rkanoid.gameplay passed=1`. The selected unprofiled `core/neutral` replay also exited 0 and recorded neutral input, 24 warm-up frames, and 120 measured guest frames.
- The receipt binds the replay argv, source locator, build commands, executable, and fixture reconstruction. The matrix worker's outer duration is explicitly unavailable; only measured collection and separately recorded configure/build/CTest durations are reported. The 25-sample collection was not repeated during hardening.
- The current benchmark, CMake integration, plan and summary were inspected. Both planned tasks retain automated evidence; the focused process-group, deadline, callback-bearing short-work and malformed-manifest self-tests close the code-review and roadmap-criterion gaps.

## Validation Sign-Off

- [x] All tasks have automated verification or an explicit Wave 0 dependency.
- [x] Sampling continuity: no three consecutive tasks without automated verification.
- [x] Wave 0 covers all missing test infrastructure.
- [x] No watch-mode flags.
- [x] `nyquist_compliant: true` set after implementation and command verification.

**Verification:** The final canonical run's ARM CTest/JUnit and reused five-mode receipt passed. The standalone receipt self-test, JUnit validator and selected core/neutral replay passed. The original 25-sample collection was preserved and not repeated during hardening.

**Approval:** validated

## Validation Audit 2026-12-04

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
