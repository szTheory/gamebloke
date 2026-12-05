# Phase 33: Targeted External Test Decision - Context

**Gathered:** 2026-12-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Decide whether one exact, BIOS-free external test case adds a named behavior not already established by Gamebloke's existing tests and Phase 31 route. Trace the chosen case to its pinned source, expected result, build and packaged files, profile assumptions, rights, and recurring cost. If no case clears those conditions or adds distinct evidence, record why the ladder adds no case and keep recurring CI unchanged. This phase does not authorize a BIOS/profile change, commercial content, owner files, save access, RetroArch UI testing, or broad-suite adoption.

</domain>

<decisions>
## Implementation Decisions

### Target behavior
- Derive a candidate from a specific uncovered behavior in the current inventory and evidence receipts; suite size or popularity is not evidence of a gap.
- Treat an existing component test as coverage of its named behavior. A guest-ROM case needs to add a distinct cross-component failure signal or an independently observable behavior, not merely repackage the same assertion.
- If no eligible named gap remains, record a no-case decision and the evidence that rules out each considered route.

### Profile and admission
- Keep the existing `agb` / direct-start / BIOS-none / ROM-only version 16 profile with `save=none` and no peripherals.
- Require a pinned source revision, exact packaged files and notices, build/toolchain inputs, generated header/logo review, no-save/device path review, and an observable result before any candidate is materialized, built, or run.
- Treat missing or ambiguous rights, startup, profile, or expected-result evidence as a deferral; do not use a digest or public suite inclusion as permission.

### Result and recurring cost
- A qualifying case needs a source-grounded semantic result and a meaningful negative control; record raw video/audio bytes separately from guest progress and repeatability.
- Measure setup, build, route, and full workflow separately, then compare the distinct recurring failure signal and measured cost with the existing ARM diagnostics lane.
- Promote at most one case to the existing lane when every gate passes. Add no new CI lane and no broad corpus dependency for this decision.

### Decided autonomously
- [Target behavior] Q: "What gap warrants this phase's external case?" → Selected: "Only a named behavior not already established by current tests, unless a distinct guest integration signal is demonstrated." — the evidence comparison can be revised before any fixture or CI change.
- [Profile and admission] Q: "Which machine profile is in scope?" → Selected: "Keep the existing BIOS-none, save-none, peripheral-none `agb` profile." — this carries forward the owner's accepted milestone scope and requires no migration.
- [Result and recurring cost] Q: "What happens when no candidate passes or adds distinct value?" → Selected: "Record the blockers and add no fixture or CI registration." — this is the fail-closed milestone rule and can be revisited in a later phase.

### the agent's Discretion
- Use the existing candidate and suite research as the starting pool, then inspect only the exact test case and source paths that could change the no-case recommendation.
- Prefer a documentary deferral over new source imports, dependencies, or guest runs when any admission prerequisite is unresolved.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `tests/bus_test.c` exposes named `waitcnt.boundary` and `ppu.latch` component checks; `tests/inventory/ci.txt` shows the recurring CI selection.
- `docs/profile-agb.md` and `docs/evidence-contract.md` describe the current profile and the limits of source- and test-derived observations.
- Phase 31's fixture notice, source lock, route gate, and result receipt provide the admission and cost-reporting pattern.

### Established Patterns
- Compare each external case against named existing tests before admitting it.
- Keep fixture source/build identity, expected-result provenance, semantic guest progress, raw outputs, and host presentation as separate evidence.
- Use bounded deterministic input and a negative control; preserve zero passes when a route stops before its expected result.

### Integration Points
- A qualifying case would use the existing fixture manifest and ARM diagnostics lane through CMake/CTest and its literal inventory.
- Change no inventory, CMake, workflow, or fixture file unless the exact case passes source, rights, profile, and result admission.

</code_context>

<specifics>
## Specific Ideas

Start with the existing [GBA source-built test-suite review](../../../../../research/v10-open-gba-compatibility/TEST-SUITES.md), especially its case-level NBA hardware probes, and compare each candidate against Gamebloke's current bus, PPU, CPU, and guest-route evidence. Confirm whether a BIOS-free case offers distinct value before selecting it.

</specifics>

<deferred>
## Deferred Ideas

BIOS boot, replacement BIOS or authored BIOS code, commercial ROM testing, save support, unsupported peripherals, RetroArch GUI testing, physical hardware qualification, and any estimate of the commercial compatibility gap remain outside this phase. Wholesale corpus adoption remains out of scope.

</deferred>
