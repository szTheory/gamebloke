# Phase 37 Research: Verified Improvement and CI Decision

**Date:** 2026-12-04  
**Scope:** PERF-04 and PERF-05  
**Provenance:** The typed research role was attempted twice but did not produce its artifact. This concise synthesis uses the live in-repo sources cited below and the official GitHub runner documentation returned during the first research pass. No benchmark was run for this research.

## User Constraints

The following locked choices are copied from `37-CONTEXT.md` and constrain the plan:

- Reconstruct the baseline from the validated Phase 35 receipt and effective-source manifest, not from the current working tree. Apply the retained Phase 36 patch to that same reconstructed source and verify both source identities before building.
- Collect fresh unprofiled Release samples for baseline and candidate on the same host, compiler, effective flags, fixture, input, warm-up, work bounds, and `core/neutral` observation mode. Use at least five fresh samples per variant and pair them closely with a balanced order; retain Phase 35's original five-sample receipt as provenance and historical baseline spread.
- Keep builds and source reconstructions in task-owned isolated scratch. Bind each sample to its source/build identity, executable, argv, host and toolchain, guest work, timing interval, and raw observations. Do not use sampled/profiled timings as throughput evidence.
- Treat any apparent gain that falls within the reconstructed baseline's observed variation, or any behavioral mismatch, as unverified. Do not widen the workload or make a second speculative optimization to force a positive result.
- Reuse the strict Phase 35 admission, receipt, replay, and output validators where they cover Phase 37; extend the existing checker only for comparison-specific evidence.
- Require both revisions to agree on fixed guest work and progress, applied logical input, valid-frame semantics, and fresh same-input replay. Compare applicable raw video/audio bytes or digests, frame/sample counts, and delivery outcomes; label a boundary `not applicable` only where the selected `core/neutral` mode does not exercise it.
- Retain the changed-input witness and the genuine insufficient-work negative control through the same correctness gate. A quick callback or successful process exit does not replace guest-work and frame checks.
- Fail visibly on missing, skipped, stale, malformed, or mismatched required samples and reports; do not infer success from an aggregate or a hash alone.
- Make the configured canonical local verification command exercise the admitted benchmark's positive route and correctness negative control, while preserving its existing fast selectors. Keep the comparison collection separately invocable so routine verification does not silently become an unbounded performance matrix.
- Reuse the existing bounded `diagnostics-arm` workflow and its admitted fixture route. Do not add a new CI lane or runtime dependency unless inspection proves the current lane cannot satisfy the locked criteria.
- Report measured guest throughput separately from host setup/configure, build, CTest, and post-processing. Measure and record the recurring critical-path change for the existing lane before choosing a performance gate.
- Run the canonical local path and cheap selector/evidence checks before any longer hosted measurement. Use local workflow replay only when it materially shortens feedback, and record runner differences that limit its evidence.
- Keep deterministic correctness gating regardless of the performance disposition. Characterization is the default until repeated matched measurements on the intended runner show a margin beyond that runner's variation, the recurring critical-path cost is acceptable, and a deliberately slowed run fails the threshold.
- Enable a threshold only when every roadmap prerequisite is evidenced by the actual intended runner and the threshold has a meaningful negative control. Otherwise record the characterization result, the missing prerequisite, and the next evidence needed without claiming a regression gate.
- Keep threshold inputs, mode, runner identity, sample count, and missing/skipped handling explicit so ordinary CI cannot pass by omitting a required measurement.

**Discretion:** Choose the exact paired-run schedule, collection artifacts and summaries; choose direct CTest wiring or a small wrapper while preserving bounded local checks; use `act` only when it materially shortens feedback; keep the threshold disabled when any prerequisite is unproven.

**Deferred:** Broader/gameplay-state workload studies, RetroArch presentation, commercial compatibility, physical hardware, BIOS work, and publication remain out of scope.

## Project Constraints (from AGENTS.md)

- Keep deterministic machine behavior separate from host timing and presentation. The comparison is source-built homebrew evidence for the exact fixture/profile only.
- Use only the pinned `rkanoid-fast-smoke.bin` fixture on `agb` v16, direct-start, BIOS-none, ROM-only, with no save or peripherals. Do not inspect or use owner ROMs, BIOS files, or save files.
- Preserve pre-existing owner-edited files and staging state. Keep generated scratch task-owned, use bounded process groups, and remove task-owned scratch and processes after retaining required evidence.
- Do not add a dependency or CI lane by default. Run the canonical local path and inexpensive deterministic checks before any longer hosted CI run. `act` is best effort and does not replace host-specific qualification.
- Separate guest throughput from setup, configure, build, test, packaging, and post-processing time. Keep missing/skipped evidence visible and fail closed.
- Do not report a throughput, compatibility, hardware-accuracy, or publication claim beyond the exact evidence collected.

## Existing Path and Evidence Findings

| Finding | Evidence | Planning consequence |
|---|---|---|
| Phase 35's receipt selected `core/neutral` and held five samples for that local Release mode. Its measured range was 4.515561–4.654380 FPS (spread 0.138820). | `35-01-SUMMARY.md` lines 95–105; local receipt `private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json` | Preserve this distribution and collect a fresh paired baseline beside the candidate; do not use only a historical or only a single-sample comparison. |
| The retained ARM baseline and Phase 36 candidate each have a single sample. The apparent difference between those two records is unpaired and is not Phase 37 evidence. | `private/phase35-matched-release-baseline/evidence/phase35-arm-single.json`; Phase 36 candidate evidence summarized in `36-01-SUMMARY.md` | Do not promote the existing ARM rows to an improvement or CI-threshold claim. |
| The Phase 36 handoff contains a single-file `src/machine.c` patch, verified source identity, replay and affected-boundary results. It explicitly defers the unprofiled throughput comparison to Phase 37. | `36-01-SUMMARY.md`; `36-CANDIDATE.json`; ignored `private/phase36-sampled-bottleneck/evidence/candidate/candidate.patch` | Reconstruct the receipt-bound base and apply the exact patch; verify both fingerprints before measuring. |
| The admitted CTest route registers `homebrew.rkanoid.gameplay` for the ARM diagnostics group and its CMake gate invokes the Phase 35 benchmark. | `CMakeLists.txt` lines 708–725, especially the literal `NAME homebrew.rkanoid.gameplay`; `tests/gates/homebrew_rkanoid.cmake` lines 497–541 | Extend/reuse this route rather than introducing a second fixture admission path. |
| The ARM gate defaults to one sample, permits one or five, and reports a positive sample plus `short-work=invalid-guest-work`. | `tests/gates/homebrew_rkanoid.cmake` lines 505–539, including literal `set(phase35_samples 1)` and `phase35: arm characterization ... short-work=invalid-guest-work` | Keep routine CI bounded. A correctness refusal control is already available; a slowdown control is required only if a performance threshold is proposed. |
| The current diagnostics workflow invokes `cmake --workflow --preset diagnostics-arm`; CI has Ubuntu 26.04 x64 and macOS 26 arm64 runner entries. | `.github/workflows/ci.yml` lines 155–197, including literal `run: cmake --workflow --preset diagnostics-arm`; `CMakePresets.json` lines 44–62 | The existing workflow covers different host/compiler classes. A threshold must be tied to one intended runner and cannot be shared across the matrix without matched runner-specific evidence. |
| The current configured canonical local command is `sh scripts/verify-phase12-fast.sh`; that script validates a `ci` or `asan` build and exact Phase 12 selectors but does not run the admitted fixture benchmark. | `.planning/config.json` line 56; `scripts/verify-phase12-fast.sh` lines 1–7, 40–50, 64–139 | Add bounded benchmark/control coverage to the canonical command or its explicit wrapper; preserve current exact-selection behavior. |
| The original Phase 35 canonical run separately recorded 1.813 s configure, 0.278 s build, and 58.161 s ARM CTest/oracle time; its outer collection duration was unavailable. | `35-01-SUMMARY.md` lines 103–105 | Do not reconstruct absent wall-clock timing. Measure new phases separately and compare the lane's actual recurring critical path. |

### Hosted runner limits

- GitHub documents `ubuntu-26.04` as an Ubuntu x64 hosted runner and `macos-26` as an arm64 Apple Silicon hosted runner. The current workflow's diagnostics matrix uses both labels. [GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)
- Standard hosted runners start a new VM per job, and runner images are updated regularly. The workflow run's setup log records the actual image details. These documents do not promise benchmark-repeatability or a stable Ubuntu CPU model. [Runner images and logs](https://docs.github.com/en/enterprise-cloud@latest/actions/concepts/runners/github-hosted-runners)
- Runner context fields such as `runner.os` and `runner.arch` can bind evidence to a host class, but they do not make separate VMs or image revisions the same performance environment. [GitHub Actions contexts](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts)

**Inference:** Current CI's one-sample-per-job, multi-host matrix can characterize the route and expose correctness failures, but it does not establish a shared speed threshold. A runner-specific threshold would need repeated matched evidence, a version/image capture, a slow-run control, and measured recurring cost on that exact lane.

## Recommended Plan Structure

1. Add a fail-closed comparison command beside `phase35_benchmark.py`. It should validate the Phase 35 receipt and Phase 36 candidate handoff; create base and candidate source snapshots in a task-owned `gamebloke-phase37-*` temp root; reconstruct the base, apply the exact patch, verify digests, and run fresh unprofiled Release samples in balanced pairs. Preserve the original receipt, fresh baseline, candidate results, per-sample records, and separate setup/build/collection/checking durations. Refuse before launch on source, fixture, profile, toolchain, or candidate mismatch.
2. Extend the existing comparison checker with equivalent guest-work, input, valid-frame, fresh replay, applicable media/delivery, changed-input, insufficient-work, and missing/skipped/malformed controls. Run the exact same oracle on both variants and keep raw evidence in ignored local storage with tracked sanitized summaries and digests.
3. Wire the single-sample admitted ARM route and real invalid-work control into the configured canonical local command while preserving its current exact-selection checks. Reuse the existing `diagnostics-arm` preset and workflow. Run cheap selectors first, then one bounded positive/negative route; keep the multi-sample Release comparison separately invoked.
4. Measure the updated workflow's real critical path by setup/configure, build, CTest, and post-processing; report guest throughput separately. Use `act` only if it can materially exercise this workflow, record the host/container limitations, and do not imply hosted runner qualification from it.
5. Default the CI result to correctness plus characterization. Leave the speed threshold disabled unless a specified single runner has repeated matched samples beyond its observed spread, acceptable recurring cost, and a deliberately slowed run that fails. If any evidence is missing, preserve the gate and explicitly report why PERF-04 or the threshold prerequisite remains pending.

## Pitfalls

- The original Phase 35 local receipt, the one-sample ARM baseline, and the one-sample candidate sample are different evidence sets; do not combine their medians or infer a paired gain.
- Phase 35's known local core range is a historical reference, not a substitute for a fresh baseline collected beside the Phase 37 candidate.
- `diagnostics-arm` is a build preset, not a single immutable host. Keep Ubuntu x64/GCC and macOS arm64/AppleClang observations separate.
- A callback count, process exit, valid frame, or matching output hash alone is not proof of equal guest work or correctness; preserve the semantic and replay assertions.
- CI wall time must not be attributed to emulator throughput, and an unavailable old outer timing must remain unavailable.
- A speed threshold that lacks same-runner repeats or a failing slowdown control can create a noisy or vacuous gate. Keep characterization when its prerequisites are unproven.

## Dependencies

No new library or runtime dependency is needed. Existing CMake, CTest, Python standard library, toolchain lock, receipt validators, and GitHub workflow are sufficient.

## Verification Direction

Before benchmarking, run static preflight and candidate/receipt self-tests. Then run the matched fresh Release comparison and inspect every sample and replay. Run exact local CTest selection and the canonical local command with visible positive and invalid-work rows. Validate a meaningful mutation/short-work control. Run the bounded workflow locally or via supported `act` only after local cheap checks; before hosted CI, capture the same workflow's local critical-path baseline. Keep speed-threshold tests separate and enable them only after runner-specific repeated data and a deliberate slowdown refusal.

## Package Legitimacy Audit

No packages are proposed, so no package-legitimacy check applies.

## Code Examples

No new API or external tool syntax is required. The existing checked route is the exact CTest name `homebrew.rkanoid.gameplay` and the existing workflow step is `cmake --workflow --preset diagnostics-arm` (sources: `CMakeLists.txt:718`, `.github/workflows/ci.yml:197`). The planner should preserve these existing selectors and command values rather than inventing a second route.

## Unresolved Evidence

- No fresh Phase 37 baseline/candidate pair has been collected yet; the old single ARM rows are not paired performance evidence.
- The precise CI runner on which a future threshold might be useful is not selected or qualified. Existing matrix data cannot support a runner-independent threshold.
- Hosted runner image and CPU details vary by run; capture the actual workflow run's environment if hosted threshold evidence is pursued.

## RESEARCH COMPLETE
