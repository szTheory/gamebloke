# Project Retrospective

*A living document updated after each milestone. Lessons feed forward into future planning.*

## Milestone: v1.0 — Evidence Spine

**Closeout:** Completed with carried evidence gaps on 2026-11-15; no software release claimed.
**Phases:** 5 of 6 complete | **Plans:** 68 of 71 recorded complete | **Sessions:** not reliably recorded

### What Was Built
- Canonical CI and local verification, fixture provenance, result contracts, and negative controls.
- A portable C17 core, timing-bearing bus, safe content loader, ARM7TDMI runner, and original diagnostics.
- Determinism and source-bound fixture paths, with the Phase 6 audit identifying the remaining evidence boundaries.

### What Worked
- Keeping local observations, hosted evidence, guest outcomes, and claims distinct made the closeout gaps explicit.
- Cheap policy checks and focused test selection helped expose workflow errors before longer suites.
- Archiving the phase artifacts and audit preserves the full rationale for the carryovers.

### What Was Inefficient
- Phase 6 reached its closeout checkpoint before source-bound ARM/Thumb results and hosted Linux x64 evidence were complete.
- Generated milestone summaries used “shipped” wording that needed correction to match the incomplete phase evidence.

### Patterns Established
- A stop before a source-bound observation remains `GUEST_STOP`; it cannot become a pass by inference.
- A local architecture/compiler result does not substitute for a separately required hosted x64 result.
- Event-boundary and test-selection checks belong before long suites.

### Key Lessons
1. Bind a guest verdict to the exact source evaluator and result register before treating zero as success.
2. Carry missing evidence forward by requirement ID and keep it visibly open in every milestone summary.
3. Before building timers, resolve how bus accesses advance machine time; a one-cycle placeholder can make timer results look more precise than they are.

### Cost Observations
- Model mix and session count: not reliably recorded.
- No hosted x64 run or publication was performed for Phase 6 closeout.

---

## Milestone: v2.0 — Time, Interrupts, DMA, First Pixels

**Closeout:** Completed 2026-11-19; no software release claimed.
**Phases:** 4 complete | **Plans:** 33 | **Tasks:** 63 | **Requirements:** 13/13 verified

### What Was Built
- One deterministic machine clock now coordinates timers, interrupts, HALT, logical input, DMA, PPU events, and CPU/bus timing observations.
- The core produces raw mode-3 frames and runs an original BIOS-free Playable 0 diagnostic guest through a real Libretro module.
- A dependency-free terminal host provides visible output and live controls. The owner ran it and accepted this scoped demo after managed macOS policy denied RetroArch launch.
- Current phase verification, security, fast-path, and cross-phase integration evidence was refreshed and archived.

### What Worked
- Cheap deterministic selection and fixture checks before longer suites caught setup and selection errors early.
- The owner judgment used the actual running guest, making the acceptance decision concrete. A markdown review file alone would not have answered whether the demo behaved as expected.
- Timing-model limits, unresolved DMA/PPU disputes, and local-only rights limits stayed visible in the runtime evidence and milestone record.

### What Was Inefficient
- Generated phase summaries and verification state needed reconciliation after final UAT and evidence refresh; the auto-generated milestone list initially still said G6 was pending.
- An installed RetroArch launch was blocked by managed macOS policy, so the planned host trial needed a terminal fallback. The fallback supplied useful behavior evidence, but remains downsampled and below real time.

### Patterns Established
- Keep semantic guest progress, elapsed machine time, device requests, CPU effects, raw video, and host presentation as separate observations.
- Repeatable output and agreement with another emulator remain weaker evidence than an independent hardware-backed oracle.
- Show an owner the runnable artifact for subjective acceptance, and write the accepted scope and exclusions beside the result.
- Preserve disputed or unmodeled hardware behavior as an explicit limit when a project model is useful for deterministic development.

### Key Lessons
1. Validate generated closeout summaries against the final UAT and verification reports before archiving; phase-time status can become stale after the last refresh.
2. Keep a dependency-free local host available as a practical fallback when managed desktop policy blocks an installed frontend.
3. A successful local demo is a product-scope judgment, not evidence of retail compatibility, hardware timing, physical-controller behavior, or redistribution rights.

### Cost Observations
- Model mix and session count: not reliably recorded.
- The terminal host introduced no runtime dependency. Exact aggregate test/runtime cost is available in phase evidence, not summarized here.

---

## Milestone: v3.0 — PPU Modes and Composition

**Closeout:** Completed 2026-11-21; local milestone archive and tag only, no software release or hardware qualification claimed.
**Phases:** 5 complete | **Plans:** 40 | **Tasks:** 76 | **Requirements:** 18/18 verified

### What Was Built
- A deterministic raw-video software model for modes 0–5, with text, affine, and bitmap backgrounds, regular and affine OBJ, shared priorities, windows, color effects, mosaic, and forced blank.
- Capability and output metadata through the `agb` profile and production runner, plus bounded CPU/DMA scene evidence over canonical video memory.
- An explicit project access policy that retains current VRAM, palette RAM, and OAM bus behavior without adding PPU stalls or access denial.
- Semantic pixel expectations and integration evidence through the shared machine clock and canonical runner. Hardware qualification remains UNKNOWN; HBlank, DMA-latch, and within-line visibility disputes remain open.

### What Worked
- Feature-level semantic vectors caught wrong colors and coordinates directly; deterministic hashes remained supplemental repeatability evidence.
- Exact, cheap selector and consistency checks ran ahead of long suites and provided useful failure signals before spending time on the full workflow.
- Cross-phase integration followed the actual data path from CPU/DMA and canonical memory through row capture, composition, raw frames, and runner metadata.
- The final canonical local workflow passed without duplicate configure/build work. Its measured critical path was about 19 minutes, with no evidence that changing the two-worker test setting would safely reduce it.

### What Was Inefficient
- A final-run preflight initially exposed an absolute-path assumption; resolving it before the full canonical workflow avoided spending the long suite on a known setup failure.
- An independent production-accounting review found a mismatch in observed wait/DMA cycle reconciliation. The implementation and focused controls were corrected before the final canonical run.
- Two-worker CTest remained the supported setting. No coverage-preserving speedup was evidenced, so no speculative concurrency, cache, or dependency was added.

### Patterns Established
- Compare production behavior against semantic expected pixels and machine-time observations; matching hashes establish repeatability only.
- Keep selected software policies separate from hardware facts, and carry unresolved timing disputes and unknown qualification into every closeout summary.
- Keep capability metadata synchronized across profile and runner boundaries, with integration checks that detect drift.
- Preserve existing access costs and behavior when the evidence does not support introducing a new restriction or stall.

### Key Lessons
1. Validate cycle totals across internal work, observed waits, DMA pause accounting, and elapsed machine time; each subtotal needs an independent failure control.
2. Run path, selection, identity, and documentation hygiene checks before the expensive suite, then measure the full CI critical path after each run.
3. Retain complete passing coverage and negative controls; only shorten future runs when measured evidence identifies duplicate work or a safe, distinct gate.
4. A deterministic software model is a useful implementation result, but it does not settle hardware timing, rights, or broad compatibility.

### Cost Observations
- Final canonical local workflow: 1,159.66 seconds overall; CTest accounted for 1,151.66 seconds. 1,238 checks ran and passed; one permitted owner-local signature check was skipped because its local input was not configured.
- No hosted CI rerun, `act`, Docker lane, software release, or publication occurred for this closeout. The slowest tests and measured cost are detailed in the archived phase evidence.
- Model mix and session count: not reliably recorded.

---

## Milestone: v4.0 — Audio

**Closeout:** Completed locally 2026-11-23; planning archive only. No software release, hosted CI run, publication, or hardware qualification claimed.
**Phases:** 4 complete | **Plans:** 17 | **Tasks:** 42 | **Requirements:** 13/13 verified

### What Was Built
- Guest-time PSG channels 1–4 and Direct Sound FIFO A/B now share the canonical machine clock, timers, and DMA arbitration.
- The machine produces deterministic six-source pre-PWM stereo S16LE on a fixed reset-aligned 512-cycle grid.
- The production runner captures bounded audio transactionally and keeps guest, capture, and artifact states separate.
- A source-bound BIOS-free diagnostic verifies literal PCM and guest progress in a local-only lane; redistribution remains unknown.

### What Worked
- Exact selectors, profile/result checks, and fixture-exclusion controls ran before the final 19m47s canonical workflow.
- The independent integration pass followed actual bus, timer, FIFO, DMA, mixer, runner, and fixture paths and found all five required flows wired.
- Independent source and security reviews caught a destination replacement race; descriptor-relative cleanup and exclusive publication were fixed and re-audited before final verification.
- The focused Docker Linux audio lane found a GCC 15 portability warning and missing fixture prerequisites before the full canonical run. The named container and temporary source snapshot were removed, while the pinned base image was kept as a reusable cache.

### What Was Inefficient
- Initial Linux lane runs failed on an affine sign-conversion warning and missing build prerequisites. The targeted fixes made the lane self-contained and gave it a generated synthetic CLI fixture, avoiding an ARM toolchain dependency.
- The final canonical run spent 1,176.23 of 1,187.20 seconds in CTest. Five longest controls covered distinct mutation paths, so no coverage-preserving reduction or worker-count change was justified from one run.
- The initial phase review had an artifact-doc mismatch for the literal model ID and sanitizer/local-guest evidence predating the last security fix. Both were resolved with a documentation edit and focused reruns before final verification.

### Patterns Established
- Keep a short, documented platform lane for compiler- and OS-specific file-publication behavior, using generated fixtures and exact resource ownership.
- Name Docker containers with project/task identity, remove only the created container ID and temporary snapshot, and record reusable images explicitly.
- Record critical-path time after every CI run, preserve distinct negative controls, and refresh only evidence affected by a source change.
- Keep CI/release efficiency guidance in both `.planning/PROJECT.md` and the developer-facing `docs/verify.md`.

### Key Lessons
1. Run cheap policy, manifest, inventory, and source-consistency checks before expensive suites; they provide earlier failure signals without weakening acceptance.
2. Re-run focused sanitizer and guest evidence when a reviewed fix changes the code path they exercise, even when the canonical suite is green.
3. Change concurrency only when runner-representative timing shows a safe improvement; distinct long mutation checks remain part of passing coverage.
4. Local fixture authorization does not imply redistribution or publication rights; keep the local lane and external gates explicit.

### Cost Observations
- Final native canonical workflow: 1,187.20 seconds end-to-end; CTest was 1,176.23 seconds (99.1%). 547 tests ran, 726 declared skips were reconciled, and zero failed.
- Pinned Docker `runner-audio` lane: about 32 seconds after 24 seconds setup. The task container and source snapshot were removed; the pinned Ubuntu 26.04 base image was retained for reuse.
- ASan/UBSan refresh passed 14/14 in 10.72 seconds; the final local guest passed 1/1 in 18.75 seconds. No hosted run or `act` run applied.
- Model mix and session count: not reliably recorded.

---

## Milestone: v5.0 — Deterministic Core API and Installed Consumer Proof

**Closeout:** Completed locally 2026-11-24; no software release or hardware qualification claimed. The audit retains one non-blocking relocated-consumer evidence limit, and one verification gap from v1.0 remains acknowledged from its earlier close.
**Phases:** 2 complete | **Plans:** 3 | **Tasks:** 7 | **Requirements:** 9/9 verified

### What Was Built
- A versioned opaque C API over the one canonical machine, with sized extensible structs, caller allocation callbacks, bounded advancement, caller-owned raw media, and documented refusal behavior.
- An installable static API component and a relocated public-only C consumer that checks guest semantics, timed input, literal BGR555LE video, and pre-PWM S16LE audio.
- Failure-atomic refusal and clean retry checks, plus a LibFuturo fit report tied to current consumer measurements and read-only source identities.

### What Worked
- The installed consumer made the public boundary and its exact evidence claims observable without access to private machine structures.
- Literal guest and media assertions stayed independent from hashes, and refusal tests compared corrected retries against clean references.
- The final canonical workflow passed through `ci-post` with 551 tests passed, 726 explicitly allowed skips, and zero failures. A prior hygiene failure from absolute local paths was repaired and kept as historical evidence.
- The fit evaluation identified timing and caller-selected cycle-budget gaps against the real consumer before any dependency or contract change.

### What Was Inefficient
- The first canonical workflow attempt stopped at the historical-path hygiene check and required a focused repair followed by a full rerun.
- The inherited fast regression exceeded its original 600-second limit without a failing test; its one authorized longer retry completed the Phase 7–11 closure and exact Phase 12 selectors in 279 seconds.
- Verification fingerprints and milestone audit records needed refreshing after the validation metadata was reconciled. No implementation files changed for that refresh.

### Patterns Established
- Keep public ABI evolution and allocation policy explicit at the C boundary while retaining one canonical machine implementation.
- Pair API status, guest verdict, stop outcome, and media validity as separate observations.
- Bind consumer and integration claims to exact local artifacts and source identities; keep fixture permission local and hardware qualification unknown.

### Key Lessons
1. Evaluate integration contracts through a real consumer; similar names for frames, input, or capacity do not prove equivalent timing and work limits.
2. Use independent semantic guest checks and literal output expectations; hashes establish identity or repeatability only.
3. Keep accepted evidence limits visible: Phase 20 covers reset, unload, and unsupported-request refusal, while the relocated Phase 21 consumer does not repeat those cases.
4. A measured fit report can justify deferring a dependency or contract change without treating that decision as permanent.

### Cost Observations
- The final canonical workflow took 2,986 seconds in CTest plus 3.8 seconds configure and 0.47 seconds for the `ci-post` inventory; 551 checks passed, 726 allowed skips were accounted for, and none failed.
- The relocated-consumer negative-control check took 20 seconds. The inherited regression retry took 279 seconds.
- Model mix and session count were not reliably recorded. No hosted run, release, or publication occurred.

---

## Milestone: v6.0 — Public API Host Session Readiness

**Closeout:** Completed locally 2026-11-25; the integration PR merged and required hosted CI passed on 2026-11-26. No software release or hardware qualification claimed.
**Phases:** 2 complete | **Plans:** 3 | **Tasks:** 7 | **Requirements:** 6/6 verified

### What Was Built
- A fixture-free preflight checks the archived Phase 21 witness metadata before fixture setup.
- A relocated C17 consumer verifies a bounded public API session, guest progress, literal raw A/V, refusal-safe retry, and teardown.
- A source-cited report records LibFuturo fit against one exact Playstead snapshot and preserves unsupported behavior as unknown.

### What Worked
- The relocated consumer exercised the installed boundary without reaching into private machine structures.
- The report tied fit claims to a fixed source snapshot, making later checkout drift visible.
- Both required end-to-end flows and hosted CI passed after the follow-up fixes.

### What Was Inefficient
- Hosted macOS jobs hit time limits and required follow-up CI fixes before the final required run passed.
- The local closeout did not have a separate retrospective entry until this milestone; details remain in the archived v6.0 evidence.

### Patterns Established
- Keep a relocated consumer separate from internal unit tests when validating a public installation boundary.
- Bind integration reports to exact source identities and keep a historical result distinct from the live checkout.
- A GSD milestone closeout and a software release are separate events.

### Key Lessons
1. Test installed behavior through the installed artifact and consumer, not only through internal calls.
2. Keep product-fit observations tied to the exact source snapshot they describe.
3. Preserve local verification and hosted qualification as separate evidence.

### Cost Observations
- The archived canonical workflow selected 1,277 checks: 551 ran and 726 were explicitly skipped for the absent optional toolchain. The audit records zero failures.
- Model mix and session count were not reliably recorded.

---

## Milestone: v7.0 — Retail Route Triage and Diagnostic Libretro Foundation

**Closeout:** Completed locally 2026-11-30 after the owner-approved scope revision. No commercial gameplay, software release, or hardware qualification claimed.
**Phases:** 2 complete | **Plans:** 4 | **Tasks:** 9 | **Requirements:** 6/6 satisfied

### What Was Built
- A local admission and bounded-runner path binds permitted candidate roles, exact inputs, and result evidence before execution.
- Route and independent scene policies separate a confirmed first blocker from a claim of playable progress.
- A generated diagnostic and dynamic consumer verify lifecycle, input, video, and audio through the real Libretro module.
- The milestone audit checks both phase paths, all six requirements, and Nyquist validation.

### What Worked
- Diagnostic Libretro work proceeded independently while the retail route stayed stopped.
- Generated controls exercised role binding, stale evidence rejection, route policy, and safe handoff without using a game.
- The final canonical local CMake workflow passed with 551 tests run, 726 allowed skips, and no failures; 30 Phase 24 generated-only controls also passed.

### What Was Inefficient
- The primary route stopped at a BIOS-dependent SWI, and no accessible first-party per-call reference was found. The alternate had no verified endpoint, so the expected gameplay deliverable could not proceed under the existing authority.
- An early discovery step crossed the approved three-role boundary by listing filenames under private subdirectories and reading header metadata from additional direct `.gba` files. No subdirectory contents were opened, and those extra files were not hashed or run. The incident is recorded in the archived Phase 24 review and validation reports.
- The first canonical workflow attempt found task-created Python bytecode caches during the hygiene check; removing those exact caches allowed the full rerun to pass.

### Patterns Established
- Keep local permission separate from identity hashes, and bind each role to its own expected image metadata and private receipt.
- Revalidate saved refusal and route evidence before using it to unlock later work.
- Test the real Libretro ABI with a generated diagnostic when the commercial route is not ready.
- A scope boundary mistake must be reported and recorded; it does not grant wider access.

### Key Lessons
1. Stop at the first evidenced prerequisite when the next action would need new authority; do not invent a handler or claim a later game checkpoint.
2. Keep exact-path and extension restrictions at discovery time; never broaden authorized local content access through recursive listing.
3. Separate the GSD milestone number from a software release and keep rights, host, and playability gates visible.

### Cost Observations
- Final canonical local workflow: 551 tests ran, 726 declared skips, and zero failures. The generated Phase 24 controls passed 30/30.
- No hosted CI/CD, public release, game replay, BIOS use, or hardware check was part of this closeout refresh.
- Model mix and session count were not reliably recorded.

---

## Milestone: v10.0 — OSS and Homebrew Compatibility Ladder

**Closeout:** Completed 2026-12-02 as an internal workstream milestone; no software release.
**Phases:** 4 complete | **Plans:** 4 | **Tasks:** 6 | **Requirements:** 6/6 verified

### What Was Built
- An admitted source-built modern rkanoid route with bounded input-to-frame and replay evidence in the existing ARM diagnostics lane.
- Source-reviewed decisions that defer Solar Guard and Ghost Capture with their exact build, rights, save-access, and reopening conditions.
- A no-case decision for the external test candidate, followed by a measured value assessment that justifies no additional fixture or CI job.

### What Worked
- Fixture admission and profile constraints were checked before adding another candidate.
- The stopping rule included both distinct evidence and recurring CI cost, making the no-case outcome actionable.
- Independent phase verification and a final integration pass preserved clear handoffs between evidence decisions.

### What Was Inefficient
- The Phase 33 summary still described its independent handoff as pending after the handoff had completed. The final integration audit caught this; the summary and verifier were reconciled before closeout. Add the handoff status check to the phase-to-phase review so this mismatch is found earlier.

### Patterns Established
- A refusal, deferral, or incomplete route contributes zero fixture passes.
- A candidate needs a distinct observable behavior, accepted provenance, and a measured recurring-cost case before promotion to CI.
- Compatibility claims stay bound to the exact profile and observed result; this milestone makes no estimate of the commercial compatibility gap.

### Key Lessons
1. Resolve source, rights, build, profile, and persistence prerequisites before running or promoting a candidate.
2. Use a negative control and semantic guest witness when claiming behavior; deterministic hashes establish repeatability only.
3. Reconcile summary handoff status with the final verification report during integration review.

### Cost Observations
- Model mix and session count were not recorded.
- The workstream state records 49 minutes of GSD plan execution time; this is not emulator, CI, or hosted wait time.
- No additional fixture or CI lane was justified by the measured evidence and cost recorded in the assessment.

---

## Milestone: v11.0 — GBA Runtime Performance

**Shipped:** 2026-12-05
**Phases:** 4 | **Plans:** 7

### What Was Built
- A source-bound Release receipt comparing five fixed-work modes, handing Phase 36 a verified core/neutral replay and measurement window.
- A symbolized sampling profile identified the external copy leaf; a bounded in-place preview candidate raised median FPS 4.307 to 7.457 (one host, `rkanoid-fast-smoke`, core/neutral) and is landed in `src/machine.c` with refusal-postcondition tests.
- A canonical local route and ARM CI lane with a characterization-only CI disposition (no speed threshold).

### What Worked
- Digest-bound receipts made every claim re-checkable; the milestone audit's integration pass caught a real broken route that per-phase verification missed.
- Fan-out research with adversarial lenses converged quickly on a small, scoped gap-closure phase.

### What Was Inefficient
- The canonical route was coupled to byte-exact uncommitted owner files (INT-1), and the improvement was left as a scratch-only gitignored patch until Phase 38.
- Receipts were produced from an uncommitted driver; review predated the final driver commit.

### Patterns Established
- Narrow live-tree guards to build-relevant files and record excluded live hashes in the receipt; keep negative controls.
- Never archive phase directories that tracked gate scripts read by fixed path.

### Key Lessons
- Run the audit's integration check before declaring a perf route "canonical"; commit the driver before generating receipts.
- Evidence under gitignored `private/` is locally verifiable only; a fresh clone should fail fast with a clear message.

### Cost Observations
- Model mix and session count were not recorded.

## Milestone: v12.0 — Arkanoid Gameplay Witness

**Shipped:** 2026-12-05
**Phases:** 3 | **Plans:** 11

### What Was Built
- Gate hardening: Python gate unit tests registered in CTest and the CI inventory, receipt `validate` subcommands, and a fresh-clone refusal (`private-evidence-missing`).
- A source-grounded menu-to-gameplay witness for the patched Arkanoid fixture (IWRAM block table and return-address witnesses), with no-input, wrong-input, jitter and replay controls and six negatives.
- A matched-pair in-game measurement (six ABBA pairs, guest-work equality, capture separation) bound to the witness, with a stop-reason recorder and an owner-decision exit for BIOS-none SWI/IRQ stops (none met).

### What Worked
- Direct state oracles plus paired negative controls caught real defects (vacuous tests, hollow receipts) in review before merge.
- Calibrating timeouts as hang detectors (about 1.5x observed maximum, job budget above the lane cap) turned a marginal red CI into a stable one; the fix landed as its own PR.
- Pre-applying plan-checker lessons (hygiene patterns, baseline notation, one vocabulary block) cut Phase 41 planning to one revision round.

### What Was Inefficient
- A receipt is bound to the script digest, so each later edit to the measurement script invalidated the previous receipt and forced a re-measure.
- Exporting `GSD_WS` once replaced tracked symlinks; handlers must get `--ws=` as an argument.
- PR titles need Conventional Commit form; the first Phase 41 PR failed `title` for that alone.

### Patterns Established
- Hang-detector timeouts: about 1.5x observed maximum, job budget above lane cap, recalibrate on runner image change, no retry-on-test-failure.
- Local-only measurement evidence under ignored `private/` with a validator and a hermetic unit test in hosted CI.
- A BIOS-none stop is an owner decision with a distinct exit code and decision file, never a workaround.

### Key Lessons
1. Verify a plan against hosted history (observed maxima) before trusting a hand-set cap.
2. Bind measured workload to the semantic witness (digest cross-check) so an "in-game" label cannot drift.
3. Keep measured numbers in dated tables that cite a validating receipt.

### Cost Observations
- Model mix and session count were not recorded.

## Milestone: v13.0 — Session Measurement and In-Game Throughput

**Shipped:** 2026-12-06
**Phases:** 3 | **Plans:** 28

### What Was Built
- A headless Libretro session consumer, JSON report and oracle-backed validator with stalled, throttled, sink-starved and corrupted-image controls, and docs that state the slower-than-real-time behavior without a playability or audio claim.
- An in-game profile harness (three bound captures), a decision record that promoted two leaves above the 20 percent bar, and two bounded fixes with identical guest work (6 of 6 matched pairs each, medians 33.07 and 52.16 percent, scoped to this fixture and host class).
- A local owner-authorized Golden Sun trace under host-enforced save denial that names the first stop (Thumb SWI 0x0b), and an owner-pending G4 options note with no BIOS or HLE code.

### What Worked
- Profiling the real workload first showed copy and zero work, not emulation logic, was the cost; promote-or-stop against a fixed bar kept the fixes bounded.
- Recording the first stop as separate observations (loader, stop, frame, presentation) turned an owner-reported black screen into a decision input.
- Review rounds with paired mutation controls caught real defects in every phase before merge.

### What Was Inefficient
- Fixture fetches from a single host time out intermittently and produced transient red runs.
- STATE.md body drifted (stale progress and next steps) because `state advance-plan` reported `plan_position_unreadable`; it was hand-fixed at close.
- Phase 42 VALIDATION.md was never reconciled by validate-phase.

### Patterns Established
- Local-only evidence, validator and hermetic unit test in CI; owner-pending decision notes marked `blocking-human`.
- One bounded change per promoted leaf, kept only on equal guest work and a verified matched-pair gain.

### Key Lessons
1. Profile the actual in-game workload before optimizing; the largest leaves were allocator-level copies, not guest logic.
2. A black screen is an observation; name the first stop before choosing BIOS, HLE or hardware work.
3. Hand-reconcile STATE.md when a state verb fails, and run validate-phase before the audit.

### Cost Observations
- Model mix and session count were not recorded.

---

## Milestone: v14.0 — BIOS-Less Service Path

**Shipped:** 2026-12-09
**Phases:** 5 | **Plans:** 15 | **Tasks:** 23

### What Was Built
- A tracked G4 S1 authorization and secondary-source-qualified SWI 0x0B identity record.
- A closed `hle:cpuset` registry, an opt-in `agb-hle` profile (lineage v1 / contract v16), and profile-driven `bios_provider`.
- Decode-time ARM/Thumb HLE dispatch, the full CpuSet copy/fill/guard/register/cycle policy, and two named stops.
- An owned synthetic HLE ROM, install/relocation proof, an evidence manifest, and fresh-process determinism.
- One local/private Golden Sun replay that advanced past SWI 0x0B to `no-bios-irq` at 198,573 cycles.

### What Worked
- Treating the profile/registry as the single authority and keeping the grammar registry-unaware made the refusal controls small and provable.
- Generated owned fixtures and hermetic gates kept public CI free of private content.
- Separating the timeout recalibration into its own PR kept HLE behavior reviewable on its own.

### What Was Inefficient
- Several plan-checker passes were spent on mechanical notation/inventory issues that a tighter plan template would have avoided.
- The Phase 45 inventory insertion broke a Phase 44 neighbor canary and the Phase 45 plans embedded absolute home paths; both were caught late and repaired in Phase 46.
- A provider rate limit interrupted one executor after its implementation commits; the orchestrator had to reconcile the SUMMARY.

### Patterns Established
- Contract → profile → runner mask → core dispatch → result claim is one traceable chain with a gate at each boundary.
- Evidence manifests list the exact CI check ids and are reconciled in both directions against the inventory.
- Local/private commercial evidence is a sanitized tracked record plus ignored private result/trace, with a gate that refuses digests and private paths.

### Key Lessons
- Do not insert inventory rows without updating neighbor canaries and hygiene expectations in the same change.
- Keep planning artifacts free of absolute host paths; use repo-relative or `~` forms.
- When a subagent is interrupted, reconcile on-disk commits and verified tests before re-dispatching.

---

## Owner-Supplied Cross-Project Advice — 2026-12-09

**Provenance:** owner-supplied cross-project advice dated 2026-12-09, from a
read-only meta-analysis of sibling emulator projects (their planning records,
docs and git history; nothing was built or run). Verified against this
repository on 2026-12-09 by six read-only lenses: tests/oracles, process cost,
visible result, libfuturo fit, repository hygiene, and performance. This is the
distilled, verified result; the source text is not reproduced here.

**Checked:** current tree, tests, CI inventory, pins, git history, planning
records, the public `gbl_v1_*` API, and the libfuturo public header (its
SHA-256 matched the archived fit record). **Not checked:** sibling-project
claims about other emulators, the owner's subjective play observations, and
private evidence behind them.

### Adopted

| Takeaway | Evidence here | Action |
|---|---|---|
| End every milestone with a human-visible result. | The RetroArch core renders 240x160 frames and plays audio, but the v12-v14 end-of-milestone artifacts are headless JSON/trace only; no tracked png/wav/mp4. The owner's only sensory evidence is the v8 diagnostic marker and tone. | Make the next milestone exit on a real host session (valid frame, input response), not only headless output. |
| Add an external-oracle lane at the seams. | 729/737 manifest rows are project-authored; jsmolka is pinned (`pins.txt:16-18`) but local-only (`scripts/run-local-cpu-suites.sh:49-57`) and never gates CI. | Run jsmolka locally and report pass counts; keep the self-authored gates for privacy and evidence. |
| Batch HLE instead of one service per milestone. | The next Golden Sun stop is `no-bios-irq` (PC 0x08006866, 198,573 cycles), outside the `cpuset` subset; no IRQ service exists. | Next HLE phase covers the IRQ trampoline plus common SWIs (VBlankIntrWait/IntrWait, Halt, CpuFastSet) with semantic and refusal controls. |
| Treat performance as a human correctness bar; set the target as an owner decision. | ~7 FPS against 59.7 Hz (0.10-0.13x); no real-time target and no speed gate. The measured bottleneck is `_platform_memmove`/`__bzero` in the per-operation time-preview copy/zero path (`docs/verification.md:610-760`), not CPU decode. | Add a post-fix re-profile and a hosted-variance study before any gate; ask the owner for the target. |
| Add process brakes against ceremony. | v14.0 was 58.2% planning-only commits; gate/verification code is ~87k lines against ~17.6k source lines; `runner_test.c` is 6,510 lines; two plan-creation commits per phase. | Cap new planning-document gates; require a behavior test with each new gate; keep STATE short; stop adding prerequisite plans for bookkeeping. |
| Fix stale live state. | STATE says "Current focus: Phase 46" and "No plans completed yet"; PROJECT says the latest milestone is v10.0 and v14 Phase 45 is gated; ROADMAP says shipped while PR #27 is open; the branch says phase-46. | Correct the live records; distinguish "complete/archived" from "merged". |
| Push and merge branches; prune. | Local `main` is 43 commits ahead of origin/main; 30 local branches; a 22 GB build directory; a prunable `/tmp` worktree. | Merge PR #27 and #26, reset local main to origin/main, prune stale branches/worktree/build. |
| Prototype a thin libfuturo adapter. | No adapter exists. libfuturo has no 16-bit video format and samples one input mask at advance start; Gamebloke exposes BGR555_LE video and a cycle-stamped input timeline. | Host-side shim for the no-BIOS diagnostic with BGR555 to RGB24; validate against archived Phase 21 proof bytes; file extension requests only with owner approval. |

### Adapted

- "Set a real-time target before more correctness" becomes measure and set the
  target in parallel. The immediate visible blocker is the `no-bios-irq` stop,
  not throughput; the earlier "do not chase speed now" research stays true until
  a target exists.
- "Stop gate-hardening plans for planning documents" keeps the privacy and
  evidence gates that enforce rights and claim ceilings; stop adding gates that
  only police planning prose. Phase 47 also fixed real runner/fixture behavior,
  so the blanket framing overstates the problem.
- "File libfuturo extension requests" becomes draft them; filing is an
  external-publication owner gate.

### Rejected / not applicable

- "Phase 1 should have shipped a ROM-free test card and release pipeline":
  phase 1 explicitly forbids a release or tag; that is a standing owner gate.
  Adding a test card is new scope, not a correction.
- "Add a claim ladder / over-claim column": no ladder exists, but the evidence
  contract already has a six-field claim tuple and the v14 ceiling has enforced
  non-claims. A second structure would create two authorities.
- Sibling-specific findings (NES, SNES, PS1, N64 and others) do not transfer.

### What this does not establish

- It does not establish that the sibling projects' diagnoses apply here.
- It does not establish a real-time target, compatibility, playability,
  presentation, or hardware accuracy.
- The libfuturo fit was verified against the public header only; no adapter was
  built or run.

---

## Milestone: v15.0 — First Visible Session

**Shipped:** 2026-12-10 (override closeout: HLE-25 owner session deferred)
**Phases:** 6 | **Plans:** 30 | **Tasks:** 61

### What Was Built
- A closed six-service HLE registry with explicit `kind`, a bounded provider-list parser, `agb-hle` v2, and a project-selected BIOS boot state.
- An asynchronous IRQ trampoline with a validated handler pointer, four return forms, named stops, and a mask-0 byte-identical control.
- `Halt`/`IntrWait`/`VBlankIntrWait` through per-service planners, with the guest-owned flag word and IME handling.
- A dedicated `CpuFastSet` decode plus owned synthetic ROMs, evidence rows, and the installed-consumer relocation check.
- The `gamebloke_hle` Libretro core option, `capture_epoch` freshness, a real-frontend session gate, and an input-response differential.
- A post-fix re-profile (20.37–23.86 guest FPS), jsmolka pass counts, a libfuturo BGR555LE→RGB24 prototype, and the v15.0 evidence ceiling.
- The first public software prerelease: Linux x86_64 core, `.info`, `SHA256SUMS`, `BUILD-INFO.txt` (`v0.1.0-alpha.1`).

### What Worked
- Binding every claim to a gate (session, replay, ceiling) kept the evidence ceiling intact while the feature surface grew.
- Re-running the phase verifiers after shared-file changes made the milestone manager's readiness signal trustworthy.
- Tag-driven release packaging turned "ship a fix" into one tag push.

### What Was Inefficient
- Verification staleness cascaded: each later phase touched shared contracts/docs and re-staled earlier phases, forcing a final re-verification sweep.
- The release workflow initially used `v*`, which would have published the GSD milestone tag `v15.0` as a core release.
- A direct `ctest` run on a stale `build/ci` produced ~740 false diagnostics failures before the canonical workflow reconfigure.
- `hle.libretro-session` TIMEOUT 5 has only ~1.2x headroom and timed out once under load.

### Patterns Established
- Milestone close = green canonical lane → fresh phase verifications → audit → override or verified closeout → tag → release.
- Release tags are three-component semver; GSD milestone tags are two-component and must not trigger packaging.
- The diagnostics lane pins the reviewed HEAD, so any commit after setup requires a workflow reconfigure, not a bare `ctest`.

### Key Lessons
- Re-run verification only after the last covered-file edit; bookkeeping commits count.
- Narrow release triggers before creating milestone tags.
- Treat test timeout headroom as a gate: 1.5x observed, not "close enough".

---

## Cross-Milestone Trends

Ten milestone entries are recorded in this retrospective. Each established that evidence must be bound to the exact claim and that missing observations stay open instead of being inferred from adjacent results.

### Process Evolution

| Milestone | Sessions | Phases | Key Change |
|-----------|----------|--------|------------|
| v1.0 | Unknown | 5 complete, 1 incomplete | Evidence claims and carryover gaps are recorded separately. |
| v2.0 | Unknown | 4 complete | One shared deterministic clock integrates device behavior while preserving explicit timing and compatibility limits. |
| v3.0 | Unknown | 5 complete | Semantic raw-pixel behavior now spans modes 0–5 and composition, with timing disputes and qualification limits still explicit. |
| v4.0 | Unknown | 4 complete | Guest-time audio and bounded raw capture now integrate through the canonical runner, with critical-path measurements and local-only rights limits retained. |
| v5.0 | Unknown | 2 complete | A versioned opaque API and relocated public consumer provide measurable integration evidence; adoption remains separate from fit. |
| v6.0 | Unknown | 2 complete | A relocated installed consumer and source-bound host-fit report preserve the exact integration boundary and its unknowns. |
| v7.0 | Unknown | 2 complete | Bounded retail triage and a separate real-module Libretro diagnostic completed without relaxing the commercial route gates. |
| v10.0 | Not recorded | 4 complete | Candidate promotion now requires distinct evidence, admission, and measured recurring cost; no new fixture was justified. |
| v11.0 | Not recorded | 4 complete | Verified fixture-specific speedup landed; audit-driven gap closure decoupled the canonical route from unrelated owner edits. |
| v12.0 | Not recorded | 3 complete | A semantic in-game witness and its matched-pair measurement landed with a fresh-clone-safe gate contract; no BIOS-none stop was met. |
| v13.0 | Not recorded | 3 complete | A Libretro session report, two verified bounded speedups on one fixture, and a named first Golden Sun stop (SWI) with the G4 decision left to the owner. |

### Cumulative Quality

| Milestone | Tests | Coverage | Zero-Dep Additions |
|-----------|-------|----------|-------------------|
| v1.0 | See archived phase evidence | Not summarized | Not summarized |
| v2.0 | See archived phase evidence | 13/13 requirements; 4/4 phase verifications | Dependency-free terminal host |
| v3.0 | 1,238 passed; one allowed local-only skip | 18/18 requirements; 5/5 phase verifications | None |
| v4.0 | 547 passed; 726 explicitly allowed skips; zero failures | 13/13 requirements; 4/4 phase verifications; 5/5 integration flows | None |
| v5.0 | 551 passed; 726 explicitly allowed skips; zero failures | 9/9 requirements; 2/2 phase verifications; 1/1 E2E flow | None |
| v6.0 | See archived audit: 551 ran; 726 allowed skips; zero failures | 6/6 requirements; 2/2 phase verifications; 2/2 E2E flows | None |
| v7.0 | 551 ran; 726 allowed skips; zero failures; plus 30 generated Phase 24 controls | 6/6 requirements; 2/2 phase verifications; 2/2 local flows; 2/2 Nyquist-compliant | None |
| v10.0 | Existing bounded Phase 31 route; no new fixture case in Phases 32–34 | 6/6 requirements; 4/4 phase verifications; 3/3 handoffs | None |
| v15.0 | 1,338 expected; 1,337 ran; 1 allowed skip; zero failures | 19/20 requirements; 5/6 phase verifications passed, 1 human_needed (HLE-25 deferred); 11/11 integration flows | None |

### Top Lessons (Verified Across Milestones)

1. Bind each pass to the exact guest, source, profile, and evidence path it proves; keep missing observations open.
2. Run cheap deterministic checks before longer suites when they catch known selection or setup failures.
3. Separate local project-model results from hosted, hardware, rights, and compatibility claims.
4. Measure long-run bottlenecks before changing concurrency; keep all distinct required controls and use focused reruns after fixes.
5. Measure required integration semantics through the real consumer before inferring that another library's frame-level contract preserves timed input or a strict caller-selected cycle budget.
6. Keep a blocked commercial route separate from machine-checkable adapter work so one unresolved authority gate does not stop independent progress.
7. Enforce local-content path and extension limits before discovery; a review cannot undo an access that already exceeded the owner's boundary.
