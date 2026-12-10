---
phase: "49"
slug: "evidence-ci-and-close-out"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-09"
---

# Phase 49 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| milestone record → public docs | The ceiling record and docs state only evidence-backed claims. | Evidence text |
| profile → evidence gate | The gate pins the live `agb` v16 profile. | Version and digest |
| milestone branch → external PR | The timeout change is isolated from HLE behavior. | One CI file |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-49-01 | Repudiation | evidence ceiling record/docs | high | mitigate | Exact ceiling + non-claims; gate requires phrases and rejects overclaims with sentence-scoped negation. | closed |
| T-49-02 | Tampering | `agb` v16 profile/evidence | medium | mitigate | Version 16 + SHA-256 pinned and checked by the gate. | closed |
| T-49-03 | Tampering | timeout PR / tags | medium | mitigate | One-file PR, no HLE changes, no tag or release. | closed |
| T-49-04 | Information disclosure | record/docs/PR | medium | mitigate | No private paths, ROM digests, or owner identifiers. | closed |
| T-49-SC | Tampering | package installs | high | mitigate | No package installs; Python stdlib only. | closed |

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
