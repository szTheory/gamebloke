# Phase 36: Sampled Bottleneck and Targeted Change — Pattern Map

**Mapped:** 2026-12-04
**Files classified:** 5 planned artifacts plus one profile-selected source location
**Analogs found:** 5 / 5 planned artifacts; no profile-specific sampler exists

> Scope: `36-CONTEXT.md` records the autonomous discussion for the established phase scope. Phase 35 has a completed Release receipt at `private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json`; its selected workload is `core/neutral`. Phase 36 preflight must validate the final receipt and require completed Phase 35 verification before profiling. The driver's existing `--window-markers` option exposes its PID and monotonic window. Candidate source locations remain hypothetical until independent samples identify a stable named path. Do not infer a target from historical FPS, filenames, or this map.

## File Classification

| Planned file or location | Role | Data flow | Closest analog | Match quality |
|---|---|---|---|---|
| `tests/gates/phase36_profile.py` | test / utility | file I/O, batch transform, bounded subprocess | `tests/gates/phase35_benchmark.py`; `tests/gates/diagnostic_receipt.cmake` | role match; receipt/process patterns, not a sampler parser |
| `36-PROFILE.json` | evidence artifact | file I/O, transform | Phase 35 release receipt schema and validation | partial; no profile report exists yet |
| `36-CANDIDATE.json` | evidence artifact | file I/O, transform | Phase 35 receipt and `tests/gates/diagnostic_receipt.cmake` | partial; bind the candidate to actual profile evidence and exact source inputs |
| `36-BLOCKER.md` (only when execution stops) | documentation | transform | phase verification/blocker records | partial; no Phase 36 blocker exists |
| One production source file in an isolated candidate snapshot (chosen only after attribution) | model or utility | depends on observed stack | the exact tracked symbol implementation named by the profile | unknown until sampled |

The plan does not require a persistent CMake preset, CI profiling job, new dependency, or `CMakeLists.txt` change. The `core/neutral` workload runs the headless driver; Libretro callback code is outside this selected observation mode and is not a candidate based on this receipt.

## Pattern Assignments

### `tests/gates/phase36_profile.py` and `36-PROFILE.json`

**Closest analogs:** `tests/gates/phase35_benchmark.py` and `tests/gates/diagnostic_receipt.cmake`.

Use the Phase 35 Python harness for strict JSON, path identity, bounded argument-vector subprocesses, stable refusal codes, and non-vacuous self-tests. Its `run_bounded()` runs each child in a new POSIX session and terminates the owned process group from `finally`; its regression self-test covers a descendant that ignores `SIGTERM` (`tests/gates/phase35_benchmark.py:376-477,2050-2110`). Reuse the approach and keep all raw capture files in a task-owned ignored directory. Validate types before sorting or making sets from receipt values.

For fail-closed receipt identity, follow `check_identity()`: compare the source revision and input-manifest digest, then bind each executable digest (`tests/gates/diagnostic_receipt.cmake:51-69`). Phase 36 should additionally bind the actual final receipt digest, exact selected argv, workload, profile binary, effective compiler flags, sampler, PID, and capture interval. Derive accepted attribution from observed stack rows instead of a report's claimed success field.

No code currently parses `/usr/bin/sample` output. Keep the report checker small and local; do not add a profiler package or recurring CI profiling job. Reject absent or skipped evidence, path traversal, symlinked or out-of-scope evidence paths, unresolved dominant stacks, and contradictory leaders. Store only sanitized stack summaries and evidence references in tracked planning artifacts.

### Profile window and sampler invocation

**Closest analog:** `tests/benchmarks/phase35_rkanoid.c`.

The benchmark already parses `--window-markers` and emits `phase35-window begin/end` messages with PID, `CLOCK_MONOTONIC` timestamps, mode, and scenario (`tests/benchmarks/phase35_rkanoid.c:661-679,756-790`). Use the receipt's exact profile invocation in fresh processes. The begin marker precedes the actual measured `start_ns`; therefore, a marker alone is not proof of overlap. Record sampler invocation start/end on the shared monotonic clock and require the entire capture interval to lie inside the run record's actual measured `start_ns` / `end_ns`. If the existing markers and final run record cannot prove containment, discard the capture and record the blocker.

On the researched Darwin arm64 host, `/usr/bin/sample -fullPaths -file` is available. Treat its stacks as sampled relative weight, not invocation counts, exact call durations, or throughput. Keep profiler observations separate from unprofiled Release throughput. Recheck actual tool availability at execution and stop with evidence if symbols or interval containment cannot be established.

### Candidate workload and behavior checks

**Closest analog:** `tests/gates/homebrew_rkanoid.cmake`.

This gate executes fresh fixture cases, checks guest state and expected work, validates frame byte length and digest, then repeats identical input and compares a changed-input control. Its current checks reject malformed/incorrect run results and verify frame identity before accepting the scenario (`tests/gates/homebrew_rkanoid.cmake:321-463`). Reuse the same semantic-plus-byte-level distinction for the profile and the candidate: preserve fixed neutral guest work and valid output, use fresh state, confirm same-input replay, and retain the distinguishing input result. Add a focused boundary oracle only after the profile names the affected subsystem.

### Conditional source candidate

No source file is selected yet. After the independent captures corroborate a named stack, follow that exact implementation and invariant. For CPU work, `src/cpu.c` validates bounded run inputs and refuses invalid time-operation preparation before committing progress (`src/cpu.c:4786-4825,5134-5158`). For machine work, `src/machine.c` keeps preview validation separate from commit (`src/machine.c:3728-3828,4190-4248`). Those are conditional examples, not optimization targets. Preserve the applicable timing, refusal, progress, and state-mutation contracts and add no broader edits than the observed work justifies.

The selected `core/neutral` receipt does not include Libretro scheduling, callbacks, audio delivery, or video presentation. The modified owner file `adapters/libretro/gamebloke_libretro.c` remains part of the current dirty worktree and must be preserved; do not treat it as an eligible target for this headless workload. Reconstruct the measured build from the receipt's as-run source manifest, source supplement, and recorded metadata deltas rather than from HEAD alone.

## Shared Patterns

### Receipt and source identity

**Sources:** `tests/gates/diagnostic_receipt.cmake:51-69`; `tests/gates/phase35_benchmark.py:1660-1714`; final Phase 35 receipt.
**Apply to:** preflight, every capture, and candidate evidence.

Require the final verified Phase 35 receipt; identify its exact digest, admitted fixture, `agb` v16 BIOS-none/no-save profile, `core/neutral` workload, source/build provenance, and exact invocation. In the current dirty checkout, include all effective build inputs (including owner-edited files) in the isolated snapshot fingerprint. Preserve those files byte-for-byte and unstaged. Do not confuse the as-run source manifest, later metadata-only changes, and current source state.

### Optimized symbolized build

**Sources:** Phase 35 receipt build commands and `CMakePresets.json:6-62`.
**Apply to:** the profile build only.

Create a separate output tree and preserve the receipt's compiler, architecture, optimizer/codegen flags, macros, LTO, and link settings while adding debug symbols. Compare actual compile/link commands and effective flags; a configuration name such as `RelWithDebInfo` is not evidence of equivalence. Record the profile binary identity separately from the unprofiled Release executable and use only unprofiled Release results for throughput.

### Reproducible result and stop behavior

**Sources:** `tests/gates/homebrew_rkanoid.cmake:398-463`; PERF-03 in `.planning/REQUIREMENTS.md:28-31`.
**Apply to:** both profiling and the isolated candidate.

Keep guest work, progress/stop reason, logical input, valid raw frame, and any applicable media behavior as separate observations. Retain a blocker and stop before target selection if symbols, window containment, repeated attribution, source recovery, or a focused behavior oracle cannot be established. If a safe narrow candidate is not supported, do not create a speculative patch.

## No Exact Analog Found

The project has no native stack-sampler wrapper, profile report parser, or profile schema. Use `/usr/bin/sample` directly and add only the small local checker/report needed by the plan. There is no exact source-edit analog for a yet-unknown bottleneck; the future edit must follow the symbol and invariant actually established by Phase 36 samples.

## Metadata

**Analog search scope:** `src/`, `adapters/libretro/`, `tests/`, `tests/gates/`, root CMake presets, and Phase 36 artifacts.
**Tracked-source check:** all named code analogs are tracked files (`git ls-files` verified); ignored build/runtime mirrors were not used.
**Worktree note:** `CMakeLists.txt`, `adapters/libretro/gamebloke_libretro.c`, and other files are owner-edited and must remain byte-identical and unstaged in the main checkout. The Phase 36 base/candidate identity must include their measured effective bytes.
**Pattern extraction date:** 2026-12-04
