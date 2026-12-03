# Phase 32: Genre-Distinct Homebrew - Context

**Gathered:** 2026-12-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Audit Solar Guard first for one reproducible source-built checkpoint that adds a shooter behavior distinct from Phase 31's patched input-to-video/replay result. If Solar Guard cannot meet the source and asset terms, reproducible build, profile, no-save/device, and observable-result gates, assess only one individually selected Microjam game as a conditional fallback. If neither candidate qualifies or adds meaningful evidence, record the exact failed condition and keep the second route deferred with zero fixture passes.

</domain>

<decisions>
## Implementation Decisions

### Candidate order and fixture admission
- The owner-selected order is Solar Guard first; only if it is unsuitable may one individually selected Microjam game be assessed, and only if it adds distinct evidence and independently passes the same admission checks.
- Review the exact packaged source, assets, terms, notices, build inputs, profile fit, save behavior, and device requirements before admitting any candidate. Treat missing or unclear evidence as a failed admission prerequisite; do not fetch, build, or run a fixture before its required review.
- If neither candidate qualifies, report the reason for each assessed route, any checks excluded by the stopping rule, and the evidence that could reopen the decision. A refusal, incomplete route, or missing result counts as zero fixture passes.

### Profile and execution boundary
- Reuse the existing headless `agb` direct-start, BIOS-none, ROM-only profile with fresh machine state and deterministic bounded logical input.
- Do not use BIOS files or implementations, save files or persistence, unsupported peripherals, commercial content, owner files, or RetroArch GUI interaction in this phase.

### Checkpoint and result evidence
- Select one fixed scenario only after tracing it to the exact candidate source. Its pass condition must be a machine-readable semantic input/result checkpoint, with a negative control that distinguishes the expected action from an unchanged state.
- Record applicable raw video or other byte-level output separately from guest semantics. A digest or repeatable image alone is not a semantic oracle or a compatibility claim.
- If the guest stops before the source-confirmed checkpoint or no reliable distinguishing result is available, name the observed boundary and leave the checkpoint unverified.

### CI value and measured cost
- If a fixture qualifies, prefer the existing ARM diagnostics lane and the Phase 31 admission/evidence pattern. Retain recurring CI only when the route adds a distinct observable behavior or recurring failure class and its measured cost is justified; add no separate lane without distinct value.
- Keep setup, build, route, and full workflow measurements separate. Do not present per-test duration as marginal workflow cost or emulator throughput.

### Decided autonomously
- Reuse the existing manifest, CMake/CTest registration, pinned-source, and fail-closed admission patterns where they fit; this can be changed cheaply before implementation.
- Minimize the candidate's imported and built file set to the exact route dependencies after source and asset review; omitting unused source/assets is easy to revise before admission.
- Derive the checkpoint and its control from the selected source instead of assuming a previously proposed mission or input sequence; the scenario is cheap to adjust before it becomes a pinned fixture contract.
- Preserve named refusals and zero-pass accounting for all blocked or unverified outcomes; this is additive evidence and does not change the existing route.

### the agent's Discretion
- Choose the smallest source-grounded implementation and documentation changes that satisfy the route criteria.
- Reuse existing runner and test interfaces where they expose the needed semantic result without changing the substantive guest route; avoid adding dependencies or instrumentation that materially changes the behavior under test.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- Phase 31's `tests/fixtures/manifest.json`, locked raw-file source intake, notice/license pattern, route-specific gate, supervision controls, and measured receipt provide an admission and accounting example.
- `CMakeLists.txt`, `tests/inventory/diagnostics-arm.txt`, and the diagnostics ARM workflow provide the existing recurring integration point.
- The canonical headless runner accepts the existing `agb` profile, timed logical input, bounded guest cycles, and machine-readable guest, video, and audio observations.

### Established Patterns
- Bind a fixture manifest row to fixed source/build/profile policy before fixture work; refuse before import/build/run on mismatch.
- Separate semantic guest progress from frame validity/digest, replay, stop reason, and host presentation.
- Use a meaningful negative control for each new machine-checkable result and keep test inventories literal.
- Preserve unrun checks and fixture pass counts explicitly; hashes prove identity or repeatability only.

### Integration Points
- A qualifying fixture would enter the existing manifest, CMake/CTest gate, and ARM inventory only after source/asset and runtime admission.
- Keep candidate-specific source build and scenario details in a fixture notice/record and receipt, linked to the broader `HOME-02` requirement.
- Update the v10 workstream roadmap, state, and requirements with either the measured checkpoint result or a concrete deferral.

</code_context>

<specifics>
## Specific Ideas

Start with the previously selected Solar Guard shooter route, but derive the exact action/result checkpoint from the pinned source and packaged assets. Consider a Microjam fallback only if Solar Guard is unsuitable and one specific game can be independently licensed, isolated, built, and tested under the same profile.

</specifics>

<deferred>
## Deferred Ideas

BIOS boot or replacement BIOS work, authored BIOS code, save support, commercial ROM testing, RetroArch GUI testing, physical hardware qualification, and any estimate of the commercial compatibility gap remain outside this phase. Selection of an external test belongs to Phase 33.

</deferred>
