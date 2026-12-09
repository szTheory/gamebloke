---
phase: "46"
slug: "hle-dispatch-and-cpuset"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-09"
---

# Phase 46 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest/CMake with C test binaries (`cpu_test`, `runner_test`, `determinism_test`) and Python/CMake gates |
| **Config file** | `CMakeLists.txt`, `tests/core.cmake`, `tests/gates.cmake`, `tests/ci_gates.cmake`, `CMakePresets.json` |
| **Quick run command** | `cmake --build build/ci --target cpu_test runner_test && ctest --test-dir build/ci -R '^(cpu\.hle|runner\.unit|runner\.profile|hle\.)' --output-on-failure` |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | ~180 seconds for the quick selector |

---

## Sampling Rate

- **After every task commit:** the quick selector above.
- **After every plan wave:** full `ctest --test-dir build/ci --output-on-failure`.
- **Before `/gsd-verify-work`:** full `cmake --workflow --preset ci` green, plus hygiene for the parity gate and the no-BIOS control.
- **Max feedback latency:** 240 seconds.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 46-01-01 | 01 | 1 | HLE-04 | — | Mask seam validates bits; mask 0 preserves the no-BIOS path | unit | `ctest --test-dir build/ci -R '^cpu\.hle$'` | ❌ W0 | ⬜ pending |
| 46-02-01 | 02 | 2 | HLE-04 | — | ARM bits 23:16 and Thumb imm8 dispatch; condition-false no-op; correct return PC/ISA; unsupported named stop | unit | `ctest --test-dir build/ci -R '^cpu\.hle$'` | ❌ W0 | ⬜ pending |
| 46-03-01 | 03 | 3 | HLE-05 | — | CpuSet copy/fill 16/32-bit, count 0, guard, unaligned, ignored bits, overlap; register/mode effects | unit | `ctest --test-dir build/ci -R '^cpu\.hle$'` | ❌ W0 | ⬜ pending |
| 46-03-02 | 03 | 3 | HLE-06 | — | No vector fetch, no SVC/SPSR/bank change; documented cycle policy; no-BIOS control unchanged | unit | `ctest --test-dir build/ci -R '^cpu\.hle$'` | ❌ W0 | ⬜ pending |
| 46-04-01 | 04 | 4 | HLE-07 | Tampering | Negative controls: HLE off, unknown SWI, guard writes nothing | unit/integration | `ctest --test-dir build/ci -R '^(cpu\.hle|runner\.unit)$'` | ❌ W0 | ⬜ pending |
| 46-04-02 | 04 | 4 | HLE-07 | — | Two fresh processes produce identical trace/cycles/mailbox | integration | `ctest --test-dir build/ci -R '^hle\.determinism$'` | ❌ W0 | ⬜ pending |
| 46-04-03 | 04 | 4 | HLE-07 | Tampering | C table ↔ `contracts/hle-services.json` parity | gate | `ctest --test-dir build/ci -R '^hle\.parity'` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/cpu_test.c` — new `hle` group: dispatch, CpuSet matrix, register/mode, trace/cycle, no-BIOS control, determinism digest.
- [ ] `tests/runner_test.c` — new stop rows and an in-process mask/mapping test.
- [ ] `tests/gates/test_hle_parity.py` — C table ↔ `contracts/hle-services.json`.
- [ ] `tests/gates/hle_determinism.cmake` — run the `cpu_test hle.determinism` selector twice and compare digests.
- [ ] `src/hle_services.h` — closed hand-maintained service table (name, SWI, mask).
- [ ] Inventory updates: `tests/inventory/ci.txt`, `asan.txt`, `hygiene.txt` (sorted, exact labels).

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
