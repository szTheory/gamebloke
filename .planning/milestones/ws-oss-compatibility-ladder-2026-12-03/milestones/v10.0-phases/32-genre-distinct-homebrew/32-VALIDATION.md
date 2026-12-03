---
phase: "32"
slug: "genre-distinct-homebrew"
status: validated
nyquist_compliant: true
wave_0_complete: true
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
| 32-01-01 | 01 | 1 | HOME-02 | T-32-01 | Unadmitted source or assets are not materialized, built, or run; the record explicitly preserves zero passes | Local evidence-contract check | Decision-record validator in `32-01-PLAN.md` (`<verify>`, first automated command) | ✅ Task 32-01-01 | ✅ passed |
| 32-01-02 | 01 | 1 | HOME-02 | T-32-01 | Workstream handoff is consistent and no candidate is promoted into recurring CI | Handoff consistency and scoped document checks | Handoff validator, protected fixture diff and `git diff --check` in `32-01-PLAN.md` | ✅ | ✅ checks passed; final handoff passed after phase verification |

The machine-readable decision record must name Solar Guard and Microjam Ghost Capture, their exact blockers, checks excluded by the stop rule, evidence required to reopen them, `fixture_passes: 0`, and `ci_registered: false`. The command is finalized in the plan against that schema. This is a one-off local check, not a new recurring CI lane.

---

## Wave 0 Requirements

- [x] `32-HOMEBREW-DECISION.json` — Task 32-01-01 verified exact candidate dispositions, blockers, excluded checks, reopening evidence, zero passes, and no CI registration.

No new runner, framework, dependency, source import, fixture, or CI target is required. Existing infrastructure covers implementation regressions if the scope later changes to include code.

---

## Manual-Only Verifications

All behaviors in this phase have automated or source-record verification. No manual game run, rights opinion, or RetroArch check is needed to record a deferral. This record does not claim that either candidate's content is cleared for redistribution.

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 5 seconds for scoped checks
- [x] `nyquist_compliant: true` set in frontmatter

**Verification:** Task 32-01-01's decision-record validator passed after its commit (0.017 s); its fixture-manifest and ARM-inventory comparison passed (0.006 s). Task 32-01-02's handoff consistency check passed (0.016 s), its protected fixture-manifest and ARM-inventory comparison passed (0.006 s), and the scoped whitespace check passed (0.006 s). Each check completed under the five-second feedback target. No emulator, candidate build or guest route was run.

**Regression gate:** The required prior-phase command `sh scripts/verify-phase12-fast.sh` passed the configured Phase 7–12 fast selectors (37/37 CTests, no skips or unrun tests). The initial run reported setup=2 s, Phase 11 closure=63 s, focused build=0 s, tests=1 s; the stale-verification recovery rerun also passed and reported setup=2 s, Phase 11 closure=64 s, focused build=0 s, tests=0 s. This gate did not run a candidate build or guest route.

**Phase-level status:** `roadmap.update-plan-progress` initially kept Phase 32 `In Progress` until the independent verifier ran. The verifier passed 4/4 must-haves at 2026-12-02T23:17:33Z. The normal GSD `phase.complete` update marked Phase 32 complete and Phase 33 current; the plan's final handoff consistency check passed.

**Approval:** validated

## Validation Audit 2026-12-02

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
