# Phase 33: Targeted External Test Decision - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-02
**Phase:** 33-Targeted External Test Decision
**Areas discussed:** Target behavior, profile and admission, result and recurring cost

---

## Decided autonomously

[auto] [Target behavior] — Q: "What gap warrants this phase's external case?" → Selected: "Only a named behavior not already established by current tests, unless a distinct guest integration signal is demonstrated." (reversible technical — the evidence comparison can be revised before any fixture or CI change)

[auto] [Profile and admission] — Q: "Which machine profile is in scope?" → Selected: "Keep the existing BIOS-none, save-none, peripheral-none `agb` profile." (reversible technical — this carries forward the accepted milestone scope and requires no migration)

[auto] [Result and recurring cost] — Q: "What happens when no candidate passes or adds distinct value?" → Selected: "Record the blockers and add no fixture or CI registration." (reversible technical — this is the fail-closed milestone rule and can be revisited in a later phase)

## the agent's Discretion

- Inspect the smallest set of candidate source paths that could change the no-case recommendation.
- Select one case only if its profile fit, expected-result provenance, and distinct value are supported by evidence.

## Deferred Ideas

- BIOS-dependent and save-dependent test routes remain outside the current profile and phase.
- Whole-suite or corpus adoption remains out of scope.
