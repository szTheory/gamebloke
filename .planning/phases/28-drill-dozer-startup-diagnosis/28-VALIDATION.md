---
phase: "28"
slug: "drill-dozer-startup-diagnosis"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-01"
---

# Phase 28 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|-------|-------|
| **Framework** | Python standard-library `unittest`, CMake/CTest |
| **Config file** | `CMakePresets.json`, `CMakeLists.txt` |
| **Quick run command** | `python3 tests/drill_dozer_startup_local_test.py` |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | Under 5 seconds targeted; about 3 minutes for the measured full workflow |

---

## Sampling Rate

- **After every task commit:** Run `python3 tests/drill_dozer_startup_local_test.py`
- **After every plan wave:** Run the distinct changed-boundary checks; use `cmake --workflow --preset ci` when shared C/CMake behavior changes.
- **Before phase verification:** Run `cmake --workflow --preset ci` and inspect the targeted route-helper output.
- **Max feedback latency:** 5 seconds for the targeted helper test.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 28-01-01 | 28-01 | 1 | DRILL-01, DRILL-02, DRILL-04, DRILL-05 | T-28-01 | Missing/mismatched content or host authority and any save access are refused before protected file access or process start. | unit/contract | `python3 tests/drill_dozer_startup_local_test.py` | ❌ Wave 1 | ⬜ pending |
| 28-01-02 | 28-01 | 1 | DRILL-02, DRILL-03 | T-28-02 | Runner results, callback delivery, and visible presentation remain separate; missing observations cannot become a pass. | integration | `cmake --workflow --preset ci` | ❌ Wave 1 | ⬜ pending |

---

## Wave 0 Requirements

Existing infrastructure covers the required test framework and CI workflow. The phase plan creates the targeted synthetic test in Wave 1; no framework install or commercial fixture is required.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Exact content permission and documented rights basis | DRILL-01 | The agent cannot establish rights from a file name or digest. A matching authority record must cover this exact input and permitted use. | Inspect the authorized private manifest/receipt and verify it names the selected local input, scope, and allowed use before any content read. Keep unresolved as `blocking-human`. |
| RetroArch host authorization and visible presentation/input response | DRILL-03 | Phase 27's host grant covered a generated diagnostic only. Authority for this commercial attempt and actual visible application behavior require an owner-authorized host observation. | Before launch, record a grant for this exact attempt and selected host. After authorization, observe actual presentation and prescribed input response; retain the private evidence reference. |

---

## Validation Sign-Off

- [ ] All plan tasks have an automated verify command or explicit human gate.
- [ ] No three consecutive tasks lack automated verification.
- [ ] The synthetic refusal checks use generated inputs only and prove no content read, save access, or process spawn.
- [ ] The full workflow is green before phase verification.
- [ ] `nyquist_compliant: true` set after validation.

**Approval:** pending
