# Roadmap: Gamebloke

## Milestones

- 🚧 **v11.0 GBA Runtime Performance** — Phases 35–37

## v11.0 — GBA Runtime Performance

Measure the pinned MIT Arkanoid fixture reproducibly in Release, profile the
measured cost, and verify a targeted improvement on the same host. The scope is
one source-built `rkanoid-fast-smoke.bin` workload on `agb` v16 with direct
start, BIOS-none, ROM-only, no save device, and no peripherals. Use the existing
canonical machine and Libretro adapter. Keep host timing, sampling, and receipts
in the benchmark driver.

The owner-local 3.75–4.70 FPS probe ran the patched title screen in a headless
Libretro host. Its two 60-frame windows were stable within each mode. The mode
change bundled callbacks and capture, so the observed difference leaves the
audio synthesis cost and the dominant code path unresolved. The current
`libretro.release_cadence` metric runs a different marker guest with audio
callbacks disabled. Use a separate benchmark entry point and preserve the
owner's local edits to `tests/libretro_frontend_test.c`. The existing CTest and
workflow durations describe verification cost. [Performance research](../../research/v11-performance-SUMMARY.md)

The v10 evidence ceiling remains bounded timed input to a valid raw video
frame, fresh replay, and a changed-input comparison for the exact patched
build. A gameplay witness, original startup timing, audio correctness,
frontend presentation, and commercial compatibility remain unestablished.
Commercial ROMs, BIOS files or implementation, save access, RetroArch hotkeys
and presentation, and hardware qualification are outside v11.
[v10 milestone audit](../../milestones/ws-oss-compatibility-ladder-2026-12-03/milestones/v10.0-MILESTONE-AUDIT.md)

## Phases

- [x] **Phase 35: Matched Release Baseline** - Reproduce the admitted workload locally and in the existing ARM diagnostics lane, isolate timing boundaries, and prove the correctness check catches a bad run. (completed 2026-12-04)
- [x] **Phase 36: Sampled Bottleneck and Targeted Change** - Attribute the dominant cost on the fixed workload and make one bounded change supported by the profile. (completed 2026-12-04)
- [x] **Phase 37: Verified Improvement and CI Decision** - Verify a same-host Release improvement with replay and decide whether runner evidence supports a CI speed threshold. (completed 2026-12-05)
- [x] **Phase 38: Close v11.0 Audit Gaps** (completed 2026-12-05)

## Phase Details

### Phase 35: Matched Release Baseline

**Goal**: A developer can reproduce the exact headless workload and tell which execution and output costs each measurement includes.

**Depends on**: Nothing

**Requirements**: PERF-01, PERF-02

**Success Criteria** (what must be TRUE):

1. The canonical local benchmark admits the exact source-built `.bin` and emits a machine-readable receipt binding source revision and changed build inputs, effective Release configuration and flags, host and toolchains, profile and BIOS mode, fixture source/lock/patch/image identity, fixed logical input, warm-up, guest-work bounds, and observation mode.
2. Each locally compared mode has at least five independent fresh-state Release samples with identical warm-up and a fixed 120-guest-frame measured interval. The receipt reports each sample's elapsed time, guest work and throughput, stop or progress result, and valid-frame status separately from callback counts. It summarizes the median and observed spread and identifies missing or skipped observations.
3. Matched measurements keep the guest timeline fixed while changing one boundary at a time. They distinguish canonical guest execution, adapter delivery, and video/audio capture or sink work where each can be isolated. They keep setup, build, and assertion overhead separate from the timed guest work. Enabling the Libretro audio callback also enables adapter PCM capture, so that comparison reports the combined path until a narrower measurement isolates its parts.
4. A bounded characterization in the existing ARM diagnostics workflow uses the same admitted fixture, input and guest-work bounds for its selected mode and reports guest throughput separately from setup/build/test time. A deliberately stopped or invalid-frame run fails the same correctness gate even if it returns callbacks quickly. Missing and skipped required samples are visible in the result.

**Plans**: 1/1 plans complete
- [x] 35-01-PLAN.md

**Verification approach.** Reuse the manifest admission and the v10 `right`,
`right-repeat`, and `no-right` correctness cases before timing. Keep semantic
input application, guest cycles and termination, valid raw frames, and replay
checks alongside timing. Use exact CTest selection and inventory/JUnit checks
for the bounded CI run. Local benchmarking can use more repetitions and modes
than CI. Record which CI comparisons are actually present. Preserve the local
Release receipt for the final comparison.
[Fixture gate](../../../tests/gates/homebrew_rkanoid.cmake) · [CI workflow](../../../.github/workflows/ci.yml)

**Stop gate.** Resolve fixture/profile mismatch, guest-work or replay mismatch,
and invalid or missing required timing evidence before profiling. If the new
baseline differs from the original probe, record the discrepancy and diagnose
the reproducible workload. A stable average alone cannot establish a trend.

### Phase 36: Sampled Bottleneck and Targeted Change

**Goal**: A developer can identify the dominant measured cost and inspect a bounded candidate change aimed at that cost.

**Depends on**: Phase 35

**Requirements**: PERF-03

**Success Criteria** (what must be TRUE):

1. A retained sampling report ties named hot stacks and their relative sample weight to the benchmark receipt, an identified optimized symbolized build, its compiler and flags, the sampler, and the measured mode. The report distinguishes the sampled attribution from unprofiled Release throughput.
2. A repeated sample or a focused corroborating observation supports the same dominant path before a target is selected. One bounded candidate change addresses that path and passes focused behavior and replay checks for the affected machine or adapter boundary. The candidate and its source identity are available for the final paired comparison.

**Plans**: 1/1 plans complete
- [x] 36-01-PLAN.md — Attribute the receipt-selected workload and verify one profile-supported candidate.

**Verification approach.** Use native sampling on the reference host with a
separate symbolized build. Compare repeated call stacks on the fixed workload.
Use focused measurements only to resolve ambiguity left by sampling. Replay the
original workload after the candidate change and rerun checks that cover the
affected boundary, including refusal or timing invariants when applicable.
[Architecture research](../../research/v11-performance-ARCHITECTURE.md)

**Stop gate.** If profiling fails to resolve a repeatable dominant path or a
safe targeted change, retain attribution and the blocker. Leave improvement
pending and defer speculative optimization and wider subsystem changes.

### Phase 37: Verified Improvement and CI Decision

**Goal**: A developer can verify the improvement for the exact Release workload and see whether the existing CI lane warrants a speed threshold.

**Depends on**: Phase 36

**Requirements**: PERF-04, PERF-05

**Success Criteria** (what must be TRUE):

1. The preserved before/after receipt compares fresh, unprofiled Release samples on the same host with the same compiler, flags, fixture, input, warm-up, work bounds and observation mode. The median guest throughput gain exceeds the baseline's observed run-to-run range in the same units.
2. Both revisions satisfy the same checks for guest work, progress or bounded stop, applied logical input, valid-frame semantics, and fresh replay. Applicable raw video and audio bytes or digests, sample and frame counts, and delivery outcomes match. The changed-input control still distinguishes the expected guest response.
3. The canonical local verification command and bounded ARM diagnostics CI lane exercise the admitted benchmark and reject the intentionally invalid case through the correctness gate. Their receipts separate measured emulator throughput from CI setup, build, tests, and post-processing costs. The CI disposition includes the measured change in critical-path cost.
4. A CI threshold is enabled only when repeated matched measurements on the intended runner show a margin beyond normal variance, its recurring critical-path cost fits the lane, and a deliberately slowed run fails the threshold. If any prerequisite remains unproven, the lane reports characterization and keeps deterministic correctness gating. A missing, skipped, or malformed required result is visible in either disposition.

**Plans**: 2/2 plans complete
- [x] 37-01-PLAN.md
- [x] 37-02-PLAN.md

**Verification approach.** Pair baseline and candidate runs closely to limit
host drift. Compare the per-sample receipts and the affected regression checks
before interpreting speed. Run the canonical local workflow and cheap
selection checks before any authorized hosted measurement. Assess CI variance
within the intended runner environment and mode, with runner image, CPU and
toolchain recorded. A hosted run is evidence for that runner and lane.
[Measurement pitfalls](../../research/v11-performance-PITFALLS.md)

**Stop gates.** Reject a speed claim when guest behavior differs or the gain
falls within baseline variation. Keep PERF-04 pending if no verified improvement
is available. Leave the threshold off when there is insufficient runner evidence,
a weak negative control, or unacceptable recurring cost. A stop in diagnosis
still permits the CI characterization disposition and cannot satisfy PERF-04.

## Progress

| Phase | Plans Complete | Status | Completed |
|---|---|---|---|
| 35. Matched Release Baseline | 1/1 | Complete    | 2026-12-04 |
| 36. Sampled Bottleneck and Targeted Change | 1/1 | Complete    | 2026-12-04 |
| 37. Verified Improvement and CI Decision | 2/2 | Complete    | 2026-12-05 |

## Rolling Horizon

| Horizon | Option | Evidence to promote or defer |
|---|---|---|
| Near term | Complete the v11 fixture-specific performance loop. Keep CI characterization by default, with a runner-specific threshold as the conditional alternative. | Promote a fix after matched Release evidence shows a gain above observed spread and guest/replay checks pass. Promote the threshold only with same-runner repeatability, a passing normal case, a failing slowdown control, and measured acceptable recurring cost. Defer speculative optimization or a noisy gate. |
| Mid term | Time a named in-game Arkanoid state, or retain the title-screen benchmark as the performance reference. | Promote gameplay measurement only after a source-grounded menu-to-gameplay transition is reproducible from fresh state under timed input, distinguishes a no-transition control, and yields a valid frame. Remeasure that exact workload before making a gameplay speed claim. Widen to sustained or additional workloads only for a distinct, evidenced performance question. |
| Long term | Qualify the installed RetroArch frontend on an authorized route, or defer frontend/retail qualification while improving headless evidence. | For presentation, hotkeys, latency or host audio, require direct observation at the installed frontend boundary. For a bounded retail route, prove OS-enforced save denial on the selected host before launch and establish a bounded executable path under the existing BIOS-none/no-save authority. Keep v9 Drill Dozer independently deferred before launch until that proof exists. BIOS work, physical qualification, and publication require their own owner decisions. |
| Long term | Evaluate LibFuturo Player and then Playstead reuse through LibFuturo, or continue with the existing Libretro route. | Follow the commercial Libretro checkpoint with a real Gamebloke GBA session in LibFuturo Player once the core and consumer support the same named profile and persistence behavior. Carry forward exact timed input, cycle bounds, raw media, and refusal evidence. Defer adoption, contract extension, and Playstead reuse until the matching consumer route demonstrates the required behavior. |

[v9 prelaunch audit](../../milestones/ws-drill-dozer-startup-route-2026-12-03/v9.0-MILESTONE-AUDIT.md) · [Milestone history](../../MILESTONES.md)

### Phase 38: Close v11.0 Audit Gaps

**Goal:** The v11.0 audit blocker INT-1 and cheap tech debt are closed: the canonical PERF-05 local command runs regardless of unrelated owner edits to AGENTS.md, the verified PERF-04 candidate is landed in tracked source, and receipts and review cover the final driver.
**Requirements**: PERF-04, PERF-05
**Depends on:** Phase 37
**Success Criteria** (what must be TRUE):
  1. `scripts/verify-phase37-fast.sh` passes on the current dirty tree (live AGENTS.md drift no longer refuses it; live hash recorded in the receipt), while perturbing a build-relevant owner file (e.g. CMakeLists.txt) still refuses with owner-overlay-mismatch (negative control). In a clean clone without private/ evidence the route fails fast in seconds with a clear 'private evidence missing, local-only' message (fresh-clone reproducibility is deferred debt).
  2. The route has a seconds-fast preflight that reports missing private evidence or owner-file drift before the long suite.
  3. The Phase 36 candidate patch (digest 9fc42481...) is applied to `src/machine.c` (gbl_preview_advance_to works in place) with a test proving a refused/failed mid-span advance leaves the live machine state unchanged; the full diagnostics-arm CTest passes.
  4. Receipts (fast.json etc.) record the committed driver sha; 37-COMPARISON/37-CI-DISPOSITION digests and PERF-04/05 wording are updated (landed patch, scoped to one host/fixture/core-neutral); 37-REVIEW is refreshed or marked superseded for the final driver.
  5. Commits are path-scoped; the owner's uncommitted files (AGENTS.md, CMakeLists.txt, adapters/libretro, cmake/CheckContract.cmake, contracts/evidence.json, docs/*, tests/gates/contract_case.cmake, tests/inventory/ci.txt, tests/libretro_frontend_test.c) are never staged or reverted.
Deferred (recorded debt): wiring unit tests into CTest/inventory (touches owner-dirty files), receipt validate subcommand, hosted ARM lane run, fresh-clone reproducibility of private/ evidence.
**Plans:** 3/3 plans complete

Plans:
- [x] 38-01-PLAN.md — Narrow the owner-overlay check for live AGENTS.md, add preflight and negative-control tests (wave 1)
- [x] 38-02-PLAN.md — Land the Phase 36 candidate in src/machine.c with a refusal-postcondition test; full diagnostics-arm CTest (wave 2)
- [x] 38-03-PLAN.md — Focused review, regenerate the canonical receipt, update digests, trust note, STATE fix (wave 3)
