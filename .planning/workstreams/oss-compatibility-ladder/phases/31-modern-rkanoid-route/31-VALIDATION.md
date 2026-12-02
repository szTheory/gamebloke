---
phase: "31"
slug: "modern-rkanoid-route"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-02"
---

# Phase 31 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CMake / CTest |
| **Config file** | `CMakePresets.json` |
| **Quick run command** | `ctest --test-dir build/diagnostics-arm -R '^homebrew[.]rkanoid[.]admission' --output-on-failure` (planned admission controls; configure first) |
| **Full suite command** | `cmake --workflow --preset diagnostics-arm` |
| **Estimated runtime** | Unmeasured; measure selected admission control, route, and full ARM lane separately. |

---

## Sampling Rate

- **After every task commit:** Run the narrow CTest selection for the changed admission or result contract, after configuring the diagnostics ARM preset.
- **After every plan wave:** Run `cmake --workflow --preset diagnostics-arm`.
- **Before `$gsd-verify-work`:** Full diagnostics ARM workflow must be green.
- **Max feedback latency:** Keep the negative admission control under 5 seconds; record the actual route and full-lane durations rather than using workflow timeouts as estimates.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 31-01-01 | 01 | 1 | FIX-01 | — | Missing or mismatched admission data refuses before source/build/run operations. | integration/control | `ctest --test-dir build/diagnostics-arm -R '^homebrew[.]rkanoid[.]admission' --output-on-failure` | ❌ W0 | ⬜ pending |
| 31-01-02 | 01 | 1 | FIX-02, HOME-01 | — | Bounded fresh runs report exact profile/input/stop/frame/replay evidence without claiming semantic progress. | integration | `ctest --test-dir build/diagnostics-arm -R '^homebrew[.]rkanoid[.]gameplay$' --output-on-failure` | ✅ | ⬜ pending |
| 31-01-03 | 01 | 1 | FIX-01, FIX-02, HOME-01 | — | Admission runs before the route; actual route and ARM lane cost are captured for the CI disposition. | workflow | `cmake --workflow --preset diagnostics-arm` | ✅ | ⬜ pending |

## Wave 0 Requirements

- [ ] Add positive and negative controls for the route-specific admission check.
- [ ] Update the CTest inventory for each new recurring diagnostics ARM test.

---

## Manual-Only Verifications

All Phase 31 behaviors have automated verification. No subjective playability, physical hardware, rights, publication, or RetroArch judgment is part of this phase.

---

## Validation Sign-Off

- [ ] All plan tasks have an automated verification command.
- [ ] Sampling continuity: no 3 consecutive tasks without automated verification.
- [ ] Wave 0 covers all missing test references.
- [ ] No watch-mode flags.
- [ ] `nyquist_compliant: true` set in frontmatter after all checks pass.

**Approval:** pending automated implementation and verification
