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
| T1 | 52-01 | 1 | HLE-18 | T-52-01 | Halt dispatches through its planner tag; mask 0 keeps the SVC path; an unknown service takes the named terminal stop | unit | `build/ci/cpu_test hle.wait`, `build/ci/cpu_test hle`, `build/ci/cpu_test hle.irq` | new | ⬜ pending |
| T2 | 52-01 | 1 | HLE-18, HLE-20 | T-52-02 | Halt immediate-pending leaves IF unchanged; mask-zero control; evidence manifest lists `cpu.hle.wait` | unit + gate | `build/ci/cpu_test hle.wait`, `ctest --test-dir build/ci -R "gates\.hle\.evidence\.unit"` | new | ⬜ pending |
| T1 | 52-02 | 2 | HLE-19 | T-52-03, T-52-05 | IntrWait/VBlank plan and executor; 16-bit flag-word contract preserving the upper halfword; IME written through a data slot | unit | `build/ci/cpu_test hle`, `build/ci/cpu_test hle.irq` | new | ⬜ pending |
| T2 | 52-02 | 2 | HLE-19, HLE-20 | T-52-04 | Post-sampler completion; serviceability gate (CPSR.I, IME, or empty pipeline) reaches the bounded timeout instead of spinning | unit | `build/ci/cpu_test hle.wait`, `build/ci/cpu_test hle.determinism` | new | ⬜ pending |
| T1 | 52-03 | 3 | HLE-20 | T-52-06 | `intrwait_active`/`intrwait_flags` in canonical equality, direct-start, digest, and CHECK_CPU_FIELD | unit | `build/ci/cpu_test hle.wait`, `build/ci/cpu_test hle.determinism` | existing | ⬜ pending |
| T2 | 52-03 | 3 | HLE-20 | T-52-06 | Parity PLANNERS mapping pins halt, intrwait, vblankintrwait; three wrong-tag controls; CpuSet suites unchanged | gate | `ctest --test-dir build/ci -R "gates\.hle\.parity\.unit"`, `build/ci/cpu_test hle` | existing | ⬜ pending |
| T1 | 52-04 | 4 | HLE-18, HLE-19, HLE-20 | T-52-07 | Contract return text describes implemented behavior and keeps the evidence ceiling | gate | `ctest --test-dir build/ci -R "hle\.lint\|gates\.hle\.parity\.unit\|gates\.hle\.evidence\.unit"`, text greps | existing | ⬜ pending |
| T2 | 52-04 | 4 | HLE-18, HLE-19, HLE-20 | T-52-07 | Profile narrative names the implemented waits and cpufastset as remaining; no new claim | gate | `ctest --test-dir build/ci -R "profile\.lint\.agb-hle\|gates\.hle\.evidence\.unit"`, text greps | existing | ⬜ pending |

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
