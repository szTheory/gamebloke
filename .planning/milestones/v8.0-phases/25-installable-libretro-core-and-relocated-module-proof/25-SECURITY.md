---
phase: "25"
slug: "installable-libretro-core-and-relocated-module-proof"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-01"
---

# Phase 25 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| CTest build paths to install and scratch directories | Install and cleanup operations must stay within a private task-owned child of the build tree. | Build outputs, generated prefixes, task-local copies |
| Installed payload to validation result | Missing, extra, redirected, symlinked, or changed files can invalidate package evidence. | Module, metadata, relative paths, SHA-256 digests |
| Local-only diagnostic to build and test lanes | Guest inputs and generated diagnostic bytes must not enter public CI or the installed package. | Generated no-BIOS diagnostic, module path, consumer output |

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-25-01 | Tampering | Scratch allocation and removal | medium | mitigate | Canonical build-root validation, private random child, ownership marker, containment and symlink checks, and verified cleanup in `tests/gates/libretro_install_helpers.cmake`. | closed |
| T-25-02 | Tampering | Component layout and content | medium | mitigate | Exact relative regular files, source digest comparison, relocated-prefix validation, and distinct missing/misnamed controls in the package gate. | closed |
| T-25-SC | Tampering | Dependency acquisition | low | accept | The plan uses existing CMake/POSIX tools and acquires no packages. | closed |
| T-25-03 | Tampering | Relocated consumer input and launch | medium | mitigate | Shared package preflight runs before launch; the consumer receives the absolute verified moved module; inherited loader overrides are cleared; refusal controls prove the child is not run. | closed |
| T-25-04 | Information disclosure | Local-only generated diagnostic | high | mitigate | Guest-backed inputs remain in `local-libretro`; configure refuses that lane under CI; provenance is checked before use; the public package gate receives only the built module and metadata. | closed |

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| R-25-SC | T-25-SC | No package acquisition or new third-party dependency is introduced by this phase. | Phase 25 plan disposition | 2026-12-01 |

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-01 | 5 | 5 | 0 | Codex ASVS L1 mitigation check |

## Sign-Off

- [x] All threats have a disposition.
- [x] The accepted low-severity risk is documented.
- [x] `threats_open: 0` is confirmed.
- [x] `status: verified` is set in frontmatter.

**Approval:** verified 2026-12-01
