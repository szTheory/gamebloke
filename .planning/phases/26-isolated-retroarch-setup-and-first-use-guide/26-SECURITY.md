---
phase: "26"
slug: "isolated-retroarch-setup-and-first-use-guide"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-01"
---

# Phase 26 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| CLI inputs to selected module and diagnostic | Caller paths must resolve to the exact Phase 25 module/metadata pair and manifest-selected project diagnostic. | Local paths, fixture metadata, digest |
| CLI paths to generated configuration | Caller-controlled roots must not redirect writes outside a fresh task directory. | Filesystem paths, config values |
| Printed command to later human execution | Shell text must preserve argv as data and must not run the application during preparation. | Executable path, config, module, diagnostic |
| Guide to developer actions | Instructions must preserve local-only fixture use and the Phase 27 host gate. | Build commands, rights notice, evidence claims |

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-26-01 | Spoofing / information disclosure | Input selection and local fixture authority | high | mitigate | Require exact supported module and matching metadata; bind the diagnostic to the local-only, project-authored, BIOS-free manifest entry, source revision, fixed path, size, and digest. CI uses synthetic content. See `scripts/prepare-retroarch.py` and `tests/retroarch_preflight_test.py`. | closed |
| T-26-02 | Tampering | Task root and config writes | high | mitigate | Reject traversal and symlink components, check canonical containment, require an empty root, and create fixed outputs through no-follow directory handles. Tests verify sentinels and recovery. See `scripts/prepare-retroarch.py` and `tests/retroarch_preflight_test.py`. | closed |
| T-26-03 | Tampering / elevation of privilege | Config encoding and shell command rendering | high | mitigate | Refuse unsafe config strings before writes; render argv with `shlex.join`; never invoke the selected executable. Synthetic tests verify exact arguments and an absent executable marker. | closed |
| T-26-04 | Information disclosure / tampering | First-use guide and evidence claims | medium | mitigate | The guide links the fixture rights notice, bounds evidence to the tested consumer, and preserves the separate permitted-host Phase 27 gate. The CTest checks the notice link resolves. | closed |
| T-26-SC | Tampering | Dependency acquisition | low | accept | Use only Python's standard library and the existing distribution `python3` package in Linux CI lanes that configure the `ci` lane; no pip dependency or runtime download is introduced. | closed |

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| R-26-SC | T-26-SC | Python 3.8+ is required for the local preparation and synthetic test tooling. The helper uses only the standard library; Linux CI installs the distribution package, and the package set is checked by the synthetic lane witness. This small host-tool requirement avoids another project dependency. | Phase 26 plan disposition | 2026-12-01 |

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-01 | 5 | 5 | 0 | GSD security auditor and Codex orchestrator |

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-01
