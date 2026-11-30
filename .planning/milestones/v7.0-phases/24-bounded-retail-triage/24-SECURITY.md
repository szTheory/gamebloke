---
phase: "24"
slug: "bounded-retail-triage"
status: verified
# threats_open counts OPEN threats at or above the configured high threshold.
threats_open: 0
asvs_level: 1
created: "2026-11-28"
---

# Phase 24 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Local manifest to bounded runner | Admission binds authorized local content and machine inputs before process launch. | Content bytes, permission, profile, runner, timeline, bounds |
| Machine observations to route decision | Native results, host outcomes, traces, and media are distinct evidence with bounded claims. | Runner result, progress, trace, video/audio observations |
| Private evidence to handoff | Identifying evidence stays in ignored local storage; tracked reports use sanitized outcomes. | Receipts, logs, captures, route/scene status |

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-24-01 | I | Local input and output containment | high | mitigate | Admission rejects escaping/tracked paths, requires private output, sanitizes diagnostics, and has generated containment and canary controls (`tests/retail_triage_local_test.py`, `docs/retail-triage.md`). | closed |
| T-24-02 | T/D | Image extent and local runner | high | mitigate | Candidate file type, extent, fixed role header, separate private role/path/size/digest receipt, runner budget, and watchdog are checked; generated identity and outcome controls passed (`scripts/verify-retail-triage-local.py`, `tests/retail_triage_local_test.py`). | closed |
| T-24-03 | T | Preflight to process | high | mitigate | Missing or mismatched role receipts and changed image bindings refuse before launch; generated controls assert the runner-start sentinel remains untouched (`tests/retail_triage_local_test.py`). | closed |
| T-24-04 | R/T | Outcome receipt | high | mitigate | Receipt shape, status/termination relations, digest bindings, and distinct host/guest outcomes are validated; forged scene and outcome mutations are rejected (`tests/retail_triage_local_test.py`). | closed |
| T-24-05 | I | Case orchestration, logs, and summaries | high | mitigate | Reports use allowlisted sanitized outcomes while exact identifiers and artifacts remain private; handoff and privacy controls passed (`docs/retail-triage.md`, `tests/retail_triage_local_test.py`). | closed |
| T-24-06 | T/D | Candidate and runner process | high | mitigate | Each attempt revalidates the separate local role/image receipt plus build/image/timeline/profile bindings, uses a fresh process and guest budget, and records host watchdog outcomes separately (`scripts/verify-retail-triage-local.py`, `tests/retail_triage_local_test.py`). | closed |
| T-24-07 | R/T | Checkpoint and route claim | high | mitigate | Route and scene policies require supported semantic evidence and matching fresh attempts; timeout, output hash, or host failure cannot establish a scene or route (`tests/retail_triage_local_test.py`). | closed |
| T-24-08 | E | Private route handoff and owner scope | high | mitigate | Primary order, alternate eligibility, independent scene outcome, and owner-scope decisions are checked; saved primary refusals are revalidated and verification errors stop routing; alternate eligibility requires a current attempt and a contained blocker artifact matching its digest (`scripts/verify-retail-triage-local.py`, `docs/retail-triage.md`, `tests/retail_triage_local_test.py`). | closed |
| T-24-SC | T | Toolchain | low | accept | Existing CMake and Python standard-library paths are used; no package-manager install or new dependency was added (`24-01-SUMMARY.md`, `24-02-SUMMARY.md`). | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Only open threats at or above the configured high threshold count toward `threats_open`.*

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| R-24-SC | T-24-SC | The plan records only the low toolchain risk from existing tools; no new packages or installs were introduced. | Phase 24 plan | 2026-11-26 |

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-11-28 | 9 | 9 | 0 | Phase 24 execution verification (ASVS L1) |

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-11-28

## Security Audit 2026-11-29

| Metric | Count |
|---|---|
| Threats found | 9 |
| Closed | 9 |
| Open | 0 |

## Security Control Refresh 2026-11-30

Generated-only checks passed for the separate exact-image binding, missing and changed
bindings, malformed preflight records, saved-refusal revalidation, same-second timestamp
ordering, and fail-closed routing exceptions. The standard code review is clean. No guest
game was run. The private receipt contains only local identity bindings and makes no rights
or redistribution claim.
