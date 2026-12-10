---
phase: "48"
slug: "golden-sun-route-replay-local-private"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-09"
---

# Phase 48 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Local runner invocation + a hermetic Python/CMake text gate (no public-CI private content) |
| **Config file** | `tests/ci_gates.cmake`, `tests/gates/` |
| **Quick run command** | `ctest --test-dir build/ci -R '^gates\.phase48\.replay\.unit$' --output-on-failure` |
| **Full suite command** | `cmake --workflow --preset ci` (public content only) |
| **Estimated runtime** | < 60 seconds for the gate; the local replay is a one-off run |

---

## Sampling Rate

- **After the replay:** inspect the private result and trace.
- **After the record and gate:** run the gate in `build/ci`.
- **Before `/gsd-verify-work`:** gate green and the private evidence retained.
- **Max feedback latency:** 120 seconds.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 48-01-01 | 01 | 1 | HLE-09 | — | Fresh-state `agb-hle` replay advances past SWI 0x0B; private result/trace retained | local run | manual/local command recorded in the plan | — | ✅ (manual/local by design) |
| 48-01-02 | 01 | 1 | HLE-09 | Information disclosure | `48-REPLAY.md` records the required fields and omits ROM/BIOS digests, private paths, and bytes | gate | `ctest --test-dir build/ci -R '^gates\.phase48\.replay\.unit$'` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `private/phase48-golden-sun/` — ignored replay result and trace.
- [x] `48-REPLAY.md` — tracked record.
- [x] `tests/gates/test_phase48_replay.py` + registration — hermetic record gate.

*No public-CI private content.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| The local replay itself | HLE-09 | It reads an owner-authorized private ROM and must not run in public CI | Run the recorded local command; inspect the private result and trace |

*The record gate is automated; the replay is local/private by design.*

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 120s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** 2026-12-09 — gate green in ci+hygiene; local replay recorded
