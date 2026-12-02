---
phase: "32"
slug: "genre-distinct-homebrew"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-02"
---

# Phase 32 — Validation Strategy

> Per-phase validation contract for documenting a fail-closed homebrew deferral.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Python 3 standard library for the local decision-record check; CMake + CTest for the existing emulator suite |
| **Config file** | `CMakePresets.json`; no new test configuration |
| **Quick run command** | `python3 -I -c '<decision-record and fixture-admission assertions>'` |
| **Full suite command** | Not applicable to a documentation-only deferral; run `cmake --workflow --preset diagnostics-arm` only if implementation changes a build, test, fixture, or inventory input |
| **Estimated runtime** | Under 5 seconds for the local record and inventory checks |

---

## Sampling Rate

- **After every task commit:** Run the targeted decision-record and no-registration checks below.
- **After every plan wave:** Run `git diff --check` and the targeted checks; run the full diagnostics workflow only if emulator or fixture inputs changed.
- **Before `$gsd-verify-work`:** Confirm the candidate decision record is complete, reports zero fixture passes, and no candidate fixture or ARM inventory entry was added.
- **Max feedback latency:** 5 seconds for the scoped check.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 32-01-01 | 01 | 1 | HOME-02 | T-32-01 | Unadmitted source or assets are not materialized, built, or run; the record explicitly preserves zero passes | Local evidence-contract check | `python3 -I -c '<assert exact candidate IDs, deferred dispositions, non-empty blockers/excluded checks/reopen evidence, fixture_passes == 0, and ci_registered is false in 32-HOMEBREW-DECISION.json>'` | ❌ Wave 0 | ⬜ pending |
| 32-01-02 | 01 | 1 | HOME-02 | T-32-01 | No candidate is silently promoted into recurring CI | Manifest and ARM inventory diff check | `git diff --exit-code -- tests/fixtures/manifest.json tests/inventory/diagnostics-arm.txt` | ✅ | ⬜ pending |

The machine-readable decision record must name Solar Guard and Microjam Ghost Capture, their exact blockers, checks excluded by the stop rule, evidence required to reopen them, `fixture_passes: 0`, and `ci_registered: false`. The command is finalized in the plan against that schema. This is a one-off local check, not a new recurring CI lane.

---

## Wave 0 Requirements

- [ ] `32-HOMEBREW-DECISION.json` — phase outcome with exact candidate dispositions, blockers, excluded checks, reopen evidence, zero passes, and no CI registration.

No new runner, framework, dependency, source import, fixture, or CI target is required. Existing infrastructure covers implementation regressions if the scope later changes to include code.

---

## Manual-Only Verifications

All behaviors in this phase have automated or source-record verification. No manual game run, rights opinion, or RetroArch check is needed to record a deferral. This record does not claim that either candidate's content is cleared for redistribution.

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5 seconds for scoped checks
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
