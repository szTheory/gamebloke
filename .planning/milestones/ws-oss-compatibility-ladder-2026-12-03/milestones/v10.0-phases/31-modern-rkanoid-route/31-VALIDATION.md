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
| **Measured runtime** | Final targeted CTest: 26.06 s (controls 5.27279 s, route 20.7739 s). Fixed-revision full workflow: 114.87 s wall. |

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

**Verification:** After adding JSON boolean type checks and the `ON` negative controls, the final targeted CTest passed both rkanoid tests with zero failures or skips. At fixed HEAD `a0672e548adc47b087c2704e6456da3bb7cec1f2`, the full local diagnostics ARM workflow passed 553/553 tests and its inventory post check passed 1/1. The receipt validator passed. The deliberate admission bypass failed at the expected source-import sentinel assertion; malformed runner string booleans were refused with named errors and zero route passes. Full workflow wall time was 114.87 s; its route/control JUnit times were 18.2752 s and 5.406 s. These per-test timings are not marginal wall-time estimates. Hosted timing is unmeasured. Exact evidence hashes, timing provenance and claim limits are recorded in [the measured receipt](31-RKANOID-RESULT.json).

## Validation Audit 2026-12-02

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |

**Final post-fix audit:** At reviewed HEAD `a0672e548adc47b087c2704e6456da3bb7cec1f2`, the targeted run passed the admission-controls and gameplay tests (2/2, no skips). The control output shows separate refusals for string `ON` in `fixture.ran` and `raw_video.emitted`, each at its named boolean field; gameplay reports a complete route pass with the expected valid-frame and replay/change-input observations. The targeted log SHA-256 is `953591a8c1f518dea668d91a5ab491377abfc5ca7feef9aa2b0637b683a394f7`. The final full workflow passed 553/553 tests and the inventory post check passed 1/1. This covers the final result-schema change with behavioral controls; no validation gap remains. Per-test durations and the full workflow wall time remain separate in the measured receipt.
