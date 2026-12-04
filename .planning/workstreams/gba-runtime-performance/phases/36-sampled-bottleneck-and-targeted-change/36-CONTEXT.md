# Phase 36: Sampled Bottleneck and Targeted Change - Context

**Gathered:** 2026-12-04
**Status:** Ready for planning

<domain>
## Phase Boundary

Use the completed Phase 35 receipt to profile the exact source-built `rkanoid-fast-smoke.bin` `core/neutral` workload, identify a repeatable dominant named path, and make one bounded candidate change only if the evidence supports a safe target. Preserve source, build, sampler, measured-window, replay, and affected-boundary evidence for Phase 37. This phase does not establish a Release throughput gain, gameplay compatibility, frontend behavior, or hardware accuracy.

</domain>

<decisions>
## Implementation Decisions

### Attribution method and workload
- Validate the passed Phase 35 verification, final Release receipt, admitted gate, and receipt-selected `core/neutral` replay before building or sampling — the receipt and workload are established upstream inputs.
- Use the same `agb` v16, direct-start, BIOS-none, ROM-only, no-save, no-peripheral workload with mask 0, 24 warm-up frames, and 120 measured guest frames — these bounds are the accepted Phase 35 handoff.
- Build a separate symbolized executable while preserving and comparing the receipt's actual compiler and optimized compile/link settings — profile attribution needs symbols without substituting a differently optimized workload.
- Use the host's native `/usr/bin/sample` tool for two fresh independent captures — the research confirms it is available on the reference host and avoids a new profiler dependency.
- Prove the sampler interval falls fully inside the benchmark's actual measured monotonic interval and bind each capture to the launched PID and executable — the begin marker alone precedes measured work.
- Report named active-thread stacks and relative sample weight as sampled observations, never as invocation counts, exact call time, or throughput — sampling suspends the target.

### Candidate selection and verification
- Select a source target only after repeated captures or a focused observation support the same named dominant path — this prevents guesses from historical FPS or unrelated modes.
- Make at most one bounded source change aimed at that path; add no profiler dependency, CI profiling job, speed threshold, or broader subsystem rewrite in this phase — these are outside PERF-03 and are easy to defer.
- Verify the affected boundary and replay the same receipt-bound workload with fresh state, semantic progress, valid frame, and the changed-input control — these checks preserve the current correctness evidence.
- If attribution remains ambiguous or no safe narrow change is supported, retain the evidence and a concrete blocker and stop before speculative optimization — the roadmap explicitly leaves PERF-03 open in that case.

### Source and evidence handling
- Reconstruct the measured source from the validated receipt and perform builds/captures in task-owned isolated scratch — this keeps the comparison tied to the actual Phase 35 inputs.
- Preserve all existing owner-edited and staged files byte-for-byte and unstaged; do not use commercial ROMs, BIOS data or implementation, save files, or unapproved content — these are standing project boundaries.
- Keep raw sampler output and exact launch details in ignored local evidence; retain only reviewable sanitized summaries and digests in tracked phase artifacts — this supports audit without placing runtime captures in source control.

### Decided autonomously
- [Attribution method and workload] Q: "Which workload and measurement source should be profiled?" → Selected: "The receipt-validated `core/neutral` workload and `/usr/bin/sample` on the reference host." — The selected mode is already fixed and the native sampler is locally available.
- [Attribution method and workload] Q: "How should symbols be added while preserving the measured build?" → Selected: "Use a separate symbolized optimized build and compare actual compiler and link settings with the receipt." — A separate build tree can be discarded without changing the source snapshot.
- [Attribution method and workload] Q: "What supports a target selection?" → Selected: "Two fresh captures with the same named leading path, or one capture plus a focused corroboration." — Additional captures are local evidence and do not alter the workload.
- [Attribution method and workload] Q: "What does sampled weight mean?" → Selected: "Relative observed stack weight only; unprofiled Release receipts remain the throughput source." — This preserves the existing measurement boundary.
- [Candidate selection and verification] Q: "When may a source target be chosen?" → Selected: "Only after the measured path is corroborated." — The target remains an isolated implementation choice until evidence exists.
- [Candidate selection and verification] Q: "How wide may the change be?" → Selected: "One bounded candidate with focused boundary checks and same-workload replay." — The patch can be reverted locally if it fails.
- [Candidate selection and verification] Q: "What if no safe optimization is established?" → Selected: "Retain attribution, document the blocker, and stop before speculative edits." — This follows the roadmap stop gate.
- [Source and evidence handling] Q: "How should source identity and owner work be preserved?" → Selected: "Build and capture from receipt-bound isolated inputs and leave all existing owner edits unchanged." — Temporary copies and evidence are removable without altering owner files.
- [Source and evidence handling] Q: "Where should raw captures live?" → Selected: "In ignored, task-owned local evidence, with sanitized summaries and digests in tracked artifacts." — Raw captures can be removed after their reviewed summaries are verified.

### the agent's Discretion
Choose the exact eligible source location and focused regression command only after the observed profile names the affected path. If the profile does not support a safe, narrow change, follow the blocker route.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `tests/gates/phase35_benchmark.py` validates the Phase 35 receipt, input/source identity, bounded processes, replay, and guest/output evidence.
- `tests/benchmarks/phase35_rkanoid.c` emits the measured-window PID and monotonic timing markers used to prove capture containment.
- `tests/gates/homebrew_rkanoid.cmake` runs the admitted fixture, checks semantic progress and raw-frame validity, replays fresh state, and distinguishes the changed-input control.
- `36-PATTERNS.md` maps the profile checker, report, candidate record, and likely source analogs; no source target is selected there.

### Established Patterns
- Bind evidence to actual receipt bytes, source/build manifests, executable digest, exact argv, fresh state, and strict refusal checks.
- Keep sampled attribution separate from unprofiled throughput, and keep host sampling outside deterministic machine behavior.
- Reject absent, skipped, ambiguous, malformed, stale, or out-of-window evidence; preserve a specific blocker rather than infer a result.

### Integration Points
- Add the phase-local profile and candidate checks beside `tests/gates/phase35_benchmark.py`.
- Use the workstream's phase-35 local receipt and admitted fixture route as the only workload authority.
- Hand verified candidate patch and source identities to Phase 37 for the paired Release comparison.

</code_context>

<specifics>
## Specific Ideas

Follow the existing Phase 36 plan's fail-closed preflight, exact receipt handoff, owned process controls, and evidence map. Preserve separate attribution captures and guest-window records. Do not decide an optimization from the profile research examples; they remain conditional until the named stacks support them.

</specifics>

<deferred>
## Deferred Ideas

Broader workloads, gameplay-state benchmarking, additional profilers, CI speed thresholds, frontend/audio analysis, and speculative subsystem optimization remain outside this phase.

</deferred>
