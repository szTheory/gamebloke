---
phase: 24-bounded-retail-triage
reviewed: 2026-11-28T15:47:58Z
depth: standard
files_reviewed: 3
files_reviewed_list:
  - scripts/verify-retail-triage-local.py
  - tests/retail_triage_local_test.py
  - docs/retail-triage.md
findings:
  critical: 1
  warning: 0
  info: 0
  total: 1
  necessity: 0
status: issues_found
---

# Phase 24: Code Review Report

**Reviewed:** 2026-11-28T15:47:58Z
**Depth:** standard
**Files Reviewed:** 3
**Status:** issues_found

## Summary

The admission, receipt, and route-policy code keeps private identifiers out of normal output and has broad generated controls. One critical evidence-binding gap remains: stored attempts can be reused after the manifest's timed input changes, including to authorize the conditional alternate. The route tests exercise the pure policy helper but do not cover this stored-evidence boundary.

## Critical Issues

### CR-01: Stored route evidence is not bound to the current input schedule

**File:** `scripts/verify-retail-triage-local.py:1605-1611`
**Issue:** `_verify_attempt_directory` checks a stored attempt's input digest and canonical timeline digest against that same receipt's `admission` fields, but never compares them with the current manifest case's `input_sha256` or the current preflight `Admission.canonical_input_sha256`. `_claim_matches_attempts` then checks only that receipts agree with the claim's own input binding. More directly, `_alternate_gate` at lines 2096-2105 reads receipts through `_stored_attempts` without fully verifying their attempt directories, re-preflights the current manifest, and checks only the candidate title; it never requires the prior blocker evidence to match the current schedule. If a manifest is updated in place while old attempts and `decisions/route.json` remain, a blocker observed under the old schedule can authorize the alternate probe, and verification can reuse that old claim for the current manifest. This can turn stale evidence into a route decision and violates the exact-input binding required by the phase.
**Fix:** Bind each route/scene decision to the current manifest digest and current case input digest. Before using any stored attempt for a decision or probe authorization, run the full attempt and artifact verification and require its candidate, input-file digest, canonical timeline digest, profile, and build bindings to equal the current preflight admission. Add an integration control that changes the manifest timeline while preserving old attempts/decisions and asserts that route verification becomes incomplete and the alternate probe is refused.

## Narrative Findings (AI reviewer)

No additional defects were confirmed in the reviewed documentation or generated-control test file.

---

_Reviewed: 2026-11-28T15:47:58Z_  
_Reviewer: the agent (gsd-code-reviewer)_  
_Depth: standard_
