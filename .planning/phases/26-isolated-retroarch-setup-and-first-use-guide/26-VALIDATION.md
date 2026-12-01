---
phase: "26"
slug: "isolated-retroarch-setup-and-first-use-guide"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-01"
---

# Phase 26 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest with Python 3 standard-library `unittest` |
| **Config file** | `CMakeLists.txt` and `tests/core.cmake` |
| **Quick run command** | `cmake -S . -B build/phase26-validation -DGBL_LANE=ci -DCMAKE_BUILD_TYPE=Release && cmake --build build/phase26-validation --target gamebloke_libretro && ctest --test-dir build/phase26-validation --output-on-failure --no-tests=error -R '^retroarch[.]setup[.]preflight$'` |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | Preflight under 5 seconds; full canonical CI lane is several minutes |

---

## Sampling Rate

- **After every task commit:** Run `ctest --test-dir build/phase26-validation --output-on-failure --no-tests=error -R '^retroarch[.]setup[.]preflight$'`
- **After every plan wave:** Run `cmake --workflow --preset ci`
- **Before phase verification:** Full canonical CI workflow must be green
- **Max feedback latency:** 5 seconds for the targeted preflight

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 26-01-01 | 01 | 1 | SETUP-01 | T-26-01 / T-26-02 | Reject unsafe roots and selection mismatches; keep all mutable config paths under the task root; never execute the supplied RetroArch path | integration | `cmake --build build/phase26-validation --target gamebloke_libretro && ctest --test-dir build/phase26-validation --output-on-failure --no-tests=error -R '^retroarch[.]setup[.]preflight$'` | ❌ W0 | ⬜ pending |
| 26-02-01 | 02 | 1 | DOC-01 | T-26-03 | Guide claims are checked against the supported matrix and recorded evidence limits | documentation | `ctest --test-dir build/phase26-validation --output-on-failure --no-tests=error -R '^retroarch[.]setup[.]preflight$'` | ❌ W0 | ⬜ pending |

---

## Wave 0 Requirements

- Existing CTest and CMake inventory mechanisms cover both requirements; the Python helper/test use only the standard library. The preflight test itself must be implemented in Plan 26-01 before dependent documentation checks.

---

## Manual-Only Verifications

All Phase 26 behaviors have automated verification. Actual RetroArch discovery
and visible presentation are Phase 27's separate `blocking-human` gate, not a
manual check for this phase.

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending plan review
