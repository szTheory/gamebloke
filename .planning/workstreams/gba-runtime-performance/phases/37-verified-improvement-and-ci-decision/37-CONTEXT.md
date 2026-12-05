# Phase 37: Verified Improvement and CI Decision - Context

**Gathered:** 2026-12-04
**Status:** Ready for planning

<domain>
## Phase Boundary

Compare the Phase 36 profile-supported candidate with the exact Phase 35 source
using fresh, unprofiled Release samples and the admitted
`rkanoid-fast-smoke.bin` `agb` v16, direct-start, BIOS-none, ROM-only workload.
Preserve correctness, replay, media, and timing evidence, connect the admitted
benchmark and its invalid-work control to the canonical local verification
command and existing bounded ARM diagnostics lane, then decide whether that
lane has enough same-runner evidence and acceptable recurring cost for a speed
threshold. This phase does not establish gameplay or commercial compatibility,
frontend behavior, broad performance, or hardware accuracy.

</domain>

<decisions>
## Implementation Decisions

### Matched Release comparison
- Reconstruct the baseline from the validated Phase 35 receipt and effective-source manifest, not from the current working tree. Apply the retained Phase 36 patch to that same reconstructed source and verify both source identities before building.
- Collect fresh unprofiled Release samples for baseline and candidate on the same host, compiler, effective flags, fixture, input, warm-up, work bounds, and `core/neutral` observation mode. Use at least five fresh samples per variant and pair them closely with a balanced order; retain Phase 35's original five-sample receipt as provenance and historical baseline spread.
- Allow one receipt-bound build-command difference established by the Phase 36 validator: `GBL_LIBRETRO_BUILD_VERSION` is a build fingerprint. Each actual value must match `0.0.0+g<12-hex receipt source-head short>.s<12 lowercase hex>`. Require the macro in the same command rows and with the same count on both sides, retain both actual values and hashes, and compare every other command token and metadata field exactly. Do not sort command rows or normalize additional fields.
- Keep builds and source reconstructions in task-owned isolated scratch. Bind each sample to its source/build identity, executable, argv, host and toolchain, guest work, timing interval, and raw observations. Do not use sampled/profiled timings as throughput evidence.
- Treat any apparent gain that falls within the reconstructed baseline's observed variation, or any behavioral mismatch, as unverified. Do not widen the workload or make a second speculative optimization to force a positive result.

### Correctness and replay evidence
- Reuse the strict Phase 35 admission, receipt, replay, and output validators where they cover Phase 37; extend the existing checker only for comparison-specific evidence.
- Require both revisions to agree on fixed guest work and progress, applied logical input, valid-frame semantics, and fresh same-input replay. Compare applicable raw video/audio bytes or digests, frame/sample counts, and delivery outcomes; label a boundary `not applicable` only where the selected `core/neutral` mode does not exercise it.
- Retain the changed-input witness and the genuine insufficient-work negative control through the same correctness gate. A quick callback or successful process exit does not replace guest-work and frame checks.
- Fail visibly on missing, skipped, stale, malformed, or mismatched required samples and reports; do not infer success from an aggregate or a hash alone.

### Local and ARM diagnostics verification
- Make the configured canonical local verification command exercise the admitted benchmark's positive route and correctness negative control, while preserving its existing fast selectors. Keep the comparison collection separately invocable so routine verification does not silently become an unbounded performance matrix.
- Reuse the existing bounded `diagnostics-arm` workflow and its admitted fixture route. Do not add a new CI lane or runtime dependency unless inspection proves the current lane cannot satisfy the locked criteria.
- Keep the matched benchmark build in the receipt's `diagnostics-arm` lane. The exact Phase 35 source registers only `homebrew.rkanoid.gameplay` in `tests/inventory/diagnostics-arm.txt`; `time.events.refusal`, `dma.sound_refusal`, and `determinism.phase10` are registered in the `ci`/`asan` source lanes. Run those three named checks in a separate test-only `GBL_LANE=ci` Release configuration for each reconstructed source. Do not reconfigure or alter the matched benchmark builds. Bind each test build to the same receipt/candidate source rows, host compiler, environment, and Release flags; retain the exact selector file/digest, CTest argv, non-skipped JUnit, logs, and configuration/build cost separately from the timed window. `--show-only=json-v1` is a full registry inventory on the pinned CTest; use it to confirm all seven expected names are registered and record unrelated rows as inventory, not as selected tests. Use the exact three-name selector file for execution, then require exactly the seven unique cases in JUnit to pass without skips and record the four automatically added names separately.
- Report measured guest throughput separately from host setup/configure, build, CTest, and post-processing. Measure and record the recurring critical-path change for the existing lane before choosing a performance gate.
- Run the canonical local path and cheap selector/evidence checks before any longer hosted measurement. Use local workflow replay only when it materially shortens feedback, and record runner differences that limit its evidence.

### Threshold disposition
- Keep deterministic correctness gating regardless of the performance disposition. Characterization is the default until repeated matched measurements on the intended runner show a margin beyond that runner's variation, the recurring critical-path cost is acceptable, and a deliberately slowed run fails the threshold.
- Enable a threshold only when every roadmap prerequisite is evidenced by the actual intended runner and the threshold has a meaningful negative control. Otherwise record the characterization result, the missing prerequisite, and the next evidence needed without claiming a regression gate.
- Keep threshold inputs, mode, runner identity, sample count, and missing/skipped handling explicit so ordinary CI cannot pass by omitting a required measurement.

### Decided autonomously

All 16 questions below are reversible technical choices constrained by the
approved Phase 37 roadmap. They are recorded here without prompting; undoing
them requires only changing this phase's local plan or evidence procedure.

| Area | Question | Decision | Why it is cheap to undo |
|---|---|---|---|
| Matched Release comparison | Which source is the baseline authority? | Reconstruct the Phase 35 receipt-bound effective source, not current HEAD. | Source selection is local to the comparison harness. |
| Matched Release comparison | How is the candidate established? | Apply the exact retained Phase 36 patch and require the recorded candidate fingerprint. | The patch can be reapplied or discarded in scratch. |
| Matched Release comparison | What sample set is required? | At least five fresh samples per variant, closely paired with balanced order. | Sample count and order are local measurement settings. |
| Matched Release comparison | Which result can establish throughput? | Only fresh, unprofiled Release runs; retain Phase 35 as historical provenance and spread. | Evidence selection does not alter production behavior or a published interface. |
| Correctness and replay | Which validators should be reused? | Reuse Phase 35 strict admission, replay, and output validators, extending only the comparison-specific checks. | Checker scope is internal and can be revised locally. |
| Correctness and replay | What must match between revisions? | Guest work/progress, applied input, valid-frame semantics, fresh replay, and applicable outputs/delivery. | These are test assertions over an existing bounded route. |
| Correctness and replay | How should unexercised boundaries be treated? | Record `not applicable` with the reason; never imply evidence for an unexercised path. | This is a report annotation for the selected mode. |
| Correctness and replay | Which negative controls are retained? | Keep the changed-input witness and insufficient-work refusal through the correctness gate. | Controls remain in the existing test path and can be adjusted without a contract migration. |
| Local and ARM diagnostics verification | How should the canonical local command change? | Include the positive admitted benchmark and correctness negative control while preserving existing fast selectors; keep multi-sample comparison separately invocable. | The command wiring and script can be changed without changing a public API. |
| Local and ARM diagnostics verification | Which CI lane should be used? | Reuse the bounded `diagnostics-arm` lane; add no new lane by default. | Lane selection is internal workflow configuration. |
| Local and ARM diagnostics verification | Which times belong in the receipt? | Separate guest throughput from setup/configure, build, CTest, and post-processing. | Timing fields are internal evidence and can be refined without changing guest behavior. |
| Local and ARM diagnostics verification | What is the pre-hosted order? | Run the canonical local path and cheap selection/evidence checks first; use `act` only if it materially shortens feedback. | This is reversible task sequencing. |
| Threshold disposition | What is the default CI result? | Correctness gate plus characterization until every threshold prerequisite is proven. | A local disposition can be changed after runner evidence is collected. |
| Threshold disposition | What evidence permits a threshold? | Repeated matched intended-runner measurements beyond that runner's variation, acceptable recurring cost, and a failing deliberate slowdown control. | The threshold remains conditional and can stay disabled. |
| Threshold disposition | How are missing or skipped results handled? | Required missing, skipped, stale, malformed, or mismatched evidence is visible and fails closed. | This is an internal gate behavior with existing fail-closed patterns. |
| Threshold disposition | What if no gain clears baseline spread? | Keep PERF-04 pending and report no verified improvement; do not manufacture a claim or widen the workload. | The result is a phase-local disposition and preserves the current scope. |

### the agent's Discretion
- Choose the exact paired-run schedule, collection artifacts, and comparison summaries after reviewing the Phase 35 and Phase 36 evidence schemas.
- Decide whether the canonical command can call the existing CTest route directly or needs a small wrapper, preserving its current fast-selection checks and bounded runtime.
- Decide whether `act` supports a useful replay of the existing diagnostics workflow; do not treat a replay as hosted-runner qualification.
- Leave the threshold disabled whenever any prerequisite is unproven; record the runner-specific reason and evidence needed to revisit it.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Scope and project constraints
- `.planning/workstreams/gba-runtime-performance/ROADMAP.md` §Phase 37 — Locked goal, PERF-04/PERF-05 success criteria, verification approach, stop gates, and rolling performance horizon.
- `.planning/workstreams/gba-runtime-performance/REQUIREMENTS.md` — PERF-04 and PERF-05 acceptance conditions.
- `.planning/PROJECT.md` — Product scope, performance evidence limits, and current v11 status.
- `AGENTS.md` — Project verification, CI, evidence, ownership, and content-handling constraints.

### Baseline and candidate evidence
- `.planning/workstreams/gba-runtime-performance/phases/35-matched-release-baseline/35-01-SUMMARY.md` — Phase 35 five-sample mode matrix, selected core/neutral handoff, receipt, and measured critical-path records.
- `private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json` — Exact baseline receipt, workload, source/build identity, sample data, and historical spread; local ignored evidence.
- `private/phase35-matched-release-baseline/evidence/effective-source-manifest.json` — Receipt-bound effective source reconstruction; local ignored evidence.
- `.planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-CONTEXT.md` — Locked workload, candidate boundary, and evidence handling from Phase 36.
- `.planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-01-SUMMARY.md` — Candidate rationale, patch fingerprint, replay results, and current evidence limits.
- `.planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-CANDIDATE.json` — Candidate source identity, patch digest, and exact handoff; inspect before using local evidence.
- `private/phase36-sampled-bottleneck/evidence/candidate/candidate.patch` — Exact candidate patch; local ignored evidence.
- `.planning/workstreams/gba-runtime-performance/research/v11-performance-PITFALLS.md` — Measurement and interpretation pitfalls.

### Existing benchmark and CI wiring
- `tests/gates/phase35_benchmark.py` — Strict receipt validation, source reconstruction, replay, sample collection, and ARM JUnit checks.
- `tests/gates/homebrew_rkanoid.cmake` — Admitted fixture route and bounded positive/short-work checks.
- `tests/benchmarks/phase35_rkanoid.c` — Fixed guest-work benchmark and measurement markers.
- `tests/diagnostics.cmake` — Diagnostics test registration and lane conditions.
- `CMakeLists.txt` — Existing ARM diagnostics CTest selection and route wiring.
- `CMakePresets.json` — `diagnostics-arm` configure/build/test workflow.
- `.github/workflows/ci.yml` — Existing hosted runner and diagnostics workflow job.
- `.planning/config.json` — Current canonical local test command.
- `scripts/verify-phase12-fast.sh` — Current local fast verification command and exact-selection gate.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `tests/gates/phase35_benchmark.py` validates Phase 35 receipts and source manifests and already has commands for local matrix and ARM sample evidence.
- `tests/gates/homebrew_rkanoid.cmake` runs the source-built fixture route and a real insufficient-work refusal through the same validator.
- `CMakePresets.json` defines the existing bounded `diagnostics-arm` workflow; `.github/workflows/ci.yml` already invokes it.
- `scripts/verify-phase12-fast.sh` enforces exact test selection and reports setup/build/test timing, so it can anchor the local verification change.

### Established Patterns
- Receipts bind source/build inputs, executable, argv, fixed logical input, guest work, raw outputs, and replay rather than relying on a single hash or aggregate.
- Benchmarks keep emulator guest time distinct from fixture setup, compilation, CTest, and post-processing.
- Required missing, skipped, malformed, or stale observations fail visibly; a correctness negative control must reach the production gate.
- Local comparison results do not establish host-specific or hosted-runner qualification.

### Integration Points
- Phase37 comparison checks belong alongside the Phase35 receipt tooling, with candidate and baseline revisions reconstructed from ignored, receipt-bound evidence.
- The admitted CTest route and benchmark receipt connect the local command and the existing ARM diagnostics lane.
- The threshold decision is downstream of paired comparison evidence, CI runner evidence, slowdown control, and measured recurring critical-path cost.

</code_context>

<specifics>
## Specific Ideas

- Preserve two distinct baseline views: the original Phase 35 receipt and its measured range, plus a fresh paired Phase 37 baseline collected beside the candidate. Report both so the result cannot hide drift in a stale comparison.
- Treat a phase36 candidate throughput gain as established only when the same-host paired unprofiled measurements clear the relevant baseline spread and the guest/replay/output checks remain equivalent.
- If the intended hosted runner cannot provide repeatable matched samples within the existing lane, finish with characterization and leave the speed threshold off.

</specifics>

<deferred>
## Deferred Ideas

- Gameplay-state and broader multi-workload performance studies remain deferred until a separate reproducible guest-state transition and performance question are established.
- RetroArch presentation, commercial compatibility, physical hardware, BIOS work, and publication remain outside this performance phase and retain their existing authority/evidence gates.

</deferred>

---

*Phase: 37-verified-improvement-and-ci-decision*
*Context gathered: 2026-12-04*
