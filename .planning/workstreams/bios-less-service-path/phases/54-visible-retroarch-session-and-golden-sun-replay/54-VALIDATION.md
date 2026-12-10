---
phase: "54"
slug: "visible-retroarch-session-and-golden-sun-replay"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-10"
---

# Phase 54 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest + CMake `-P` gate scripts; Python `unittest` for record gates |
| **Config file** | `CMakePresets.json` (`ci` preset; `tests/inventory/ci.txt`) |
| **Quick run command** | `ctest --test-dir build/ci -R '^(hle\.libretro-session|hle\.libretro-session-controls|gates\.phase54\.(replay|owner-session)\.unit)$' --output-on-failure` |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | ci lane; measure during execution |

---

## Sampling Rate

- **After every task commit:** Run the quick run command
- **After every plan wave:** Run `cmake --workflow --preset ci`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** measure during execution

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 54-01-* | 01 | 1 | HLE-23 | T-54-01 | Exact `gamebloke_hle` match; refuse unknown non-empty values | integration | `ctest --test-dir build/ci -R '^hle\.libretro-session$' --output-on-failure` | ❌ W0 | ⬜ pending |
| 54-01-* | 01 | 1 | HLE-23 | T-54-02 | Judge rules can fail (offline twin) | unit | `ctest --test-dir build/ci -R '^hle\.libretro-session-controls$' --output-on-failure` | ❌ W0 | ⬜ pending |
| 54-02-* | 02 | 1 | HLE-24 | T-54-03 | Fresh vs stale capture is observable | unit | `ctest --test-dir build/ci -R '^(bus|determinism)\.' --output-on-failure` | ✅ existing, add mutation | ⬜ pending |
| 54-03-* | 03 | 2 | HLE-24 | T-54-04 | No-input vs held-input; input-disabled control | integration | `ctest --test-dir build/ci -R '^hle\.libretro-session$' --output-on-failure` | ❌ W0 | ⬜ pending |
| 54-04-* | 04 | 3 | HLE-25 | T-54-05 | Owner record structure and no-claim language | unit (hermetic) | `ctest --test-dir build/ci -R '^gates\.phase54\.owner-session\.unit$' --output-on-failure` | ❌ W0 | ⬜ pending |
| 54-05-* | 05 | 3 | HLE-26 | T-54-06 | Replay record sanitized, no private content | unit (hermetic) | `ctest --test-dir build/ci -R '^gates\.phase54\.replay\.unit$' --output-on-failure` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `include/gamebloke/gamebloke.h` — add `capture_epoch` to `gbl_ppu_timing_state`
- [ ] `src/machine.c` — increment `capture_epoch` in `gbl_ppu_publish_if_complete`; add it to the state digest/mutation test
- [ ] `adapters/libretro/gamebloke_libretro.c` — option registration/read, mask/boot install, reset re-apply, per-run marker
- [ ] `adapters/libretro/gamebloke_libretro.info` — `core_options = "true"`, `core_options_version = "2.0"`
- [ ] `tests/fixtures/instruction_image.c` + `CMakeLists.txt` — `owned-hle-input.gba`, `owned-hle-input-disabled.gba`
- [ ] `tests/libretro_hle_session.c` — new consumer
- [ ] `tests/gates/libretro_hle_session.cmake`, `_oracle.cmake`, `_controls.cmake`
- [ ] `tests/core.cmake` + `tests/inventory/ci.txt` — register the new gate/controls
- [ ] `tests/gates/phase54_replay.py`, `test_phase54_replay.py`
- [ ] `tests/gates/phase54_owner_session.py`, `test_phase54_owner_session.py`
- [ ] `tests/ci_gates.cmake` + `tests/inventory/ci.txt` + `tests/inventory/hygiene.txt` — register the record gates
- [ ] `docs/phase54-owner-session-runbook.md`, `scripts/play-hle-session-local.sh`
- [ ] `54-REPLAY.md`, `54-OWNER-SESSION.md`
- [ ] `docs/verification.md`, `docs/verify.md` — new HLE session report/gates sections
- [ ] Framework install: none (existing CTest/CMake/Python)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Human-visible frame and input response on a permitted host | HLE-25 | Presentation and playability are subjective/authority-bearing; the managed host denies launch | Owner runs `scripts/play-hle-session-local.sh`, holds Right/A, records the marker and screenshot observations in `54-OWNER-SESSION.md`; leave `blocking-human` until confirmed. |
| Golden Sun replay on the owner-authorized local file | HLE-26 | Rights-bearing content cannot run in public CI | Agent runs the local runner command; raw evidence stays in `private/`; only sanitized fields are transcribed to `54-REPLAY.md`. |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency within the lane budget
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
