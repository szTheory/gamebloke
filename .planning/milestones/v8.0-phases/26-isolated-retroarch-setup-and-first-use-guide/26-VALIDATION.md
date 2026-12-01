---
phase: "26"
slug: "isolated-retroarch-setup-and-first-use-guide"
status: validated
nyquist_compliant: true
wave_0_complete: true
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
| **Measured runtime** | Preflight 0.35 seconds; full canonical CI lane 131.67 seconds |

---

## Sampling Rate

- **After every task:** Run the targeted preflight command above, including configure for inventory changes.
- **Before phase verification:** Run the local component and diagnostic preparation rehearsal, then the full canonical local CI workflow on the final changes. Use the targeted check for fast feedback between waves.
- **Max feedback latency:** Target 5 seconds for CTest after configure. Record measured times.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 26-01-01 | 01 | 1 | SETUP-01 | T-26-01, T-26-02, T-26-03 | Exact installed pair and fixture selection, contained config paths, safe command rendering, no application call or profile mutation | integration | Quick preflight above | Created by 26-01-01 | green |
| 26-01-02 | 01 | 1 | SETUP-01 | T-26-01, T-26-02, T-26-03 | Invalid selection, malformed config values, or redirected paths refuse with preserved sentinels and clean recovery | negative controls | Quick preflight above | Extended by 26-01-02 | green |
| 26-02-01 | 02 | 2 | DOC-01 | T-26-04 | Guide matches the platform layout, build targets and actual preparation CLI | documentation and integration | Quick preflight above | Extended by 26-02-01 | green |
| 26-02-02 | 02 | 2 | DOC-01 | T-26-04 | Guide link and claim boundaries remain explicit, and the local producer outputs prepare successfully | documentation and local rehearsal | Quick preflight above and the second `<automated>` command of Task 2 in [26-02-PLAN.md](26-02-PLAN.md), plus `cmake --workflow --preset ci` | Extended by 26-02-02 | green |

---

## Wave 0 Requirements

- Existing CTest and CMake inventory mechanisms cover both requirements; the Python helper/test use only the standard library. The preflight test itself must be implemented in Plan 26-01 before dependent documentation checks.

---

## Manual-Only Verifications

All Phase 26 behaviors have automated verification. Actual RetroArch discovery
and visible presentation are Phase 27's separate `blocking-human` gate, not a
manual check for this phase.

## Audit Evidence

- The existing `retroarch.setup.preflight` CTest passed locally: 1/1 in 0.35
  seconds. Its synthetic `unittest` cases exercise the helper's two supported
  module layouts, command/config selection, refusal and recovery behavior,
  sentinel preservation, and guide claims and links.
- The Plan 26-02 real producer rehearsal on macOS arm64 built and installed the
  component, generated the manifest-selected diagnostic, and prepared the
  command. It checked the installed module and metadata paths, task-local
  environment/config paths, all 17 writable config values, and the absent
  executable-stub marker.
- The final canonical local `cmake --workflow --preset ci` rerun passed 553
  required tests with 726 expected ARM-toolchain skips in 131.67 seconds. The
  initial run exposed the Linux snapshot witness's stale `GBL_PACKAGES=gcc`
  expectation after Python was added to the lane; the witness was corrected to
  `GBL_PACKAGES=gcc python3` before the passing rerun.
- No RetroArch process was launched. Application discovery and visible
  presentation remain Phase 27's `blocking-human` gate on a permitted host.

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 5s
- [x] `nyquist_compliant: true` set in frontmatter

**Validation:** complete. Phase 27 runtime evidence remains a separate
`blocking-human` gate.

## Validation Audit 2026-12-01

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
| Task map entries audited | 4 |
