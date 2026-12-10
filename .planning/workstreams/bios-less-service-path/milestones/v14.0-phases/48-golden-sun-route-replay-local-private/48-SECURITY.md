---
phase: "48"
slug: "golden-sun-route-replay-local-private"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-09"
---

# Phase 48 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| private evidence → tracked record | The replay result and trace stay ignored; only a sanitized record is tracked. | Sanitized behavior fields |
| record → public CI | The hermetic gate reads the tracked record in ci and hygiene. | Record text |
| replay → host | The owner-authorized ROM runs locally only. | Private ROM bytes (never tracked) |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-48-01 | Information disclosure | tracked `48-REPLAY.md` | high | mitigate | Gate refuses 64-hex digests (including split), `/private/` and home paths, BIOS/save filenames, binary content; observed forbidden values are redacted from stderr; `rom_digest: omitted`. | closed |
| T-48-02 | Tampering | `gates.phase48.replay.unit` selection | medium | mitigate | Registered ci+hygiene with sorted inventory rows and configure-time compare; 31 negative/positive tests. | closed |
| T-48-03 | Information disclosure | ignored `private/phase48-golden-sun/` | high | mitigate | `/private/` is ignored; no tracked private path; the gate reads only the tracked record. | closed |
| T-48-04 | Repudiation | evidence-ceiling overstatement | medium | mitigate | Gate requires the one-build/host and no-claim phrases; the record claims no BIOS equivalence. | closed |
| T-48-SC | Tampering | npm/pip/cargo installs | high | mitigate | No package installs; Python stdlib only. | closed |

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
| 2026-12-09 | 5 | 5 | 0 | gsd-security-auditor (ASVS L1) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-09
