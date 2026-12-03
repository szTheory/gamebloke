# Phase 32: Genre-Distinct Homebrew - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log records the basis and autonomous technical choices.

**Date:** 2026-12-02
**Phase:** 32-Genre-Distinct Homebrew
**Areas discussed:** Candidate order and admission, profile and evidence boundary, CI value and measured cost

---

## Owner-selected scope

- The owner selected source-built OSS/homebrew evidence until distinct cases reach diminishing returns.
- The accepted v10 roadmap audits Solar Guard first. One individually selected Microjam game is a fallback only if Solar Guard is unsuitable and the selected game independently adds distinct evidence and meets the same gates.
- The route remains headless `agb` direct-start, BIOS-none, ROM-only. Commercial content, BIOS use/implementation, save access, and RetroArch GUI remain outside the workstream.
- Phase 32 succeeds with either one source-grounded semantic checkpoint or a documented prerequisite/value deferral with zero fixture passes.

## Decided autonomously

[auto] [Implementation pattern] — Q: "Which harness and recurring integration pattern should a qualifying second fixture follow?" → Selected: "Reuse the existing manifest, CMake/CTest, and ARM diagnostics pattern where it fits." (reversible technical — the internal harness can be adjusted before the fixture contract is pinned)

[auto] [Source scope] — Q: "How much candidate source and asset content should be admitted?" → Selected: "Only the exact files required by the selected route after rights and dependency review." (reversible technical — the allowlist can be revised before admission)

[auto] [Checkpoint] — Q: "How should the semantic scenario be selected?" → Selected: "Derive one bounded input/result checkpoint and its distinguishing negative control from the pinned source." (reversible technical — the scenario is adjustable before it becomes a fixture contract)

[auto] [Failure accounting] — Q: "How should refusals and stopped routes count?" → Selected: "Keep named refusals, unrun checks, and zero fixture passes explicit." (reversible technical — reporting can be refined without widening scope)

## the agent's Discretion

- Select the smallest implementation and result channel that meet the source-grounded phase criteria without changing the substantive guest route.
- Avoid new dependencies and unnecessary CI lanes; use measured cost and distinct failure coverage to support any recurring registration.

## Deferred Ideas

None — discussion stayed within Phase 32's approved candidate choices and evidence boundaries.
