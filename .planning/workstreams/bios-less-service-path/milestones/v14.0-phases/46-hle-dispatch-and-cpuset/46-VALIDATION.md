---
phase: "46"
slug: "hle-dispatch-and-cpuset"
status: validated
nyquist_compliant: true
wave_0_complete: true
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
| 46-01-01 | 01 | 1 | HLE-04 | Tampering | HLE seam validates the mask (unknown bits refused); Thumb `DF0B` count-1 16-bit copy through a non-timing write projector; mask 0 keeps the no-BIOS path | unit | `ctest --test-dir build/ci -R '^cpu\.hle$'` | ✅ | ✅ green |
| 46-01-02 | 01 | 1 | HLE-04 | Tampering | ARM bits 23:16 dispatch; condition-false no-op; unsupported-SWI stop; ARM return PC/ISA (T bit unchanged) | unit | `ctest --test-dir build/ci -R '^cpu\.hle$'` | ✅ | ✅ green |
| 46-02-01 | 02 | 2 | HLE-05 | Tampering | copy/fill 16/32-bit, control word, odd/ignored/unaligned/overlap; fill reads one fixed source unit at r0 | unit | `ctest --test-dir build/ci -R '^cpu\.hle$'` | ✅ | ✅ green |
| 46-02-02 | 02 | 2 | HLE-05, HLE-06 | Tampering | count-0 Z no-op; source guard terminal stop with Z before effects; r3=0x170, r0/r1 rule, r2/flags preserved; no SVC | unit | `ctest --test-dir build/ci -R '^cpu\.hle$'` | ✅ | ✅ green |
| 46-02-03 | 02 | 2 | HLE-06, HLE-07 | — | fixed cycle policy charged once via the time authority; no-BIOS control unchanged; trace/cycles/mailbox digest selector | unit | `ctest --test-dir build/ci -R '^(cpu\.hle|cpu\.hle\.determinism)$'` | ✅ | ✅ green |
| 46-03-01 | 03 | 3 | HLE-04, HLE-07 | Tampering | runner maps the exact `hle:cpuset` token only; setter failure is a harness failure; stop classification | unit/integration | `ctest --test-dir build/ci -R '^runner\.(unit|profile)$'` | ✅ | ✅ green |
| 46-03-02 | 03 | 3 | HLE-04, HLE-07 | — | runner stop rows (`unsupported-hle-swi`, `hle-cpuset-guard`); `hle:unknown` leaves HLE off | unit/integration | `ctest --test-dir build/ci -R '^runner\.(unit|profile)$'` | ✅ | ✅ green |
| 46-04-01 | 04 | 4 | HLE-07 | Tampering | C table ↔ `contracts/hle-services.json` parity (positive + five negatives) | gate | `ctest --test-dir build/ci -R '^gates\.hle\.parity'` | ✅ | ✅ green |
| 46-04-02 | 04 | 4 | HLE-07 | Tampering | two fresh processes: identical trace/cycles/mailbox; mutation control goes red | integration | `ctest --test-dir build/ci -R '^hle\.determinism$'` | ✅ | ✅ green |
| 46-04-03 | 04 | 4 | HLE-07 | — | lane inventories correct (ci/asan/hygiene); stale doc claims corrected | gate | `cmake --workflow --preset ci` + hygiene | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `tests/cpu_test.c` — new `hle` group: dispatch, CpuSet matrix, register/mode, trace/cycle, no-BIOS control, determinism digest.
- [x] `tests/runner_test.c` — new stop rows and an in-process mask/mapping test.
- [x] `tests/gates/test_hle_parity.py` — C table ↔ `contracts/hle-services.json`.
- [x] `tests/gates/hle_determinism.cmake` — run the `cpu_test hle.determinism` selector twice and compare digests.
- [x] `src/hle_services.h` — closed hand-maintained service table (name, SWI, mask).
- [x] Inventory updates: `tests/inventory/ci.txt`, `asan.txt`, `hygiene.txt` (sorted, exact labels).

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

**Approval:** 2026-12-09 — 23/23 targeted tests passed

## Validation Audit 2026-12-09

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
