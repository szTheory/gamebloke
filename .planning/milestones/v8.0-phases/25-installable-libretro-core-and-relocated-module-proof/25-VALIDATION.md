---
phase: "25"
slug: "installable-libretro-core-and-relocated-module-proof"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-01"
---

# Phase 25 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CMake 3.25+ and CTest |
| **Config file** | `CMakePresets.json`, `tests/gates.cmake`, and phase test drivers under `tests/gates/` |
| **Quick run command** | `cmake --workflow --preset hygiene` |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | ~535 seconds for the latest hosted macOS CTest suite, plus configure/build setup |

## Sampling Rate

- **After every task commit:** Run the focused CTest named in the task's verify block; use `cmake --workflow --preset hygiene` for repository hygiene and policy checks.
- **After every plan wave:** Run the phase-relevant package or local consumer CTests, followed by the canonical `cmake --workflow --preset ci` when the changes affect the required CI lane.
- **Before `$gsd-verify-work`:** The hosted package matrix and the local consumer checks must be green.
- **Max feedback latency:** 600 seconds for the full hosted macOS CI test suite.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 25-01-01 | 01 | 1 | PKG-01 | T-25-01, T-25-02 | Scratch stays under the build root; the moved package has the exact regular-file layout and source digests. | integration | `cmake --workflow --preset ci` (includes `libretro.package.layout`) | ✅ `tests/gates/libretro_package.cmake` | ✅ green; hosted Ubuntu and macOS passed |
| 25-01-02 | 01 | 1 | PKG-01 | T-25-01, T-25-02 | Default install omits the Libretro pair; missing or misnamed files produce distinct refusals and cleanup is checked. | integration | `ctest --test-dir <ci-build> --verbose --no-tests=error -R '^libretro[.]package[.]layout$'` | ✅ `tests/gates/libretro_package.cmake` | ✅ green; hosted package test passed on both hosts |
| 25-02-01 | 02 | 2 | SMOKE-01 | T-25-03, T-25-04 | Consumer loads only the verified moved module, clears loader overrides, and keeps the generated diagnostic in the local lane. | integration | `ctest --test-dir <local-libretro-build> --verbose --no-tests=error -R '^libretro[.]frontend[.]audio$'` | ✅ `tests/gates/libretro_relocated_consumer.cmake` | ✅ green; retained local audio run passed |
| 25-02-02 | 02 | 2 | SMOKE-01 | T-25-03, T-25-04 | Missing or misnamed artifacts stop before child launch; CI refusal and inventory separation protect local-only inputs. | integration | `ctest --test-dir <local-libretro-build> --verbose --no-tests=error -R '^libretro[.]frontend[.](relocated_artifacts|duplicate)$'` | ✅ `tests/gates/libretro_relocated_consumer.cmake` | ✅ green; refusal and positive controls passed |

## Wave 0 Requirements

Existing CMake and CTest infrastructure covers all phase requirements. No Wave 0 setup was required.

## Manual-Only Verifications

All Phase 25 behaviors have automated verification. Hosted native execution was authorized and inspected for commit `7f48f13`; no Phase 25 manual-only behavior remains.

## Validation Sign-Off

- [x] All tasks have automated verification.
- [x] Sampling continuity is maintained across both plan waves.
- [x] No Wave 0 gaps remain.
- [x] No watch-mode flags are used.
- [x] The full-suite feedback window is bounded by the 10-minute hosted job budget.
- [x] `nyquist_compliant: true` is set in frontmatter.

**Approval:** approved 2026-12-01
