---
phase: "54"
slug: "visible-retroarch-session-and-golden-sun-replay"
status: ready
nyquist_compliant: true
wave_0_complete: true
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
| 54-01-* | 01 | 1 | HLE-24 | T-54-03, T-54-09 | `capture_epoch` distinguishes fresh from stale and is digest-sensitive | unit | `ctest --test-dir build/ci -R '^(determinism\.phase10|determinism\.phase10\.controls|determinism\.phase13|determinism\.phase13\.controls|cpu\.hle\.determinism)$' --output-on-failure` | ✅ existing, add mutation | ⬜ pending |
| 54-02-* | 02 | 2 | HLE-23, HLE-24 | T-54-01, T-54-10 | Exact `gamebloke_hle` match; refuse unknown non-empty values; reset re-apply | integration | `ctest --test-dir build/ci -R '^(libretro\.core\.identity|libretro\.package\.layout)$' --output-on-failure` | ✅ existing | ⬜ pending |
| 54-03-* | 03 | 3 | HLE-23, HLE-24 | T-54-02, T-54-04 | Judge rules can fail (offline twin); no-input vs held-input differential | integration | `ctest --test-dir build/ci -R '^hle\.libretro-session(-controls)?$' --output-on-failure` | ❌ W0 | ⬜ pending |
| 54-04-* | 04 | 4 | HLE-25 | T-54-05, T-54-13 | Owner record structure and no-claim language; human observation stays `blocking-human` | unit (hermetic) + blocking-human | `ctest --test-dir build/ci -R '^gates\.phase54\.owner-session\.unit$' --output-on-failure` | ❌ W0 | ⬜ pending |
| 54-05-* | 05 | 1 | HLE-26 | T-54-06, T-54-15 | Replay record sanitized, no private content | unit (hermetic) | `ctest --test-dir build/ci -R '^gates\.phase54\.replay\.unit$' --output-on-failure` | ❌ W0 | ⬜ pending |
| 54-06-* | 06 | 5 | HLE-23, HLE-24, HLE-25, HLE-26 | T-54-07, T-54-17 | Docs ceiling and registration parity | integration (controls) | `ctest --test-dir build/ci -R '^hle\.libretro-session-controls$' --output-on-failure` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `include/gamebloke/gamebloke.h` — add `capture_epoch` to `gbl_ppu_timing_state`
- [x] `src/machine.c` — increment `capture_epoch` in `gbl_ppu_publish_if_complete`; add it to the state digest/mutation test
- [x] `adapters/libretro/gamebloke_libretro.c` — option registration/read, mask/boot install, reset re-apply, per-run marker
- [x] `adapters/libretro/gamebloke_libretro.info` — `core_options = "true"`, `core_options_version = "2.0"`
- [x] `tests/fixtures/instruction_image.c` + `CMakeLists.txt` — `owned-hle-input.gba`, `owned-hle-input-disabled.gba`
- [x] `tests/libretro_hle_session.c` — new consumer
- [x] `tests/gates/libretro_hle_session.cmake`, `_oracle.cmake`, `_controls.cmake`
- [x] `tests/core.cmake` + `tests/inventory/ci.txt` — register the new gate/controls
- [x] `tests/gates/phase54_replay.py`, `test_phase54_replay.py`
- [x] `tests/gates/phase54_owner_session.py`, `test_phase54_owner_session.py`
- [x] `tests/ci_gates.cmake` + `tests/inventory/ci.txt` + `tests/inventory/hygiene.txt` — register the record gates
- [x] `docs/phase54-owner-session-runbook.md`, `scripts/play-hle-session-local.sh`
- [x] `54-REPLAY.md`, `54-OWNER-SESSION.md`
- [x] `docs/verification.md`, `docs/verify.md` — new HLE session report/gates sections
- [x] Framework install: none (existing CTest/CMake/Python)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Human-visible frame and input response on a permitted host | HLE-25 | Presentation and playability are subjective/authority-bearing; the managed host denies launch | Owner runs `scripts/play-hle-session-local.sh`, holds Right/A, records the marker and screenshot observations in `54-OWNER-SESSION.md`; leave `blocking-human` until confirmed. |
| Golden Sun replay on the owner-authorized local file | HLE-26 | Rights-bearing content cannot run in public CI | Agent runs the local runner command; raw evidence stays in `private/`; only sanitized fields are transcribed to `54-REPLAY.md`. |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency within the lane budget
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** planned (all tasks carry automated verification or a blocking-human checkpoint; no Wave 0 gaps)
