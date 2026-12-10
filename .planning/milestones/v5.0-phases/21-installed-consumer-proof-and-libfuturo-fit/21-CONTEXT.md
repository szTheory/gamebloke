# Phase 21: Installed Consumer Proof and LibFuturo Fit - Context

**Gathered:** 2026-11-23
**Status:** Ready for planning

<domain>
## Phase Boundary

Deliver an independently buildable C consumer that uses only Phase 20's installed public API after both its source and build trees have been relocated. Run it against a newly authored, original BIOS-free diagnostic under the owner's explicit local Phase 21 permission. Record provenance, build recipe, digest, license/notice, BIOS mode, expected results, and permitted use. Assert guest semantics and literal raw video/audio values separately from hashes. Prove documented refusal statuses and unchanged observations/buffers for invalid size, capacity, and budget requests. Use the real API and consumer evidence to assess LibFuturo's fit for input timing, bounded work, output ownership, and evidence semantics. This phase does not authorize public CI use or redistribution of the generated diagnostic, adopt LibFuturo, change its contract, alter Playstead, or claim hardware accuracy or broad compatibility.

</domain>

<decisions>
## Implementation Decisions

### Diagnostic rights
- Owner authorized creating and using one original BIOS-free diagnostic for local Phase 21 consumer verification only. Record its source, source revision, build recipe, digest, license/notice, BIOS mode, expected results, and permitted use. Keep generated ROM bytes under an ignored local build directory; do not add this fixture to public CI or redistribute/upload it. — **Reversibility:** one-way — the owner granted a specific fixture-use boundary, and any wider use needs separate authority.

### Installed consumer
- The example must compile and run against only the relocated `GameblokeCoreApi` package's public header and library, outside both the repository source and build trees.
- Keep the C consumer runnable by a developer and let a separate local check build/install/relocate it; preserve the existing API v1 contract and canonical machine implementation.

### Evidence and refusal behavior
- Use fresh machine state, deterministic timestamped input, and a finite guest-cycle bound. Assert the diagnostic's semantic result plus literal raw video and audio values; use hashes only for identity and repeatability.
- Compare public observations and caller buffers before and after invalid size, insufficient-capacity, and exhausted-budget requests, then prove a valid retry where applicable.

### LibFuturo fit
- Compare the actual Gamebloke API and relocated-consumer observations with LibFuturo's current public contract in the four requirement dimensions. Treat this as a read-only assessment; dependency adoption and contract changes remain separate decisions.

### Decided autonomously
- [Consumer packaging] Q: Where should the runnable consumer and relocation check live? → Selected: Keep a small developer-facing C consumer separately buildable from the installed package, with its temporary build/install/relocation harness in the local verification path — this file layout can be changed before downstream callers adopt it.
- [LibFuturo assessment] Q: Should this phase link or modify LibFuturo? → Selected: Inspect and compare its existing public API/profile evidence without adding a dependency or editing its repository — the phase only requires a fit report, so a later integration decision remains open.
- [Evidence format] Q: Should output hashes be the expected-value oracle? → Selected: Assert independently derived guest and literal raw A/V expectations, and retain hashes only for identity/repeatability — this is required by EVID-02 and is easy to refine before the consumer is adopted.

### the agent's Discretion
Choose exact source/build directory names, the minimal guest program, literal output values, temporary directory strategy, and report/table layout while preserving the scope, rights limit, and API contract above.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- Phase 20 provides `include/gamebloke/gamebloke_v1.h`, `docs/core-api-v1.md`, `GameblokeCoreApi`, and the installed `gamebloke::api` CMake target. The public test demonstrates the opaque API and refusal postconditions.
- Existing diagnostic tooling and manifests show how to bind a fixture to source revision, build inputs, recipe, digest, BIOS requirement, expected result, and use permissions. The existing ARM diagnostic notice allows public CI only; audio and playable fixture notices carry prior local-use scopes, so none is reused for this phase.
- The existing `agb` core supports direct-start ROM-only execution and structured guest mailbox, video, and audio observations.

### Established Patterns
- A public consumer includes only the stable installed header; it must not include `gamebloke.h` or inspect `gbl_machine`.
- CI and diagnostic inventories expose required versus skipped checks. This fixture's explicit local-only grant means its execution must stay on a local path.
- Semantic assertions and literal outputs establish expected behavior; digests bind exact content but do not establish rights or correctness by themselves.

### Integration Points
- CMake exports the API archive/header/package through the `GameblokeCoreApi` install component; the consumer should resolve the package after install relocation.
- Phase 20's `gbl_v1_set_input`, `gbl_v1_advance`, `gbl_v1_observe`, and raw media calls provide the behavior and observations for the proof.
- The local LibFuturo checkout exposes a shared C contract and profiles but no GBA profile. Its public API supports frame-unit advances and input sampled at advance start; exact comparison must cite the inspected source/docs state and avoid presenting its profile behavior as Gamebloke evidence.

</code_context>

<specifics>
## Specific Ideas

Keep the consumer small enough for an integrator to understand. Show the complete path from installed package discovery through profile selection, allocator callbacks, copied ROM load, timed input, bounded advance, semantic observation, raw video/audio checks, refusal postconditions, retry, and cleanup.

</specifics>

<deferred>
## Deferred Ideas

No new product capabilities were raised. LibFuturo adoption, changes to either API, public CI/redistribution of this diagnostic, Playstead integration, new cartridge devices, hardware qualification, and release remain outside this phase or require separate authority.

</deferred>
