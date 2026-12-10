---
phase: "55"
slug: "re-profile-jsmolka-libfuturo-and-close-out"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-10"
---

# Phase 55 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest + CMake `-P` gate scripts; Python `unittest` for record gates; host C compiler for the conversion test |
| **Config file** | `CMakePresets.json` (`ci` preset; `tests/inventory/ci.txt`) |
| **Quick run command** | `ctest --test-dir build/ci -R '^(gates\.phase55\.|libfuturo\.rgb24)' --output-on-failure` |
| **Full suite command** | `cmake --workflow --preset ci` |

---

## Sampling Rate

- **After every task commit:** `cmake --preset ci && ctest --test-dir build/ci -R '^(gates\.phase55\.|libfuturo\.rgb24)' --output-on-failure`
- **After every plan wave:** `cmake --workflow --preset ci` (and `cmake --workflow --preset hygiene` for the record gate)
- **Before `/gsd-verify-work`:** Full ci and hygiene green; the three local lanes run and their receipts validate; the archive preflight passes; HLE-25 remains `blocking-human`.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 55-01-* | 01 | 1 | HLE-27 | T-55-01 | Re-profile record is source-bound and threshold-free | unit (hermetic) | `ctest --test-dir build/ci -R '^gates\.phase55\.evidence\.unit$' --output-on-failure` | ❌ W0 | ⬜ pending |
| 55-01-* | 01 | 1 | HLE-27 | T-55-02 | Private receipt is internally consistent | local validation | `python3 -B tests/gates/phase41_measure.py validate --kind measurement --receipt RECEIPT --require-files` | ✅ harness | ⬜ pending |
| 55-02-* | 02 | 1 | HLE-28 | T-55-03 | jsmolka record uses the source-bound table and named stop | unit (hermetic) | `ctest --test-dir build/ci -R '^gates\.phase55\.evidence\.unit$' --output-on-failure` | ❌ W0 | ⬜ pending |
| 55-02-* | 02 | 1 | HLE-28 | T-55-04 | Local lane reports the three suite stops | local only | `sh scripts/run-local-cpu-suites.sh --fetch --build-dir build/ci` | ✅ lane | ⬜ pending |
| 55-03-* | 03 | 1 | HLE-29 | T-55-05 | BGR555LE→RGB24 conversion is exact and tail-preserving | unit (owned synthetic) | `ctest --test-dir build/ci -R '^libfuturo\.rgb24$' --output-on-failure` | ❌ W0 | ⬜ pending |
| 55-04-* | 04 | 2 | HLE-29 | T-55-06 | Archive literals validate after restore | local only | `sh scripts/check-installed-consumer.sh --archive-preflight` | ✅ archive | ⬜ pending |
| 55-05-* | 05 | 3 | HLE-30 | T-55-07 | Ceiling record states the exact ceiling and non-claims | unit (hermetic) | `ctest --test-dir build/ci -R '^gates\.phase55\.evidence\.unit$' --output-on-failure` | ❌ W0 | ⬜ pending |
| 55-05-* | 05 | 3 | HLE-30 | T-55-08 | Gate registration matches both inventories | unit (hermetic) | `cmake --preset ci && cmake --workflow --preset hygiene` | ❌ W0 | ⬜ pending |
| 55-06-* | 06 | 4 | HLE-30 | T-55-09 | Close-out and state mark only evidenced completion | close-out check | `git tag --list 'v15*'; git ls-remote --tags origin 'v15*'; gh release view v15.0; shasum -a 256 profiles/agb.json` | ✅ commands | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `docs/v15.0-evidence-ceiling.md` — the exact ceiling and non-claims
- [ ] `tests/gates/phase55_evidence.py` + `test_phase55_evidence.py` — record gate + negative controls
- [ ] `tests/gates/libfuturo_rgb24.cmake` + `libfuturo_rgb24_test.c` — owned-synthetic conversion behavior test
- [ ] `examples/libfuturo-adapter/{convert.c,convert.h,main.c,CMakeLists.txt}` — thin prototype + local driver
- [ ] `55-REPROFILE.md`, `55-JSMOLKA.md`, `55-LIBFUTURO.md`, `55-CLOSE-OUT.md`
- [ ] `docs/verification.md`, `docs/verify.md`, `docs/jsmolka-source-audit.md`
- [ ] `docs/evidence-contract.md`, `docs/profile-agb-hle.md` — v15 ceiling cross-link
- [ ] `tests/ci_gates.cmake`, `tests/inventory/ci.txt`, `tests/inventory/hygiene.txt` — registration and sorted rows
- [ ] `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md` — status/progress updates
- [ ] Phase 21 archive restore (tracked `.planning/milestones/v5.0-phases/...`)
- [ ] Pinned ARM toolchain install (environment, not a file)
- [ ] Framework install: none (existing CTest/CMake/Python)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Owner RetroArch session on a permitted host (HLE-25) | Not this phase's success criterion; recorded in close-out | Presentation/playability are subjective/authority-bearing; the managed host denies launch | Owner runs the Phase 54 runbook; `54-OWNER-SESSION.md` stays `blocking-human`; no presentation/playability claim. |
| Local re-profile / jsmolka / libfuturo full runs | HLE-27/28/29 | Rights-bearing/local-only content cannot run in public CI | The agent runs the local commands; raw evidence stays in `private/`/`build/`; only sanitized records are tracked. |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency within the lane budget
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
