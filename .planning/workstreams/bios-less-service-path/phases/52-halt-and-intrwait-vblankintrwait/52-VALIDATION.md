---
phase: "52"
slug: "halt-and-intrwait-vblankintrwait"
status: ready
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-10"
---

# Phase 52 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest + in-repo TAP `cpu_test` selectors; Python `unittest` gates |
| **Config file** | `tests/core.cmake`, `tests/inventory/ci.txt`, `CMakePresets.json` |
| **Quick run command** | `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.wait` |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | ~5-8 minutes (full canonical lane) |

---

## Sampling Rate

- **After every task commit:** `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.wait` (plus `hle` and `hle.irq` for the dispatch refactor).
- **After every plan wave:** `cmake --workflow --preset ci`.
- **Before `/gsd-verify-work`:** Full suite must be green.
- **Max feedback latency:** ~300 seconds.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| TBD | TBD | TBD | HLE-18 | T-52-01 | `Halt` enters HALTED, wakes on `(IE & IF) != 0` independent of IME/CPSR.I, preserves IF | unit | `build/ci/cpu_test hle.wait` | ❌ Wave 0 | ⬜ pending |
| TBD | TBD | TBD | HLE-19 | T-52-02 | `IntrWait` preserves CPSR.I, forces IME=1, waits on the flag word with the handler running, clears matched bits, completes `r0=0`; VBlank is `IntrWait(1,1)` | unit | `build/ci/cpu_test hle.wait` | ❌ Wave 0 | ⬜ pending |
| TBD | TBD | TBD | HLE-20 | T-52-03 | Per-service plan/executor dispatch; `cpuset` byte-identical; registry planner tags pinned | unit + gate | `build/ci/cpu_test hle`, `build/ci/cpu_test hle.irq`, `ctest --test-dir build/ci -R "gates\.hle\.parity\.unit"` | ✅ existing | ⬜ pending |
| TBD | TBD | TBD | HLE-20 | T-52-04 | Evidence manifest/inventory registration | gate | `ctest --test-dir build/ci -R "gates\.hle\.evidence\.unit"` | ✅ existing | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/cpu_test.c` — `hle_wait_functions[]` and `CPU_TEST_GROUP("hle.wait", N, ...)`; `N` equals the actual `test_case` count.
- [ ] `tests/state_check.h` — add `intrwait_active`/`intrwait_flags` to `gbl_test_cpu_equal`, `gbl_test_cpu_is_direct_start`, and the CPU digest.
- [ ] `tests/cpu_test.c` — add `CHECK_CPU_FIELD` entries for the new fields.
- [ ] `tests/core.cmake` — add `hle.wait` to the selector foreach.
- [ ] `tests/inventory/ci.txt` — add `cpu.hle.wait core,cpu,unit`.
- [ ] `contracts/hle-evidence.json` — add `"cpu.hle.wait"`.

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
