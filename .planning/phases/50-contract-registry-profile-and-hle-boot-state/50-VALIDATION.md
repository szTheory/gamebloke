---
phase: "50"
slug: "contract-registry-profile-and-hle-boot-state"
status: planned
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-09"
---

# Phase 50 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | CTest (CMake 3.25+) with CMake script-mode gates, Python `unittest`, and the in-tree C `check.h` harness |
| **Config file** | `CMakePresets.json` (`ci` configure/build/test/workflow presets); `tests/*.cmake` registrations |
| **Quick run command** | `cmake --preset ci && ctest --test-dir build/ci -L hle --output-on-failure` |
| **Full suite command** | `cmake --workflow --preset ci` |
| **Estimated runtime** | ~5-8 minutes (full canonical lane) |

---

## Sampling Rate

- **After every task commit:** Run the focused selector for the changed gate (e.g., `-R '^hle\.'` or `-R '^profile\.'`).
- **After every plan wave:** Run `cmake --workflow --preset ci` (full lane).
- **Before `/gsd-verify-work`:** Full suite must be green.
- **Max feedback latency:** ~300 seconds for the focused HLE lane.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 50-01/T1 | 50-01 | 1 | HLE-11 | T-50-01 / T-50-02 | Two-service tracer: registry, gate, table, mask, named stop, stop-result mapping | CMake gate + Python parity + C unit | `ctest --test-dir build/ci -R '^(hle\.(lint|pos\.copy|nc\.bad_schema)|gates\.hle\.parity\.unit|cpu\.hle)$' --output-on-failure` | ✅ extend | ⬜ pending |
| 50-02/T1 | 50-02 | 2 | HLE-11 | T-50-01 | Six-service closed set; kind negatives refuse with stable codes | CMake gate + Python parity | `ctest --test-dir build/ci -R '^(hle\.(lint|pos\.copy|nc\.(bad_kind|irq_with_swi|swi_missing_swi))|gates\.hle\.parity\.unit)$' --output-on-failure` | ✅ extend | ⬜ pending |
| 50-02/T2 | 50-02 | 2 | HLE-11 | T-50-01 | Parity gate pins kind, planner, per-service mask bits; drift has teeth | Python unittest | `ctest --test-dir build/ci -R '^(gates\.hle\.parity\.unit|hle\.lint|cpu\.hle|hle\.determinism)$' --output-on-failure` | ✅ extend | ⬜ pending |
| 50-03/T1 | 50-03 | 3 | HLE-12 | T-50-03 / T-50-04 | Bounded provider list → mask; unknown/malformed/too-many refuse; runner token case | C unit + runner integration | `ctest --test-dir build/ci -R '^(runner\.unit|runner\.profile\.refusal|hle\.runner\.cpuset)$' --output-on-failure` | ✅ extend | ⬜ pending |
| 50-03/T2 | 50-03 | 3 | HLE-12 | T-50-04 | Multi-token/duplicate positives; unknown-token and boundary refusals | CMake gate | `ctest --test-dir build/ci -R '^(runner\.unit|runner\.profile|runner\.profile\.refusal|hle\.runner\.cpuset)$' --output-on-failure` | ✅ extend | ⬜ pending |
| 50-03/T3 | 50-03 | 3 | HLE-12 | T-50-05 | Mask-0 no-profile vs `none` byte-identical including explicit trace | CMake gate differential | `ctest --test-dir build/ci -R '^(runner\.profile|hle\.runner\.cpuset|hle\.determinism)$' --output-on-failure` | ✅ extend | ⬜ pending |
| 50-04/T1 | 50-04 | 4 | HLE-13 | T-50-06 | `agb-hle` v2 full list + boot state; narrative matches; profile positives | CMake profile gate | `ctest --test-dir build/ci -R '^(profile\.lint\.agb-hle|profile\.pos\.agb_hle)$' --output-on-failure` | ✅ extend | ⬜ pending |
| 50-04/T2 | 50-04 | 4 | HLE-13 | T-50-07 | Evidence manifest and every consumer pin name v2; `agb` SHA unchanged | Python unittest + runner gates | `ctest --test-dir build/ci -R '^(gates\.hle\.evidence\.unit|gates\.phase49\.evidence\.unit|hle\.runner\.cpuset|runner\.relocation|runner\.unit)$' --output-on-failure` | ✅ extend | ⬜ pending |
| 50-05/T1 | 50-05 | 5 | HLE-13 | T-50-06 | Boot-state validator and doc sync reject planted mutations | CMake gate + negative controls | `ctest --test-dir build/ci -R '^(profile\.lint|profile\.lint\.agb-hle|profile\.pos\.agb_hle|profile\.nc\.bad_bios_boot_state|profile\.nc\.bad_hle_service)$' --output-on-failure` | ✅ extend | ⬜ pending |
| 50-06/T1 | 50-06 | 6 | HLE-13 | T-50-08 | Boot constants and explicit apply API; setter/reset unchanged | C unit | `ctest --test-dir build/ci -R '^(cpu\.hle|cpu\.hle\.determinism)$' --output-on-failure` | ✅ extend | ⬜ pending |
| 50-06/T2 | 50-06 | 6 | HLE-13 | T-50-08 / T-50-09 | Runner applies only on nonzero mask; reset/set/apply restores; mailbox unchanged | C unit + runner integration | `ctest --test-dir build/ci -R '^(cpu\.boot_state|hle\.runner\.cpuset|cpu\.hle)$' --output-on-failure` | ✅ extend | ⬜ pending |
| 50-06/T3 | 50-06 | 6 | HLE-13 | T-50-08 | C boot constants equal profile boot-state values; drift has teeth | Python unittest | `ctest --test-dir build/ci -R '^(gates\.hle\.parity\.unit|cpu\.boot_state)$' --output-on-failure` | ✅ extend | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `cmake/CheckHleServices.cmake` — per-service pin table (kind/SWI/encodings/sources) and `bad-kind` reason.
- [ ] `tests/gates/hle_case.cmake` — update `copy` count to 6, `bad_schema` to `/1`, add `bad_kind`, `irq_with_swi`, `swi_missing_swi` controls.
- [ ] `tests/gates/test_hle_parity.py` — parse kind/SWI/mask/planner, pin per-service mask bits, extend negative controls, add profile/boot-state parity.
- [ ] `tests/gates/profile_case.cmake` — v1→v2 positive regex, doc sentence anchors, boot-state value/doc controls.
- [ ] `tests/runner_test.c` — status-returning mask mapping, unknown/duplicate/boundary cases, provider assertion.
- [ ] `tests/gates/hle_runner.cmake` and `tests/gates/runner_relocation.cmake` — provider claim update.
- [ ] `tests/gates/runner_case.cmake` — 255-byte boundary provider becomes a run refusal (or a grammar-only check).
- [ ] `tests/cpu_test.c` — `boot_state` selector (apply, guard, reset, re-apply, mailbox unchanged).
- [ ] `contracts/hle-evidence.json` and `tests/gates/test_hle_evidence.py` — `agb-hle` v2 + full provider; keep the `agb` SHA pin.
- [ ] `tests/inventory/ci.txt` / `hygiene.txt` — add any new test IDs in sorted order.
- [ ] `tests/gates.cmake` / `tests/ci_gates.cmake` — register any new controls/selectors.

---

## Manual-Only Verifications

All phase behaviors have automated verification. This phase changes no runtime behavior and makes no human-gated claim.

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 300s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** pending execution
