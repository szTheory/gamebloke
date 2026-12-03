# Phase 31: Modern rkanoid Route - Context

**Gathered:** 2026-12-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Finish the pinned modern rkanoid route so a developer can reproduce and interpret its result. Enforce the fixture's admission record before recurring CI uses the image, report the bounded guest input and valid-frame/replay observations, state whether a title-menu-to-gameplay witness exists without changing the substantive route, and decide recurring CI disposition using distinct regression value and measured cost. The profile remains `agb`, direct-start, BIOS-none, ROM-only. No commercial content, BIOS, save access, RetroArch GUI, or broad compatibility claim enters this phase.

</domain>

<decisions>
## Implementation Decisions

### Fixture admission and route
- Use only the modern `@rkanoid/current-modern` source scope at the roadmap-pinned source revision, the exact fast-start patch, and the locked xPack toolchain. Keep generated assets separate from the repository's archival ROMs.
- Bind the recurring test to a complete matching fixture admission row, including source scope and revision, patch/build identity, artifact digest, license and notices, permitted use, BIOS mode, and save/peripheral behavior. Missing or changed evidence must refuse use before fixture source/build/run work starts.
- Run from fresh state under the existing `agb` direct-start, BIOS-none, ROM-only profile. Do not add BIOS, save-file, physical-device, or host-presentation dependencies.

### Evidence ceiling
- Preserve the bounded timed input route, valid-frame checks, raw-frame digest, identical-input replay comparison, and changed-input negative control.
- Report a semantic title-menu-to-gameplay witness only when it can be observed without changing the substantive guest route and has a negative control that distinguishes the transition. Otherwise report the witness as absent and limit the result to input-to-video and replay evidence for the patched build.
- State that original startup timing and audio correctness remain unestablished when no semantic witness is available. A valid non-black frame or changed frame digest alone is not proof of gameplay progress or broad compatibility.

### CI disposition
- Evaluate the existing recurring CI placement against the enforced admission check, distinct failure class, negative control, and measured added cost. Do not broaden the route to more CI lanes without a distinct regression reason.
- Record any refusal or prerequisite failure with the checks that did not run and zero route passes.

### the agent's Discretion
- Choose the smallest code and documentation changes that meet the approved admission, evidence, and cost criteria.
- Use the repository's existing CMake/CTest registration, inventory, and fixture-validation patterns where they provide the needed gate.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `tests/gates/homebrew_rkanoid.cmake` builds the pinned source, checks the patch and ROM digests, runs bounded input cases, and compares raw frames.
- `tests/fixtures/manifest.json`, the fixture notice/license, `cmake/CheckManifest.cmake`, and the fixture manifest tests provide the existing admission vocabulary and validation patterns.
- `tests/inventory/diagnostics-arm.txt` and the `homebrew.rkanoid.gameplay` CTest registration show the current ARM diagnostics integration point.

### Established Patterns
- Register tests through `gbl_add_test`, keep inventories as literal snapshots, and use a negative control for a new machine-checkable admission boundary.
- Keep the source-built image and scratch files in the ignored build tree and remove them after the test.
- Keep repeatability, semantic guest progress, raw video, and host presentation as separate claims.

### Integration Points
- `CMakeLists.txt` registers the route for diagnostics ARM; `.github/workflows/ci.yml` runs that lane in the diagnostics matrix.
- Fixture identity lives in `tests/fixtures/manifest.json`; its admission needs to be checked before the route fetches or uses source/image artifacts.
- The current runner reports `semantic.state = absent`; route output and the fixture notice must make the missing witness and evidence ceiling explicit.

</code_context>

<specifics>
## Specific Ideas

Follow the owner-approved v10 roadmap exactly: the route is a bounded homebrew smoke test, and the compatibility claim stops at the evidence actually observed.

</specifics>

<deferred>
## Deferred Ideas

BIOS boot or replacement BIOS work, save support, commercial ROM testing, RetroArch GUI testing, hardware qualification, and a claim about the size of the commercial compatibility gap remain outside this phase.

</deferred>
