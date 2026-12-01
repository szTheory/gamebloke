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
| **Config file** | `tests/core.cmake` and `tests/inventory/ci.txt` |
| **Quick run command** | `mkdir -p build && (phase26_test=$(mktemp -d build/gamebloke-phase26-preflight.XXXXXXXXXX) && trap 'rm -rf "$phase26_test"' EXIT && cmake -S . -B "$phase26_test" -DGBL_LANE=ci -DCMAKE_BUILD_TYPE=Release && ctest --test-dir "$phase26_test" --output-on-failure --no-tests=error -R '^retroarch[.]setup[.]preflight$')` |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | Preflight under 5 seconds; full canonical CI lane is several minutes |

---

## Sampling Rate

- **After every task:** Run the targeted preflight command above, including configure for inventory changes.
- **Before phase verification:** Run the local component and diagnostic preparation rehearsal, then the full canonical local CI workflow on the final changes. Use the targeted check for fast feedback between waves.
- **Max feedback latency:** Target 5 seconds for CTest after configure. Record measured times.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 26-01-01 | 01 | 1 | SETUP-01 | T-26-01, T-26-02, T-26-03 | Exact installed pair and fixture selection, contained config paths, safe command rendering, no application call or profile mutation | integration | Quick preflight above | Created by 26-01-01 | pending |
| 26-01-02 | 01 | 1 | SETUP-01 | T-26-01, T-26-02, T-26-03 | Invalid selection, malformed config values, or redirected paths refuse with preserved sentinels and clean recovery | negative controls | Quick preflight above | Extended by 26-01-02 | pending |
| 26-02-01 | 02 | 2 | DOC-01 | T-26-04 | Guide matches the platform layout, build targets and actual preparation CLI | documentation and integration | Quick preflight above | Extended by 26-02-01 | pending |
| 26-02-02 | 02 | 2 | DOC-01 | T-26-04 | Guide link and claim boundaries remain explicit, and the local producer outputs prepare successfully | documentation and local rehearsal | Quick preflight above and the second `<automated>` command of Task 2 in [26-02-PLAN.md](26-02-PLAN.md), which builds and installs the real component, generates the local diagnostic, checks the printed command, and verifies the stub never ran | Extended by 26-02-02 | pending |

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
