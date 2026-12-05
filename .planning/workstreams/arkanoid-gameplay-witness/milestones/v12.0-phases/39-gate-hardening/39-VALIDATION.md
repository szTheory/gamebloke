---
phase: "39"
slug: "gate-hardening"
status: executed
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-05"
---

# Phase 39 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Source: 39-RESEARCH.md § Validation Architecture.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Python `unittest` (stdlib) driven by CTest; CMake script/Python controls |
| **Config file** | none; registrations in `tests/gates.cmake` / `tests/ci_gates.cmake`, `tests/inventory/ci.txt` |
| **Quick run command** | `cd tests/gates && python3 -B -m unittest test_phase37_arm test_phase37_compare test_phase37_receipts test_phase37_fresh_clone` |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | ~1 s quick; full workflow per local CI cost |

---

## Sampling Rate

- **After every task commit:** quick run command, plus `python3 -B tests/gates/phase37_arm.py self-test` and `preflight` (local, needs `private/`)
- **After every plan wave:** `cmake --preset ci && ctest --test-dir build/ci -R '^(gates|inventory|ci)\.' --output-on-failure && ctest --test-dir build/ci -R '^(phase1[0-5]\.selection\.|audio\.guest\.local-exclusion$)' --output-on-failure` (the second command runs the consumers of `tests/inventory/ci.txt`: research assumption A4, checked in Plan 01 and re-run every wave; about 75 s)
- **Before `/gsd-verify-work`:** `cmake --workflow --preset ci` green and `sh scripts/verify-phase37-fast.sh` green locally
- **Max feedback latency:** ~5 s per task (quick run)

---

## Per-Task Verification Map

| Req | Behavior | Test Type | Automated Command | File Exists | Status |
|-----|----------|-----------|-------------------|-------------|--------|
| GATE-01 | Existing 20 tests run under CTest; rows in ci.txt | unit via ctest | `ctest --test-dir build/ci -R '^gates\.phase37\.(arm\|compare)\.unit$' --output-on-failure` | present | ✅ green |
| GATE-01 | Deliberately broken gate fails (arm, compare; later guard and validate controls) | control | `ctest --test-dir build/ci -R '^gates\.python\.(nc\|pos)\.'` | present | ✅ green |
| GATE-02 | validate accepts good fast/lane/cost; rejects malformed, stale-digest, wrong-schema | unit | `python3 -B -m unittest test_phase37_receipts` (in `tests/gates`) | present | ✅ green |
| GATE-03 | Each dependent Phase 37 command (arm, compare, verify-phase37-fast.sh) refuses with `private-evidence-missing`, no traceback, no side effects; `broken_guard` and `broken_compare_guard` controls bite | unit (temp tree) + control | `python3 -B -m unittest test_phase37_fresh_clone` | present | ✅ green |
| GATE-03 | ci.txt drift passes preflight; CMakeLists drift still refuses | unit | `python3 -B -m unittest test_phase37_arm` | updated in place | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `tests/gates/test_phase37_receipts.py` — GATE-02 matrix
- [x] `tests/gates/test_phase37_fresh_clone.py` — GATE-03 CLI table over temp tree
- [x] `tests/gates/python_gate_controls.py` — mutation controls (clean + broken)
- [x] Update `test_phase37_arm.py` guard tests; add guard tests to `test_phase37_compare.py`

---

## Manual-Only Verifications

All phase behaviors have automated verification. (An independent fresh-clone probe in `git clone --shared` is run once before the PR as a cross-check.)

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 10s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
