---
phase: "45"
slug: "authority-service-identity-and-profile-contract"
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-08"
---

# Phase 45 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest + CMake script validators + C unit harness (`tests/runner_test.c`) + Python gate unit tests |
| **Config file** | `CMakePresets.json`; registration in `tests/core.cmake`, `tests/gates.cmake`, `tests/ci_gates.cmake` |
| **Quick run command** | `cmake --preset ci && cmake --build --preset ci && ctest --test-dir build/ci -R '^(profile|hle|contract|result|runner)\.' --output-on-failure` |
| **Full suite command** | `ctest --test-dir build/ci --output-on-failure` |
| **Estimated runtime** | ~120 seconds for the quick selector; full suite is the existing CI suite |

---

## Sampling Rate

- **After every task commit:** Run the quick selector above.
- **After every plan wave:** Run the full `ctest --test-dir build/ci`.
- **Before `/gsd-verify-work`:** Full suite must be green, including `hygiene.tree`.
- **Max feedback latency:** 180 seconds.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 45-01-01 | 01 | 1 | HLE-01 | — | G4 record has required frontmatter and authorization phrases; no implementation commit precedes it | text gate | `ctest --test-dir build/ci -R '^gates\.phase45\.records\.unit$'` | ✅ | ✅ green |
| 45-01-02 | 01 | 1 | HLE-01 | — | Identity record names Thumb `DF0B`, ARM `SWI #0x0B0000`, `CpuSet`, and `secondary-source-qualified` | text gate | `ctest --test-dir build/ci -R '^gates\.phase45\.records\.unit$'` | ✅ | ✅ green |
| 45-02-01 | 02 | 2 | HLE-02 | — | `agb-hle` profile and narrative lint pass; `agb` v16 lint unchanged | profile gate | `ctest --test-dir build/ci -R '^(profile\.lint|profile\.lint\.agb-hle)$'` | ✅ | ✅ green |
| 45-03-01 | 03 | 3 | HLE-02 | — | `contracts/hle-services.json` schema/entry valid; `cpuset` is the only service | contract gate | `ctest --test-dir build/ci -R '^hle\.lint$'` | ✅ | ✅ green |
| 45-03-02 | 03 | 3 | HLE-02 | Tampering | Unknown/misspelled/duplicate/empty/mismatch service names refused with `bad-hle-service` | profile gate | `ctest --test-dir build/ci -R '^profile\.nc\.bad_hle_service'` | ✅ | ✅ green |
| 45-04-01 | 04 | 4 | HLE-03 | Spoofing/Tampering | `--profile` valid forms pass verbatim; no flag stays `none` | unit | `ctest --test-dir build/ci -R '^runner\.profile'` | ✅ | ✅ green |
| 45-04-02 | 04 | 4 | HLE-03 | Tampering | Unknown/malformed provider → REFUSED `bad-bios-provider`; missing/unreadable → `profile-missing`/`profile-unreadable`; all `guest-not-executed` | unit | `ctest --test-dir build/ci -R '^runner\.profile\.refusal'` | ✅ | ✅ green |
| 45-04-03 | 04 | 4 | HLE-03 | — | Result claim grammar accepts `hle:cpuset`; existing `agb` pins/results byte-identical | contract/integration | `ctest --test-dir build/ci -R '^(result\.pos\.bios_provider_forms|runner\.result_contract|runner\.relocation)$'` | ✅ existing | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `contracts/hle-services.json` — closed registry authority.
- [x] `profiles/agb-hle.json` — opt-in profile with `contract_version: 16`, `profile_version: 1`.
- [x] `docs/profile-agb-hle.md` — full synchronized narrative (clone of `docs/profile-agb.md`).
- [x] `cmake/CheckHleServices.cmake` — registry schema/membership validator.
- [x] `tests/gates/hle_case.cmake` — registry positives and negatives.
- [x] `tests/gates/profile_case.cmake` — `bad_hle_service` variants plus the clean `agb-hle` positive.
- [x] `tests/gates/runner_case.cmake` / `tests/runner_test.c` — `--profile` CLI positive/negative cases.
- [x] `tests/gates/phase45_records.py` — G4/SWI record text gate.
- [x] `tests/inventory/ci.txt`, `tests/inventory/hygiene.txt`, `tests/inventory/asan.txt` — every new test line in its lane.

*Existing infrastructure covers the result-contract and `agb` pin checks; new files cover the new authorities.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| — | — | All phase behaviors have automated verification. | — |

*All phase behaviors have automated verification.*

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 180s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** 2026-12-09 — 72/72 targeted tests passed

## Validation Audit 2026-12-09

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
