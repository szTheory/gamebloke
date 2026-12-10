---
phase: "45"
slug: "authority-service-identity-and-profile-contract"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-09"
---

# Phase 45 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| owner authority → records | The two records are authored from the owner's decision and the Phase 44 trace; no untrusted input crosses here. | Decision and identity text |
| repo authority → validator | `contracts/hle-services.json` and `profiles/agb-hle.json` are repo-authoritative input to the CMake validators. | Profile and registry JSON |
| caller → runtime | `--profile PATH` reads a caller-supplied file; the runner treats it as hostile input. | Untrusted profile bytes |
| runner → result | `claim.bios_provider` is a result-schema field; it must be JSON-escaped and grammar-valid even on refusal. | Provider string |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-45-01 | Repudiation | records (`45-G4-DECISION.md`, `45-SWI-0B-IDENTITY.md`) | medium | mitigate | Records carry the locked S1 scope, `secondary-source-qualified`, and the primary-source ceiling; the hermetic gate asserts the decision/status/identity phrases. | closed |
| T-45-02 | Tampering | `tests/gates/phase45_records.py` text gate | medium | mitigate | Gate reads the real records and red-turns on a mutated copy (`test_phase45_records.py`). | closed |
| T-45-03 | Tampering | `contracts/hle-services.json` closed registry | medium | mitigate | Schema pinned; exactly one `cpuset` entry; `CheckHleServices.cmake` refuses unknown names. | closed |
| T-45-04 | Tampering | `profiles/agb-hle.json` lineage vs `profiles/agb.json` | medium | mitigate | `contract_version: 16` fallback at the four minimums; `profiles/agb.json` byte-identical (`git diff --exit-code` empty). | closed |
| T-45-05 | Elevation of privilege | `CheckProfile.cmake` + `CheckHleServices.cmake` closure | medium | mitigate | Unknown/misspelled/duplicate/empty/mismatch → `bad-hle-service`, never silent. | closed |
| T-45-06 | Tampering | `CheckContract.cmake` `gbl_bios_provider_valid` grammar boundary | medium | mitigate | Grammar stays registry-unaware; grammar failures remain `bad-bios-provider`. | closed |
| T-45-07 | Spoofing | `runner/run.c` key extraction | medium | mitigate | Depth-aware top-level scan; duplicate/nested/escape/NUL/non-UTF-8/trailing garbage refused; strict grammar mirror. | closed |
| T-45-08 | Denial of service | `runner/run.c` bounded read + `runner/result.c` claim writer | medium | mitigate | Bounded profile read rejects oversized; `gbl_runner_json_string` escapes the claim. | closed |
| T-45-SC | Tampering | npm/pip/cargo installs | low | accept | No package-manager install tasks; no new third-party dependencies (verified across the phase commits). | closed — accepted risk |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above `workflow.security_block_on` count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-45-01 | T-45-SC | The phase adds no package-manager install tasks and no third-party dependencies; `tech-stack: added: []` in all four summaries and no dependency-manifest changes in the phase commits. | owner (standing project policy) | 2026-12-09 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-09 | 9 | 9 | 0 | gsd-security-auditor (ASVS L1) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-09
