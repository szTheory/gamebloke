# Phase 43: In-Game Profile and Bounded Fix - Research

**Researched:** 2026-12-05
**Domain:** macOS `sample(1)` profiling of a headless C emulator driver; receipt/decision-record gating; matched Release A/B measurement
**Confidence:** HIGH for harness mechanics (probed locally this session); MEDIUM for the fix seam (read, not yet tried)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- [Harness] Q: "Repurpose tests/gates/phase36_profile.py?" -> Selected: "No; new tests/gates/phase43_profile.py, stdlib only, may import helpers by copy of small ideas but not edit phase36 or any OWNER_FILES entry" - phase36 is owner-pinned to the title workload (roadmap criterion 1)
- [Workload] Q: "Which driver and window?" -> Selected: "Reuse the Phase 41 rkanoid_measure core variant and the Phase 40 schedule, extended to a deadline giving at least 3 s of guest time after IN_GAME (about 50.3M cycles); a longer run is a new argument, not a driver rewrite unless the driver caps epochs (MEASURE_EPOCH_MAX 31)" - the cap may force a small driver option; keep it additive
- [Sampler] Q: "Profiler?" -> Selected: "macOS sample(1) on the driver process, as Phase 36 did, 1 ms interval, per-capture raw output kept in ignored private storage, only digests and the leaf table in tracked records" - no new dependency
- [Receipt] Q: "How is a capture bound?" -> Selected: "Each capture record carries image sha256, driver binary sha256, schedule/events digests, guest-work fields (cycles, instructions, frame/RAM digest) equal across captures, and the sample report's executable/UUID identity" - follows Phase 36/41 binding practice
- [Decision] Q: "Leaf definition and bar?" -> Selected: "Leaf = exclusive (self) samples per symbol after merging threads of the driver; promote only if a leaf is at least 20 percent of sampled time in every capture (repeat across 2+ captures); otherwise stop" - matches ROADMAP stop rule and v11 evidence bar
- [Decision] Q: "Where is the decision record?" -> Selected: "43-DECISION.md in the phase dir with a machine-checkable header (verdict: promote|no-cheap-win, leaves table, capture digests) validated by a hermetic unit test in CI; raw captures stay private" - tracked record has no host paths or game bytes
- [Fix] Q: "Bounded fix rules if promoted?" -> Selected: "One change per promoted leaf in its own commit; guest cycles, retired instructions, frame digest and RAM digest must be identical before and after; at least 6 matched ABBA Release pairs reporting median and spread; claim names fixture, host, profile only" - from PROF-03
- [CI] Q: "CI additions?" -> Selected: "Only hermetic unit tests of the harness and decision-record validator (no private evidence, no speed threshold)" - PROF-04

### Claude's Discretion
Names of files, JSON field names and test names follow the Phase 41 measure script conventions.

### Deferred Ideas (OUT OF SCOPE)
- CI speed threshold (needs hosted variance evidence)
- Hosted-runner profile
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PROF-01 | New non-owner-pinned harness samples >=3 s of in-game guest time, 2+ captures, bound to receipt and driver digest | Driver epoch cap must be raised (1 line); `sample` works unprivileged on the Release driver; binding via Binary Images UUID + sha256; feasibility probe below |
| PROF-02 | Decision record promotes or stops against 20% leaf bar | Probe shows two libc leaves above 20% in two probe captures (plausible promote); record format and validator design below |
| PROF-03 | If promoted: one bounded change per leaf, guest work identical, >=6 matched Release pairs, scoped claim | Seam identified (per-instruction preview struct zero+copy); pairs method reuses phase41 `abba_order`/`stats` and the phase37 acceptance rule; weak-digest hazard flagged |
| PROF-04 | CI characterization-only | Only a hermetic unit test registered; collision with test_phase41 inventory adjacency check flagged |
</phase_requirements>

## Summary

Everything the CONTEXT decisions need is feasible, with two corrections the planner must carry. (1) The driver cannot run a 3 s in-game window today: `rkanoid_measure.c` hard-caps `--last-epoch` at 31 (about 0.52 s of guest time), so a one-line additive edit (raise the constant, e.g. to 255) is required; that changes the driver binary digest, so the Phase 41 receipt in `private/` will validate as `stale-driver` after a rebuild in the same build dir (local-only, acceptable, document it). Because of that, "bound to the receipt and driver digest" must mean a NEW Phase 43 capture receipt that records the new driver digest plus the schedule-source digests, not the Phase 41 `measurement.json`. (2) The in-game guest state is a static idle loop: frame and RAM digests at epochs 10, 40, 100 and 190 are byte-identical in the probe, so digest equality is a WEAK correctness oracle for a fix; cycles and retired instructions, the PCM-capture digest, and the existing CTest suites must carry the weight.

The local probe (throwaway build of the driver with the cap raised, sampled with `/usr/bin/sample`, outputs kept in the session scratchpad, nothing committed) shows `sample` works with no sudo on the Release driver, names resolve with no dSYM, and the profile is dominated by two libc leaves: `_platform_memmove` 39.3% and `__bzero` 34.3% of 25286 main-thread samples at last_epoch 190 (53.6M cycles, 3.19 s guest, 31.5 s wall under sampling), and 42.0% / 32.2% of 4077 samples in a second capture at last_epoch 31 with the real built driver. Their nearest in-repo callers are `gbl_machine_prepare_operations_audio_internal` (memmove, 32.1% of total), `gbl_machine_time_copy_preview` (bzero, 30.3%), `gbl_cpu_build_time_operations` (memmove, 7.2%) and `gbl_cpu_run_audio` (bzero, 4.0%). The cause is visible in source: the 34,768-byte `gbl_machine_time_preview` is zeroed and copied several times per retired instruction. So the stop rule is unlikely to fire; plan for PROF-03 as the probable branch while keeping the "no cheap win" branch fully supported.

**Primary recommendation:** Build `tests/gates/phase43_profile.py` as a sibling of `phase41_measure.py` (import its helpers, do not edit it), raise `MEASURE_EPOCH_MAX` additively, capture >=2 unprofiled-identical `sample` runs of the unmodified Release driver at `--last-epoch 190`, write `43-DECISION.md` with a recomputable counts table validated by a hermetic unit test, and, if promoted, change only the preview zero/copy path in `src/machine.c` behind the full existing CTest suites plus an ABBA baseline-versus-candidate series that also compares the `core-pcm` digest.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Timed in-game window and guest-work fields | C driver `tests/witness/rkanoid_measure.c` | - | Only the driver owns the machine run; Python never touches guest state |
| Process launch, sampler attach, identity binding, parsing | Python harness `tests/gates/phase43_profile.py` | OS `sample`/`dwarfdump` | Same split as phase36/phase41: launch and evidence in Python, one native tool for sampling |
| Raw evidence | Ignored `private/` tree | `build/` scratch | Rights and hygiene: no game bytes or host paths in tracked files |
| Decision record and validator | Tracked `43-DECISION.md` + `validate-decision` subcommand | CTest unit test | Hermetic, runs in CI without private evidence (PROF-04) |
| The bounded fix | `src/machine.c` (core) | `src/cpu.c` caller | Both leaves originate in time-preview handling inside the core |
| Equivalence and A/B timing | Python harness driving two Release driver builds | Existing CTest suites | Guest-work equality is checked per launch; behavior regressions by the repo suites |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python stdlib (`argparse`, `json`, `hashlib`, `subprocess`, `re`, `statistics`) | local 3.15.2; code must stay 3.8-compatible | Harness | Locked: stdlib only. CI Python gate tests enforce 3.8-era API limits (see Pitfalls) [VERIFIED: tests/gates/test_phase41_measure.py CompatTests, read this session] |
| `/usr/bin/sample` | macOS 26.6.2 (25G83), arm64 | 1 ms sampling of the driver | Locked decision; probed working unprivileged [VERIFIED: local probe] |
| `/usr/bin/dwarfdump --uuid` | system | Mach-O UUID of the launched binary (works without a dSYM) | Used by phase36 for identity; probed on the Release driver [VERIFIED: local probe] |
| `tests/gates/phase35_benchmark.py` helpers (`run_bounded`, `atomic_write_private_file`, `strict_json_bytes`, `read_regular`, `sha_file`, `FIXTURE_SHA256`, `BenchError`) | tracked, not pinned | Reuse via the same `sys.path` import phase41 uses | phase41_measure.py imports exactly these [VERIFIED: tests/gates/phase41_measure.py:29-32] |
| CMake/CTest, Release build | existing `build/diagnostics-arm` is `CMAKE_BUILD_TYPE:STRING=Release`, `-O3 -DNDEBUG` | Driver builds | Existing lane [VERIFIED: CMakeCache.txt read this session] |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `phase41_measure.py` functions (`derive_schedule`, `driver_argv`, `abba_order`, `stats`, `check_guest_work_equal`, `parse_record`, `classify_sample`) | tracked | Schedule derivation, strict record parsing, ABBA | Import, do not copy, so the schedule can never drift from Phase 41 sources. Note `parse_record` hard-checks `deadline_cycle == sched["deadline_cycle"]` and `last_epoch`; pass a derived schedule dict with the extended `last_epoch`/`deadline_cycle` (Phase 41 `control_stop_command` already does this by `dict(sched)` override) |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Raising the cap in `rkanoid_measure.c` | Second driver source | Duplicates ~600 lines; rejected. The one-line edit is additive and Phase 41 tests use stub drivers, no test asserts the cap [VERIFIED: grep of tests for `--last-epoch`/`EPOCH_MAX` this session] |
| `sample` | `xctrace`/Instruments | Heavier, needs more permissions; locked decision is `sample` |

**Installation:** none. No external packages; the Package Legitimacy Gate does not apply.

## Package Legitimacy Audit

No external packages are installed or recommended (Python stdlib and system tools only).

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| none | - | - | - | - | n/a | n/a |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 phase43_profile.py capture
   |
   |-- guard: fixture present? (private/...rkanoid-fast-smoke.bin) --no--> refuse private-evidence-missing (exit 2)
   |-- derive_schedule(oracle+facts) -> events, extended last_epoch/deadline  (imports phase41_measure)
   |-- preflight: driver built Release? driver sha256, dwarfdump UUID, fixture sha == pinned
   |
   v  (repeat N>=2 captures, each a FRESH driver process)
 Popen(driver --rom fixture ... --variant core --last-epoch 190 --label capture-NN)
   |        stdout/stderr pipes (driver prints ONE ~800 B JSON line at exit)
   |-- verify pid: `ps` lstart + argv equals what we launched
   |-- run: /usr/bin/sample PID <cap> 1 -fullPaths -file <private>/capture-NN.sample.txt
   |        (sample returns when the target exits; report is written)
   v
 collect driver JSON -> parse_record + is_clean + extended-deadline check
 parse sample report: Process/Identifier/Code Type/Platform lines,
        Binary Images "+<exe> (0) <UUID>" == dwarfdump UUID of launched binary,
        Launch Time vs ps start, Call graph -> exclusive (self) counts per symbol
   |
   v
 receipt (private, 0600): per-capture {sample report sha256, driver json sha256, guest fields,
        top leaves (symbol, image, count, total), UUID, driver sha256, schedule digests}
   |
   +--> guest-work fields equal across captures (else refuse guest-output-mismatch)
   +--> `decide`: leaf share per capture, promote iff some symbol >= 20% in EVERY capture, >=2 captures
   v
 43-DECISION.md (tracked): header (machine-checkable) + counts table, no host paths, no game bytes
   |
   v  hermetic CTest unit test: validate-decision on the real file + mutation controls
 [verdict promote] -> bounded change (own commit) -> baseline/candidate Release builds
        -> ABBA x6 (plain `core`, extended window, unsampled) -> guest-work equality + spread report
```

### Recommended Project Structure
```
tests/gates/phase43_profile.py        # new harness (capture, validate-receipt, validate-decision, compare)
tests/gates/test_phase43_profile.py   # hermetic unit tests (stub driver, stub sample report text)
tests/witness/rkanoid_measure.c       # one-line cap raise (additive)
tests/ci_gates.cmake                  # + gates.phase43.profile.unit registration
tests/inventory/ci.txt                # + one sorted row (see Pitfall 4)
docs/verification.md                  # profile section next to "## In-game measurement"
.planning/workstreams/libretro-session-throughput/phases/43-.../43-DECISION.md
private/phase43-profile/evidence/run-<UTC stamp>-<8 hex>/   # ignored raw evidence
```

### Pattern 1: Window and deadline arithmetic (what to pass to the driver)

Frame cycles and sample offset from the oracle [VERIFIED: tests/gates/rkanoid_witness_oracle.cmake read this session]:
`set(WITNESS_FRAME_CYCLES 280896)`, `set(WITNESS_SAMPLE_OFFSET 197384)`, `set(WITNESS_PRESS_CYCLE 1100000)`, `set(WITNESS_HOLD_FRAMES 3)`, `set(WITNESS_BOUND_EPOCH 8)` (latest allowed first IN_GAME epoch; research observed 5). The driver deadline for epoch E is `E * GBL_PPU_FRAME_CYCLES + 197120 + 264` = `E*280896 + 197384` [VERIFIED: tests/witness/rkanoid_measure.c, `MEASURE_COMPLETION_OFFSET UINT64_C(197120)`, `MEASURE_SAMPLE_MARGIN UINT64_C(264)`].

The cap [VERIFIED: tests/witness/rkanoid_measure.c:46]: `#define MEASURE_EPOCH_MAX 31u`, enforced in the parser by `measure_number(value, MEASURE_EPOCH_MAX, &number) || number < 1u`. The Phase 41 window is `--last-epoch 10`, deadline 3006344, final cycles 3006347 (observed).

3 s of guest time is 3 * 16777216 = 50,331,648 cycles = 179.2 frames [REQUIREMENT arithmetic, REALTIME_CYCLES_PER_SECOND 16777216 VERIFIED: phase41_measure.py:94]. Measured from the latest permitted first IN_GAME epoch (8): (L - 8) * 280896 >= 50,331,648 => L >= 188. Use **`--last-epoch 190`**: deadline 53,567,624 cycles (3.19 s total guest time; at least 3.0 s after the bound epoch, about 3.1 s after the observed IN_GAME epoch 5). Probe result: `epoch_reached 190`, `stop window-complete`, `final_cycles 53567627`, `retired_instructions 5963298`, `cpu_stopped 0`, `last_termination 1`, `last_reason 2` (clean per `is_clean`).

Driver edit: change `#define MEASURE_EPOCH_MAX 31u` to a larger bound (255u suffices; PCM buffer is `(last_epoch+1) * GBL_AUDIO_MAX_CAPTURE_BYTES` with `GBL_AUDIO_MAX_CAPTURE_BYTES ((size_t)131072u)` [VERIFIED: src/audio_internal.h:12], i.e. 33.5 MB at 255, 25 MB at 190, so `core-pcm` equality runs at the long window are affordable). Nothing else in the driver needs to change; the loop is epoch-agnostic. The IN_GAME state is verified by the probe below, not by the witness (the witness has its own `WITNESS_EPOCH_MAX 32u` cap and is not used for the long window).

Timing: the sampled run takes about 31 s wall (one run), the same binary unsampled took 43 s in one run and 22 s for last_epoch 100 (28.3M cycles) in another: **0.07 to 0.13x real time, with large run-to-run host variance** (consistent with Phase 41's own noisy spreads). Per-launch timeout must be raised well above phase41's `DEFAULT_TIMEOUT = 30.0`; recommend a 180 s default with a bound like `bounded_float(1, 600)`, and the phase gap `PAIR_GAP_MAX_NS` logic reused only if pairs are run.

### Pattern 2: In-game state is a static idle loop (probe of the stack and block table)

A throwaway copy of the driver dumped, at the end of the run, the count of the Phase 40 return words in the 256-byte stack window and the number of non-zero `bonusx` fields in the 162-entry block table, using the facts file constants [VERIFIED: tests/witness/rkanoid-witness-facts.txt] `ret_menu=0x0800018c`, `ret_game=0x080001a8`, `blocks_address=0x030003a8`, `blocks_size=6480`, `block_size=40`, `bonusx_offset=34`, `stack_window_address=0x03007e00`, `stack_window_length=256`. At last_epoch 10, 40, 100 and 190 every run reported `ret_menu=0 ret_game=1 nonzero_bonusx=162`: the guest is in-game for the whole window (no game-over return to the menu with no input). The same runs gave identical `frame_sha256` `3f94b814...a398` and `ram_sha256` `08bea45a...3e46` at all four epochs [VERIFIED: local probe output]. Consequence: the post-IN_GAME workload is an idle wait loop on a static screen; equality of the two digests is necessary but weak.

### Pattern 3: Capturing with `sample(1)` (copy these ideas from phase36, not the code)

Phase 36 command, verbatim from the source [VERIFIED: tests/gates/phase36_profile.py:1276-1277]: `sampler_argv = ["/usr/bin/sample", str(child.pid), str(SAMPLE_SECONDS), str(SAMPLE_INTERVAL_MS), "-fullPaths", "-file", str(raw_path)]` with `SAMPLE_INTERVAL_MS = 1`, run via a bounded runner while a collector drains the child's pipes, after verifying the pid's command line and start identity (`verify_pid_command`) and checking the child is still alive afterwards. Differences for the new harness:

- The driver prints no begin marker (phase36's `phase35_rkanoid` did), so there is no readiness signal. Spawn the driver, verify pid/argv via `ps`, then run `sample PID <cap> 1 -fullPaths -file <raw>` immediately (~50 ms after spawn). Probe: `sample PID 120 1 -fullPaths -file ...` **returned rc 0 at process exit (31.3 s), wrote a complete report, no sudo, no entitlement prompt**. So set the sample duration to the launch timeout, not a fixed 8 s, and expect `sample` to end when the target exits. The sampled window then covers fresh start to the last deadline (menu epochs 0-5 are about 3% of 190 epochs); record that honestly as "window = fresh state to epoch 190, of which at least 3.0 s of guest time follows the bound IN_GAME epoch".
- The driver output is one ~800-byte line; pipes (64 KB) cannot fill, so plain `Popen(..., stdout=PIPE, stderr=PIPE)` plus `communicate(timeout)` after `sample` returns is sufficient. No need for phase36's `BoundedPipeCollector`.
- Process-group termination on timeout: reuse the idea (start_new_session=True, kill the group) from phase36 `_terminate_group`/`terminate_and_reap_group`.

Report layout actually produced [VERIFIED: local probe of build/diagnostics-arm driver]:
```
Analysis of sampling rkanoid_measure (pid 31765) every 1 millisecond
Process:         rkanoid_measure [31765]
Path:            <redacted by sample, see Pitfall 5>
Identifier:      rkanoid_measure
Code Type:       ARM64
Platform:        macOS
Launch Time:     2026-12-05 21:09:09.777 -0500
Call graph:
    4077 Thread_...   DispatchQueue_1: com.apple.main-thread  (serial)
      4077 start  (in dyld) + ...
        4077 main  (in rkanoid_measure) + ...
          ... nested rows "+ ! : |" with inclusive counts, two columns of indent per level
Total number in stack (recursive counted multiple, when >=5):
Sort by top of stack, same collapsed (when >= 5):
        _platform_memmove  (in libsystem_platform.dylib)        1712
        __bzero  (in libsystem_platform.dylib)        1314
        ...
Binary Images:
   0x102204000 - 0x10222330f +rkanoid_measure (0) <93E73534-2517-380A-B489-1A45AB84DC9E> <redacted home path>/rkanoid_measure
```
Parsing: copy phase36's row regex and indentation rule (count column advances 2 per level relative to the `Thread_` row; fail closed on a non-integral or level-skipping column) [VERIFIED: tests/gates/phase36_profile.py:999-1036]; exclusive count = row count minus sum of direct children counts, and the sum over all rows must equal the thread count (phase36 conserves this, `malformed-sample-counts`) [VERIFIED: phase36_profile.py:1071-1086]. In the probe the exclusive counts summed to exactly 25286 = thread total. Simpler and equally valid: the report's own "Sort by top of stack" section lists exclusive counts per symbol "same collapsed (when >= 5)", but symbols under 5 samples are dropped, so derive from the call graph (conserving) and cross-check the top rows against that section.

CONTEXT's "merging threads of the driver": the driver is single-threaded (one `Thread_` row); implement the merge generally (sum per symbol across `Thread_` rows) and record `thread_count`; refuse a missing call graph.

Leaf key: use `(symbol, image)` where image is the text after `(in ` (e.g. `libsystem_platform.dylib`, `rkanoid_measure`). `<deduplicated_symbol>` (ICF-folded code) and `???` rows must be counted and reported as `unresolved`; if unresolved samples are at least as large as the leader, refuse (phase36's `unresolved-symbols` rule) because the leader could be mis-ranked. Denominator = total samples across threads of the driver process (the 20% bar is "of sampled time").

Caller attribution for external leaves (what makes a libc leaf actionable): group each external leaf's exclusive count by the nearest parent frame in the driver image, as phase36's `external_callers` does [VERIFIED: phase36_profile.py:1119-1143]. Probe result at last_epoch 190 (25286 samples):

| Leaf (exclusive) | Samples | % | Nearest caller in driver image |
|---|---|---|---|
| `_platform_memmove` | 9950 | 39.3 | `gbl_machine_prepare_operations_audio_internal` 8124 (32.1%); `gbl_cpu_build_time_operations` 1825 (7.2%) |
| `__bzero` | 8669 | 34.3 | `gbl_machine_time_copy_preview` 7650 (30.3%); `gbl_cpu_run_audio` 1014 (4.0%) |
| `gbl_machine_time_copy_preview` (self) | 2219 | 8.8 | - |
| `gbl_machine_commit_time_checked` | 857 | 3.4 | - |
| `gbl_ppu_bind_prepared_registers` | 368 | 1.5 | - |
| `gbl_audio_state_equal` | 342 | 1.4 | - |

Second capture, real built driver at last_epoch 31 (4077 samples): `_platform_memmove` 1712 (42.0%), `__bzero` 1314 (32.2%), `gbl_machine_time_copy_preview` 315 (7.7%). Both leaves exceed 20% in both probe captures. This is a throwaway probe, not evidence for the record; the planned captures must be produced by the new harness [VERIFIED: local probe, one host, one day].

### Pattern 4: Bound captures to identity (what to record, what `sample` can and cannot prove)

`sample` redacts the `Path:` line to a home-style placeholder ending in `/*/rkanoid_measure` (home-relative paths are replaced; `/private/tmp/*/...` for scratch) even with `-fullPaths`; call-graph source paths for `-g` code are not redacted. Phase 36 accepted the redacted path only with an independent binding [VERIFIED: phase36_profile.py:935-953]. For the new harness bind as follows, all recomputable and refused with a stable code on mismatch:

1. `Process:` equals `rkanoid_measure [<pid>]` for the pid you spawned; `Identifier:` equals `rkanoid_measure`; `Code Type: ARM64`; `Platform: macOS` (refuse otherwise; Intel hosts are out of scope).
2. `Launch Time:` within 1.5 s of `ps -o lstart= -p <pid>` taken before sampling (phase36's start-identity rule, `abs(ps_start - report_start) > 1.5` refused) [VERIFIED: phase36_profile.py:925-933].
3. The `Binary Images:` row beginning with `+rkanoid_measure (0) <UUID>` (the `+` marks the main image) must equal `dwarfdump --uuid <driver>` of the exact binary launched. This ties the report to the binary without a dSYM. The sha256 of the driver file before and after the run must equal the receipt's driver digest (`profile-binary-changed` otherwise).
4. The driver's own JSON (`label`, `image_sha256` equal to `FIXTURE_SHA256 = b04e9232...b48`, `events_sha256`, `deadline_cycle`, guest fields) parsed with the phase41 strict parser and `is_clean`.
5. Guest-work equality across captures: `image_sha256, events_sha256, epoch_reached, final_cycles, retired_instructions, frame_sha256, ram_sha256` identical (phase41 `check_guest_work_equal` already covers exactly these) [VERIFIED: phase41_measure.py:531-574].

No frame-pointer or dSYM prerequisite for names: the Release driver is built `-O3 -DNDEBUG` with no `-g` and `sample` still resolved even `static` functions (`gbl_machine_time_copy_preview`, `gbl_machine_prepare_operations_audio_internal`) from the symbol table [VERIFIED: local probe]. Arm64 macOS mandates frame pointers, so caller chains are reliable for frame-setup functions; for frameless leaf libc routines (`_platform_memmove`, `__bzero`) the parent comes from the link register, which is correct unless the leaf is entered by a tail call, so treat caller attribution of external leaves as MEDIUM confidence and confirm by reading the source. Caveats to state in the record: no line numbers (no `-g`), inlined callees are attributed to their host function, and `<deduplicated_symbol>` rows (identical-code folding) cannot be named.

### Pattern 5: Receipt, validation, private storage, fresh clone (follow phase41)

Phase 41 layout to mirror [VERIFIED: tests/gates/phase41_measure.py read this session]:
- Evidence root default `private/phase41-measurement/evidence`; `resolve_evidence_root` allows only `private/` or `build/`; `make_run_dir` creates `run-<UTC stamp>-<uuid8>` with `records/`, using `mkdir_private` (per-component `lstat` walk, refuses symlinks). New default: `private/phase43-profile/evidence` (the `private/` tree is ignored: `.gitignore:15:/private/`).
- Receipt written once, 0600, atomically (`write_receipt` refuses an existing path); `validate` is private-free, exact key sets, pinned ceiling object, `task_driver_sha256` equals the script's own digest (`stale-driver`), `retained_reports` rows `{path, sha256, size}` for driver, fixture, oracle, facts and every record, `contained_path` allowing only roots `private`, `build`, `tests/gates`, `tests/witness`; absent retained files give `validate partial` and exit 5, `--require-files` refuses (`retained-report-absent`).
- Exit codes: 0 ok, 2 refusal (including `private-evidence-missing`), 3 owner decision, 4 stop recorded, 5 partial. Keep the same vocabulary; add a distinct code for a leaf-bar `no-cheap-win` only if useful, but prefer exit 0 for a successful capture (the verdict belongs to the decision record, not the exit code).
- Fixture: `FIXTURE_RELATIVE = "private/phase35-matched-release-baseline/evidence/fixture/rkanoid-fast-smoke.bin"` [VERIFIED: phase41_measure.py:52-53]; present locally (182,816 bytes). A fresh clone has no `private/`, so `capture` refuses `private-evidence-missing` (`private/ is gitignored, so this route is local-only and cannot run from a fresh clone`), and only `validate-receipt` (partial) and `validate-decision` (hermetic) run there.
- Phase 41 retained runs exist locally: `private/phase41-measurement/evidence/run-20261205T223514Z-dd749276/measurement.json` (the one documented in docs/verification.md) and three earlier runs [VERIFIED: ls this session, docs/verification.md read].
- Receipt scope ceiling object: copy `ceiling_object()` semantics (scope = patched fast-boot build sha256 `b04e9232...b48`, one host, headless, BIOS-none, ROM-only; `real_time_claim`, `frontend_claim`, `audio_claim`, `adapter_claim`, `hardware_claim`, `hosted_claim` all `False`; `speed_verdict` `None`) and add the profile-only text; `validate` must refuse any difference.

### Pattern 6: Which files are pinned (what the new harness and a fix may touch)

`OWNER_FILES` [VERIFIED: tests/gates/phase37_arm.py:41-57]:
```
OWNER_FILES = (
    "AGENTS.md", "CMakeLists.txt", "adapters/libretro/gamebloke_libretro.c",
    "cmake/CheckContract.cmake", "contracts/evidence.json",
    "docs/evidence-contract.md", "docs/retroarch-first-use.md",
    "tests/gates/contract_case.cmake", "tests/inventory/ci.txt",
    "tests/libretro_frontend_test.c",
)
```
`LIVE_UNCHECKED = frozenset({"AGENTS.md", "tests/inventory/ci.txt", "adapters/libretro/gamebloke_libretro.c"})` [VERIFIED: phase37_arm.py:58-59]. `TASK_FILES` (a separate class, line ~210 also iterates it): `.planning/config.json, scripts/verify-phase37-fast.sh, scripts/check-workflow.sh, tests/gates/phase37_arm.py, tests/gates/phase37_compare.py, .github/workflows/ci.yml, tests/ci/ci_cases.cmake` [VERIFIED: phase37_arm.py:60-64].

Consequences:
- NOT pinned, free to edit: `tests/gates/phase43_profile.py` (new), `tests/witness/rkanoid_measure.c`, `tests/diagnostics.cmake`, `tests/ci_gates.cmake`, `docs/verification.md`, `src/*.c` (including `src/machine.c` and `src/cpu.c`). `phase36_profile.py` is not in OWNER_FILES either; the "do not edit" rule is a CONTEXT decision, keep it.
- Pinned: `CMakeLists.txt` (no new targets or top-level options there; new driver-side targets would go in `tests/diagnostics.cmake`, which is not pinned), `tests/inventory/ci.txt` (pinned but in `LIVE_UNCHECKED`: a new CTest name row is allowed, live drift is only recorded; Phase 41 already did this, commit 9bd4f8f), `adapters/libretro/gamebloke_libretro.c` (LIVE_UNCHECKED), `docs/retroarch-first-use.md` (pinned, leave untouched, Phase 42 left it untouched).
- A core edit in `src/` does not trip the Phase 37 ARM gate: it reconstructs baseline and candidate from the private supplement and never from live `src/`; the only `src/machine.c` comparisons read the reconstructed tree [VERIFIED: phase37_arm.py:620-640]. What a core edit DOES trip: the full ci/diagnostics CTest suites (cpu, determinism, bus/time, PPU, audio, witness `homebrew.rkanoid.witness`, session gate `homebrew.rkanoid.libretro-session`), the text-copy mutation/time-authority gates that compile copies of `src/machine.c` (`tests/gates/time_authority.cmake:280-306`, `core_mutation.cmake`, `mutation_objects.cmake`; the mutation matchers I grepped do not target `time_copy_preview` or `*preview = candidate`), and the profile policy string `direct_sound_dma_publication_policy|whole-private-machine-candidate,all-interleaved-effects-and-sound-words-commit-or-refuse|STRING` in `cmake/CheckProfile.cmake:139` which documents the very candidate-copy architecture a fix would touch: the fix must preserve the commit-or-refuse atomicity it names, or the string and `docs/profile-agb.md` must change deliberately. Also: `verify-phase37-fast.sh` refuses `owner-worktree-changed` if the tree changes while it runs (Phase 42 lesson); do not edit during a fast run.

Exact path for a core edit: own commit on the phase branch; run `cmake --workflow --preset diagnostics-arm` and `sh scripts/verify-phase37-fast.sh` (the configured `workflow.test_command` [VERIFIED: .planning/config.json]) clean-tree after the commit; rebuild baseline from `git worktree`/`git archive` of the parent commit in a separate `build/` directory so the Phase 41 receipt's driver is not overwritten unintentionally.

### Pattern 7: Decision record (`43-DECISION.md`)

No existing machine-checkable decision-record header exists in the tracked tree for this phase; follow the Phase 41 receipt idea (exact key set, recomputable numbers, pinned ceiling). Recommended shape, validated by `phase43_profile.py validate-decision` and a unit test that ALSO runs it on the real tracked file:

```
---
schema: gamebloke.phase43-decision/1
verdict: promote            # promote | no-cheap-win
bar_percent: 20
captures: 2                 # >= 2
window: fresh state to epoch 190 ...; guest cycles N; at least 3.0 s after IN_GAME
image_sha256: <64 hex, equals pinned FIXTURE_SHA256>
driver_sha256: <64 hex>
macho_uuid: <uuid>
events_sha256: <64 hex>
guest_work: {final_cycles, retired_instructions, frame_sha256, ram_sha256}   # equal across captures
prof03: triggered | not-triggered
claim: this fixture (sha256 ...), this host class, Release profile only; no real-time, frontend, audio, hardware or hosted claim
---
| leaf (symbol, image) | capture 1 count/total | pct | capture 2 count/total | pct | ... |
capture rows: raw sample report sha256, driver record sha256 (digests only)
```
Validator rules: schema and exact key set; digests 64-hex; counts and totals integers and `pct` recomputed from them (refuse a stated percent that differs by more than rounding); the verdict is recomputed (promote iff some `(symbol,image)` has count*100 >= 20*total in EVERY capture and captures >= 2, else `no-cheap-win`; a mismatch is `decision-verdict-mismatch`); `prof03` must be `not-triggered` iff verdict is `no-cheap-win`; `image_sha256` equals the pinned constant; the claim sentence is present verbatim and none of the forbidden claim words appear unnegated (reuse the idea of Phase 42's `doc_claim_check`); hygiene: no match for `GBL_HY_HOME`-style patterns, no email, no credential shapes (reuse the regexes' intent; `scripts/hygiene.sh --tree` also runs in CI over the file). The file must carry no raw sample text beyond symbol names, no ROM-derived bytes (only digests), and no absolute path.

Counts are public-safe numbers, so the CI test can recompute the verdict from the tracked file with no private evidence, which is what makes the record a real gate rather than prose.

### Pattern 8: Matched Release pair methodology for PROF-03 (reuse)

- Order and statistics: `abba_order(pair_count)` yields `("a","b")` for even pairs and `("b","a")` for odd [VERIFIED: phase41_measure.py:505-506]; `stats()` gives min, median, max, spread; per-pair `b - a` deltas with signs; `bounded_int(1, 12)` pairs, default 6; `LAUNCH_GAP_SECONDS = 0.05`, `PAIR_GAP_MAX_NS = 10 s` (a gap over 10 s between consecutive launches invalidates the series, `pair-gap-invalid`). Reuse these; for this comparison slot a = baseline driver, slot b = candidate driver, both plain `core`, both Release, same fixture, same extended schedule, UNSAMPLED (sampling perturbs timing).
- Phase 37 acceptance rule to reuse for the verdict [VERIFIED: phase37_compare.py:1554-1593]: improvement is "verified" only if `median_pair_delta > 0` AND `median gain > fresh baseline spread`; otherwise "pending: gain does not clear historical spread". Express in elapsed-time terms: candidate faster in the median paired delta and the median elapsed gain exceeds the baseline's own max-min spread. Report all six (or more) deltas and signs, median, min/max, spread.
- Host variance is large: the same binary took 31 to 43 s and Phase 41 recorded plain spreads up to 0.9 s on 1.4 s runs. With 6 pairs of ~30-40 s runs the series costs about 7 to 9 min; do not lower `--pairs` below 6 (PROF-03). Same-runner repeatability: both slots run in one session on one host, alternating; if the load is unstable (the Phase 42 note: host load average 43-55 caused timeouts) refuse to claim and re-run rather than widen the claim.
- Invariants a fix must hold (per launch and across slots a/b): `final_cycles`, `retired_instructions`, `frame_sha256`, `ram_sha256`, `events_sha256`, `epoch_reached` identical to the baseline values (Phase 41 `check_guest_work_equal` run on the union of baseline and candidate records, plus pinned expectations from the baseline run). Add: `core-pcm` variant equality of `pcm_bytes` and `pcm_sha256` baseline vs candidate on the long window (audio-state digest; the driver supports it and the buffer is affordable), and equality at the Phase 41 `--last-epoch 10` window and the Phase 40 witness cross-check (`witness_crosscheck` already compares `final_cycles`, frame, RAM, events digests). Because frame and RAM digests are constant for epochs 10 to 190, they cannot detect a change that only perturbs transient state; the retired-instruction and cycle counts, PCM digest and the repo suites are the real guards.
- Claim wording: fixture sha256, host (Darwin arm64, Release `-O3 -DNDEBUG`), profile (agb, direct-start, bios none, rom-only, save none). No real-time, frontend, hosted, audio or hardware claim; no CI speed threshold (PROF-04).

### Pattern 9: Where the fix seam is (for the plan, not a mandate)

Read this session [VERIFIED: src/machine.c:3028-3075, 3727-3830, 4189-4260; include/gamebloke/gamebloke.h:350-410]: `gbl_machine_time_copy_preview` begins with `*preview = (gbl_machine_time_preview){ 0 };` (the `__bzero` leaf) then field-copies, including `preview->audio = machine->audio` twice-equivalent (`audio`, `audio_prepared`), `ppu`, `events[]`, `input_events[]`; `gbl_machine_prepare_operations_audio_internal` builds a local `gbl_machine_time_preview candidate;`, calls the copy, advances, then ends with `*preview = candidate;` (the `_platform_memmove` leaf); `gbl_machine_commit_time_checked` copies the whole `events[]` and `input_events[]` arrays back (`for index < GBL_EVENT_CAPACITY` and `GBL_INPUT_EVENT_CAPACITY`) on every commit. `sizeof(gbl_machine_time_preview)` is 34,768 bytes (compiled this session on this host). The existing design ("whole-private-machine-candidate", commit-or-refuse) is why the copies exist: `*preview` must be untouched when the call refuses. Candidate bounded changes, each its own commit and each separately proven by the A/B series: (a) drop the zero-initialization for fields the copy then overwrites (keeping zero for fields it does not copy such as `ppu_memory_writes` counts), (b) avoid the final whole-struct `*preview = candidate` when the caller's preview is dead (needs reading every caller: `src/cpu.c` `gbl_cpu_build_time_operations` and `gbl_cpu_run_audio`). The planner should treat (a) as the `__bzero` leaf and (b) as the `_platform_memmove` leaf, and require guest-cycle/instruction equality plus the full suites after each. This is a recommendation from reading, not an experiment: whether either gives a measurable gain is exactly what the matched series decides.

### Anti-Patterns to Avoid
- **Editing `phase36_profile.py`, any `OWNER_FILES` entry, or `phase37_arm.py`/`phase37_compare.py`** (CONTEXT; they also have a 3.8-era self-test surface and TASK_FILES treatment).
- **Sampling the pair-comparison runs.** `sample` at 1 ms slows the target; pairs are unsampled.
- **Using one capture's percentage.** The rule is "in every capture"; the decision validator must recompute it from counts.
- **Computing a leaf by inclusive count.** Inclusive rows overlap their descendants (`main` is 100%); only exclusive counts, per CONTEXT.
- **Claiming a real-time or speed verdict** anywhere; the record is a dated characterization.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Schedule constants (press cycle, hold, frame cycles) | New constants in the harness | `phase41_measure.derive_schedule` (reads the oracle and facts files, checks facts image digest) | Single source; staleness is detected by schedule-source digests |
| Strict driver JSON parse and clean-run check | A second parser | `parse_record`, `is_clean`, `classify_sample`, `check_guest_work_equal` from phase41 | Exact key vocabulary and equality rules already unit-tested (94 tests) |
| Bounded process runs, private atomic writes, strict JSON | Ad hoc `subprocess`/`open` | `phase35_benchmark.run_bounded`, `atomic_write_private_file`, `strict_json_bytes`, `read_regular` | Same containment, caps and 0600 handling as Phase 41 |
| ABBA order and spread statistics | New scheduling code | `abba_order`, `stats` | Matches Phase 41 receipts and docs |
| Symbolication / UUID | Parsing Mach-O yourself | `sample` symbol table + `dwarfdump --uuid` | System tools, no dSYM needed |
| Hygiene of tracked text | Ad hoc checks | `scripts/hygiene.sh --tree` runs in CI; add a harness-side check only for decision-specific fields | Existing gate already covers home paths, emails, credentials |

**Key insight:** every piece except the `sample` report parser and the decision validator already exists and is tested; the new work is thin glue plus a parser that is conserved by construction (exclusive counts sum to the thread total).

## Runtime State Inventory

Not a rename/refactor/migration phase. Omitted. (State that does exist: the local Phase 41 `private/` receipts become `stale-driver` after the driver is rebuilt with the raised cap; nothing else is cached or registered.)

## Common Pitfalls

### Pitfall 1: The epoch cap silently blocks the whole phase
**What goes wrong:** `--last-epoch 190` is refused `rkanoid-measure: arguments-invalid: --last-epoch` (exit 2) with the unmodified driver; a plan that assumes "just a new argument" fails at the first launch.
**Why:** `MEASURE_EPOCH_MAX 31u`. **How to avoid:** make the one-line raise the first task, with a unit-visible control (the harness test that a stub driver rejecting a too-large epoch yields a stable `arguments-invalid` classification). **Warning signs:** exit 2 with `arguments-invalid` and the argument name.

### Pitfall 2: Rebuilding the driver invalidates the Phase 41 receipt
**What goes wrong:** `phase41_measure.py validate --require-files` on the old receipt raises `stale-driver` after `cmake --build ... --target rkanoid_measure`. **How to avoid:** expected; document in the profile section; build baseline and candidate drivers into separate directories and bind each receipt to its own driver sha256. Do not "fix" the Phase 41 receipt.

### Pitfall 3: Weak digest oracle
**What goes wrong:** frame/RAM digests are constant from epoch 10 to 190 (probe), so a change that breaks time evolution but not the idle loop still "passes". **How to avoid:** require cycles and retired instructions equal, `core-pcm` digest equal, the Phase 41 window (`--last-epoch 10`) equal, the witness cross-check, and the complete CTest suites; say in the record that digest equality is repeatability, not an oracle (AGENTS.md: "Hashes establish repeatability unless backed by an independent oracle").

### Pitfall 4: New CTest row breaks the Phase 41 inventory-adjacency test
**What goes wrong:** `test_phase41_measure.check_inventory` requires the rows immediately around `gates.phase41.measure.unit gate,unit` to be exactly `gates.phase37.receipts.unit gate,unit` before and `gates.python.nc.broken_arm control,gate` after [VERIFIED: tests/gates/test_phase41_measure.py `ROW_BEFORE`/`ROW_AFTER`, read this session]. Any new `gates.phase43.*` row sorts between them (`phase41` < `phase43` < `python`) and fails `row-position`. Also `test_no_threshold_or_measurement_test_is_registered` requires `len(re.findall(r"phase41", ci_gates.cmake)) == 3` and that no other tracked `*.cmake` under `tests/` mention "phase41"; the phase43 registration must not contain that token.
**How to avoid:** in the same commit, update `ROW_AFTER` in `test_phase41_measure.py` to the new row (an edit to a Phase 41 test file, not to any pinned file), or choose it deliberately and keep the byte-sort order (the test also asserts the whole inventory is byte-sorted). Register with `TIMEOUT 60` like Phase 41 and give the test a matching `check_inventory/check_registration` pair.

### Pitfall 5: `sample` redacts the path and the redaction contains a home-like token
**What goes wrong:** the `Path:` line reads a placeholder that starts with the macOS home root plus the literal word USER; the repo hygiene home-path regex (macOS or Linux home root followed by a name) matches it, so pasting it into any tracked file fails `hygiene.tree`. Phase 36 built its placeholder with string concatenation to avoid this (`HOME_PLACEHOLDER_PATH` is assembled from two string pieces) [VERIFIED: phase36_profile.py:50]. **How to avoid:** never write the Path line, the Binary Images path, call-graph source paths or `ps` output into tracked files; the decision record carries symbol names, counts, digests and the UUID only; harness unit-test fixtures build such strings by concatenation. Phase 42 had to fix exactly this in a tracked file (42-06 deviation, commit 79ebd79).

### Pitfall 6: Sampling attach race and the "window"
**What goes wrong:** no begin marker, so the first tens of milliseconds (ROM read, sha256) may be unsampled and the report covers the menu epochs too. **How to avoid:** document the window honestly (fresh start to epoch 190; menu is epochs 0-5, about 3%); compute the guest-time claim from the driver's `final_cycles` (>= 50,331,648 after the bound epoch), not from wall time. If a stricter in-game-only profile is wanted, an additive stderr "window begin" marker in the driver is possible later; it is not needed for the 20% decision.

### Pitfall 7: Host variance and load
**What goes wrong:** the same binary ran 22-43 s depending on host load; a timeout tuned to one run kills the next. **How to avoid:** per-launch timeout >= 180 s (Phase 42 lesson: timeouts are hang detectors, about 1.5x observed maximum; do not retry on failure), check `uptime` load average before a series and record it in the receipt, never widen the claim to hide variance, and keep any speed number as a dated characterization.

### Pitfall 8: Python compatibility gate
**What goes wrong:** `CompatTests` forbid Python 3.9+ APIs outside comments (`str.removeprefix/removesuffix`, `math.prod/lcm`, `functools.cache`, `zoneinfo`, `Path.is_relative_to`, `Path.readlink`, `itertools.pairwise`, `datetime.UTC`, `zip(strict=)`, subscripted builtin generics `list[...]`, dict-union operators, `match` statements) and require exactly one `from __future__ import annotations`; CI declares Python 3.8+ for gate tests (`find_package(Python3 3.8 ...)`) while this host runs 3.15.2, so violations pass locally and fail in CI [VERIFIED: test_phase41_measure.py CompatTests and ci_gates.cmake:166-170]. **How to avoid:** copy the `CompatTests` class for the new script and test file (use `typing.List/Dict/Optional`).

### Pitfall 9: Static functions and ICF in symbol attribution
A leaf named `<deduplicated_symbol>` or inlined helper cannot be ranked by name; keep them as explicit rows, report `unresolved` separately, and refuse a decision when unresolved >= leader (phase36 rule).

## Code Examples

### Raise the cap (the only driver change)
```c
/* tests/witness/rkanoid_measure.c  [VERIFIED: current text "#define MEASURE_EPOCH_MAX 31u"] */
-#define MEASURE_EPOCH_MAX 31u
+#define MEASURE_EPOCH_MAX 255u
```

### Driver argv for the long window (reuse phase41 helpers)
```python
# Source: tests/gates/phase41_measure.py (derive_schedule, driver_argv) -- imported, not copied
sched = measure.derive_schedule(ROOT)
long_sched = dict(sched)                       # same override idea as control_stop_command
long_sched["last_epoch"] = 190
long_sched["deadline_cycle"] = 190 * sched["frame_cycles"] + sched["sample_offset"]   # 53567624
argv = measure.driver_argv(driver, long_sched, fixture, measure.FIXTURE_SHA256, "core", "capture-01")
```
Probe values with these arguments: `events 0:0,1100000:8,1942688:0`, `events_sha256 a14f141bd5bd4e432a05b7e3d5b37ad353f6a52cb34bdfdf11d2caf815a05a35`, `blocks 0x030003a8 size 0x1950 (6480)`, `stack 0x03007e00 length 256` [VERIFIED: probe run and facts file].

### Exclusive counts from the call graph (conserving)
```python
# idea copied from phase36_profile.parse_call_graph (do not import it)
for node in reversed(thread_nodes):
    self_count = node["count"] - sum(c["count"] for c in node["children"])
    if self_count < 0: refuse("malformed-sample-counts")
# afterwards: assert sum(self_counts) == thread_total  (probe: 25286 == 25286)
```

### Capture skeleton
```python
child = subprocess.Popen(argv, cwd=str(ROOT), stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
# verify pid command + start identity via ps, then:
rc = run_bounded(["/usr/bin/sample", str(child.pid), str(cap_seconds), "1", "-fullPaths",
                  "-file", str(raw_path)], timeout=cap_seconds + 20, check=False)[0]
out, err = child.communicate(timeout=30)   # driver already exited when sample returned
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Phase 36 profiled the title workload with `phase35_rkanoid` and a private `-g` copy plus dSYM | Profile the plain Release driver; names resolve from the symbol table | probed this session | No separate profile build, so the profiled binary IS the measured binary |
| Phase 41 window of 10.7 frames (3.0M cycles) | 190-epoch window (53.6M cycles, 3.19 s guest) | this phase | Needs the driver cap raise; about 30-45 s wall per run |

**Deprecated/outdated:** none relevant.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The nearest-caller attribution of frameless libc leaves (`_platform_memmove`, `__bzero`) from `sample` is correct (link-register parent) | Pattern 3/4 | A wrong caller would point the fix at the wrong function; mitigated by reading source and the A/B series |
| A2 | Removing the preview zero-init or the final whole-struct copy is safe wrt commit-or-refuse semantics and callers | Pattern 9 | A refusal path could leave a partially written preview; the plan must read every caller and keep `*preview` untouched on non-OK |
| A3 | 255 is a sufficient new epoch cap and the PCM buffer at 190 epochs (25 MB) is acceptable | Pattern 1 | If memory limits bite, cap `core-pcm` equality at a smaller epoch |
| A4 | The IN_GAME idle state remains static with this schedule on other hosts/builds | Pattern 2 | Digests could differ per build; the plan pins values from the baseline run, not from this probe |
| A5 | The probe percentages (39.3/34.3 and 42.0/32.2) will repeat in the harness-produced captures | Summary | If a leaf falls under 20% in one capture, the verdict is no-cheap-win; the validator recomputes it either way |
| A6 | `sample` behavior (report written when the target exits) holds on other macOS versions | Pattern 3 | Local-only harness on this host; refuse with a stable code if the report is absent |

## Open Questions (RESOLVED)

1. **What exactly is "the receipt" PROF-01 binds to?** (RESOLVED: a new Phase 43 capture receipt binding driver digest, image digest, schedule digests and guest-work fields; see CONTEXT research amendment and plan 43-01)
   - Known: the Phase 41 `measurement.json` binds the pre-edit driver; rebuilding makes it stale.
   - Unclear: whether the owner expects binding to that Phase 41 file.
   - Recommendation: bind to a new Phase 43 capture receipt that records fixture digest, schedule-source digests (oracle and facts, as Phase 41) and driver digest; mention the Phase 41 receipt only by file name and its recorded schedule digests. Flag in the plan as a CONTEXT interpretation.
2. **Should one change address both leaves?** (RESOLVED: no; one commit and one matched A/B series per promoted leaf, the second leaf only after the first is measured; see CONTEXT amendment and plans 43-07 and 43-08) CONTEXT says one bounded change per promoted leaf in its own commit. memmove and bzero originate in the same struct handling, so two commits touching adjacent code is fine, but each needs its own A/B series (12 more runs, about 7-9 min each).
3. **Menu inclusion in the profile window.** (RESOLVED: accepted and stated in the record as a labelled limitation; see CONTEXT amendment and plan 43-04) Accepted as about 3% of the samples (Pitfall 6); revisit only if a leaf sits near 20%.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| `/usr/bin/sample` | captures | yes | macOS 26.6.2 (25G83), no sudo needed (probed) | none; harness refuses `sampler-unavailable` off macOS |
| `/usr/bin/dwarfdump` | UUID binding | yes | system | none |
| `/usr/bin/atos` | optional symbolication | yes | system | not needed |
| cc / cmake / ninja, Release build dir `build/diagnostics-arm` | driver build | yes (`CMAKE_BUILD_TYPE:STRING=Release`) | AppleClang `-O3 -DNDEBUG` | - |
| Python 3 | harness | yes | 3.15.2 locally; CI gates assume 3.8+ | - |
| Pinned fixture `private/phase35-matched-release-baseline/evidence/fixture/rkanoid-fast-smoke.bin` | all captures | yes, locally (182,816 bytes) | sha256 `b04e9232...3a97b48` | none on a fresh clone: harness refuses `private-evidence-missing` |
| Driver binary `build/diagnostics-arm/rkanoid_measure` | captures | yes (built 17:35) | arm64 Mach-O, UUID `93E73534-2517-380A-B489-1A45AB84DC9E` before the edit | rebuild: `cmake --build build/diagnostics-arm --target rkanoid_measure` |
| Locked toolchain `build/toolchains/arm-none-eabi` | only for the witness cross-check route | yes | - | - |

**Missing dependencies with no fallback:** none locally. On a fresh clone or hosted runner the capture route is unavailable by design (deferred hosted-runner profile).

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Python `unittest` (stdlib) driven by CTest, same as `gates.phase41.measure.unit` |
| Config file | none; registration in `tests/ci_gates.cmake`, row in `tests/inventory/ci.txt` |
| Quick run command | `cd tests/gates && python3 -B -m unittest -v test_phase43_profile` (Phase 41's 94 tests take about 1.3 s) |
| Full suite command | `ctest --test-dir build/ci -R "gates\.phase(37\|41\|43)" --output-on-failure`, then `sh scripts/verify-phase37-fast.sh` (configured `workflow.test_command`) |

### Phase Requirements to Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PROF-01 | Argv built with extended epoch; sample-report parser: exclusive counts conserve thread total; identity binding refuses wrong pid, wrong UUID, wrong arch, mismatched launch time; capture refuses without private fixture (exit 2) | unit with stub driver and a stub `sample` writing a synthetic report built from concatenated pieces | `python3 -B -m unittest -v test_phase43_profile` | no, Wave 0 |
| PROF-01 | Guest-work equality across captures; differing `final_cycles` or frame digest refused | unit | same | no, Wave 0 |
| PROF-02 | `validate-decision` recomputes verdict from counts; negative controls: promote claimed with a leaf at 19.9% in one capture, single capture, percent that differs from counts, wrong image digest, `prof03` inconsistent with verdict, claim-word overreach, home path or email, extra key | unit, plus the same validator run on the real tracked `43-DECISION.md` | same | no, Wave 0 |
| PROF-03 | A/B comparison: ABBA order, guest-work equality baseline vs candidate, refuse on a changed `retired_instructions`/PCM digest, verdict rule (median delta > 0 and gain > baseline spread) with synthetic series for both outcomes | unit; the real series is a local run, not CI | same | no, Wave 0 |
| PROF-04 | No CI speed threshold: only `gates.phase43.profile.unit` registered, no other `phase43` token in any other `tests/**/*.cmake`, registered test has no elapsed threshold | unit (copy the Phase 41 registration tests) | same | no, Wave 0 |

### Negative Controls
- Decision validator: the mutation list above (each must fail with its stable code).
- Parser: report with one indentation off-by-one column, a thread row with children summing above its count, a missing `Call graph:`, unresolved samples at least equal to the leader.
- Capture: driver exit non-zero, malformed driver JSON, timeout (stub `__sleep`), `sample` rc non-zero, report absent. Copy the Phase 41 stub-driver pattern (stub script reading a mutation table from an environment variable).
- Real-driver control kept local: run the real driver with `--last-epoch 190` against a deliberately wrong `--image-sha256` and expect `image-sha-mismatch`; and a fix candidate that is intentionally perturbed (for example changing one retired-instruction-visible behavior in a scratch copy) must fail guest-work equality.

### Sampling Rate
- **Per task commit:** the quick unittest command (about 1-2 s); `scripts/hygiene.sh --tree` after any tracked doc or record.
- **Per wave merge:** `ctest --test-dir build/ci -R gates.phase43` plus Phase 41 tests (Pitfall 4 coupling).
- **Phase gate:** `cmake --workflow --preset diagnostics-arm` and `sh scripts/verify-phase37-fast.sh` clean-tree, full CI green; PROF-03 branch additionally the local A/B receipt.

### Wave 0 Gaps
- [ ] `tests/gates/phase43_profile.py` and `tests/gates/test_phase43_profile.py` (new)
- [ ] Driver cap raise in `tests/witness/rkanoid_measure.c` and a rebuilt local driver
- [ ] `tests/ci_gates.cmake` registration, `tests/inventory/ci.txt` row, and the `ROW_AFTER` adjustment in `test_phase41_measure.py` (Pitfall 4)
- [ ] Docs section in `docs/verification.md` ("In-game profile") with the claim ceiling, plus the decision record file

## Security Domain

`security_enforcement` is enabled (ASVS level 1, block on high) [VERIFIED: .planning/config.json].

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | no accounts or sessions |
| V3 Session Management | no | - |
| V4 Access Control | yes (local evidence) | evidence only under `private/` or `build/`, 0600 files, per-component `lstat` symlink refusal (`mkdir_private`, `contained_path`) |
| V5 Input Validation | yes | strict JSON with key vocabulary and size caps (`strict_json_bytes`, `DRIVER_OUTPUT_LIMIT 65536`), bounded sample report size (phase36 used `MAX_SAMPLE = 12_000_000`; this report was 75 KB), regex-validated hex digests, argv lists only (no shell), integer bounds on epochs/pairs/timeouts |
| V6 Cryptography | yes (integrity only) | `hashlib.sha256` for identity; never hand-roll |
| V12 Files and Resources | yes | rights: the fixture is a rights-bearing local file; only its digest enters tracked files; no game bytes, BIOS or saves in records; driver opens the ROM `O_NOFOLLOW` read-only (existing) |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Report/driver substitution (stale or foreign binary profiled) | Spoofing | pid + argv + `ps` start identity, sha256 before and after, Binary Images UUID equals `dwarfdump --uuid` |
| Path traversal / symlink in evidence tree | Tampering | repository-relative contained paths, lstat walk, refuse symlinks |
| Hung or runaway child | Denial of service | process-group kill on timeout, bounded output |
| Host paths, emails or credentials in tracked decision text | Information disclosure | hygiene gate over the file; record carries symbols, counts and digests only; `sample` Path line never copied |
| Overclaiming from one host | Repudiation/integrity | pinned ceiling object and claim sentence validated by the decision validator |
| Untrusted sample text parsed as code | Tampering | parse by regex only, never eval; fail closed on malformed counts |

## Sources

### Primary (HIGH confidence)
- Repository files read this session: `AGENTS.md`, `43-CONTEXT.md`, workstream `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md`, `tests/witness/rkanoid_measure.c`, `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_measure.py`, `tests/gates/phase36_profile.py` (lines 890-1370), `tests/gates/phase37_arm.py` (OWNER_FILES region and reconstruction), `tests/gates/phase37_compare.py` (summarize_comparison), `tests/gates/rkanoid_witness_oracle.cmake`, `tests/witness/rkanoid-witness-facts.txt`, `tests/diagnostics.cmake`, `tests/ci_gates.cmake`, `scripts/hygiene.sh`, `docs/verification.md` (in-game measurement section), `src/machine.c` (preview functions), `include/gamebloke/gamebloke.h` (preview struct), `.planning/config.json`, Phase 42 summaries 05 and 06.
- Local probes this session (one macOS 26.6.2 arm64 host): throwaway cap-raised driver (digests and wall times at epochs 10, 40, 100, 190), `/usr/bin/sample` at 1 ms on the 190-epoch run and on the real built driver at epoch 31, `dwarfdump --uuid`, `sizeof(gbl_machine_time_preview)`. Raw outputs are in the session scratchpad and were not committed.

### Secondary (MEDIUM confidence)
- none beyond the repository (no web research was needed; `sample(1)` behavior was established empirically on the target host).

### Tertiary (LOW confidence)
- Interpretation of PROF-01 "the receipt" (Open Question 1) and the fix seam (Pattern 9) are reasoned from code, not measured.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - stdlib plus system tools, all probed.
- Architecture: HIGH - mirrors Phase 41/36 patterns read in full.
- Pitfalls: HIGH for 1-5 and 8 (read or reproduced), MEDIUM for 6, 7, 9.
- Fix seam: MEDIUM - source reading plus one profile, no experiment yet.

**Research date:** 2026-12-05
**Valid until:** 2026-12-12 for host timing figures (fast-moving: host load and macOS updates); the code facts stay valid until `tests/witness/rkanoid_measure.c`, `src/machine.c` or the Phase 41 script change.
