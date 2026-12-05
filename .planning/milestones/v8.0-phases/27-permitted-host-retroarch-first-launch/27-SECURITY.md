---
phase: "27"
slug: "permitted-host-retroarch-first-launch"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-01"
---

# Phase 27 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Isolated launch inputs to RetroArch | The direct command selected the installed Gamebloke module, matching metadata, and manifest-selected generated diagnostic through the task-local config. | Local install paths, core metadata, generated local-only fixture |
| Owner observation to tracked evidence | The live screen and input report were recorded without copying the screenshot or including workstation-specific paths. | Core identity, visual/input observations, artifact digests |

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-27-01 | Tampering | Launch evidence binding | medium | mitigate | Independently recompute module, metadata, config, and diagnostic hashes; compare installed metadata byte-for-byte to tracked metadata; match the diagnostic digest to its manifest entry; and check installed and writable config paths remain within the task root. The config digest describes its post-launch state, not a historical byte attestation or OS-wide write audit. See `27-LAUNCH-RECEIPT.md`. | closed |
| T-27-02 | Information disclosure | Evidence receipt and local fixture | medium | mitigate | Keep the owner screenshot in the conversation; tracked records contain relative artifact roles and digests only. The generated image and setup remain ignored under `build/`; no owner ROM, BIOS, or save file was used. | closed |
| T-27-SC | Tampering | Dependency acquisition | low | accept | Phase 27 adds no package, runtime dependency, or download. Existing local tools performed the artifact audit; no dependency acquisition was needed. | closed |

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| R-27-SC | T-27-SC | This phase uses the existing local CMake, Python, and GSD audit tools and introduces no new dependency or downloaded code. The small residual supply-chain exposure is limited to already-installed project tooling and was accepted in the Phase 27 plan. | Phase 27 plan disposition | 2026-12-01 |

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-01 | 3 | 3 | 0 | GSD security auditor and Codex orchestrator |

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-01
