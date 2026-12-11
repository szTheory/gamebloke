---
phase: 21-installed-consumer-proof-and-libfuturo-fit
reviewed: 2026-11-24T08:14:41Z
depth: standard
files_reviewed: 6
files_reviewed_list:
  - examples/installed-consumer/CMakeLists.txt
  - examples/installed-consumer/README.md
  - examples/installed-consumer/consumer.c
  - scripts/check-installed-consumer.cmake
  - scripts/check-installed-consumer.sh
  - tests/fixtures/phase21_diagnostic.c
findings:
  critical: 0
  warning: 1
  info: 0
  total: 1
  necessity: 0
status: issues_found
---

# Phase 21: Code Review Report

**Reviewed:** 2026-11-24T08:14:41Z  
**Depth:** standard  
**Files Reviewed:** 6  
**Status:** issues_found

## Summary

Reviewed the six scoped files at HEAD `c6751737abf4fe081a7b669580f7c5c31e7374ab`. Both prior actionable findings are resolved. The mismatched-fence control now supplies a tilde closer inside a backtick fence (`scripts/check-installed-consumer.sh:877-899`), and the parser only closes with the opener's character (`scripts/check-installed-consumer.cmake:921-924`). The bounded probe now validates echoed units and budget, start/end/elapsed arithmetic, nonzero retired instructions, and both embedded and separately observed cycle/instruction counts (`examples/installed-consumer/consumer.c:1000-1033`). One advisory warning remains: the consumer `main` is still 348 lines and coordinates several resource-owning phases. No tests were run, as requested.

## Warnings

### WR-01: Consumer main still combines lifecycle, proof, and publication

**Severity:** WARNING  
**File:** `examples/installed-consumer/consumer.c:1401-1748`  
**Issue:** `main` spans 348 lines and coordinates argument parsing, evidence-directory ownership, ROM loading, machine execution, semantic and media assertions, refusal controls, output publication, and cleanup. Shared ownership and failure state make future edits harder to place safely and increase the risk of inconsistent refusal and rollback behavior.  
**Fix:** Extract argument/path setup, the normal machine proof, and evidence publication into focused helpers with explicit result/error outputs; keep resource release and removal of created files in one cleanup path.

---

_Reviewed: 2026-11-24T08:14:41Z_  
_Reviewer: the agent (gsd-code-reviewer)_  
_Depth: standard_
