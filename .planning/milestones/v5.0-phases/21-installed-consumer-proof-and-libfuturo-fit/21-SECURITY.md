---
phase: "21"
slug: installed-consumer-proof-and-libfuturo-fit
status: verified
threats_open: 0
asvs_level: 1
created: "2026-11-24"
---

# Phase 21 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Installed package to standalone consumer | The external consumer discovers and links the relocated public package. | Package paths, descriptors, pointer spans, capacities and allocator callbacks |
| Local filesystem to consumer/API | ROM and manifest inputs become allocated memory spans and copied guest bytes. | File types, declared lengths, ROM bytes, fixture provenance and rights |
| Authorized local run to project artifacts | The generated diagnostic and proof output are constrained to the approved local Phase 21 scope. | Generated ROM bytes, raw media and normalized observations |
| Proof and adjacent LibFuturo checkout to fit report | Local measured evidence and a dirty source checkout inform a bounded contract-fit assessment. | Proof/source hashes, selected file identities, checkout status and minimized findings |

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-21-01 | Spoofing/Tampering | Installed package discovery and link inputs | high | mitigate | The checker inventories the exact installed package, checks resolved paths and audited compile/link inputs, runs from a moved prefix, and expects the missing-package control to fail. | closed |
| T-21-02 | Information disclosure | Local fixture and generated output | high | mitigate | The checker rejects CI before fixture use, confines generated ROM and proof under ignored local roots, validates source/recipe/digest and the explicit Phase 21 local grant, and confirms no public license or redistribution right. | closed |
| T-21-03 | Tampering/Denial of Service | Installed public refusal path | high | mitigate | Exact refusal statuses, complete public observations, result/output canaries, zero committed cycles and clean-equivalent retries cover invalid descriptors, ROM size, capacities and bounded work; the positive bounded probe validates the echoed request and observed progress. | closed |
| T-21-04 | Tampering/Denial of Service | Consumer file input and allocator | medium | mitigate | The consumer requires a regular file, validates length before allocation, checks complete bounded reads, uses paired allocator callbacks and destroys owned state through a common cleanup path. | closed |
| T-21-05 | Tampering/Repudiation | Fixture manifest and semantic evidence | medium | mitigate | Exact fixture source and ROM identities are bound to the manifest; literal guest, timing, video and audio assertions are checked independently, with mutation controls and normalized evidence. | closed |
| T-21-06 | Spoofing/Repudiation | LibFuturo fit report and checker | medium | mitigate | The report binds its dimensions to current proof, consumer/header/fixture identities, toolchain and inspected source files; stale digest, altered identity, missing-dimension and malformed-heading controls are refused. | closed |
| T-21-07 | Tampering/Information Disclosure | Adjacent LibFuturo checkout | high | mitigate | Inspection is read-only with optional Git locks disabled, checks only named files and relevant status, and performs no build, checkout, edit, fetch or publication. | closed |
| T-21-SC | Tampering | Build tools and reference inputs | low | mitigate | Existing local C17/CMake tools and checked sources were used; no package or external source was fetched, and LibFuturo stayed outside the build. | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above workflow.security_block_on count toward threats_open*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

## Accepted Risks Log

No accepted risks.

## Security Audit Trail

All eight distinct planned threats were checked against the phase implementation, focused proof and recorded source evidence. The plan-authored register and ASVS L1 permit this evidence-based check without a deeper auditor dispatch; no open threats remain.

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-11-24

## Security Audit 2026-11-24

| Metric | Count |
|---|---|
| Threats found | 8 |
| Closed | 8 |
| Open | 0 |
