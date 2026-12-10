---
phase: 50-contract-registry-profile-and-hle-boot-state
audited_at: 2026-12-10
asvs_level: 1
block_on: high
threats_total: 14
threats_mitigated: 13
threats_accepted: 1
threats_open: 0
verdict: SECURED
---

# Phase 50 Security Verification

**Verdict:** SECURED — every declared mitigation is present in the implemented code and covered by a passing negative or differential control.

## Threat Verdicts

| Threat ID | Category | Severity | Disposition | Verdict | Evidence |
|-----------|----------|----------|-------------|---------|----------|
| T-50-01 | Tampering | high | mitigate | CLOSED | `cmake/CheckHleServices.cmake:48-61` closed six-name set and per-service pin rows; `:218-299` name/kind/duplicate/unknown/SWI/encoding checks. Negatives `hle.nc.{empty_name,duplicate_name,unknown_name,bad_swi,bad_encoding,missing_services}` all pass. |
| T-50-02 | Tampering | high | mitigate | CLOSED | `src/cpu.c:2537-2564` mask/planner lookup skips unregistered rows; `:2657-2695` planner-tag switch: only `cpuset` reaches `gbl_cpu_hle_plan_cpuset`, `none` takes `GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED`. `tests/cpu_test.c:18156-18203` asserts no CpuSet memory/register effects for SWI 0x0C. |
| T-50-03 | Denial of Service | high | mitigate | CLOSED | `runner/run.c:15-16` fixed 6-token / 255-byte caps; `:503-579` two-pass bounded scan, no allocation, no read past 256-byte stored provider. `tests/runner_test.c:5681-5691` covers malformed/too-many. |
| T-50-04 | Tampering | high | mitigate | CLOSED | `runner/run.c:476-492` exact-name lookup in closed table; `:2445-2467` non-OK status sets `GBL_RUNNER_REFUSED`, `guest-not-executed`, `refused-before-run` before the run loop. `tests/runner_test.c:5650-5691`; `tests/gates/hle_runner.cmake:100-118` unknown and too-many refusals pass. Provider is grammar-validated first (`run.c:398-431, 1161-1165`), so no `hle:` spelling silently maps to 0. |
| T-50-05 | Tampering | medium | mitigate | CLOSED | `src/cpu.c:2663-2665` zero-mask branch schedules the unchanged SWI exception. `tests/gates/runner_case.cmake:600-655` no-profile vs `bios_provider:none` differential compares status, reason, cycles, instructions and trace SHA-256 exactly; `runner.profile` passes. |
| T-50-06 | Tampering | high | mitigate | CLOSED | `profiles/agb-hle.json:12-26` boot-state object; `cmake/CheckProfile.cmake:3619-3687` pins all 13 fields, exact field count, equivalence label, zero-handler policy; `:3308-3335` exact doc-table sync. `profile.nc.bad_bios_boot_state` (wrong sp_irq, unnegated equivalence, removed object, stale doc row) passes. |
| T-50-07 | Repudiation | medium | mitigate | CLOSED | Profile carries `classification: project-selected`, `hardware_qualification: UNKNOWN`, `equivalence: not-nintendo-bios-equivalent`; `cmake/CheckHleServices.cmake:135-176` rejects unnegated primary-source/equivalence claims (negatives in `hle.nc.bad_evidence_ceiling` pass). `contracts/hle-evidence.json` `agb_hle_profile` v2 + full provider while `agb_profile` v16 SHA pin is unchanged; `gates.hle.evidence.unit` and `gates.phase49.evidence.unit` pass. |
| T-50-08 | Tampering | high | mitigate | CLOSED | `src/machine.c:5968-5991` refuses when NULL/uninitialized/`retired_instructions != 0`/`master_cycles != 0` without mutation. `runner/run.c:2482-2494` applies only when `hle_mask != 0u`, after ROM identity verification. `gbl_machine_set_hle_services` (`machine.c:5957-5966`) does not apply it. `cpu.boot_state` guard test passes. |
| T-50-09 | Tampering | medium | mitigate | CLOSED | Apply writes only the two 32-bit words `0x03007FF8-0x03007FFB` and `0x03007FFC-0x03007FFF` (`machine.c:5982-5989`). `tests/cpu_test.c:17978-18003` seeds and asserts guest mailbox bytes `0x03007FC0` and `0x03007FD3` unchanged. Registry/profile/doc record zero handler as the named-stop policy. |
| T-50-10 | Tampering | high | mitigate | CLOSED | Six-row per-service pin table with kind branch (`cmake/CheckHleServices.cmake:55-61, 236-276`); `bad-kind`, `irq-with-swi`, `swi-missing-swi` reason codes. `hle.nc.{bad_kind,irq_with_swi,swi_missing_swi}` pass. |
| T-50-11 | Tampering | high | mitigate | CLOSED | `src/hle_services.h:23` irq row carries `GBL_HLE_NO_SWI`; `src/cpu.c:2541-2547` SWI lookup skips it so no SWI maps to the IRQ bit. `tests/gates/test_hle_parity.py:418-429` pins irq-row-with-SWI and irq kind-drift negatives; `gates.hle.parity.unit` passes. |
| T-50-12 | Tampering | high | mitigate | CLOSED | Same validator/doc-sync evidence as T-50-06; `profile.nc.bad_bios_boot_state` proves each planted mutation fails with `bad-bios-boot-state`, `bad-bios-boot-state-equivalence`, or `doc-bios-boot-state-mismatch`. |
| T-50-13 | Repudiation | medium | mitigate | CLOSED | `CheckProfile.cmake:3667-3686` reports `bad-bios-boot-state-equivalence` for any non-negated equivalence string; `docs/profile-agb-hle.md:75-99` states "project-selected BIOS-boot emulation, not BIOS equivalence" and pins the table; `CheckHleServices.cmake:135-176` rejects unnegated evidence-ceiling claims. |
| T-50-SC | Tampering | high | accept | CLOSED (accepted) | Phase diff contains no package-manager, lockfile, or dependency changes (28 changed files are source, cmake, tests, profiles, contracts, and planning records only). No install task exists. Recorded in the accepted-risks log below. |

## Accepted Risks

| ID | Risk | Rationale | Owner action |
|----|------|-----------|--------------|
| T-50-SC | Supply-chain tampering via package install | Phase 50 installs no external package and adds no dependency; there is no package-manager task or supply-chain surface in the phase diff. | None. Re-audit if a later phase adds a package install. |

## Unregistered Threat Flags

None. No SUMMARY.md in this phase contains a `## Threat Flags` section, so no new attack surface was reported outside the declared register.

## Notes

- The review-fix wave strengthened two areas without weakening any mitigation: WR-01 (`e1194f55`) now clears all four bytes of the flag word, matching the handler pointer; WR-02 (`bdbd6af5`, `c74b7d6c`) makes profile lint reject duplicate provider tokens and gives `TOO_MANY` its own `too-many-hle-services` refusal code. The latter diverges from the plan/SUMMARY text that said `TOO_MANY` shares `unknown-hle-service`; it is still a pre-run refusal and is covered by `hle.runner.cpuset` and `runner.unit`.
- `profiles/agb.json` remains byte-identical to its v16 pin and the Phase 48 replay record still records `hle:cpuset`; `gates.phase49.evidence.unit` passes.
