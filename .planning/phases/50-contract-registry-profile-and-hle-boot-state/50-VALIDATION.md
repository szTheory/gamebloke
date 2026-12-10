---
phase: "50"
slug: "contract-registry-profile-and-hle-boot-state"
status: draft
nyquist_compliant: false
wave_0_complete: false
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
| TBD | TBD | TBD | HLE-11 | T-50-01 / — | Registry refuses unknown/empty/duplicate/misspelled services | CMake gate + negative controls | `ctest --test-dir build/ci -R '^hle\.(lint|nc\.|pos\.)' --output-on-failure` | ✅ extend | ⬜ pending |
| TBD | TBD | TBD | HLE-11 | T-50-01 | C table ↔ contract parity; per-service kind/SWI/mask; `MASK_ALL` | Python unittest | `ctest --test-dir build/ci -R '^gates\.hle\.parity\.unit$' --output-on-failure` | ✅ extend | ⬜ pending |
| TBD | TBD | TBD | HLE-11 | T-50-02 | Profile closure refuses missing/empty/duplicate/unknown/mismatch; `agb` v16 unchanged | CMake gate + negative controls | `ctest --test-dir build/ci -R '^profile\.(lint|nc\.bad_hle_service|pos\.agb_hle)$' --output-on-failure` | ✅ extend | ⬜ pending |
| TBD | TBD | TBD | HLE-12 | T-50-03 | Bounded provider list → mask; unknown/malformed refuse; mask-0 identical | C unit + runner integration + differential control | `ctest --test-dir build/ci -R '^(runner\.unit|hle\.runner\.cpuset|hle\.determinism)$' --output-on-failure` | ✅ extend | ⬜ pending |
| TBD | TBD | TBD | HLE-13 | T-50-04 | `agb-hle` v2 full list + boot state applied once after reset+load and re-applied after reset; project-selected | CMake profile gate + C unit + parity gate | `ctest --test-dir build/ci -R '^(profile\.lint\.agb-hle|profile\.pos\.agb_hle|cpu\.boot_state|gates\.hle\.parity\.unit)$' --output-on-failure` | ✅ extend | ⬜ pending |
| TBD | TBD | TBD | HLE-13 / SC4 | T-50-05 | `agb` v16 SHA unchanged; evidence manifest/inventory reconciled | Python unittest | `ctest --test-dir build/ci -R '^(gates\.phase49\.evidence\.unit|gates\.hle\.evidence\.unit)$' --output-on-failure` | ✅ extend | ⬜ pending |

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

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 300s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
