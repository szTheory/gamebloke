---
phase: "47"
slug: "profile-runner-consumer-integration"
status: draft
nyquist_compliant: false
wave_0_complete: false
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
| 47-01-01 | 01 | 1 | HLE-08 | — | Generated `owned-hle-cpuset.gba` executes CpuSet via the runner and reports `hle:cpuset` with semantic effects | integration | `ctest --test-dir build/ci -R '^hle\.runner\.cpuset$'` | ❌ W0 | ⬜ pending |
| 47-01-02 | 01 | 1 | HLE-08 | — | No-HLE control stops `no-bios-swi`; unsupported SWI under `agb-hle` stops `unsupported-hle-swi` | integration | `ctest --test-dir build/ci -R '^hle\.runner\.cpuset$'` | ❌ W0 | ⬜ pending |
| 47-02-01 | 02 | 2 | HLE-08 | Tampering | Profile installs under `share/gamebloke/profiles/`; relocated runner reads it and keeps `hle:cpuset` + semantic effects | integration | `ctest --test-dir build/ci -R '^runner\.relocation$'` | ❌ W0 | ⬜ pending |
| 47-03-01 | 03 | 3 | HLE-08 | Tampering | `contracts/hle-evidence.json` matches the CI inventory; `agb` v16 pin unchanged | gate | `ctest --test-dir build/ci -R '^gates\.hle\.evidence\.unit$'` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/fixtures/instruction_image.c` — emit `owned-hle-cpuset.gba` in `generate_all`.
- [ ] `tests/runner_test.c` — in-process HLE runner case; `GBL_RUNNER_TEST_COUNT` bump.
- [ ] `tests/gates/runner_case.cmake` / `tests/core.cmake` — `hle.runner.cpuset` registration.
- [ ] `CMakeLists.txt` — install the profile under `share/gamebloke/profiles/`.
- [ ] `tests/gates/runner_relocation.cmake` — relocated runner + profile assertion; update expected install assets.
- [ ] `contracts/hle-evidence.json` + `tests/gates/test_hle_evidence.py` — manifest/inventory/pin gate.
- [ ] Inventory updates: `tests/inventory/ci.txt`, `asan.txt`, `hygiene.txt` (exact labels).

*No framework install needed; CTest is present.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| — | — | All phase behaviors have automated verification. | — |

*All phase behaviors have automated verification.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 240s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
