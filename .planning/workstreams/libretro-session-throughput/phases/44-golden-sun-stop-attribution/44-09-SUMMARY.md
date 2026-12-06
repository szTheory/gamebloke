---
phase: 44-golden-sun-stop-attribution
plan: 09
subsystem: testing
tags: [owner-file, docker, prelaunch-gate, private-evidence]
requires: ["44-08"]
provides:
  - "Private observation (executed, three attempts, check-observation ok, needs-driver=no) under the ignored private root, mode 0600"
affects: [44-10, 44-11]
tech-stack:
  added: []
  patterns: ["blocking pre-launch gate then atomic re-gate inside the run"]
key-files:
  created: []
  modified: []
key-decisions:
  - "No tracked file changed; no stop value, address, digest or path is recorded here. Values become tracked text only through the plan 11 validator."
requirements-completed: [TRACE-01, TRACE-02]
duration: 10min
completed: 2026-12-06
status: complete
actuals:
  tokens: 3000
  tasks: 2
  commits: 0
plan_head_before: c770eac33c090574b8225aabccdf3ed7e4fdd503
plan_head_after: c770eac33c090574b8225aabccdf3ed7e4fdd503
---

# Phase 44 Plan 09: Owner-file run Summary

The single authorized owner file was run through the helper under the decoy-proven container, producing a private executed observation with three attempts. Only the helper's `run` command touched the file; nothing was listed, hashed or read on the host.

## Environment
- `uptime` at start: load averages 4.09 4.28 4.09.
- Task image gamebloke-golden-sun-runner:9d4b74e5e457 was accepted as not stale; no rebuild was needed.

## Task 1: pre-launch gate
- `run --gate-only`: `gate-outcome: ready`, exit 0.
- Receipt controls-prelaunch.json: mode 0600, outcome pass, blocked_reason none, container user 65534:65534, 316 bytes, cksum 326922289.
- No task container remained; tracked tree clean.

## Task 2: full run
- Receipt cksum before and after the run: identical (326922289); the run reused it.
- `run`: `run-outcome: executed needs-driver=no`, exit 0 (not 3, so no rom-modified incident).
- Observation: outcome executed, 3 attempts; `check-observation` printed `check-observation ok`; `needs-driver` answer: no.
- Evidence files: 6 in private/phase44-golden-sun/evidence (attempt-1..3 json and trace.jsonl), all mode 0600; observation.json mode 0600, no home path.
- No task container remains; the task image is kept for plans 10 and 11.

## Deviations from Plan

**1. [Plan verify mismatch, no code change] Prelaunch receipt schema**
- **Found during:** Task 1 verify.
- **Issue:** The plan's automated check expects schema `gamebloke.phase44-controls/1` with a 12-row `controls` list in controls-prelaunch.json. The helper writes schema `gamebloke.phase44-prelaunch/1` (keys: outcome, blocked_reason, container_user, rom metadata, task_image_id) and runs the twelve controls internally. The gate reported ready with outcome pass, and the full run re-verified it, so this is a stale plan assertion, not a harness safety defect. Other verify items (mode 0600, no container left, no home path, clean tree) were checked and passed.
- **Action:** None taken; flagged for plans 10 and 11 to use the helper's real schema.

## Known Stubs
None.

## Self-Check: PASSED
- observation.json, controls-prelaunch.json and evidence files present with mode 0600; tracked tree clean at run end; no gamebloke-golden-sun-* containers.
