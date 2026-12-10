---
phase: 49-evidence-ci-and-close-out
plan: 03
subsystem: ci-timeout-isolation
tags: [ci, timeout, pull-request, isolation, phase44]
requires: ["49-01"]
provides:
  - "pushed branch ci/phase44-trace-timeout"
  - "GitHub PR #26 against main (one-file timeout change)"
  - ".planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-TIMEOUT-PR.md"
affects: []
tech-stack:
  added: []
  patterns:
    - "separate-PR isolation: a CI-only change lands from origin/main on its own branch, verified to contain exactly one file and one line"
key-files:
  created:
    - .planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-TIMEOUT-PR.md
  modified:
    - tests/ci_gates.cmake (on ci/phase44-trace-timeout only)
decisions:
  - "Auto-merge was attempted and refused by the repository (enablePullRequestAutoMerge disabled); the PR was left open rather than force-merged or ruleset-bypassed."
  - "The timeout change is committed on ci/phase44-trace-timeout off origin/main, not on the phase branch; the phase branch retains TIMEOUT 60."
metrics:
  duration: "2m46s"
  completed: "2026-12-10"
status: complete
actuals:
  tokens: 610
  tasks: 1
  commits: 1
  plan_head_before: 3bec01df7b83697cfc0532d4b663e088720af70c
  plan_head_after: 687d8a1ecdad34dc4656d627aa78e2750f95a504
---

# Phase 49 Plan 03: Isolated Phase 44 Trace Timeout PR Summary

Landed the `gates.phase44.trace.unit` timeout recalibration (60 s to 45 s) as a
single-file PR off `origin/main`, isolated from all v14.0 HLE work.

## What Was Built

- Branch `ci/phase44-trace-timeout`, created from a freshly fetched
  `origin/main`, carries one commit `b753ee87` that changes exactly one line in
  `tests/ci_gates.cmake`: `gates.phase44.trace.unit` TIMEOUT 60 to 45.
- The branch is pushed and PR https://github.com/szTheory/gamebloke/pull/26 is
  open against `main` with one file changed (1 insertion, 1 deletion).
- `49-TIMEOUT-PR.md` records the branch, commit, PR URL, exact diff, and the
  auto-merge refusal, with no private content.
- The phase branch `gsd/phase-46-hle-dispatch-and-cpuset` was restored; it still
  carries TIMEOUT 60, and the only working-tree modification is the pre-existing
  `.planning/config.json` change (never staged).

## Verification

- Precondition: `gh auth status` authenticated as `szTheory`; `origin/main`
  contains `gates.phase44.trace.unit` with `TIMEOUT 60`.
- `git diff --name-only origin/main -- tests/ci_gates.cmake` on the timeout
  branch printed only `tests/ci_gates.cmake`; the diff showed only the 60 to 45
  change.
- `git show --name-only --pretty=format: HEAD` on the timeout branch printed
  only `tests/ci_gates.cmake`; `.planning/config.json` was not committed.
- `gh pr view ci/phase44-trace-timeout --json url,state,files` — state `OPEN`,
  one file `tests/ci_gates.cmake`.
- `gh pr merge --auto --squash` — refused:
  `GraphQL: Auto merge is not allowed for this repository (enablePullRequestAutoMerge)`.
- `git tag --list 'v14*'` and `git ls-remote --tags origin 'v14*'` — both empty.
- `gh release view v14.0` — `release not found` (non-zero).
- Plan `<verify>` automated command — exit 0.

## Deviations from Plan

None - plan executed exactly as written.

## Authentication Gates

None. `gh` was already authenticated for `szTheory/gamebloke`.

## Threat Flags

None. The change adds no network endpoint, auth path, or trust-boundary input;
it is a one-line CTest timeout edit and a local record.

## Known Stubs

None.

## Commits

- `b753ee87` ci(phase44): lower trace gate timeout to 45s (on `ci/phase44-trace-timeout`, outside this branch's ancestry)
- `687d8a1e` docs(49-03): record isolated phase44 trace timeout PR

Measured `commits: 1` is the phase-branch ancestry count from
`plan_head_before` to `plan_head_after`; the timeout change is the separate
`b753ee87` commit on `ci/phase44-trace-timeout`.

## Self-Check: PASSED

- FOUND: `.planning/workstreams/bios-less-service-path/phases/49-evidence-ci-and-close-out/49-TIMEOUT-PR.md`
- FOUND: `687d8a1e`
- FOUND: `b753ee87` on `ci/phase44-trace-timeout`
