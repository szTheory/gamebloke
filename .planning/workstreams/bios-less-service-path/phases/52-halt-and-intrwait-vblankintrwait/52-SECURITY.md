---
phase: 52-halt-and-intrwait-vblankintrwait
verified: 2026-12-10
asvs_level: 1
block_on: high
threats_total: 8
threats_mitigated: 7
threats_accepted: 1
threats_open: 0
status: secured
---

# Phase 52 Security Audit: Halt and IntrWait/VBlankIntrWait

**Verdict:** SECURED
**ASVS Level:** 1
**Block threshold:** high
**Threats:** 8 total — 7 mitigated, 1 accepted, 0 open

## Per-Threat Verdict

| Threat ID | Category | Severity | Disposition | Verdict | Evidence |
|-----------|----------|----------|-------------|---------|----------|
| T-52-01 | Tampering / Elevation | high | mitigate | CLOSED | Closed hand-maintained registry `src/hle_services.h:20-26`; lookup resolves only registered SWI and reports `none` otherwise `src/cpu.c:2561-2589`; mask 0 keeps the exact SVC path `src/cpu.c:3081-3083`; dispatch switches on the planner tag `src/cpu.c:3086-3150`; unimplemented/unknown services take `GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED` / `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI` and never fall through to CpuSet `src/cpu.c:3143-3154` |
| T-52-02 | Denial of Service | medium | mitigate | CLOSED | Halt commit enters HALTED only when `(IF & IE) & 0x3FFF == 0` and never writes IF/IE/IME/CPSR `src/cpu.c:5612-5627`; wake is the existing `gbl_cpu_wait_halted` pending branch, returning immediately when pending `src/cpu.c:5433-5439`; HALTED branch calls the wait path `src/cpu.c:5990-6001`; no-event halt is bounded by the cycle budget to `GBL_CPU_POWER_CAUSE_WAIT_TIMEOUT` `src/cpu.c:5508-5512` |
| T-52-03 | Tampering / Denial of Service | high | mitigate | CLOSED | r1 masked to `0x3FFF` `src/cpu.c:2753-2756`; 16-bit read touches only the low two IWRAM bytes `src/cpu.c:2706-2719`; writes are two half-width lane writes preserving the upper halfword `src/cpu.c:2721-2729`; the service writes only the discard/already-matched pre-clear, never the handler's serviced bit `src/cpu.c:2758-2766`, and completion reads the guest-owned word `src/cpu.c:5682-5696`; wait bounded by the cycle budget `src/cpu.c:5393-5515`; `hle.wait` ack-without-flag and no-progress controls pass |
| T-52-04 | Denial of Service | high | mitigate | CLOSED | Completion sits after the boundary sampler and before decode `src/cpu.c:6002-6065`; gated on `!asynchronous_irq && !irq_trampoline_active` `src/cpu.c:6058`; zero-cycle pending wake gated by `intrwait_blocked` (CPSR.I, IME=0, or empty pipeline) `src/cpu.c:5411-5416`, `src/cpu.c:5433-5443`; blocked waits fall through to the bounded advance and trip `WAIT_TIMEOUT` `src/cpu.c:5508-5512`; WR-01 fix also completes at the IRQ return commit `src/cpu.c:6436-6447` |
| T-52-05 | Tampering | medium | mitigate | CLOSED | IME=1 committed through a 16-bit data slot at `0x04000208` with width 2 and value 1 `src/cpu.c:2767-2771`; no direct `interrupt_master_enable` assignment exists in the wait service (grep: only `machine.c` preview commit/init assign it) `src/machine.c:4303`; `gbl_cpu_time_preview_matches_machine` enforces the preview/machine agreement `src/cpu.c:5104-5105` |
| T-52-06 | Tampering / Repudiation | medium | mitigate | CLOSED | Explicit parity `PLANNERS` mapping for halt/intrwait/vblankintrwait `tests/gates/test_hle_parity.py:82-87` with wrong-tag negative controls `tests/gates/test_hle_parity.py:494-513`; wait fields in canonical equality `tests/state_check.h:513-514`, direct-start `tests/state_check.h:561`, digest `tests/state_check.h:797-798`, and two `CHECK_CPU_FIELD` mutation controls `tests/cpu_test.c:625-626`; `test_hle_wait_state_helpers` `tests/cpu_test.c:19441`; CpuSet byte-identical proof `cpu.hle` / `hle.determinism` pass |
| T-52-07 | Repudiation | medium | mitigate | CLOSED | Contract return text records only implemented behavior for halt/intrwait/vblankintrwait `contracts/hle-services.json:55,71,87`; every evidence ceiling unchanged `contracts/hle-services.json:24,40,56,72,88`; profile narrative names the implemented waits and `cpufastset` as the sole remaining unimplemented service `docs/profile-agb-hle.md:45-64`; `hle.lint`, `profile.lint.agb-hle`, parity, and evidence gates pass |
| T-52-SC | Tampering | low | accept | CLOSED (accepted) | This phase installs no package: all four plans report `tech-stack.added: []`, and the phase diff changes no dependency/CMake manifest (only `contracts/hle-services.json` and `tests/inventory/asan.txt` among manifest-like paths). Accepted risk recorded here. |

## Verification Run

- `./build/ci/cpu_test hle.wait` — 30/30 pass (includes CPSR.I timeout, ack-without-flag timeout, no-progress timeout, unit-limit completion).
- `./build/ci/cpu_test hle`, `hle.irq`, `hle.determinism`, `lifecycle` — pass.
- `ctest -R "gates\.hle\.(parity|evidence)\.unit|hle\.lint|profile\.lint\.agb-hle"` — 4/4 pass.

## Notes

- Review remediation re-verified in the current tree: CR-01 (`tests/inventory/asan.txt`, commit `af24fa8d`) and WR-01 (return-commit completion, commit `12fd875c`).
- No unregistered threat flags: no Phase 52 SUMMARY.md contains a `## Threat Flags` section.
- No implementation or planning file was modified by this audit.

_Auditor: gsd-security-auditor (read-only; verdict only, orchestrator persists this file per #2119)_
