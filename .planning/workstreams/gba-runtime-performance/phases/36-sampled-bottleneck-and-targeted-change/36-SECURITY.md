---
phase: "36"
slug: "sampled-bottleneck-and-targeted-change"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-04"
---

# Phase 36 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Phase 35 receipt and fixture to benchmark | A prior receipt selects the source snapshot, workload, fixture, input, and bounds. | Receipt fields, fixture identity, source/build manifests, and guest observations |
| Host runner to native sampler | The runner starts and samples a specific benchmark child for a bounded interval. | PID, executable identity, arguments, monotonic markers, and raw sampler output |
| Scratch evidence and candidate source to phase artifacts | Local-only evidence is summarized for review and retained for Phase 37 reconstruction. | Patch, source fingerprints, JUnit/replay records, and sanitized attribution; raw captures stay local |

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|----------|-----------|----------|-------------|------------|--------|
| T-36-01 | Spoofing / Tampering | Receipt and attribution | high | mitigate | Validate the Phase 35 receipt, fixture, source/build manifests, optimized command identity, and bound sampler captures in `tests/gates/phase36_profile.py`; retained attribution self-test passed. | closed |
| T-36-02 | Tampering / Denial of service | Paths and process arguments | high | mitigate | Reject lexical traversal before normalization; use bounded no-follow evidence reads; allowlist `/usr/bin/cc` before invocation; constrain CTest executables and recorded outputs to validated build trees. Current negative controls cover traversal, symlink escape, oversized output, and forged compiler/output paths. | closed |
| T-36-03 | Information disclosure | Raw evidence and source | high | mitigate | Keep raw captures, source copies, and the candidate patch under ignored owner-only `private/` directories; tracked reports contain relative references, digests, and bounded excerpts. | closed |
| T-36-04 | Tampering | Candidate machine behavior | high | mitigate | Bind the single-file candidate to exact baseline/candidate fingerprints and patch digest; preserve passing focused JUnit, replay, changed-input, admitted route, and short-work refusal evidence. | closed |
| T-36-05 | Spoofing / Denial of service | Process ownership and capture interval | medium | mitigate | Bind target PID, executable, argv, continuity, and monotonic interval; terminate the owned process group and reap the child on incomplete runs, including when descendants hold pipes after the leader exits. | closed |
| T-36-06 | Tampering | Owner edits and candidate reconstruction | high | mitigate | Edit only an isolated candidate snapshot; verify patch application and reverse reconstruction; check all ten pre-existing owner-edited file digests and the staged path inventory. | closed |
| T-36-SC | Supply chain | Profiling dependencies | low | accept | No profiling package or download was added; the gate uses Python's standard library, existing repository tools, and native `/usr/bin/sample`. | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above the configured high threshold count toward `threats_open`.*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party).*

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| R-36-SC | T-36-SC | The small existing-tool surface avoids new package lifetime and supply-chain cost; the plan's low-risk disposition remains appropriate. | Phase 36 plan scope | 2026-12-04 |

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-04 | 7 | 7 | 0 | gsd-security-auditor |

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-04
