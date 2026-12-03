---
phase: "33"
slug: "targeted-external-test-decision"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-03"
---

# Phase 33 — Validation Strategy

> Validation contract for the documentary no-case decision under the unchanged `agb` v16 profile.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Python 3 standard library for the receipt and accounting checks; Git for protected-scope and whitespace checks |
| **Config file** | None changed; the existing profile is `profiles/agb.json` |
| **Quick run command** | `python3 -I -c '<receipt invariants and fabricated-pass control from 33-01-PLAN.md>'` |
| **Full suite command** | Not applicable to this documentary no-case decision. Candidate builds, guest routes, emulator builds/tests, CI, and GUI interaction are excluded. |
| **Estimated runtime** | Under 5 seconds for receipt, protected-scope, and artifact checks |

## Sampling Rate

- **After Task 1:** Run the receipt invariants and fabricated-pass negative control before continuing to Task 2.
- **After Task 2:** Rerun the receipt and negative control; compare the final protected-scope fingerprint with the orchestrator preflight baseline; check protected fixture/inventory paths, scoped planning whitespace, and task artifacts.
- **Before independent verification:** Keep the candidate build, run, guest outcome, guest negative control, and recurring candidate cost explicitly unmeasured/unrun.
- **Max feedback latency:** 5 seconds for the scoped documentary checks.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 33-01-01 | 01 | 1 | OSS-01 | T-33-01 | The record preserves zero fixture passes and registrations, pins source evidence, and keeps all candidate runtime observations null. | Local evidence-contract check | Receipt and fabricated-pass validator in `33-01-PLAN.md` Task 1 `<verify>` | ✅ | ✅ passed |
| 33-01-02 | 01 | 1 | OSS-01 | T-33-01 | The task handoff matches the orchestrator's protected baseline and leaves non-planning user changes untouched. | Scope and artifact checks | Protected fixture/inventory diff, scoped `git diff --check`, and task-artifact validator in `33-01-PLAN.md` Task 2 `<verify>` | ✅ | ✅ passed |

## Wave 0 Requirements

- [x] `33-EXTERNAL-TEST-DECISION.json` — Task 1 validator confirms the exact profile and prior receipts, all candidate and homebrew pass/CI counts, pinned revisions, comparator links, and required findings. The in-memory fabricated-pass control is rejected.
- [x] Existing Python and Git are sufficient; no runner, framework, package, source import, fixture, or CI target was added.

## Scope and Evidence Boundary

The orchestrator's pre-preflight protected-scope fingerprint is `d55f38e3d80397f8eff0202087063bf7cae5940c`. The executor-start fingerprint also matched that value. The post-documentation fingerprint was recomputed with the plan's command and matched the same baseline: `d55f38e3d80397f8eff0202087063bf7cae5940c`. This check excludes `.planning/` and the ignored `private/` tree; separate protected checks covered the fixture manifest and ARM diagnostics inventory.

Candidate builds, candidate runs, candidate outcomes, candidate negative controls, and candidate recurring costs are unmeasured and unrun. The fabricated-pass negative control validates documentary accounting only. Any future admitted guest case still requires a separate source-grounded guest negative control. The Phase 31 timing values in the decision record are copied comparison context from the existing local ARM lane, not estimates of candidate marginal cost; hosted cost remains unmeasured.

The generic runtime regression hook is inapplicable to this no-code documentary task and was not run. No owner UAT is required. The independent Phase 33 decision review remains pending and will write `33-VERIFICATION.md`; the lifecycle and requirement state remain open until that review passes.

## Validation Sign-Off

- [x] All tasks have an automated documentary verify step
- [x] Sampling continuity is maintained across both tasks
- [x] Wave 0 covers all required documentary checks
- [x] No watch-mode flags
- [x] Feedback latency is under 5 seconds
- [x] `nyquist_compliant: true` is set in frontmatter

**Verification:** Task 1's final receipt validator passed and printed both the fabricated-pass rejection and evidence-invariants success lines. Task 2's protected fixture-manifest and ARM-inventory comparison returned zero; the scoped planning `git diff --check` returned zero; the task-artifact whitespace and summary-requirement check passed. The final protected-scope fingerprint matched the orchestrator baseline. No emulator, candidate build, guest route, CI job, or GUI interaction was run.

**Approval:** validated
