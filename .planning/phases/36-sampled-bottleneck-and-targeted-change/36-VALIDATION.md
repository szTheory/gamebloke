---
phase: "36"
slug: "sampled-bottleneck-and-targeted-change"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-04"
---

# Phase 36 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CMake + CTest; C17 project |
| **Config file** | `CMakeLists.txt`, `CMakePresets.json` |
| **Quick run command** | `ctest --test-dir build/diagnostics-arm -R '^homebrew\.rkanoid\.gameplay$' --output-on-failure` (after Phase 35 produces its admitted build and receipt) |
| **Full suite command** | `sh scripts/verify-phase12-fast.sh` only if the change spans beyond the selected boundary |
| **Estimated runtime** | Measure on the execution host; the Phase 35 test and full-suite costs are not a phase 36 core-throughput measure. |

## Sampling Rate

- **After each candidate edit:** Run focused behavior, timing, or refusal checks for the path selected by the profile.
- **After candidate verification:** Run the exact admitted fixture route with fresh state, replay, changed-input control, and valid-frame checks.
- **Before `$gsd-verify-work`:** Retain the Phase 35 receipt binding, profile-binary identity, sampler settings, repeated/focused attribution, candidate source identity, and focused replay evidence.
- **Feedback latency:** Use the measured duration of the focused command; do not derive emulator throughput from the profile run or CTest duration.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| Assign from Phase 36 PLAN.md | Phase 36 | 1 | PERF-03 | — | Reject missing or mismatched receipt, build, mode, or symbol identity | Artifact consistency | Add/extend the report check selected by the plan; reject missing samples, unresolved required symbols, and identity mismatch | Wave 0 gap | ⬜ pending |
| Assign from Phase 36 PLAN.md | Phase 36 | 1 | PERF-03 | — | Preserve bounded guest behavior and deterministic outputs | Integration/replay | `ctest --test-dir build/diagnostics-arm -R '^homebrew\.rkanoid\.gameplay$' --output-on-failure` | Existing route | ⬜ pending |

## Wave 0 Requirements

- [ ] Phase 35 must produce and pass the exact workload receipt and replay checks before Phase 36 collects a profile.
- [ ] Add a cheap report consistency check for required sample data, symbol resolution, and receipt/build/workload identity; do not run profiling in CI.
- [ ] Choose any subsystem regression command only after the profile identifies the affected path.

## Manual-Only Verifications

All objective behavior in PERF-03 is intended to have an automated artifact check or replay command. No owner UAT is planned. If sample stacks do not resolve or corroboration does not support one path, record the blocker and stop without an optimization.

## Validation Sign-Off

- [ ] All tasks have an automated verify command or a Wave 0 dependency.
- [ ] Sampling continuity: no three consecutive tasks without automated verification.
- [ ] Wave 0 covers all missing report checks and Phase 35 prerequisites.
- [ ] No watch-mode flags.
- [ ] `nyquist_compliant: true` set after plan and verification commands are finalized.

**Approval:** pending
