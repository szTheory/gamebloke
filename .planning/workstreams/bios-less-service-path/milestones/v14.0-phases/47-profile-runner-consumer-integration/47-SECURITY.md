---
phase: "47"
slug: "profile-runner-consumer-integration"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-09"
---

# Phase 47 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| build → fixture | The HLE ROM is generated from in-repo C17 at build time. | Generated guest bytes |
| package → consumer | The installed package ships the `agb-hle` profile. | Profile JSON |
| manifest → CI | The evidence manifest gates which HLE checks CI must run. | Check IDs and pins |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-47-01 | Tampering | build-time fixture integrity | medium | mitigate | ROM generated from in-repo C17; generated SHA-256 recorded; digest mismatch fails (`cmake/GenerateFixtureIndex.cmake`). | closed |
| T-47-02 | Information Disclosure | public-CI content provenance | high | mitigate | Owned synthetic only; no Nintendo BIOS bytes or BIOS file; control row keeps no-redistribution/local-only metadata. | closed |
| T-47-03 | Tampering | installed profile integrity | medium | mitigate | Installed profile SHA-256 compared to the tracked source; `installed-profile-identity-mismatch` (`tests/gates/runner_relocation.cmake`). | closed |
| T-47-04 | Tampering | install-path integrity | medium | mitigate | Exact two-file layout in both gates; missing profile refuses `profile-missing` with no guest run. | closed |
| T-47-05 | Repudiation/Tampering | dropped HLE check from CI | medium | mitigate | Forward+reverse manifest/inventory reconciliation with negative controls (`tests/gates/test_hle_evidence.py`). | closed |
| T-47-06 | Tampering | untrusted JSON duplicate keys / pin drift | medium | mitigate | Duplicate-key rejection, unknown-key refusal, live v16 pin checked. | closed |
| T-47-SC | Tampering | npm/pip/cargo installs | high | mitigate | No package installs this phase; the only install is the in-repo profile file. | closed |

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
| 2026-12-09 | 7 | 7 | 0 | gsd-security-auditor (ASVS L1) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-09
