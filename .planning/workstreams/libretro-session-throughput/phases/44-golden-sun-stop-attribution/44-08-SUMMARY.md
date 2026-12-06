---
phase: 44-golden-sun-stop-attribution
plan: 08
subsystem: testing
tags: [docker, container-build, decoy-controls, blocked-outcome, hermetic]
requires: ["44-07"]
provides:
  - "Real task image gamebloke-golden-sun-runner:aa361976b274 built from a clean clone snapshot (private build receipt, ok)"
  - "Real decoy controls run: blocked at network-denied (control-failed); parity and the three later rows not run"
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
  - "Single-repair rule applied: the first real controls run failed network-denied because unconfigured virtual tunnel devices (operstate down) counted as network access; the probe was fixed (non-loopback interface is live only when operstate is not down) with a hermetic test, the image rebuilt at the new commit and controls re-run once. The re-run failed the same row for a second probe defect (see below). No further repair was attempted; the outcome is recorded as blocked."
requirements-completed: []
duration: 35min
completed: 2026-12-06
status: complete
actuals:
  tokens: 6000
  tasks: 2
  commits: 1
plan_head_before: dbcbccb50e6bbcaed4cc853593ac3e9c57e6e70a
---

# Phase 44 Plan 08: Task image build and decoy controls (real Docker) Summary

The task image builds for real; the decoy controls are blocked at the network-denied row, a genuine harness probe defect that survived the single permitted repair. No owner ROM, BIOS or save file was read, listed, hashed or mounted, `run` was never invoked, and no real-shape container flag was relaxed.

## Environment
- `uptime` at start: load averages 3.52 3.04 3.69; Docker client 29.5.2, server 29.5.2 (local daemon, aarch64).

## Build (task 1): outcome ok
- Build commit (final): aa361976b2743fe10b43f2a4d858da557ffef4b4 (fix commit; the first build at dbcbccb50e6b was superseded and its image removed).
- Task image: gamebloke-golden-sun-runner:aa361976b274, id sha256:6983679ff8aa84a5aeaaabab7e5ecb75cc490c887a616930f491df70c604880a.
- Base image digest: sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c (Ubuntu 26.04, shared with scripts/linux-lane.sh).
- Identity: binary sha256 3bbd904fe7030ea8082bb0105816043a89badbb45a3488d786822e236f7974be; toolchain cmake=4.2.3;gcc=15.2.0;arch=aarch64.
- Receipt private/phase44-golden-sun/build.json, mode 0600, no home path.

## Controls (task 2): outcome blocked, reason control-failed, container user 65534:65534
- inspect-config, mount-write-denied, sibling-sav-denied, sibling-srm-denied, rootfs-write-denied, tmp-write-denied: pass.
- network-denied: FAIL (observed ok, expected denied). shm-absent, scratch-writable, decoy-readable, parity-arm-swi, parity-thumb-swi: not-run (fail-fast).
- Sensitivity map (decoy-only weakened container): all seven denial probes ok (mount-write-denied, sibling-sav-denied, sibling-srm-denied, rootfs-write-denied, tmp-write-denied, network-denied, shm-absent).
- Parity result: not reached, no Linux-versus-host comparison exists yet.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] network-denied probe counted down tunnel devices as network access**
- **Found during:** Task 2 (first real controls run)
- **Issue:** a `--network none` container still lists gre0, tunl0, sit0, erspan0 and similar devices under /sys/class/net, all operstate down with no routes, so the "only lo" rule reported a live network. The connect probe itself correctly failed ("Network is unreachable").
- **Fix:** a non-loopback entry counts only when its operstate is not down (unreadable counts as live); test asserts the operstate read.
- **Files modified:** scripts/golden-sun/controls.sh, tests/gates/test_phase44_container.py (192 tests OK)
- **Commit:** aa36197

### Unresolved defect (single-repair rule exhausted)

**2. Second probe defect, not repaired:** after fix 1 the row still fails because /sys/class/net also contains the regular file `bonding_masters` (not an interface, no operstate file); the loop reads its operstate, gets an unreadable state and treats it as live. Evidence from a diagnostic container run with the identical flags (`--network none --read-only --cap-drop ALL --ipc none`, user 65534). The connect probe fails and no interface other than lo is up, so the container is in fact network-denied; this is a probe defect, not a denial failure. Suggested follow-up for the orchestrator (a new plan or an explicit decision to spend a second repair): ignore entries that are not symlinks/directories (`[ -d "$entry" ]`) in the loop, add the matching hermetic assertion, rebuild and re-run controls. No flag of the real-shape container was relaxed and no expectation changed.

## Evidence and resources
- Private (ignored, 0600): build.json, build.log, controls.json (second run); build.json.run1, build.log.run1, controls.json.run1 (first run, moved aside because the helper refuses to overwrite receipts).
- Containers created: only transient controls and one-shot diagnostic containers (all removed or `--rm`); `docker ps -a` shows zero gamebloke-golden-sun- names; no volumes or networks created.
- Kept: task image gamebloke-golden-sun-runner:aa361976b274 (for plan 09 or a re-run; plan 11 deletes it); pinned base image (shared with scripts/linux-lane.sh, never pruned). The superseded task image gamebloke-golden-sun-runner:dbcbccb50e6b (created by this plan) was removed.
- BuildKit build cache (read-only `docker buildx du`): total 32.37GB (reclaimable 32.37GB, private 21.23GB); not task-owned by name and shared with other lanes, so kept and not pruned.
- Tracked tree clean after the plan; no src/, include/, runner/, adapters/, CI or pinned OWNER_FILES change.

## Known Stubs
None.

## Self-Check: PASSED
