---
phase: 26-isolated-retroarch-setup-and-first-use-guide
reviewed: 2026-12-01T07:01:04Z
depth: standard
files_reviewed: 8
files_reviewed_list:
  - scripts/prepare-retroarch.py
  - tests/retroarch_preflight_test.py
  - tests/core.cmake
  - tests/inventory/ci.txt
  - scripts/linux-lane.sh
  - tests/gates/linux_snapshot_docker.sh
  - docs/retroarch-first-use.md
  - docs/verify.md
findings:
  critical: 0
  warning: 1
  info: 0
  total: 1
  necessity: 0
status: issues_found
---

# Phase 26: Code Review Report

**Reviewed:** 2026-12-01T07:01:04Z  
**Depth:** standard  
**Files Reviewed:** 8  
**Status:** issues_found

## Summary

Reviewed the eight requested files against the Phase 26 plans, summaries, security audit, validation matrix, project instructions, and related build and fixture sources. The helper’s current manifest checks enforce the local-only, project-authored, no-BIOS source binding, but the required recurring test has no negative controls for those authority fields. No blocker was confirmed in the reviewed behavior. Tests were not run, per scope. The guide retains Phase 27’s separate `blocking-human` gate for live RetroArch behavior.

## Narrative Findings (AI reviewer)

### WR-01: [WARNING] Manifest rights-binding guards lack refusal tests

**File:** `tests/retroarch_preflight_test.py:64-82, 377-437`  
**Severity:** WARNING

**Issue:** The synthetic manifest fixture is constructed only in its accepted form (`project-authored`, `local-only`, `bios_requirement: none`, and a source revision/path matching the generated image). The refusal matrix tests module, metadata, image path/digest, and output-path failures, but never mutates those manifest authority fields. Consequently, removing or weakening the helper’s guards in `scripts/prepare-retroarch.py:179-197` could allow an unapproved fixture or stale source binding while the required `retroarch.setup.preflight` test still passes.

**Fix:** Add synthetic refusal cases that independently alter `expected.provenance_class`, `permitted_use`, `bios_requirement`, `source.path`, `source.revision`, and the declared artifact path/digest (plus a duplicate fixture ID). For each case, assert nonzero exit, empty stdout, the expected refusal, unchanged task/prefix/profile sentinels, and recovery with a fresh root.

---

_Reviewed: 2026-12-01T07:01:04Z_  
_Reviewer: the agent (gsd-code-reviewer)_  
_Depth: standard_
