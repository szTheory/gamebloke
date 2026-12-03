# Phase 28: Drill Dozer Startup Diagnosis - Context

**Gathered:** 2026-12-01
**Status:** Ready for planning

<domain>
## Phase Boundary

Diagnose the first Drill Dozer startup boundary through a bounded, BIOS-free route. Record content admission, guest progress or stop, complete-frame validity, Libretro callback delivery, and RetroArch presentation as separate outcomes. Do not implement a guessed machine fix, enable save access, or treat a black screen as a diagnosis.

</domain>

<decisions>
## Implementation Decisions

### Route authority and scope
- Verify the exact local content permission and documented rights basis before any commercial input is read for a route attempt; a digest establishes identity only.
- Verify that the selected RetroArch host is authorized for this exact commercial attempt. Phase 27's host authorization covered its generated diagnostic only.
- Keep game bytes, exact private content identity, traces, and route receipts in ignored local storage; never commit, upload, or use them in public CI.
- Enforce zero save-file reads and writes. If persistent backup data is needed before the target, stop before access and record a `blocking-human` gate.

### Baseline route
- Begin with the current `agb` v16 direct-start, BIOS-none, ROM-only profile; any BIOS-dependent stop must come from Drill Dozer's own trace.
- Reuse the deterministic runner, canonical core, installed Libretro core, and RetroArch setup already in the project; add no dependency without route evidence.
- Treat the deterministic runner and RetroArch as separate executions bound to the same route tuple; neither execution stands in for the other's observations.
- Start every bounded attempt from fresh machine state with a fixed logical input schedule and explicit execution bounds.

### Evidence and refusal behavior
- Use a private, machine-readable route receipt to bind content identity, state freshness, core build, profile/version, BIOS mode, input schedule, bounds, and effective RetroArch core/configuration.
- Report loader admission, guest progress/stop, valid complete frame, Libretro callback, and visible RetroArch presentation/input response independently.
- Mark every unobserved layer as missing or skipped with a reason; refuse launch when required route identity or authority evidence is missing or mismatched.
- Add synthetic checks for the authorization and save-access refusals; they must not open the commercial content or any save file.

### Decided autonomously
- [Baseline route] Q: "Which execution path should establish guest behavior?" → Selected: "Reuse the existing deterministic runner and canonical core." — No dependency or public interface is added, so the choice is local to this phase.
- [Baseline route] Q: "How should the runner and RetroArch results relate?" → Selected: "Keep them as separate executions and bind both to the same route tuple." — Receipt fields can be revised locally without changing machine behavior.
- [Evidence and refusal behavior] Q: "What form should join the attempt identity and layer results?" → Selected: "Use a private machine-readable route receipt." — It has no public consumer and remains local to the diagnostic workflow.
- [Evidence and refusal behavior] Q: "How should unavailable observations appear?" → Selected: "Record each as missing or skipped with a reason." — This is additive reporting detail and does not change the core contract.
- [Evidence and refusal behavior] Q: "How should missing or mismatched route identity behave?" → Selected: "Refuse before launch and cover the refusal with synthetic inputs." — The guard can be adjusted locally before any commercial attempt.

### the agent's Discretion
- Choose receipt field names and storage layout that match existing project conventions while keeping all commercial identities and evidence ignored.
- Reuse existing test targets and helpers where they prove a distinct boundary; do not add recurring CI work without a distinct failure class.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `runner/run.c` and the deterministic runner cover bounded guest execution and machine evidence.
- `adapters/libretro/gamebloke_libretro.c` and the installed-consumer checks exercise the canonical core through Libretro.
- Phase 27's isolated RetroArch setup and direct-load evidence provide a host configuration pattern, not commercial launch authority.

### Established Patterns
- Keep deterministic machine state separate from frontend clocks, files, input discovery, display, and persistence.
- Bind machine-checkable evidence to exact profile and build inputs; keep private content identity out of tracked artifacts.
- Represent absent observations and refused operations explicitly instead of inferring success from a screenshot or black screen.

### Integration Points
- The bounded runner establishes guest and frame observations.
- The Libretro adapter establishes callback delivery.
- The installed Gamebloke core and isolated RetroArch route establish actual host presentation and input response, subject to exact host and content authority.
- Existing CMake/CTest lanes can cover synthetic refusal behavior without commercial content.

</code_context>

<specifics>
## Specific Ideas

Preserve the first confirmed blocker as the boundary for any later fix. Do not transfer the Phase 24 Mario Kart SWI result to Drill Dozer.

</specifics>

<deferred>
## Deferred Ideas

BIOS provider/profile work, authored BIOS stubs, save-device support, rumble, broad timing/video/audio expansion, and additional commercial titles remain deferred until this route establishes a need and the relevant authority gates are resolved.

</deferred>
