# Phase 28: Drill Dozer Startup Diagnosis - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-01
**Phase:** 28-Drill Dozer Startup Diagnosis
**Areas discussed:** Route authority and scope, baseline route, evidence and refusal behavior

---

No preference or hard-to-reverse technical choice required an owner decision. Route authority, the BIOS-free profile, and the save-file boundary are already fixed by the accepted v9.0 scope. The remaining implementation choices are reversible and were recorded in CONTEXT.md.

## Decided autonomously

[auto] [Baseline route] — Q: "Which execution path should establish guest behavior?" → Selected: "Reuse the existing deterministic runner and canonical core." (reversible technical — decided autonomously: no dependency or public interface is added)

[auto] [Baseline route] — Q: "How should the runner and RetroArch results relate?" → Selected: "Keep them as separate executions and bind both to the same route tuple." (reversible technical — decided autonomously: receipt fields can be revised locally without changing machine behavior)

[auto] [Evidence and refusal behavior] — Q: "What form should join the attempt identity and layer results?" → Selected: "Use a private machine-readable route receipt." (reversible technical — decided autonomously: it has no public consumer and remains local to the diagnostic workflow)

[auto] [Evidence and refusal behavior] — Q: "How should unavailable observations appear?" → Selected: "Record each as missing or skipped with a reason." (reversible technical — decided autonomously: this is additive reporting detail and does not change the core contract)

[auto] [Evidence and refusal behavior] — Q: "How should missing or mismatched route identity behave?" → Selected: "Refuse before launch and cover the refusal with synthetic inputs." (reversible technical — decided autonomously: the guard can be adjusted locally before any commercial attempt)

## the agent's Discretion

- Choose local receipt field names and storage layout to match existing project conventions.
- Reuse existing test targets where they prove a distinct boundary.

## Deferred Ideas

- Conditional BIOS, save-device, rumble, broad machine expansion, and additional title work are outside Phase 28 unless route evidence and owner authority later justify them.
