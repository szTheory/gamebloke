---
phase: 51-irq-trampoline
verified: 2026-12-10
asvs_level: 1
block_on: high
threats_total: 11
threats_mitigated: 10
threats_accepted: 1
threats_open: 0
status: secured
---

# Phase 51 Security Audit: IRQ Trampoline

**Verdict:** SECURED
**ASVS Level:** 1
**Block threshold:** high
**Threats:** 11 total — 10 mitigated, 1 accepted, 0 open

## Per-Threat Verdict

| Threat ID | Category | Severity | Disposition | Verdict | Evidence |
|-----------|----------|----------|-------------|---------|----------|
| T-51-01 | Tampering / Elevation | high | mitigate | CLOSED | `src/cpu.c:2736-2786` reads the handler word and returns a validated ARM address or a named reason before any effect; `src/cpu.c:2814-2821` maps refusal to HLE_STOP; a zero word stops as HANDLER_ZERO and a word of 1 resolves to BIOS space, so 0x0 is never executed |
| T-51-02 | Tampering | high | mitigate | CLOSED | `src/cpu.c:2684-2707` validates the whole 24-byte span (4-aligned, EWRAM/IWRAM, and outside the reserved IWRAM tail [0x7FF4,0x7FFF]) before any write; `src/cpu.c:2824-2837` zero/short/misaligned SP_irq stops STACK_INVALID; writes scheduled only at `2856-2867` |
| T-51-03 | Tampering | medium | mitigate | CLOSED | `src/cpu.c:5559-5570` gate requires `irq_trampoline_active`, accepts only `GBL_HLE_IRQ_RETURN_SENTINEL` and sentinel-4; `src/cpu.c:6175-6176` derives resume PC from the recorded return address, not the sentinel value |
| T-51-04 | Elevation / Tampering | high | mitigate | CLOSED | `src/cpu.c:2736-2786` classifies zero, BIOS, I/O, unaligned, unmapped, and ROM-tail pointers into distinct named stops; `src/cpu.c:2795-2821` stops before fetch or write |
| T-51-05 | Tampering | high | mitigate | CLOSED | `src/cpu.c:2807-2813` checks `irq_trampoline_active` first and stops NESTED before reading the pointer or touching the stack |
| T-51-06 | Tampering | medium | mitigate | CLOSED | `src/cpu.c:2750-2754` clears bit 0 to force ARM and treats bit 1 set as HANDLER_UNALIGNED |
| T-51-07 | Tampering | high | mitigate | CLOSED | `src/cpu.c:2684-2707` word alignment and 24-byte EWRAM/IWRAM span (with reserved-tail exclusion); `src/cpu.c:2824-2837` STACK_INVALID before scheduling any write |
| T-51-08 | Tampering | medium | mitigate | CLOSED | `src/cpu.c:5561-5563` accepts sentinel and sentinel-4; `src/cpu.c:6175-6176` resume PC is the popped/recorded LR minus 4, never the sentinel value |
| T-51-09 | Tampering / Repudiation | high | mitigate | CLOSED | `src/cpu.c:2894-2911` entry writes only SPSR_irq, CPSR, IRQ-bank SP/LR, and frame bookkeeping — no IF ack, no 0x03007FF8 write, no IME/IE change, no default-handler install; negative proof in `tests/cpu_test.c:19550` |
| T-51-10 | Tampering / Repudiation | medium | mitigate | CLOSED | `src/hle_services.h:24` tags the irq row `irq`; `tests/gates/test_hle_parity.py:82-86` explicit PLANNERS mapping and `484-489` `test_irq_planner_tag_fails`; evidence-ceiling lint and manifest/inventory reconciliation unchanged |
| T-51-SC | Tampering | low | accept | CLOSED (accepted) | This phase installs no package; every plan reports `tech-stack.added: []` and no dependency manifest changed. Accepted risk recorded here. |

## Notes

- The 4-then-5 stop reasons (20-26) are all mapped to `GBL_RUN_REASON_GUEST_STOP` (`src/cpu.c:4621-4627`), with runner names (`runner/run.c:1991-2009`) and runner_test rows (`tests/runner_test.c:178-190`).
- Review remediation was re-verified in the current tree: CR-01 (`src/cpu.c:2684-2707`), WR-01 (`src/cpu.c:2931-2936`), WR-02 (`src/cpu.c:2866-2878`, `2907-2908`, `6175-6176`), WR-03 (`src/cpu.c:5556-5558`), WR-04 (`src/machine.c:5997-5999`).
- No unregistered threat flags: no SUMMARY.md in this phase contains a `## Threat Flags` section.

_Auditor: gsd-security-auditor (read-only; verdict only, orchestrator persists this file per #2119)_
