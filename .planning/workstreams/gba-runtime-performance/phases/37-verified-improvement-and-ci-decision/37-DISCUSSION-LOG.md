# Phase 37: Verified Improvement and CI Decision - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-04
**Phase:** 37-Verified Improvement and CI Decision
**Areas discussed:** Matched Release comparison, Correctness and replay evidence, Local and ARM diagnostics verification, Threshold disposition

---

All questions were classified as reversible technical choices. The Phase 37
roadmap already fixes the workload, evidence conditions, and threshold
preconditions, so no user preference, contract, dependency, or irreversible
choice remained to ask about. The selected answers below were recorded
autonomously in `37-CONTEXT.md`.

## Build fingerprint deviation (2026-12-05)

**Measured evidence:** The build-only diagnostic at
`private/phase37-verified-improvement/evidence/run-20261205T000248Z-87a4ce8fca/build-diagnostic.json`
(SHA-256 `d19fca5f66072979a65d7b263745d498aaa2c1e4c583f7d2813aecc157fb6ed8`)
compared 39 normalized compile commands and 13 effective target commands from
one fresh baseline/candidate Release build pair. Compile rows 15, 36, 37, and
38 and target commands 0, 1, and 2 differed only in the value of
`GBL_LIBRETRO_BUILD_VERSION`; the macro appears 4 and 3 times respectively in
those command sets, with matching positions on both sides. Host, toolchain,
environment, flags, and all other command fields matched. The difference was
not a row-order-only change. No fixture was launched and no guest work was
performed during this diagnosis. The artifact also retains the exact baseline
and candidate source row digests, patch digest, owner/index hashes, and cleanup
result.

**Source rule:** `tests/gates/phase36_profile.py` treats this symbol as a
build-fingerprint macro and checks that values name the receipt source head.
Therefore this plan authorizes only substitution of that macro value, after
validating `0.0.0+g<receipt-head-short>.s<12 lowercase hex>`, macro presence,
count, and command positions. The actual values remain recorded. Every other
token and metadata field stays exact and ordered; no command sorting or other
normalization is allowed.

## Focused CTest lane deviation (2026-12-05)

**Measured evidence:** The first complete Phase 37 collection attempt retained
`private/phase37-verified-improvement/evidence/run-20261205T003155Z-b2f44fc2a3/comparison.json`
with refusal `ctest-selection-mismatch`. Its exact selected CTest names were
only `homebrew.rkanoid.gameplay` (JUnit SHA-256
`08a567dfd6347796ab9f47e4b862824b6b8afc573a109226fbe21d8dd9b3fada`); that
admitted route passed and recorded right/repeat equality, changed-input
difference, and the Phase 35 short-work refusal. No six-pair timed samples ran.
At receipt source head `98cc58281fca4d1689003b52029343ed4a8cc150`,
`tests/inventory/diagnostics-arm.txt` lists only `homebrew.rkanoid.gameplay`.
The three requested unit/integration test names are present in the source but
are registered by the `ci`/`asan` lanes, not the receipt-selected admitted
diagnostics lane.

**Selector preview measurement:** Focused dry-run receipt
`private/phase37-verified-improvement/evidence/run-20261205T011102Z-ef7ee91fbf/ci-selector-check.json`
retains selector file `ci-explicit-tests.txt` with SHA-256
`b950ef23e3a017ad3ba3d7b33d236af8fd463c2d5a491062d8df88ce8754e2f9`. CTest
4.4.3's `--show-only=json-v1` returned a 31-name registry inventory despite
the exact selector file; that inventory included all three explicit tests and
all five fixture setup names. The dry-run did not execute CTest. It completed
in 10.30 seconds total, including source reconstruction, configure, build, and
preview; CMake reported 2.3 seconds for configure. The receipt records that
owner/index state was unchanged and task scratch was removed.

**Narrow remedy:** Preserve the receipt-bound `diagnostics-arm` benchmark
builds and their exact command comparison. Add one test-only Release
`GBL_LANE=ci` configuration for each reconstructed baseline/candidate source,
write a retained selector file with only `time.events.refusal`,
`dma.sound_refusal`, and `determinism.phase10`, and execute with CTest's
`--tests-from-file` option. The pinned CTest's `--show-only=json-v1` output is a
full 31-name registry inventory even with the selector; use it only to confirm
the seven required names are registered and record unrelated names as
inventory. Require fresh JUnit with exactly the three selected names plus the
fixture results. CTest also runs five named fixture setup cases;
require the seven unique cases in the combined JUnit to pass without skips and
record the four automatically added names separately (the explicit
`time.events.refusal` is also one of the setup cases). Bind test builds to the
same source rows, host compiler, environment, and Release flags. Keep these
builds and tests before the timed window and report their cost separately. This
is a local evidence-path change; it does not add a hosted lane or relax the
required test set.

## Matched Release comparison

| Question | Alternatives considered | Selected | Why |
|---|---|---|---|
| Which source is the baseline authority? | Current HEAD; receipt-bound Phase 35 effective source | Receipt-bound Phase 35 source | Current HEAD contains later and owner-edited changes; the receipt provides the exact accepted baseline. |
| How is the candidate established? | Build current Phase 36/HEAD; apply retained candidate patch and verify its fingerprint | Apply retained patch to reconstructed baseline | This reproduces the tested candidate without importing unrelated later edits. |
| What sample set is required? | One sample per side; five or more fresh paired samples | At least five per side, balanced pair order | Five matches the Phase 35 baseline's minimum and gives an observable fresh spread. |
| Which result can establish throughput? | Sampled profile, old receipt only, fresh unprofiled runs | Fresh unprofiled Release runs, with old receipt retained as provenance | Profiling suspends execution; the roadmap makes unprofiled timing the throughput authority. |

## Correctness and replay evidence

| Question | Alternatives considered | Selected | Why |
|---|---|---|---|
| Which validators should be reused? | Replace with a new phase-only validator; reuse Phase 35 strict checks and extend comparison checks | Reuse and extend narrowly | Existing validators already bind the admitted source-built fixture and outputs. |
| What must match between revisions? | Timing only; guest work/input/frame/replay/output invariants plus timing | Full applicable guest/replay/output invariants | A speed result is invalid if the candidate changed the work or behavior. |
| How should unexercised boundaries be treated? | Omit them; label not applicable with the selected mode boundary | Explicitly label not applicable and why | This avoids overstating evidence while keeping the receipt complete. |
| Which negative controls are retained? | None; changed-input and insufficient-work controls through the correctness gate | Both controls | They demonstrate input sensitivity and that invalid work is refused. |

## Local and ARM diagnostics verification

| Question | Alternatives considered | Selected | Why |
|---|---|---|---|
| How should the canonical local command change? | Leave current selectors alone; add admitted positive and invalid-work route while keeping full comparison separate | Add bounded route and control; keep matrix separately invocable | PERF-05 explicitly requires the canonical local command to exercise the benchmark and control. |
| Which CI lane should be used? | New performance lane; existing `diagnostics-arm` lane | Existing lane | It already has the admitted fixture route and short-work control. |
| Which times belong in the receipt? | One wall-clock total; split guest throughput and host setup/build/test/post-processing | Split timings | CI runtime is not emulator throughput and must be measured independently. |
| What is the pre-hosted order? | Hosted first; local canonical and cheap checks first | Local and cheap checks first | This catches deterministic selection/evidence errors before spending hosted runner time. |

## Threshold disposition

| Question | Alternatives considered | Selected | Why |
|---|---|---|---|
| What is the default CI result? | Threshold immediately; correctness plus characterization until prerequisites pass | Characterization until proven | The roadmap requires repeated same-runner margin, acceptable lane cost, and a slowdown control. |
| What evidence permits a threshold? | Any gain; all intended-runner prerequisites with a meaningful control | Repeated matched runner evidence, acceptable recurring cost, and failing slowdown | These are the explicit threshold conditions. |
| How are missing or skipped results handled? | Omit absent rows; fail visibly and closed | Fail visibly and closed | Missing evidence cannot count as a passing measurement. |
| What if no gain clears baseline spread? | Claim a smaller gain; leave PERF-04 pending and report the result | Leave pending, no claim, no scope expansion | The Phase 37 stop gate explicitly rejects gains within baseline variation. |

## the agent's Discretion

- Select the exact paired-run schedule and comparison summary from the existing receipt schemas.
- Use a direct CTest invocation or a small wrapper for the canonical local path, preserving current exact-selection checks and a bounded runtime.
- Use `act` only if it materially shortens feedback and record runner differences.
- Keep the threshold disabled if any same-runner, variance, cost, or slowdown prerequisite is unproven.

## Deferred Ideas

- Broader workload and gameplay-state performance remain deferred until a distinct reproducible in-game state is established.
- Frontend, commercial compatibility, BIOS, physical hardware, and publication decisions remain outside this phase.
