---
phase: "51"
slug: "irq-trampoline"
status: ready
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-10"
---

# Phase 51 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest (CMake 3.25+) with C test binaries and Python 3 `unittest` gates |
| **Config file** | `CMakePresets.json` (preset `ci`), `tests/core.cmake`, `tests/gates.cmake` |
| **Quick run command** | `build/ci/cpu_test hle.irq` (new selector) |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | ~5-8 minutes (full canonical lane) |

---

## Sampling Rate

- **After every task commit:** `build/ci/cpu_test hle.irq` (and `build/ci/cpu_test irq.boundary` for the no-BIOS control).
- **After every plan wave:** `cmake --workflow --preset ci`.
- **Before `/gsd-verify-work`:** Full suite must be green.
- **Max feedback latency:** ~300 seconds for the focused selector.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| T-51-01-1 | 51-01 | 1 | HLE-14 | T-51-01, T-51-02, T-51-03 | Accepted IRQ enters IRQ mode, pushes the 24-byte frame, dispatches to the handler, returns via the sentinel, and keeps the mask-0 stop unchanged | unit | `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.irq && build/ci/cpu_test irq.boundary` | ✅ `tests/cpu_test.c` | ⬜ pending |
| T-51-01-2 | 51-01 | 1 | HLE-14 | T-51-01 | The active flag is covered by the state-equality helpers and the evidence manifest reconciles with the CI inventory | unit + gate | `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.irq && ctest --test-dir build/ci -R "gates\.hle\.evidence\.unit" --output-on-failure` | ✅ `tests/state_check.h`, `contracts/hle-evidence.json` | ⬜ pending |
| T-51-02-1 | 51-02 | 2 | HLE-16 | T-51-04, T-51-05, T-51-06, T-51-07 | Zero, BIOS, I/O, unaligned, unmapped, ROM-tail, nested, and stack-invalid cases stop with distinct named reasons before any effect | unit | `cmake --build build/ci --target cpu_test runner_test && build/ci/cpu_test hle.irq && ctest --test-dir build/ci -R "runner\.unit" --output-on-failure` | ✅ `tests/cpu_test.c`, `tests/runner_test.c` | ⬜ pending |
| T-51-02-2 | 51-02 | 2 | HLE-16 | T-51-04, T-51-05, T-51-07 | The pointer-class, nested, and stack-invalid matrix asserts zero cycles, zero instructions, and no memory effect on every refusal | unit | `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.irq` | ✅ `tests/cpu_test.c` | ⬜ pending |
| T-51-03-1 | 51-03 | 3 | HLE-17 | T-51-08 | All four return forms and the sentinel-minus-4 variant resume at the interrupted instruction with restored CPSR/SP_irq/LR_irq | unit | `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.irq` | ✅ `tests/cpu_test.c` | ⬜ pending |
| T-51-03-2 | 51-03 | 3 | HLE-15, HLE-17 | T-51-09 | No IF ack, no flag-word write, no IME/IE change, no default handler; trace and instruction counts stable; IRQ-bit-clear trace-identical | unit + gate | `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.irq && build/ci/cpu_test irq.boundary && cmake --workflow --preset ci` | ✅ `tests/cpu_test.c` | ⬜ pending |
| T-51-04-1 | 51-04 | 3 | HLE-16 | T-51-10 | The registry irq planner tag is irq and a wrong-tag negative control fails | gate | `cmake --build build/ci && ctest --test-dir build/ci -R "gates\.hle\.parity\.unit" --output-on-failure` | ✅ `tests/gates/test_hle_parity.py` | ⬜ pending |
| T-51-04-2 | 51-04 | 3 | HLE-14, HLE-17 | T-51-10 | The contract return text and profile narrative describe the implemented trampoline and its must-nots within the unchanged evidence ceiling | gate | `cmake --build build/ci && ctest --test-dir build/ci -R "hle\.lint|profile\.lint\.agb-hle|gates\.hle\.(parity|evidence)\.unit" --output-on-failure && cmake --workflow --preset ci` | ✅ `contracts/hle-services.json`, `docs/profile-agb-hle.md` | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `tests/cpu_test.c` — new `CPU_TEST_GROUP("hle.irq", N, ...)` with the trampoline matrix, pointer classes, return forms, nested policy, and mask-0 control (51-01 Task 1, 51-02 Task 2, 51-03 Task 1).
- [x] `tests/core.cmake` — add the new selector to the `foreach(selector IN ITEMS ...)` list (51-01 Task 1).
- [x] `tests/inventory/ci.txt` — add the new CI row `cpu.hle.irq core,cpu,unit` (51-01 Task 1).
- [x] `contracts/hle-evidence.json` — add the new check ID `cpu.hle.irq` to `checks` (51-01 Task 2).
- [x] `tests/state_check.h` — extend `gbl_test_cpu_equal` / `gbl_test_cpu_is_direct_start` for `irq_trampoline_active` (51-01 Task 2).
- [x] `tests/runner_test.c` — add the seven new stop reasons to the stop-reason table (51-02 Task 1).
- [x] `tests/gates/test_hle_parity.py` — expect the `irq` planner tag and add a wrong-tag negative control (51-04 Task 1).

---

## Manual-Only Verifications

All phase behaviors have automated verification. This phase changes no human-gated claim.

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 300s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** planning complete; ready for execution
