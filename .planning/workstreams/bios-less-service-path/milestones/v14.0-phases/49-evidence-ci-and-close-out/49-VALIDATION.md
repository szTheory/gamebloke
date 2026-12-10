---
phase: "49"
slug: "evidence-ci-and-close-out"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-09"
---

# Phase 49 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest/CMake workflows + a hermetic Python text gate |
| **Config file** | `CMakePresets.json`, `tests/ci_gates.cmake` |
| **Quick run command** | `ctest --test-dir build/ci -R '^gates\.phase49\.evidence\.unit$' --output-on-failure` |
| **Full suite command** | `cmake --workflow --preset ci && cmake --workflow --preset hygiene && cmake --workflow --preset diagnostics` |
| **Estimated runtime** | ~10 minutes for all workflows; the text gate is < 1 second |

---

## Sampling Rate

- **After the docs/gate task:** the text gate.
- **After all changes:** ci + hygiene + diagnostics.
- **Before `/gsd-verify-work`:** all workflows green (or a recorded toolchain skip).
- **Max feedback latency:** 600 seconds.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 49-01-01 | 01 | 1 | HLE-10 | Repudiation | The evidence record states the exact ceiling, non-claims, and preserved `agb` v16 evidence | gate | `ctest --test-dir build/ci -R '^gates\.phase49\.evidence\.unit$'` | ✅ | ✅ green |
| 49-02-01 | 02 | 2 | HLE-10 | — | Full ci + hygiene + diagnostics pass or record a toolchain skip; no tag/release | workflow | `cmake --workflow --preset ci && cmake --workflow --preset hygiene` | ✅ existing | ✅ green |
| 49-03-01 | 03 | 2 | HLE-10 | — | Timeout recalibration is isolated on a separate branch and PR | PR check | `gh pr view <branch>` + diff contains only the timeout line | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `docs/v14.0-evidence-ceiling.md` — milestone evidence record.
- [x] `tests/gates/test_phase49_evidence.py` + registration — hermetic ceiling/non-claim/pin gate.
- [x] Targeted updates to `docs/evidence-contract.md` / `docs/profile-agb-hle.md`.
- [x] Separate timeout branch/PR.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| No tag or release is created | HLE-10 | GitHub release state is external | `git tag --list 'v14*'` empty and `gh release list` shows no v14.0 release |
| Separate PR is open | HLE-10 | The PR is an external artifact | `gh pr view <branch>` shows the timeout-only diff |

*Everything else is automated.*

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 600s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** 2026-12-09 — gate green in ci+hygiene; PR #26 open; no tag/release
