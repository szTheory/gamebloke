---
phase: 31-modern-rkanoid-route
fixed_at: 2026-12-02T20:16:19Z
review_path: 31-REVIEW.md
iteration: 4
findings_in_scope: 1
fixed: 1
skipped: 0
status: all_fixed
---

# Phase 31 review fixes

### CR-01 — Compare frames at one emulated boundary

The gate requires epoch 21, sample cycle 5,898,816 and completion cycle
6,095,936 in all three cases. It accepts only stops at 6,096,199 or
6,096,200 cycles. Offline controls accepted a matching boundary and refused
a valid earlier frame and an early stop before the hash comparisons.

- Commit `0c0bab0`
- Files `tests/gates/homebrew_rkanoid.cmake`,
  `tests/gates/rkanoid_admission_case.cmake`,
  `tests/fixtures/rkanoid-homebrew-NOTICE.md`
- Status `fixed: requires human verification` pending independent review.
  The matching live capture and both refusal paths are machine checked.

### WR-01 — Import only the locked modern build inputs

The first fix checked Git's filter advertisement. A fetch could negotiate
support separately, so the final fix replaces object-pack acquisition with
an importer for 84 individually named files at the pinned commit. The
committed lock binds their modes, sizes and Git blob IDs to the reviewed
modern source tree. The importer validates the complete lock before any
request, bounds every read, refuses redirects and installs the verified
files as regular files. The offline controls cover archive and other scope
paths, existing build artifacts, path traversal, lock identity, mode, missing
files and damaged content. They also check that no partial source tree
appears after a blob failure.

The final transport controls use the production reader against a loopback
HTTP server. A 302 leaves its redirect target unrequested. A response
that sends one extra byte while holding back the rest is refused without
materializing the source tree. Disposable versions with redirect support or
an unbounded read each failed the corresponding control.

- Commits `7a084ff`, superseded by `a746eb8`, and transport controls in `4caba05`
- Files `tests/fixtures/manifest.json`, `tests/fixtures/rkanoid-modern-source.lock`,
  `tests/gates/homebrew_rkanoid.cmake`, `tests/gates/rkanoid_import.py`,
  `tests/gates/rkanoid_admission_case.cmake`,
  `tests/gates/rkanoid_source_case.py`, `tests/fixtures/rkanoid-homebrew-NOTICE.md`

### WR-02 — Stop timed out workers before deleting scratch

The parent owns a unique scratch directory and gives the worker's process
group a 150-second deadline, inside the 180-second CTest limit. The offline
control shortened the deadline on a disposable gate, stalled source import with
a child process, and confirmed a zero-pass timeout, no live child and no
scratch. The final watchdog also handles SIGTERM and SIGINT. Its offline
controls sent each signal to a running watchdog, confirmed the zero-pass
cancellation and waited for the output pipe shared by the worker and its
child to close. They also checked that the scratch directory was gone.

The final fix keeps watching the saved process group after its leader has
exited. On timeout or cancellation it sends TERM and then KILL after a
bounded grace period. The new control reaps the leader first and keeps
a TERM-ignoring child holding the pipe. The old watchdog failed that
control. The final one closes the pipe and removes scratch.

- Commits `a6848e9`, `f74f106`, `4caba05`
- Files `tests/gates/homebrew_rkanoid.cmake`,
  `tests/gates/rkanoid_admission_case.cmake`,
  `tests/gates/rkanoid_supervise.py`, `tests/gates/rkanoid_supervise_case.py`

### WR-03 — Drop the unrelated build dependency

Fixture indexes depend on the rkanoid notice and MIT text. The patch
is checked in the route itself. The isolated CMake hunk removes only the
patch dependency.

- Commit `5f8bb20`
- File `CMakeLists.txt`
- Status `fixed: requires human verification` pending independent review.
  ARM configure and the runner rebuild passed.

## Verification

The checks ran in the main checkout on Darwin arm64 with the locked ARM
toolchain. Both registered rkanoid tests passed against the four source
fixes. After the final source and cancellation fixes, the guest route took
20.92 seconds and reproduced all three previous frame digests at the same
capture boundary. The registered offline suite took 4.04 seconds, including a
1.5-second deliberate deadline wait. The importer took 4.18 seconds in a
separate timed run. That independently reconstructed the same image and
passed the upstream checks. The deliberate admission bypass failed at the
source importer sentinel. The [result receipt](31-RKANOID-RESULT.json) records
the targeted evidence separately from earlier full ARM workflow timing.
The receipt validator and the log and JUnit comparison passed. No route
or control scratch remained in the build directory.

The final race and transport follow-up also passed the complete offline
suite in 5.46 seconds. This last run exercised offline controls only.

## Iteration 4

### WR-01 — Require JSON boolean types for runner results

The route now checks that `fixture.ran` and `raw_video.emitted` have JSON
type `BOOLEAN` before using their values in CMake conditions. The admission
controls independently substitute the string `"ON"` for each field and
require a named type failure with `route_passes=0` at the first route scenario.

- Commit `a0672e5`
- Files `tests/gates/homebrew_rkanoid.cmake`,
  `tests/gates/rkanoid_admission_case.cmake`
- Status `fixed`

### Iteration 4 verification

The targeted `rkanoid_admission_case.cmake` control passed in the main
checkout with `workflow.use_worktrees=false`. It exercised the synthetic
runner and both string-`ON` cases; no GBA guest or ROM was launched. The
task-specific temporary build directory was removed after the run.
