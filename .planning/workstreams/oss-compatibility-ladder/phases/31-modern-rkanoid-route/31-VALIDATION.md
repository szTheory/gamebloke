---
phase: "31"
slug: "modern-rkanoid-route"
status: validated
nyquist_compliant: true
wave_0_complete: true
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
| **Quick run command** | `cmake --preset diagnostics-arm` then `ctest --test-dir build/diagnostics-arm --no-tests=error -R '^homebrew[.]rkanoid[.]admission-controls$' --output-on-failure` (planned control selection) |
| **Full suite command** | `cmake --workflow --preset diagnostics-arm` |
| **Estimated runtime** | Unmeasured; measure selected admission control, route, and full ARM lane separately. |

---

## Sampling Rate

- **After every task commit:** Run the narrow CTest selection for the changed admission or result contract, after configuring the diagnostics ARM preset.
- **After every plan wave:** Run `cmake --workflow --preset diagnostics-arm`.
- **Before `$gsd-verify-work`:** Record the fresh full diagnostics ARM workflow and its post check. If an approved-path prerequisite prevents execution, retain the failing result, blocker, unrun checks and zero route passes. An unavailable workflow remains unverified.
- **Max feedback latency:** Keep the negative admission control under 5 seconds; record the actual route and full-lane durations rather than using workflow timeouts as estimates.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 31-01-01 | 01 | 1 | FIX-01, FIX-02, HOME-01 | T-31-01 through T-31-05 | Canonical admission precedes work. Bounded fresh runs report exact profile, input, stop, frame, comparisons and witness disposition. | integration | `cmake --preset diagnostics-arm`, `cmake --build --preset diagnostics-arm --target gamebloke-run`, then `ctest --test-dir build/diagnostics-arm --no-tests=error -R '^homebrew[.]rkanoid[.]gameplay$' -V` | Gate and notice | ✅ passed |
| 31-01-02 | 01 | 1 | FIX-01 | T-31-01, T-31-03 | Canonical positive reaches the sentinel. Missing and mismatched admission refuses before any fixture command. | integration/control | `cmake --preset diagnostics-arm` then `ctest --test-dir build/diagnostics-arm --no-tests=error -R '^homebrew[.]rkanoid[.]admission-controls$' --output-on-failure` | Gate controls and ARM inventory | ✅ passed |
| 31-01-03 | 01 | 1 | FIX-01, FIX-02, HOME-01 | T-31-04, T-31-05 | Fresh workflow and route cost inform disposition. Receipt validates explicit blockers, unrun checks, evidence boundaries and pass accounting. | workflow/receipt | `/usr/bin/time -p cmake --workflow --preset diagnostics-arm` and the receipt checker in `31-01-PLAN.md` | ARM workflow and measured receipt | ✅ passed |

## Test scaffolding before full workflow

- [x] In Task 31-01-02, add positive and negative admission controls before the full ARM workflow.
- [x] In the same task, register the control and update the literal diagnostics ARM inventory.

---

## Manual-Only Verifications

All Phase 31 behaviors have automated verification. No subjective playability, physical hardware, rights, publication, or RetroArch judgment is part of this phase.

---

## Validation Sign-Off

- [x] All plan tasks have an automated verification command.
- [x] Sampling continuity: no 3 consecutive tasks without automated verification.
- [x] Task 31-01-02 covers the new admission-control reference before full-lane verification.
- [x] No watch-mode flags.
- [x] `nyquist_compliant: true` set in frontmatter after all checks pass.

**Verification:** Targeted CTest and the full local ARM workflow with its inventory post check passed. The receipt validator passed. The independently exercised bypass control failed at the expected Git sentinel assertion. Timings and claim limits are recorded in [the measured receipt](31-RKANOID-RESULT.json).
