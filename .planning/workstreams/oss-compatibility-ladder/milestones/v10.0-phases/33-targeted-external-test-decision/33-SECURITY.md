---
phase: "33"
slug: "targeted-external-test-decision"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-02"
---

# Phase 33 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Pinned upstream sources → decision receipt | Upstream source expectations and license declarations are evidence inputs; their identity does not establish package or output permission. | Source references, expected values, declared license terms |
| Owner content and host UI → documentary phase | No owner ROM, BIOS, save, RetroArch, or GUI input is needed or admitted for this decision. | Private content and host application state remain outside the phase |
| Decision receipt → CI and lifecycle accounting | Only admitted, measured guest results can count as fixture passes or recurring CI cases. | Profile, result status, pass and registration counts, candidate timings |

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-33-01 | Tampering | Candidate and dependency identity | medium | mitigate | `33-EXTERNAL-TEST-DECISION.json` pins each NBA case revision, retains unpinned toolchain/startup inputs as blockers, and records that no candidate was imported or built. | closed |
| T-33-02 | Information disclosure | Profile and private inputs | high | mitigate | The phase used no owner ROM, BIOS, save, RetroArch, or GUI input. The pre/post protected-scope fingerprint in `33-VALIDATION.md` matches; no source or runtime files changed. | closed |
| T-33-03 | Spoofing | Pass and expected-result accounting | medium | mitigate | Receipt invariants and an in-memory fabricated-pass control were independently verified. Expected-value provenance remains an admission blocker, not a claimed oracle. | closed |
| T-33-04 | Repudiation | Source, asset, and output rights | medium | mitigate | The source license is cited separately from unverified package, notice, generated header/logo, and output permission. Unresolved output terms keep every candidate unadmitted. | closed |
| T-33-SC | Tampering | Package installs | low | accept | This documentary phase adds or installs no package, compiler, or dependency; the residual install risk is accepted for the bounded phase plan. | closed |

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| R-33-SC | T-33-SC | No package installation occurs in this phase; existing local Python and Git are sufficient for the documentary checks. | Phase 33 plan disposition | 2026-12-02 |

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-02 | 5 | 5 | 0 | GSD phase orchestrator |

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-02
