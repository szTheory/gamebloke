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
- **After every plan wave:** Run the distinct changed-boundary commands in the referenced task's `<automated>` element. The runner and Libretro lanes use separate disposable build directories.
- **Before phase verification:** Run `cmake --workflow --preset ci` and inspect the targeted route-helper output.
- **Max feedback latency:** 5 seconds for the targeted helper test.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 28-01-01 | 28-01 | 1 | DRILL-01, DRILL-02, DRILL-04, DRILL-05 | T-28-01, T-28-03 | Missing/mismatched authority and any save input refuse before protected filesystem access or process start. | CLI/contract | `python3 tests/drill_dozer_startup_local_test.py` | Planned Wave 1 | Pending |
| 28-01-02 | 28-01 | 1 | DRILL-01, DRILL-02, DRILL-03, DRILL-04, DRILL-05 | T-28-01, T-28-02, T-28-03, T-28-04 | A real fresh runner and generated fixtures distinguish loader, guest, frame and exact attempt binding. | Integration | [Runner build and `--runner-build-dir` test](28-01-PLAN.md) | Build targets exist; test planned Wave 1 | Pending |
| 28-02-01 | 28-02 | 2 | DRILL-02, DRILL-03, DRILL-05 | T-28-05 | A real relocated adapter callback reports directly observed delivery and preserves absent save/serialization exports. | Installed consumer | [Local Libretro CMake build and `ctest` selection](28-02-PLAN.md) | Existing targets and suite, expanded Wave 2 | Pending |
| 28-02-02 | 28-02 | 2 | DRILL-01, DRILL-02, DRILL-03, DRILL-05 | T-28-05, T-28-06, T-28-07, T-28-08 | Synthetic host controls prove fail-closed binding/save policy and separate observations. | Contract and policy | `python3 tests/drill_dozer_startup_local_test.py` | Expanded Wave 2 | Pending |
| 28-03-01 | 28-03 | 3 | DRILL-01, DRILL-02, DRILL-03, DRILL-04, DRILL-05 | T-28-09, T-28-10, T-28-11 | A real metadata-only preflight records a scoped refusal or ready-for-owner-gate state without reading protected inputs or launching. | CLI/contract | `python3 tests/drill_dozer_startup_local_test.py` and validate the private preflight report per the task | Available from Wave 1 | Pending |
| 28-03-02 | 28-03 | 3 | DRILL-01, DRILL-03, DRILL-05 | T-28-09, T-28-11 | Later eligible live branch requires exact-attempt human authorization. | Blocking-human with synthetic guard | `python3 tests/drill_dozer_startup_local_test.py` | Available from Wave 1 | Conditional |
| 28-03-03 | 28-03 | 3 | DRILL-01, DRILL-02, DRILL-03, DRILL-04, DRILL-05 | T-28-09, T-28-10, T-28-11 | A later eligible live report validates the exact tuple and separate private evidence. | Conditional private receipt | [`validate-report --request … --report …`](28-03-PLAN.md) | Available from Wave 1 | Conditional |

---

## Wave 0 Requirements

Existing infrastructure covers the required test framework and CI workflow. The phase plan creates the targeted synthetic test in Wave 1; no framework install or commercial fixture is required.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Authority for an eligible exact commercial attempt | DRILL-01, DRILL-03 | A documented source/rights record and exact host scope are agent-verifiable. The decision to conduct the commercial attempt belongs to the owner. | Verify metadata and safety readiness first. If missing, record the blocked receipt and preserve the gate without asking for acknowledgment. A later eligible continuation requires the exact-attempt decision. |
| RetroArch visible presentation/input response | DRILL-03 | Actual app observation requires the eligible, authorized application session. | Record presentation and response independently if observed on that attempt. Keep unavailable observations explicit. |
| Need for persistent backup data | DRILL-05 | Subsequent permission or scope changes belong to the owner. | Stop before file access, preserve the gate, and leave the checkpoint incomplete. |

---

## Validation Sign-Off

- [ ] All plan tasks have an automated verify command or explicit human gate.
- [ ] No three consecutive tasks lack automated verification.
- [ ] The synthetic refusal checks use generated inputs only and prove no content read, save access, or process spawn.
- [ ] The full workflow is green before phase verification.
- [ ] `nyquist_compliant: true` set after validation.

**Approval:** pending
