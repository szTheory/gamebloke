---
phase: "35"
slug: "matched-release-baseline"
status: draft
nyquist_compliant: false
wave_0_complete: false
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
| **Full suite command** | `cmake --workflow --preset diagnostics-arm` in the isolated Phase 35 worktree |
| **Estimated runtime** | Measure during execution; the host benchmark interval excludes fixture setup and CTest time. |

## Sampling Rate

- After each implementation task, run its focused validator or exact CTest selector.
- After the benchmark driver changes, run the full local five-sample-per-mode Release matrix.
- Before phase verification, run the one-mode positive characterization and the deliberate stop/invalid-frame control through the existing ARM diagnostics route.
- Report host setup/build/test duration separately from guest elapsed time and throughput.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---|---|---:|---|---|---|---|---|---|---|
| 35-01-01 | 01 | 1 | PERF-01, PERF-02 | T-35-01/02 | Keep fixture admission, exact test selection, missing/skipped results, and the real short-work refusal visible | ARM CTest integration + negative control | `ctest --test-dir "$PHASE35_BUILD" -R '^homebrew\.rkanoid\.gameplay$' --output-on-failure --no-tests=error --output-junit "$PHASE35_BUILD/phase35-junit.xml" && python3 tests/gates/phase35_benchmark.py validate-arm --junit "$PHASE35_BUILD/phase35-junit.xml"` | Existing fixture route; Phase 35 integration is new | ⬜ pending |
| 35-01-02 | 01 | 1 | PERF-01, PERF-02 | T-35-01/02/03 | Reject stale source/build/fixture identity, missing samples, early stop, invalid frame, and mismatched guest work | Receipt consistency + five-mode fresh-state benchmark | `python3 tests/gates/phase35_benchmark.py validate --receipt "$PHASE35_RECEIPT" --self-test` | Wave 0: driver and validator are created in 35-01-01 | ⬜ pending |

## Wave 0 Requirements

- Add the dedicated benchmark entry point, strict receipt validator, and bounded negative controls as part of task 35-01-01.
- Existing CMake/CTest and Python infrastructure covers the phase; no new framework or package is needed.
- Run fixture admission and timing while the existing worker owns the generated `.bin`; do not depend on the gate's temporary image after cleanup.

## Manual-Only Verifications

All Phase 35 behavior is objectively machine-checkable. No owner UAT is planned.

## Validation Sign-Off

- [ ] All tasks have automated verification or an explicit Wave 0 dependency.
- [ ] Sampling continuity: no three consecutive tasks without automated verification.
- [ ] Wave 0 covers all missing test infrastructure.
- [ ] No watch-mode flags.
- [ ] `nyquist_compliant: true` set after implementation and command verification.

**Approval:** pending
