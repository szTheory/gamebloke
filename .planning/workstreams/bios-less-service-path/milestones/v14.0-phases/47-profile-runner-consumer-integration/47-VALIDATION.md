---
phase: "47"
slug: "profile-runner-consumer-integration"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-09"
---

# Phase 47 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest/CMake with C test binaries, generated owned fixtures, and Python/CMake gates |
| **Config file** | `CMakeLists.txt`, `tests/core.cmake`, `tests/gates.cmake`, `tests/ci_gates.cmake`, `CMakePresets.json` |
| **Quick run command** | `cmake --build build/ci --target gamebloke-run cpu_test runner_test && ctest --test-dir build/ci -R '^(hle\.runner|gates\.hle\.evidence|runner\.(unit|relocation))' --output-on-failure` |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | ~180 seconds for the quick selector |

---

## Sampling Rate

- **After every task commit:** the quick selector above.
- **After every plan wave:** full `ctest --test-dir build/ci`.
- **Before `/gsd-verify-work`:** full `cmake --workflow --preset ci` green, plus hygiene for the evidence gate.
- **Max feedback latency:** 240 seconds.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 47-01-01 | 01 | 1 | HLE-08 | — | Generated `owned-hle-cpuset.gba` executes CpuSet via the runner and reports `hle:cpuset` with semantic effects | integration | `ctest --test-dir build/ci -R '^runner\.unit$'` | ✅ | ✅ green |
| 47-01-02 | 01 | 1 | HLE-08 | — | No-HLE control stops `no-bios-swi`; unsupported SWI under `agb-hle` stops `unsupported-hle-swi` | integration | `ctest --test-dir build/ci -R '^hle\.runner\.cpuset$'` | ✅ | ✅ green |
| 47-02-01 | 02 | 2 | HLE-08 | Tampering | Profile installs under `share/gamebloke/profiles/`; relocated runner reads it and keeps `hle:cpuset` + semantic effects | integration | `ctest --test-dir build/ci -R '^runner\.relocation$'` | ✅ | ✅ green |
| 47-03-01 | 03 | 2 | HLE-08 | Tampering | `contracts/hle-evidence.json` matches the CI inventory; `agb` v16 pin unchanged | gate | `ctest --test-dir build/ci -R '^gates\.hle\.evidence\.unit$'` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `tests/fixtures/instruction_image.c` — emit `owned-hle-cpuset.gba` in `generate_all`.
- [x] `tests/runner_test.c` — in-process HLE runner case; `GBL_RUNNER_TEST_COUNT` bump.
- [x] `tests/gates/runner_case.cmake` / `tests/core.cmake` — `hle.runner.cpuset` registration.
- [x] `CMakeLists.txt` — install the profile under `share/gamebloke/profiles/`.
- [x] `tests/gates/runner_relocation.cmake` — relocated runner + profile assertion; update expected install assets.
- [x] `contracts/hle-evidence.json` + `tests/gates/test_hle_evidence.py` — manifest/inventory/pin gate.
- [x] Inventory updates: `tests/inventory/ci.txt`, `asan.txt`, `hygiene.txt` (exact labels).

*No framework install needed; CTest is present.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| — | — | All phase behaviors have automated verification. | — |

*All phase behaviors have automated verification.*

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 240s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** 2026-12-09 — 15/15 targeted tests passed

## Validation Audit 2026-12-09

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
