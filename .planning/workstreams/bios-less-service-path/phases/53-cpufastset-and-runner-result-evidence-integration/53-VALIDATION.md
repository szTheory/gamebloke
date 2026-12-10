---
phase: "53"
slug: "cpufastset-and-runner-result-evidence-integration"
status: ready
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-10"
---

# Phase 53 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest + in-repo TAP `cpu_test` selectors; Python `unittest` gates |
| **Config file** | `tests/core.cmake`, `tests/ci_gates.cmake`, `tests/inventory/ci.txt`, `CMakePresets.json` |
| **Quick run command** | `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.cpufastset` |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | ~5-8 minutes (full canonical lane) |

---

## Sampling Rate

- **After every task commit:** `cmake --build build/ci --target cpu_test && build/ci/cpu_test hle.cpufastset` (plus `hle`/`hle.irq`/`hle.determinism` for the dispatch refactor).
- **After every plan wave:** `cmake --workflow --preset ci`.
- **Before `/gsd-verify-work`:** Full suite must be green.
- **Max feedback latency:** ~300 seconds.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| TBD | TBD | TBD | HLE-21 | T-53-01 | 32-bit copy/fill with 8-word rounding and documented overshoot | unit | `build/ci/cpu_test hle.cpufastset` | ❌ Wave 0 | ⬜ pending |
| TBD | TBD | TBD | HLE-21 | T-53-02 | Guard on the rounded wrapped source span; count 0 aborts; bit 26 ignored | unit | `build/ci/cpu_test hle.cpufastset` | ❌ Wave 0 | ⬜ pending |
| TBD | TBD | TBD | HLE-21 | T-53-03 | `r0`/`r1` advance, `r2` preserved, `r3` unspecified; CpuSet byte-identical | unit | `build/ci/cpu_test hle.cpufastset`, `hle`, `hle.determinism` | ✅ existing | ⬜ pending |
| TBD | TBD | TBD | HLE-22 | T-53-04 | Owned ROM runs under `agb-hle` and reports PASS; mask-0 control; claim survives install | integration | `ctest -R "hle\.runner\.cpufastset"`, `runner\.relocation` | ❌ Wave 0 | ⬜ pending |
| TBD | TBD | TBD | HLE-22 | T-53-05 | Manifest/inventory/parity reconcile | gate | `ctest -R "gates\.hle\.(evidence|parity)\.unit"` | ✅ existing | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/cpu_test.c` — `hle_cpufastset_functions[]`, `CPU_TEST_GROUP("hle.cpufastset", N, ...)`, replace `test_hle_cpufastset_named_stop`, update the `hle` group count.
- [ ] `tests/fixtures/instruction_image.c` — `make_hle_cpufastset_image()` + emit `owned-hle-cpufastset.gba`.
- [ ] `CMakeLists.txt` — `GBL_OWNED_FIXTURE_NAMES` + `GBL_FIXTURE_INDEX_COMMAND` entry.
- [ ] `cmake/GenerateFixtureIndex.cmake` — detect/append/branch/check `synthetic-control-hle-cpufastset`.
- [ ] `tests/gates/hle_runner_cpufastset.cmake` — PASS + mask-0 controls.
- [ ] `tests/core.cmake` — `hle.cpufastset` selector + `hle.runner.cpufastset` gate.
- [ ] `tests/inventory/ci.txt` — two sorted rows.
- [ ] `contracts/hle-evidence.json` — two check ids.
- [ ] `tests/gates/test_hle_parity.py` — `PLANNERS` entry + updated wrong-tag control.
- [ ] `tests/runner_test.c` — update the `EF0C0000` stop expectation and add the guard token.
- [ ] `contracts/hle-services.json` — cpufastset implemented return/parameters/guard.
- [ ] `docs/profile-agb-hle.md`, `docs/evidence-contract.md` — implemented narrative, keep non-claims.

---

## Manual-Only Verifications

All phase behaviors have automated verification. This phase changes no human-gated claim.

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 300s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** planning complete; ready for execution
