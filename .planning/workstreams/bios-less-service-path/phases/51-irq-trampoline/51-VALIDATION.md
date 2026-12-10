---
phase: "51"
slug: "irq-trampoline"
status: draft
nyquist_compliant: false
wave_0_complete: false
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
| TBD | TBD | TBD | HLE-14 | T-51-01 | Accepted IRQ enters IRQ mode, pushes the frame, dispatches, returns via sentinel | unit | `build/ci/cpu_test hle.irq` | ❌ Wave 0 | ⬜ pending |
| TBD | TBD | TBD | HLE-15 | T-51-02 | No IF ack, no flag-word write, no IME/IE change, no default handler | unit | `build/ci/cpu_test hle.irq` | ❌ Wave 0 | ⬜ pending |
| TBD | TBD | TBD | HLE-16 | T-51-03 | Pointer classes stop distinctly; four return forms; nested refusal | unit | `build/ci/cpu_test hle.irq` | ❌ Wave 0 | ⬜ pending |
| TBD | TBD | TBD | HLE-17 | T-51-04 | Matrix + mask-0 control; trace/count stability; parity/evidence gates | unit + gate | `build/ci/cpu_test hle.irq` and `ctest --test-dir build/ci -R 'hle\.(parity|evidence)'` | ❌ Wave 0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/cpu_test.c` — new `CPU_TEST_GROUP("hle.irq", N, ...)` with the trampoline matrix, pointer classes, return forms, nested policy, and mask-0 control.
- [ ] `tests/core.cmake` — add the new selector to the `foreach(selector IN ITEMS ...)` list.
- [ ] `tests/inventory/ci.txt` — add the new CI row (e.g. `cpu.hle.irq core,cpu,unit`).
- [ ] `contracts/hle-evidence.json` — add the new HLE-ish check ID to `checks`.
- [ ] `tests/state_check.h` — extend `gbl_test_cpu_equal` / `gbl_test_cpu_is_direct_start` for `irq_trampoline_active`.
- [ ] `tests/runner_test.c` — add the new stop reasons to the stop-reason table (if new enum values are added).
- [ ] `tests/gates/test_hle_parity.py` — expect the `irq` planner tag and add a wrong-tag negative control.

---

## Manual-Only Verifications

All phase behaviors have automated verification. This phase changes no human-gated claim.

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 300s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
