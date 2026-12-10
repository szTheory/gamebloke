# Phase 49: Evidence, CI, and Close-out - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-09
**Phase:** 49-evidence-ci-and-close-out
**Areas discussed:** Evidence record, timeout PR, close-out checks

---

## Evidence record

| Option | Description | Selected |
|--------|-------------|----------|
| New `docs/v14.0-evidence-ceiling.md` + targeted doc updates | One public milestone evidence statement; existing docs corrected only where stale. | ✓ |
| Update existing docs only | No single milestone record; ceiling spread across pages. | |

**User's choice:** New milestone evidence record plus targeted updates.

---

## Timeout PR

| Option | Description | Selected |
|--------|-------------|----------|
| Separate branch off `origin/main`, one-line change, PR via `gh` | Keeps HLE behavior and CI recalibration in separate PRs, as the phase requires. | ✓ |
| Include in the milestone branch | Violates the phase's separate-PR criterion. | |

**User's choice:** Separate branch/PR.

---

## Close-out checks

| Option | Description | Selected |
|--------|-------------|----------|
| ci + hygiene + diagnostics, recording toolchain skips | Proves gate/hygiene/diagnostic status honestly. | ✓ |
| ci only | Misses hygiene and diagnostics. | |

**User's choice:** ci + hygiene + diagnostics.

---

## Decided autonomously

- [Docs] `docs/v14.0-evidence-ceiling.md` plus targeted updates.
- [PR] Separate branch off `origin/main`, one-line TIMEOUT change, PR via `gh`.
- [Checks] ci + hygiene + diagnostics, recording skips.

## Claude's Discretion

Doc headings/wording, branch name, PR body, provided the ceiling and non-claims
are exact and no tag/release is created.

## Deferred Ideas

Presentation/playability/real-time gates, other BIOS services, save media,
license/release publication, post-fix performance re-profile.
