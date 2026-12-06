---
phase: 44-golden-sun-stop-attribution
plan: 08
subsystem: testing
tags: [docker, container-build, decoy-controls, blocked-outcome, hermetic]
requires: ["44-07"]
provides:
  - "Real task image gamebloke-golden-sun-runner:9d4b74e5e457 built from a clean clone snapshot (private build receipt, ok)"
  - "Real decoy controls pass: all twelve rows, user 65534:65534, sensitivity all ok, ARM and Thumb SWI parity ok"
affects: [44-09, 44-11]
tech-stack:
  added: []
  patterns: ["real-daemon run exposing a probe defect, one repair, one re-run, then honest blocked record"]
key-files:
  created: []
  modified:
    - scripts/golden-sun/controls.sh
    - tests/gates/test_phase44_container.py
key-decisions:
  - "Single-repair rule applied once, then a second repair was authorized by the orchestrator (routine, reversible, no container flag or expectation changed): defect 1 (down virtual tunnel devices counted as network) and defect 2 (the regular file bonding_masters under /sys/class/net counted as an interface) were both probe-script bugs; the denial itself was independently shown by a failing connect and lo as the only live interface. Final controls pass."
requirements-completed: [TRACE-01, TRACE-02]
duration: 35min
completed: 2026-12-06
status: complete
actuals:
  tokens: 6000
  tasks: 2
  commits: 2
plan_head_before: dbcbccb50e6bbcaed4cc853593ac3e9c57e6e70a
---

# Phase 44 Plan 08: Task image build and decoy controls (real Docker) Summary

The task image builds for real and the decoy controls pass all twelve rows, including Linux-versus-host SWI parity. No owner ROM, BIOS or save file was read, listed, hashed or mounted, `run` was never invoked, and no real-shape container flag, control or expected value was changed.

## Environment
- `uptime` at start: load averages 3.52 3.04 3.69; Docker client 29.5.2, server 29.5.2 (local daemon, aarch64).

## Build (task 1): outcome ok (final run)
- Build commit: 9d4b74e5e457867e3870805d314fd55828a2ce53.
- Task image: gamebloke-golden-sun-runner:9d4b74e5e457, id sha256:35edf40c1d94687da26238ac1dab71c594235ac76bc90480456e2faac4d25577.
- Base image digest (Ubuntu 26.04, shared with scripts/linux-lane.sh): sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c.
- Identity: binary sha256 3bbd904fe7030ea8082bb0105816043a89badbb45a3488d786822e236f7974be; toolchain cmake=4.2.3;gcc=15.2.0;arch=aarch64.
- Receipt private/phase44-golden-sun/build.json, mode 0600, no home path.

## Controls (task 2): outcome pass, container user 65534:65534
- All twelve rows pass in order: inspect-config, mount-write-denied, sibling-sav-denied, sibling-srm-denied, rootfs-write-denied, tmp-write-denied, network-denied, shm-absent, scratch-writable, decoy-readable, parity-arm-swi, parity-thumb-swi.
- Parity: ARM SWI ok, Thumb SWI ok (Linux container versus host binary).
- Sensitivity map (decoy-only weakened container): all seven denial probes ok (mount-write-denied, sibling-sav-denied, sibling-srm-denied, rootfs-write-denied, tmp-write-denied, network-denied, shm-absent).
- The decoy mode was 0600; plan 09 repeats the controls with the real file's mode before launch.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] network-denied probe counted down tunnel devices as network access**
- **Found during:** Task 2 (first real controls run)
- **Issue:** a `--network none` container still lists gre0, tunl0, sit0, erspan0 and similar devices under /sys/class/net, all operstate down with no routes; the connect probe itself correctly failed.
- **Fix:** a non-loopback entry counts only when its operstate is not down (unreadable counts as live).
- **Files modified:** scripts/golden-sun/controls.sh, tests/gates/test_phase44_container.py
- **Commit:** aa36197

**2. [Rule 1 - Bug, second repair approved by the orchestrator] network-denied probe counted the regular file bonding_masters as an interface**
- **Found during:** Task 2 re-run (blocked, control-failed at network-denied)
- **Issue:** /sys/class/net holds the plain file bonding_masters, which has no operstate; its unreadable state counted as live. The container was independently proven network-denied (connect failed, only lo live). The plan allows one repair; the orchestrator authorized one more, limited to this probe, with no flag, control or expectation change.
- **Fix:** only directory entries count (`[ -d "$entry" ]`). A new test class runs the real probe block under sh against a temporary sysfs stand-in: file plus down tunnel device gives denied; a live non-lo interface gives ok; file plus live interface gives ok. Mutation check: removing the directory guard fails the suite. ControlsProbeBehaviorTests is exempted in the spawn-budget guard as the one additional sanctioned spawn (documented in the test).
- **Files modified:** scripts/golden-sun/controls.sh, tests/gates/test_phase44_container.py (193 tests OK)
- **Commit:** 9d4b74e

## Evidence and resources
- Private (ignored, 0600): build.json, build.log, controls.json (final run); *.run1 (first run) and *.run2 (second run), moved aside because the helper refuses to overwrite receipts.
- Containers: only transient controls and one-shot diagnostic containers, all removed or `--rm`; zero gamebloke-golden-sun- names remain; no volumes or networks created.
- Kept: task image gamebloke-golden-sun-runner:9d4b74e5e457 (for plan 09; plan 11 deletes it); the pinned base image (shared, not pruned). Removed: the two superseded task images this plan created (dbcbccb50e6b, aa361976b274).
- BuildKit build cache (`docker buildx du`, read only): 32.37GB total (reclaimable figure equal), not task-owned by name, kept and not pruned.
- Tracked tree clean; no src/, include/, runner/, adapters/, CI or pinned OWNER_FILES change.

## Known Stubs
None.

## Self-Check: PASSED
