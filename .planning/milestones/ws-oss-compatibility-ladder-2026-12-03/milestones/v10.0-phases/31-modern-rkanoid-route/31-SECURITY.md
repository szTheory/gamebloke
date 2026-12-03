---
phase: "31"
slug: "modern-rkanoid-route"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-02"
---

# Phase 31 — Security

## Trust Boundaries

| Boundary | Description | Data Crossing |
|---|---|---|
| Manifest and fixture policy to recurring execution | Local admission record is checked before source import or guest execution. | Source revision, build recipe, rights and machine policy |
| Network and tool cache to source build | Only locked build inputs and the host-pinned compiler enter the build process. | Source bytes and compiler archive |
| Built image and runner output to evidence | Only the pinned image and validated observations support the receipt. | Image bytes, guest input, frame bytes and result metadata |

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|---|---|---|---|---|---|---|
| T-31-01 | Tampering | Fixture admission row | high | mitigate | Strict selector and fail-before-import sentinel controls | closed |
| T-31-02 | Elevation of privilege | Pinned source-build execution | high | mitigate | Import only locked modern files, verify blob IDs, use pinned patch/toolchain and verify the image | closed |
| T-31-03 | Information disclosure | Fixture rights and input scope | high | mitigate | Require exact MIT notices and permitted use; restrict imported paths; remove generated source/image/captures | closed |
| T-31-04 | Tampering | Raw-video and result interpretation | medium | mitigate | Require JSON BOOLEAN types before using runner fields; validate profile, inputs, stops, frame bytes/digest, replay, changed-input behavior and zero-pass accounting. Final negative controls refuse string `ON` for both fields. | closed |
| T-31-05 | Denial of service | Source and guest execution | medium | mitigate | Bound importer/build/guest work, terminate worker groups and clean scratch; retain a measured CTest timeout | closed |
| T-31-SC | Tampering | Package installs | low | accept | This phase adds no npm, pip or cargo package; the existing host-locked toolchain check covers its compiler prerequisite | closed |

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---|---|---|---|---|
| AR-31-01 | T-31-SC | No package manager dependency is added in Phase 31. Existing compiler inputs remain pinned by the host toolchain lock. The residual low-severity package-install threat is accepted for this phase. | Owner-approved autonomous phase scope | 2026-12-02 |

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|---|---:|---:|---:|---|
| 2026-12-02 | 6 | 6 | 0 | gsd-security-auditor |
| 2026-12-02 (final code) | 6 | 6 | 0 | gsd-security-auditor |

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risk documented in the Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-02
