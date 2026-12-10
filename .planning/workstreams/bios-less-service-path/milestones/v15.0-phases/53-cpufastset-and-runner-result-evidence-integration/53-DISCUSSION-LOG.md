# Phase 53: CpuFastSet and Runner/Result/Evidence Integration - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-10
**Phase:** 53-cpufastset-and-runner-result-evidence-integration
**Areas discussed:** CpuFastSet decode, Planner and evidence

---

## CpuFastSet decode

| Option | Description | Selected |
|--------|-------------|----------|
| Own decode: 32-bit, 21-bit word count, fill bit 24, 8-word rounding, rounded guard | Matches the secondary-source contract | ✓ |
| Reuse CpuSet's control decode | Wrong unit size, no rounding, wrong guard | |

**User's choice:** Prior approved research decision.
**Notes:** Count 0 aborts; overshoot up to 7 words documented; r2 preserved, r3 unspecified.

---

## Planner and evidence

| Option | Description | Selected |
|--------|-------------|----------|
| Own planner/executor + owned synthetic ROM + evidence/installed-consumer check | Completes the batch's public-CI evidence | ✓ |
| Defer integration to Phase 54 | Leaves the service unproven in CI | |

**User's choice:** Prior approved research decision.
**Notes:** Public CI uses owned synthetic content only; mask-0 control required.

---

## Claude's Discretion

- Exact refusal-code names, evidence-row ID, and test selector name.

## Deferred Ideas

- LZ77, Div, Sqrt, affine BIOS services; `HALTCNT` as a writable register.

## Decided autonomously

[auto] [Tests] — Q: "How is the rounded-count overshoot tested?" → Selected: "seed the words beyond the logical destination and assert the documented overshoot write" (reversible technical — test-only)
[auto] [Guard] — Q: "Guard on start or rounded end?" → Selected: "guard the rounded, 32-bit-wrapped source span" (reversible technical — internal policy)
[auto] [Evidence] — Q: "New fixture or reuse?" → Selected: "one owned synthetic CpuFastSet ROM in the existing component; no new dependency" (reversible technical — test-only)
