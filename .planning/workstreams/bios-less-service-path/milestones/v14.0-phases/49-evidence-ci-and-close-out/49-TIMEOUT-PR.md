---
schema: gamebloke.phase49-timeout-pr/1
phase: 49
branch: ci/phase44-trace-timeout
base: origin/main
commit: b753ee87dd8f8e2b81deb1cd133ed8ab199dab80
pr_url: https://github.com/szTheory/gamebloke/pull/26
pr_state: open
files_changed: tests/ci_gates.cmake
line_change: gates.phase44.trace.unit TIMEOUT 60 to 45
auto_merge: refused
auto_merge_output: "GraphQL: Auto merge is not allowed for this repository (enablePullRequestAutoMerge)"
tags: none
releases: none
---

# Phase 49 Timeout PR Record

The `gates.phase44.trace.unit` timeout recalibration is isolated on its own
branch and PR off `origin/main`, with no HLE behavior, profile, or evidence
change.

## Branch and Commit

- Branch: `ci/phase44-trace-timeout`, created from `origin/main`.
- Commit: `b753ee87dd8f8e2b81deb1cd133ed8ab199dab80`
  (`ci(phase44): lower trace gate timeout to 45s`).
- The commit contains exactly one file: `tests/ci_gates.cmake`.
- The working-tree modification to `.planning/config.json` was not staged or
  committed.

## Pull Request

- URL: https://github.com/szTheory/gamebloke/pull/26
- Base: `main`; state: open; one file changed (1 insertion, 1 deletion).
- Title: `ci(phase44): lower trace gate timeout to 45s`.
- The PR body states the timeout-only scope and that it contains no HLE
  behavior, profile, or evidence change.

## Diff

```diff
diff --git a/tests/ci_gates.cmake b/tests/ci_gates.cmake
index 5616d66e..50bdb96b 100644
--- a/tests/ci_gates.cmake
+++ b/tests/ci_gates.cmake
@@ -199,7 +199,7 @@ if(GBL_LANE STREQUAL "ci")
     LABELS gate unit
     COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase44_trace
     WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
-  set_tests_properties(gates.phase44.trace.unit PROPERTIES TIMEOUT 60)
+  set_tests_properties(gates.phase44.trace.unit PROPERTIES TIMEOUT 45)
 
   # Deliberately-broken-gate controls: a mutated copy of the arm or compare gate must
   # fail its own unit tests for the named reason (driver never touches tracked files).
```

## Auto-merge Outcome

`gh pr merge --auto --squash ci/phase44-trace-timeout` was attempted and refused:

```text
GraphQL: Auto merge is not allowed for this repository (enablePullRequestAutoMerge)
```

The PR was left open. No force-merge was attempted, the `main` ruleset was not
bypassed, and no tag or release was created.
