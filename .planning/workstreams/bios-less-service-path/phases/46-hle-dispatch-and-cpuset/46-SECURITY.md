---
phase: "46"
slug: "hle-dispatch-and-cpuset"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-09"
---

# Phase 46 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| caller → runtime | The profile's `bios_provider` is untrusted input mapped to a service mask. | Provider token |
| guest opcode → core | SWI opcodes are untrusted and select a service number. | Instruction bytes |
| core → guest memory | CpuSet reads/writes guest memory under a source guard and control-word decode. | Guest memory |
| table ↔ contract | The C service table must agree with the repo authority. | Registry data |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-46-01 | Tampering | `gbl_machine_set_hle_services` | medium | mitigate | Validates the mask; unknown bits refused without mutation (`src/machine.c:5957-5966`). | closed |
| T-46-02 | Tampering | `gbl_cpu_dispatch_swi` | high | mitigate | Opcode-derived service number; mask-0 → no-BIOS path; unregistered → `UNSUPPORTED_HLE_SWI`; ARM bits 23:16 pinned (`src/cpu.c:2627-2654`, `3374-3385`). | closed |
| T-46-03 | Tampering / Information Disclosure | CpuSet source guard | high | mitigate | Guard checks start and wrapped end below `0x02000000` before any write; terminal stop with no destination mutation (`src/cpu.c:2577-2592`). | closed |
| T-46-04 | Tampering | CpuSet control decode | high | mitigate | 21-bit count, single-bit width/fill, wrap-safe arithmetic, align-down (`src/cpu.c:42-44`, `2556-2558`, `5026-5028`). | closed |
| T-46-05 | Denial of Service | maximum count cycle budget | medium | mitigate | Cost preflighted; insufficient budget → `TIMEOUT` with no partial writes (`src/cpu.c:3510`, `5463-5473`). | closed |
| T-46-06 | Tampering | `gbl_runner_hle_mask_from_provider` | medium | mitigate | Exact `hle:cpuset` only; every other token returns 0; setter independently refuses unknown bits (`runner/run.c:479-485`). | closed |
| T-46-07 | Tampering | `src/hle_services.h` vs `contracts/hle-services.json` | medium | mitigate | Parity gate compares name/SWI/mask and r3 exactly in ci+hygiene (`tests/gates/test_hle_parity.py`). | closed |
| T-46-SC | Tampering | npm/pip/cargo installs | high | mitigate | No package installs this phase; no dependency-manifest changes. | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above `workflow.security_block_on` count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|

*No accepted risks.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-09 | 8 | 8 | 0 | gsd-security-auditor (ASVS L1) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-09
