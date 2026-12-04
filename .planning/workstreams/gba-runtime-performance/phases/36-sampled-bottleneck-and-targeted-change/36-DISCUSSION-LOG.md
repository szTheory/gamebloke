# Phase 36: Sampled Bottleneck and Targeted Change - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-04
**Phase:** 36-sampled-bottleneck-and-targeted-change
**Areas discussed:** attribution method and workload, candidate selection and verification, source and evidence handling

---

## Attribution method and workload

No user prompt was needed: the workload and measurement boundary are fixed by the completed Phase 35 receipt and phase roadmap.

| Option | Description | Selected |
|--------|-------------|----------|
| Receipt-bound native sampling | Profile the selected `core/neutral` workload with `/usr/bin/sample`; report sampled stacks only. | ✓ |
| Profile another matrix mode | Choose an adapter or media mode from the broader Phase 35 matrix. | |
| Instrument the hot loop | Add per-instruction timing or a profiler dependency before a path is known. | |

**User's choice:** No preference question; the existing receipt selects `core/neutral`.
**Notes:** Two independent fresh captures are required; target suspension makes the profile unsuitable as throughput evidence.

---

## Candidate selection and verification

No user prompt was needed: the roadmap requires a repeated or focused corroborating observation before selecting one bounded candidate.

| Option | Description | Selected |
|--------|-------------|----------|
| Evidence-led narrow candidate | Choose one named path only after corroboration, then run focused behavior and replay checks. | ✓ |
| Preselect a likely subsystem | Optimize a candidate inferred from historical FPS or earlier research. | |
| Continue without attribution | Stop with a blocker if samples are ambiguous or a safe narrow change is unsupported. | ✓ |

**User's choice:** No preference question; follow the roadmap's stop gate if evidence does not resolve the path.
**Notes:** No broad optimization or speed claim is authorized by this phase.

---

## Source and evidence handling

No user prompt was needed: the project instructions and accepted phase plan require local-only fixture evidence and preservation of the dirty owner worktree.

| Option | Description | Selected |
|--------|-------------|----------|
| Isolated receipt-bound copies | Build and capture from verified source inputs in task-owned scratch; keep raw reports in ignored local storage. | ✓ |
| Build directly in the owner tree | Reuse or overwrite existing worktree/build outputs. | |
| Retain raw sampler output in tracked files | Commit full process reports into the repository. | |

**User's choice:** No preference question; preserve the existing owner edits and local evidence boundary.
**Notes:** Keep tracked evidence to sanitized summaries and identity digests.

---

## Decided autonomously

[auto] [Attribution method and workload] — Q: "Which workload and measurement source should be profiled?" → Selected: "The receipt-validated `core/neutral` workload and `/usr/bin/sample` on the reference host." (reversible technical — the selected mode is fixed and the native sampler is locally available)
[auto] [Attribution method and workload] — Q: "How should symbols be added while preserving the measured build?" → Selected: "Use a separate symbolized optimized build and compare actual compiler and link settings with the receipt." (reversible technical — the separate build tree can be discarded)
[auto] [Attribution method and workload] — Q: "What supports a target selection?" → Selected: "Two fresh captures with the same named leading path, or one capture plus a focused corroboration." (reversible technical — additional captures are local evidence)
[auto] [Attribution method and workload] — Q: "What does sampled weight mean?" → Selected: "Relative observed stack weight only; unprofiled Release receipts remain the throughput source." (reversible technical — this preserves the existing measurement boundary)
[auto] [Candidate selection and verification] — Q: "When may a source target be chosen?" → Selected: "Only after the measured path is corroborated." (reversible technical — the source target remains a local implementation choice)
[auto] [Candidate selection and verification] — Q: "How wide may the change be?" → Selected: "One bounded candidate with focused boundary checks and same-workload replay." (reversible technical — the patch can be reverted locally)
[auto] [Candidate selection and verification] — Q: "What if no safe optimization is established?" → Selected: "Retain attribution, document the blocker, and stop before speculative edits." (reversible technical — the stop gate leaves implementation unchanged)
[auto] [Source and evidence handling] — Q: "How should source identity and owner work be preserved?" → Selected: "Build and capture from receipt-bound isolated inputs and leave all existing owner edits unchanged." (reversible technical — temporary copies are removable)
[auto] [Source and evidence handling] — Q: "Where should raw captures live?" → Selected: "In ignored, task-owned local evidence, with sanitized summaries and digests in tracked artifacts." (reversible technical — raw captures can be removed after summary verification)

## the agent's Discretion

Choose the exact eligible source location and focused regression command after the profile identifies the affected path.

## Deferred Ideas

Broader workloads, gameplay-state benchmarking, additional profilers, CI speed thresholds, frontend/audio analysis, and speculative subsystem optimization were deferred to later evidence or phases.
