---
phase: "43"
slug: in-game-profile-and-bounded-fix
status: approved
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-05"
---

# Phase 43 - Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Derived from the `## Validation Architecture` section of `43-RESEARCH.md`, mapped onto the nine plans. Plans 43-07 and 43-08 are conditional on the measured decision; their rows state the not-triggered outcome as well.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Python `unittest` (stdlib) driven by CTest (`gates.phase43.profile.unit`), same house style as `gates.phase41.measure.unit`; local-only real runs of the C driver `rkanoid_measure` under `/usr/bin/sample` |
| **Config file** | none; registration in `tests/ci_gates.cmake`, literal row in `tests/inventory/ci.txt` |
| **Quick run command** | `cd tests/gates && python3 -B -m unittest -v test_phase43_profile` (hermetic, seconds, no private evidence, no host sampler) |
| **Full suite command** | `ctest --test-dir build/ci -R "gates[.]phase(37\|41\|43)" --output-on-failure`, then `cmake --workflow --preset diagnostics-arm` and `sh scripts/verify-phase37-fast.sh` (the configured `workflow.test_command`) |
| **Estimated runtime** | quick about 2 seconds; one real sampled 190-epoch capture about 30 to 45 seconds; a 6-pair unsampled A/B series about 8 to 10 minutes; full ARM workflow several minutes |

---

## Sampling Rate

- **After every task commit:** the task's own verify command (quick unit run for harness tasks; `scripts/hygiene.sh --tree` after any tracked record or doc).
- **After every plan wave:** `ctest --test-dir build/ci -R "gates[.]phase(41|43)"` once plan 03 exists (the Phase 41 inventory-adjacency coupling), plus the quick run.
- **Before `/gsd-verify-work`:** `cmake --workflow --preset diagnostics-arm` and `sh scripts/verify-phase37-fast.sh` green on a clean tree (never edit tracked files while the fast script runs: it refuses `owner-worktree-changed`).
- **Max feedback latency:** about 2 seconds for harness work; the real captures and A/B series are local one-shot runs with an acknowledged 30 seconds to 10 minute latency (host-only, not CI).

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 43-01-01 | 01 | 1 | PROF-01 | T-43-01, T-43-04 | cap raise is additive (256 still refused, Phase 41 window values unchanged); sample report parsed by regex only, exclusive counts conserve the thread total | tracer (real driver under sample) | probe of the driver cap plus two real `capture` runs (epoch 10 and 190) | W0 (created) | pending |
| 43-01-02 | 01 | 1 | PROF-01 | T-43-02, T-43-03 | pid argv and start identity, Binary Images UUID equals `dwarfdump --uuid` of the retained driver copy, driver sha unchanged, guest work equal across captures, private 0600 receipt with no host path | integration (real, local) | real `capture --captures 2` then receipt shape greps | W0 | pending |
| 43-02-01 | 02 | 2 | PROF-01 | T-43-05 | parser and identity binding each fail closed on a one-fault mutation | unit with synthetic reports | `python3 -B -m unittest -v test_phase43_profile` | W0 (created) | pending |
| 43-02-02 | 02 | 2 | PROF-01 | T-43-05 | capture orchestration refuses driver exit, malformed JSON, timeout, sampler failure, absent report, guest mismatch, fresh clone | unit with stub driver and stub sampler | same | W0 | pending |
| 43-02-03 | 02 | 2 | PROF-01 | T-43-05 | `validate-receipt` is private-free, exact key set, pinned ceiling, partial exit 5 | unit | same | W0 | pending |
| 43-03-01 | 03 | 3 | PROF-04 | T-43-06 | one registration, sorted inventory row, Phase 41 `ROW_AFTER` updated in the same commit, no phase41 token in new cmake | CTest registration | `ctest -R "gates[.]phase(41|43)"` | edited | pending |
| 43-03-02 | 03 | 3 | PROF-04 | T-43-06 | registration, inventory, Python 3.8 compat and no-threshold checks, each proven able to fail | unit with mutation controls | quick run | exists (edited) | pending |
| 43-04-01 | 04 | 4 | PROF-02 | T-43-07, T-43-08 | `validate-decision` recomputes verdict and percentages from counts; eight mutation controls fail with stable codes | unit | quick run | exists (edited) | pending |
| 43-04-02 | 04 | 4 | PROF-02 | T-43-08 | `decide` renders a record from a validated receipt that `validate-decision` accepts (promote and no-cheap-win cases) | unit round trip | quick run | exists (edited) | pending |
| 43-05-01 | 05 | 5 | PROF-01 | T-43-09, T-43-10 | three real 190-epoch captures bound to driver digest, equal guest work, receipt passes `validate-receipt --require-files` | local real run | `capture` then `validate-receipt --require-files` | local-only | pending |
| 43-05-02 | 05 | 5 | PROF-02 | T-43-09 | tracked `43-DECISION.md` validates hermetically in CTest and passes hygiene; carries no host path or game bytes | unit on the real tracked file plus hygiene | quick run, `scripts/hygiene.sh --tree` | W0 (created) | pending |
| 43-06-01 | 06 | 6 | PROF-03 | T-43-11 | gate reads the record; no-cheap-win records PROF-03 not triggered and proves no src/ include/ diff | gate subcommand plus git diff proof | `prof03-gate`, `git diff --name-only` | exists (edited) | pending |
| 43-06-02 | 06 | 6 | PROF-03 | T-43-11 | `compare` refuses any change in cycles, instructions, frame, RAM, events or PCM digest; ABBA, spread and verdict rule on synthetic series | unit (skipped and recorded when not triggered) | quick run | exists (edited) | pending |
| 43-06-03 | 06 | 6 | PROF-03 | T-43-12 | `build-variant` builds a committed tree in its own build directory from `git archive` (argv and name validated) | unit on argv builder | quick run | exists (edited) | pending |
| 43-07-01 | 07 | 7 | PROF-03 | T-43-13 | memmove leaf gate; baseline built in its own directory from the pre-change commit | gate plus real build | `prof03-gate --leaf`, `build-variant` | local | pending |
| 43-07-02 | 07 | 7 | PROF-03 | T-43-13 | bounded change keeps commit-or-refuse atomicity; full CTest suites and the fast script green | CTest workflow | `cmake --workflow --preset diagnostics-arm`, `sh scripts/verify-phase37-fast.sh` | exists (edited) | pending |
| 43-07-03 | 07 | 7 | PROF-03 | T-43-13 | guest cycles, retired instructions, frame and RAM digests, core-pcm digest and witness cross-check equal; at least 6 ABBA pairs with spread; keep only on verified gain | local real A/B | `compare` | local | pending |
| 43-08-01 | 08 | 8 | PROF-03 | T-43-14 | bzero leaf gate and baseline (tree after leaf 1) | gate plus real build | same as 43-07-01 | local | pending |
| 43-08-02 | 08 | 8 | PROF-03 | T-43-14 | bounded change; full suites green | CTest workflow | same as 43-07-02 | exists (edited) | pending |
| 43-08-03 | 08 | 8 | PROF-03 | T-43-14 | same equality and A/B rules | local real A/B | `compare` | local | pending |
| 43-09-01 | 09 | 9 | PROF-01, PROF-02, PROF-03, PROF-04 | T-43-15 | docs section states the claim ceiling and the recorded outcome; no host path | doc heading and claim check | `grep -c` heading gates, `scripts/hygiene.sh --tree` | exists (edited) | pending |
| 43-09-02 | 09 | 9 | PROF-04 | T-43-15 | docs claim check proven able to fail, including documented subcommands that must exist in the parser; phase gate: full suites, ci and asan workflows, hygiene, pinned-file diff | unit plus workflow | quick run, diagnostics-arm and ci workflows, fast script | exists (edited) | pending |

*Status: pending - green - red - flaky*

---

## Wave 0 Requirements

Tracer-first ordering creates these inside the plans rather than in a separate scaffold wave; each is covered by the plan that owns it.

- [x] Driver cap raise in `tests/witness/rkanoid_measure.c` and a rebuilt local driver (plan 01 task 1)
- [x] `tests/gates/phase43_profile.py` (plan 01 tasks 1 and 2) and `tests/gates/test_phase43_profile.py` (plan 02 task 1)
- [x] `tests/ci_gates.cmake` registration, `tests/inventory/ci.txt` row and the `ROW_AFTER` adjustment in `tests/gates/test_phase41_measure.py` (plan 03)
- [x] `43-DECISION.md` in the phase directory (plan 05)
- [x] `docs/verification.md` "In-game profile" section (plan 09)

---

## Manual-Only Verifications

All phase behaviors have automated verification. There is no human gate: no subjective, physical-hardware, rights or publication judgment is claimed. The profile and any A/B result are dated characterizations of one fixture on one host and carry no real-time, frontend, audio, hardware or hosted-runner claim.

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency acceptable (quick run about 2 seconds; real local runs acknowledged above)
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-12-05 after the 43-09 phase gate (clean tree, HEAD 0f78d04)
