---
phase: "42"
slug: libretro-session-instrumentation
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-05"
---

# Phase 42 - Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Derived from the `## Validation Architecture` section of `42-RESEARCH.md`, mapped onto the six plans.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest plus CMake `-P` gate scripts (house style); the session consumer is a C executable; Python standard-library unittest for the owner-pin guard |
| **Config file** | `tests/diagnostics.cmake` (registration), `tests/inventory/diagnostics-arm.txt` (literal inventory) |
| **Quick run command** | `cmake -DSRC="$PWD" -P tests/gates/libretro_session_controls.cmake` (offline, seconds; exists after plan 04) |
| **Full suite command** | `cmake --workflow --preset diagnostics-arm` (hosted CI runs it through `python3 -B tests/gates/phase37_arm.py lane`); targeted: `ctest --test-dir build/diagnostics-arm -R "homebrew.rkanoid.libretro-session"` |
| **Project test_command** | `sh scripts/verify-phase37-fast.sh` (needs plan 03 once the adapter is edited; owner decision [O]) |
| **Estimated runtime** | quick about 5 seconds; gate about 1 to 3 minutes locally (scratch rebuild plus about nine consumer launches); full ARM workflow several minutes |

---

## Sampling Rate

- **After every task commit:** the task's own verify command (consumer build and run for plan 01; validator for plan 02 task 1; the offline controls twin for plans 04 and 06 task 2).
- **After every plan wave:** the targeted gate run (plans 02 and 04) and the controls twin; plan 05 adds the two CTest registrations and a Debug-configuration DISABLED check.
- **Before `/gsd-verify-work`:** `cmake --workflow --preset diagnostics-arm` green locally, `sh scripts/verify-phase37-fast.sh` green, hygiene lane green on the edited docs; hosted ARM jobs (linux-x64 and darwin-arm64) green with the inventory post-check.
- **Max feedback latency:** about 180 seconds (the gate test TIMEOUT). Acknowledged exception to the usual 30-second feedback target: the supervised gate rebuilds the pinned image in a scratch directory and launches the consumer about nine times, so its feedback is 1 to 3 minutes; the fast per-task feedback is the offline controls twin (seconds) and the consumer --probe (seconds), and the long gate runs once per wave and before verify-work.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 42-01-01 | 01 | 1 | SESS-01, SESS-02 | T-42-01, T-42-02, T-42-04 | SYSTEM_RAM window only after load and 32768 bytes; strict CLI, facts and ROM grammar; digest checked before the core sees bytes | tracer (build plus real-image --probe plus refusal of a non-image) | build `gamebloke_libretro` and `libretro_session`, run `--probe` on the real image, assert the probe-ok line and a non-image refusal | W0 (created by this task) | pending |
| 42-01-02 | 01 | 1 | SESS-01, SESS-02 | T-42-01, T-42-02 | report holds digests and integers only; video_frame_ok observes delivery, not capture completeness | integration | pass and stalled consumer runs, embedded Python assertions on the JSON | W0 | pending |
| 42-02-01 | 02 | 2 | SESS-03 | T-42-03 | report read only through `string(JSON ... ERROR_VARIABLE)` | integration | `cmake -DREPORT=... -DFACTS=... -P tests/gates/libretro_session_validate.cmake` (PASS on pass report, `no-transition-observed` on stalled) | W0 | pending |
| 42-02-02 | 02 | 2 | SESS-01, SESS-03 | T-42-05, T-42-06 | rebuild only the pinned MIT homebrew; supervised worker with process-group kill; digest pinned | integration | `cmake -DBIN -DMANIFEST -DTOOLCHAIN_ROOT -DMODULE -P tests/gates/libretro_session.cmake` prints `session_passes=1` | W0 | pending |
| 42-03-01 | 03 | 2 | SESS-03 | T-42-07 | owner-approved narrowing by exact file (adapter only); widening guard, per-file drift tests and mutation control updated together | unit plus mutation control | `python3 -B tests/gates/phase37_arm.py preflight`, the four `test_phase37_*` modules, `python_gate_controls.py --case clean_copy` and `--case broken_arm` | exists (edited) | pending |
| 42-04-01 | 04 | 3 | SESS-02, SESS-03 | T-42-08, T-42-09 | every validator rule fails on a one-field mutation with a stated vector and first-failing-rule reason; audio identity anchored to guest cycles, boundary pair pinned; duty rule self-relative | offline control twin | `cmake -DSRC="$PWD" -P tests/gates/libretro_session_controls.cmake` | W0 | pending |
| 42-04-02 | 04 | 3 | SESS-02, SESS-03 | T-42-08, T-42-09 | stalled, early-press, throttled, sink-starved and corrupted-image controls fail with named reasons on the real image | integration plus real-image controls | gate run asserting each `negative_control=NAME failed-as-expected=` line and `session_passes=1` | exists (extended) | pending |
| 42-05-01 | 05 | 4 | SESS-01, SESS-02, SESS-03 | T-42-10 | DISABLED outside admitted Release; consumer located by path; inventory literal and sorted; added wall time checked against hosted headroom | CTest registration | timed `ctest -R "^homebrew[.]rkanoid[.]libretro-session(-controls)?$"` plus one repeat and a Debug configure showing `Not Run (Disabled)` with ctest exit 0 | exists (edited) | pending |
| 42-06-01 | 06 | 5 | SESS-04 | T-42-11, T-42-12 | ceiling sentence in every new docs section; no host or path leak; retroarch guide untouched | doc heading check | three exact-heading `grep -c` gates and a no-diff check on `docs/retroarch-first-use.md` | exists (edited) | pending |
| 42-06-02 | 06 | 5 | SESS-04 | T-42-11 | docs claim check proven able to fail on synthetic text; forbidden overclaim phrases absent | offline control twin | `cmake -DSRC="$PWD" -P tests/gates/libretro_session_controls.cmake` | exists (extended) | pending |

*Status: pending - green - red - flaky*

---

## Wave 0 Requirements

Tracer-first ordering creates these inside the plans rather than in a separate scaffold wave; each is covered by the plan that owns it.

- [ ] `tests/libretro_session.c` and the `libretro_session` target in the admitted Release block (plan 01 tasks 1 and 2)
- [ ] `tests/gates/libretro_session_oracle.cmake` and `tests/gates/libretro_session_validate.cmake` (plan 02 task 1)
- [ ] adapter `SYSTEM_RAM` export with the consumer assertion that SAVE_RAM stays NULL/0 (plan 01 task 1)
- [ ] `tests/gates/libretro_session.cmake` supervised gate (plan 02 task 2)
- [ ] `tests/gates/libretro_session_controls.cmake` offline twin, including the negative controls listed in `42-RESEARCH.md` Pattern 5 and the docs claim cases (plans 04 and 06)
- [ ] `tests/inventory/diagnostics-arm.txt` plus two lines and DISABLED else-branch entries (plan 05)

---

## Manual-Only Verifications

All phase behaviors have automated verification. Playability, audible output and RetroArch frontend qualification are explicitly out of scope for Phase 42 and remain the separate `blocking-human` gate; no document written in this phase claims them, and plan 06 machine-checks that.

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency under 180 s (the over-30-second gate latency is an acknowledged exception, see Sampling Rate)
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
