# Phase 41: In-Game Measurement and Stop-Reason Triage - Research

**Researched:** 2026-12-05
**Domain:** headless emulator-core measurement driver (C) plus a local-only Python receipt gate; stop-reason recording
**Confidence:** HIGH for measurement design and stop surface (run on this host); HIGH for Phase 39 wiring facts (read and run); MEDIUM for the follow-on evidence (copied from retained Phase 36/37 records, not re-run)

Confidence labels used below: **VERIFIED-RUN** (observed by running on this host this session), **CITED-SRC** (read in the repo source/planning record this session), **ASSUMED** (not verified; needs confirmation). Scratch for the prototype lives under `/private/tmp/claude-501/s/598475269132/scratchpad/p41/` (not in the repo; the repo is clean apart from the pre-existing untracked `.planning/sessions/`).

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Evidence ceiling (locked, MEAS-02)**
- Patched fast-boot build (`b04e9232...`), one host, headless, BIOS-none, ROM-only. No frontend, audio, adapter, hardware or real-time claim (measured throughput is far below 59.7 FPS and is reported as such, not as a pass or fail). Any speed number is "this workload, this host, this build".

**D-01 Workload and driver**
- The workload is the Phase 40 schedule (START mask 8, hold 3 frames from cycle 1,100,000) run from fresh state through the in-game transition to the bound sampled window (epochs 3..10). Reuse the Phase 40 `--events` parsing and schedule constants; do not duplicate the schedule definition by hand (derive from the same constants or the witness facts).
- The existing `tests/benchmarks/phase35_rkanoid.c` driver is title/idle only and has no input-schedule or run-to-state mode; do NOT edit it. Add a NEW driver (for example `tests/witness/rkanoid_measure.c`) built like `rkanoid_witness`, which runs the schedule, times the measured window with a monotonic clock, and emits JSON: guest cycles, retired instructions, frame sha, oracle RAM sha, `cpu.stopped`, `cpu.stop_reason`, last termination and reason, elapsed ns. It must RECORD a stop instead of refusing it, so WIT-04 captures it.

**D-02 Matched pair, spread, separation**
- Mirror the v11 shape: six adjacent balanced pairs in ABBA order with a small launch gap, per-variant min/median/max/spread of elapsed and FPS, paired deltas, and a guest-work equality check (cycles, instructions, frame sha, oracle RAM sha equal across all samples; refuse `guest-output-mismatch` otherwise).
- Variants separate guest work from capture: A = core only (no video/audio capture), B = the same workload with the capture path the v11 Phase 35 modes use (core, core-pcm and the video-hash mode as available in the driver without frontend code). Capture-versus-guest separation is the B-minus-A delta in elapsed and frame/PCM bytes. If a mode would need frontend/libretro code that cannot run headless in the new driver, report only the modes that can and say so; do not claim a frontend number.
- Report spread honestly; do not state a speedup or regression verdict (there is no baseline/candidate revision pair in this phase); this is a characterization.
- The measurement script is new (for example `tests/gates/phase41_measure.py`); it may import read-only helpers (`run_bounded`, strict JSON, `sha_file`) from `phase35_benchmark.py` but must not edit it. Do NOT edit `phase35_benchmark.py`, `phase36_profile.py`, `phase37_arm.py` or `phase37_compare.py` or any `OWNER_FILES` entry in `phase37_arm.py` (AGENTS.md, CMakeLists.txt, `adapters/libretro/gamebloke_libretro.c`, `cmake/CheckContract.cmake`, `contracts/evidence.json`, `docs/evidence-contract.md`, `docs/retroarch-first-use.md`, `tests/gates/contract_case.cmake`, `tests/inventory/ci.txt`, `tests/libretro_frontend_test.c`).

**D-03 Local-only evidence, no CI speed gate**
- Measurement is local-only with receipts under the ignored `private/phase41-measurement/evidence/` tree, following the Phase 39 contract: on a fresh clone without `private/` the measurement command exits 2 with `private-evidence-missing` (add the same guard and a unit test). Hosted CI gets only cheap deterministic checks: unit tests for the script's parsing, validation and refusal paths, registered under the Phase 39 `gates.*` CTest wiring (and its `tests/inventory/ci.txt` rows only if truly required; `ci.txt` is an owner-pinned snapshot recorded-but-unchecked since Phase 39, check `LIVE_UNCHECKED` behavior and the preflight before editing; prefer an inventory-free approach if one exists). No speed threshold in CI (characterization only, per the Phase 37 CI disposition).
- Add a `validate` path for the new receipt kind following the Phase 39 pattern (schema, digest, stale-driver, ceiling fields, negative controls).

**D-04 Stop-reason recorder (WIT-04)**
- The script collects every record's CPU stop (`cpu.stopped`/`stop_reason`), run termination and reason, and any refusal string into a `stops[]` table in the receipt with the cause text. An empty table must be stated explicitly ("no stop met; ended at cycle budget"). Unexpected stops fail the measurement (never silently skip).
- Telling SWI from IRQ requires `machine->cpu.stop_reason` (`SWI_NO_BIOS`, `IRQ_NO_BIOS`); the run-level reason alone collapses them to `GUEST_STOP`.

**D-05 Owner decision on SWI/IRQ (blocking-human)**
- If any run stops on `SWI_NO_BIOS` or `IRQ_NO_BIOS` (or another BIOS-none stop), the script exits with a distinct code, writes `OWNER-DECISION.md` into the evidence dir (cause, the BIOS-none boundary, options: owner BIOS/HLE authority, stay BIOS-none, defer), and the GSD run must STOP at a `blocking-human` gate for the owner. Do not implement HLE, add BIOS bytes or work around it. Absent such a stop, no owner action is needed. Phase 40 evidence suggests none occurs (VCOUNT polling), but that is an inference to be measured.

**D-06 Follow-on performance work (recorded, not started)**
- Record in the phase SUMMARY/ROADMAP rolling horizon, with promote-or-defer evidence and without starting: (a) re-profile the in-game workload; the Phase 36 leaf was `_platform_memmove` in `machine.c` (about 4.5k samples, candidate gave +73%, 4.31 to 7.46 FPS on the title/neutral fixture); promote only if a leaf is above ~20% of sampled time and same-runner repeatability holds; (b) hosted-runner variance measurement before any speed gate (defer); (c) real-time throughput toward ~59.7 FPS (future requirement).

### Claude's Discretion
Driver and script names, the exact variant set that is feasible headlessly, receipt field names, unit-test structure, and whether the measurement is exposed through a small shell wrapper, within the constraints above.

### Deferred Ideas (OUT OF SCOPE)
- CI speed threshold, hosted-runner variance study, real-time throughput work, BIOS-less SWI/IRQ handling, frontend (RetroArch) session measurement: all roadmap items, not in this phase.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| WIT-04 | Any stop reason, refusal, or unsupported-behavior stop met on the transition path is recorded with its cause. A BIOS-none SWI/IRQ stop is escalated to the owner as a decision and is not worked around. | Observed path ends with `cpu.stopped=0 stop_reason=0 termination=1 (TIMEOUT) reason=2 (CYCLE_BUDGET)`, so `stops[]` is empty on this path (VERIFIED-RUN). The recorder, the exit-code split, and the OWNER-DECISION.md template are specified in sections "Stop surface" and "Owner-decision mechanism". The recorder is proven against a real SWI stop with the generated `owned-arm-swi.gba` diagnostic (stop_reason 6) (VERIFIED-RUN). |
| MEAS-01 | The exact in-game workload is measured with the v11 matched-pair Release method on the same host, with spread, guest-work equality, and capture-versus-guest separation reported. | New driver runs the schedule to the epoch-10 sample deadline; variants core / core-pcm / core-video-hash all produce byte-identical guest work (VERIFIED-RUN); six ABBA pairs per A/B pairing; measured spread and deltas in "Measurement facts". |
| MEAS-02 | Results state their ceiling; follow-on performance work is recorded as a roadmap item with promote-or-defer evidence, not started. | Ceiling fields are fixed in the receipt and enforced by `validate`; the promote-or-defer table with Phase 36/37 numbers is in "Follow-on performance options". |
</phase_requirements>

## Summary

The Phase 40 in-game workload (schedule `0:0,1100000:8,1942688:0`, run from fresh state to the epoch-10 sample deadline) costs about 1.40 s of wall time per run on this host: 3,006,347 guest cycles, 335,358 retired instructions, about 7.6 guest frames per second, about 0.128 of real time (VERIFIED-RUN). Twelve back-to-back runs of the core-only variant ranged 1368 to 1434 ms (spread 66.6 ms, 4.8% of the median 1400 ms) and every run produced identical cycles, instructions, frame sha and RAM sha. A full matched-pair series (about 24 driver launches) therefore costs roughly 45 s, cheap enough to run locally on demand.

A headless A/B pair is feasible without any libretro frontend code, using three core-API variants that differ only in what is done at each frame deadline: **core** (A: `gbl_cpu_run` only), **core-pcm** (B1: `gbl_audio_capture_begin` + `gbl_cpu_run_audio` per frame, the same calls the Phase 35 `core-pcm` mode makes), and **core-video-hash** (B2: SHA-256 of `machine->video_frame` at each deadline, the core-level analogue of Phase 35 `retro-video-hash`). Guest work was byte-identical across all three (VERIFIED-RUN). PCM capture costs about +327 ms (+22%, every one of six pairs positive); the per-frame video hash is below the noise floor (median paired delta -35 ms, signs mixed). The Phase 35 `retro-*` modes are NOT feasible for this workload: the libretro adapter sets a one-event input timeline at the current cycle on every `retro_run`, so it cannot express a press at cycle 1,100,000 and guest work would not be equal (CITED-SRC adapter lines 451-454).

No SWI/IRQ (or any other) stop occurs on the path: `cpu.stopped=0`, `stop_reason=0`, last termination `1` (`GBL_RUN_TIMEOUT`), last reason `2` (`GBL_RUN_REASON_CYCLE_BUDGET`) at epoch 10; a longer scan to epoch 40 (11.4M cycles) also showed no stop (VERIFIED-RUN). The in-game scene is static under this schedule: the frame sha and RAM sha at epoch 40 equal those at epoch 10, so the frame/RAM digests prove equality of final state, while cycles and instructions are the strong work-equality fields. The Phase 39 wiring means the new CI unit test needs exactly one new `tests/inventory/ci.txt` row (the junit inventory check is exact; there is no inventory-free way to register a new CTest), and Phase 39 already moved `ci.txt` to `LIVE_UNCHECKED`, so this edit is the sanctioned pattern (preflight verified to pass with live drift).

**Primary recommendation:** add `tests/witness/rkanoid_measure.c` (CMake target next to `rkanoid_witness`, no CTest registration, no diagnostics inventory change), add `tests/gates/phase41_measure.py` that derives the schedule from `rkanoid_witness_oracle.cmake`, runs 2 x six ABBA pairs against the retained digest-pinned fixture, writes a `gamebloke.phase41-measurement/1` receipt under `private/phase41-measurement/evidence/`, and register one `gates.phase41.measure.unit` CTest (plus one `ci.txt` row).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Run schedule to epoch-10 deadline, time the window, report guest facts and CPU stop | C driver (`rkanoid_measure`, links `gamebloke_core`) | - | Needs `machine->cpu`, `master_cycles`, raw `video_frame`; the core API is the only no-frontend route. |
| Schedule/constant derivation | Python gate (parses `rkanoid_witness_oracle.cmake`) | `tests/witness/rkanoid-witness-facts.txt` | One source of truth for press cycle, hold frames, frame cycles, sample offset, stack/blocks facts; no hand duplication. |
| ABBA ordering, launch gaps, spread, equality, stop classification | Python gate | - | Host orchestration and policy, stdlib only, reuses `run_bounded`/strict JSON. |
| Receipt, retained reports, `validate` | Python gate | `private/phase41-measurement/evidence/` | Local-only evidence, digest-bound like Phase 37 receipts. |
| Cheap deterministic checks in CI | CTest `gates.phase41.measure.unit` (unittest) | `tests/inventory/ci.txt` | Parsing, validation, refusal paths with stub drivers; no speed assertions. |
| Owner escalation | Python gate (exit code 3 + `OWNER-DECISION.md`) | GSD `blocking-human` gate | Authority decision, not machine-checkable. |

## Standard Stack

### Core
| Component | Version | Purpose | Why Standard |
|-----------|---------|---------|--------------|
| C driver `tests/witness/rkanoid_measure.c` | C17 (project standard, `CMAKE_C_STANDARD 17`) | Run schedule, time window, emit one JSON object | Same build shape as `rkanoid_witness`: `target_include_directories(... include src runner)`, `target_link_libraries(... gamebloke_core gbl_warnings)`, sources plus `runner/sha256.c` (CITED-SRC tests/diagnostics.cmake 137-141). Needs `src/audio_internal.h` (hence `src` in the include path) for `gbl_audio_capture_begin` / `gbl_cpu_run_audio`. |
| `tests/gates/phase41_measure.py` | Python 3.8-compatible (CI `find_package(Python3 3.8 ...)`; host has 3.15.2) | Orchestration, receipt, validate | Stdlib only, as every Phase 35-39 gate script. |
| `phase35_benchmark.py` helpers (`run_bounded`, `strict_json_bytes`, `sha_file`, `BenchError`) | repo head | bounded subprocess, strict JSON, digest | Import-safe: imported in a temp tree with no `private/`, no side effects, `__main__` guarded (VERIFIED-RUN). |

### Supporting
| Component | Purpose | When to Use |
|-----------|---------|-------------|
| `unittest` + `tempfile` + stub driver scripts | CI unit tests | all CI-registered tests (hermetic, no private/) |
| `tests/gates/python_gate_controls.py` mutation harness | optional mutation control for the new guard/validate | only if the planner wants a `gates.python.nc.*` control; requires extending its `COPY_GLOBS`, `CLEAN_TARGETS` and case table |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| CMake target for the driver | script compiles with `cc` on demand | Avoids touching `tests/diagnostics.cmake` but drifts from the Release flags (`-O3 -DNDEBUG` via the `diagnostics-arm` preset) and `gbl_warnings`; measurement validity prefers the CMake target. The 4-line stanza adds no test and no inventory row (see Registration). |
| Libretro `retro-*` variants | none | Not feasible for this workload (frame-granular input, cannot press at cycle 1,100,000; also needs adapter code). |

**Installation:** none. No external packages are installed in this phase.

**Version verification:** not applicable (no registry packages). Toolchain facts: `build/diagnostics-arm` is `CMAKE_BUILD_TYPE=Release`, `CMAKE_C_FLAGS_RELEASE=-O3 -DNDEBUG`, `GBL_DIAGNOSTIC_STAGE=admitted`, `GBL_LANE=diagnostics` (VERIFIED-RUN, CMakeCache).

## Package Legitimacy Audit

No external packages are recommended or installed (C core + Python standard library only). The audit is therefore empty by construction.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| none | - | - | - | - | - | - |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 phase41_measure.py measure
   |
   | 1. require_private_evidence()  --absent--> exit 2 "private-evidence-missing" (before any build/run)
   | 2. derive schedule + epochs from tests/gates/rkanoid_witness_oracle.cmake
   |      (press, hold_frames, frame_cycles, sample_offset, last epoch)  + facts file (image sha, blocks/stack)
   | 3. build target rkanoid_measure in build/diagnostics-arm (Release, admitted)   [cmake --build ...]
   | 4. locate retained fixture private/phase35-.../evidence/fixture/rkanoid-fast-smoke.bin, check sha256 == b04e9232...
   v
 ABBA schedule: pairs i=0..5, order A,B if i even else B,A, for (core vs core-pcm) and (core vs core-video-hash)
   |        each sample = one fresh process:
   |        rkanoid_measure --rom R --image-sha256 S --events E --last-epoch 10 --variant V
   |              fresh machine -> set_input_timeline(E) -> t0 -> per-epoch deadline loop -> t1
   |              (variant adds: pcm capture per frame | sha256(video_frame) per frame) -> one JSON line
   v
 per-sample classify: exit/JSON strict -> stop table (cpu.stopped/stop_reason, termination/reason, refusal text)
   |   BIOS-none stop? --yes--> write OWNER-DECISION.md, receipt status owner-decision, exit 3
   |   other stop/refusal? --yes--> receipt status stopped, exit 4 (never skipped)
   v
 equality: cycles, instructions, frame sha, ram sha (and audio sha per pcm variant) equal across ALL samples
   |   else refuse guest-output-mismatch
   v
 stats: per-variant min/median/max/spread (elapsed, guest fps), paired deltas (B-A), launch gaps (<10 s),
        separation = B-A elapsed delta + pcm bytes + video hashes
   v
 receipt measurement.json (schema gamebloke.phase41-measurement/1) + retained raw driver lines (path+sha256)
   -> `phase41_measure.py validate --receipt ...` (schema, digest, stale driver, ceiling, owner-decision open)
```

### Recommended Project Structure
```
tests/witness/rkanoid_measure.c            # new driver (C17), built like rkanoid_witness
tests/gates/phase41_measure.py             # measure / validate subcommands (stdlib only)
tests/gates/test_phase41_measure.py        # unittest, registered as gates.phase41.measure.unit
tests/diagnostics.cmake                    # +add_executable(rkanoid_measure ...) inside the admitted+Release arm block
tests/inventory/ci.txt                     # +1 row: gates.phase41.measure.unit gate,unit
tests/ci_gates.cmake                       # +1 gbl_add_test (or extend the module foreach, see Registration)
docs/verification.md                       # short "In-game measurement" section (ceiling + how to run)
private/phase41-measurement/evidence/run-<UTCstamp>-<id>/   # ignored: measurement.json, records/*.json, OWNER-DECISION.md (only on a BIOS-none stop)
```

### Pattern 1: per-epoch deadline loop shared by every variant (guest work provably equal)
**What:** every variant iterates the same deadlines `e * 280896 + 197384` for `e = 0..10` and calls the same run primitive with the same budget arithmetic; variants differ only in the work done at a deadline (capture, hash). Segmentation therefore cannot differ between A and B.
**Evidence:** the run reproduced Phase 40 exactly: final cycles 3,006,347, RAM sha `08bea45a...`, frame sha `3f94b814...` for the real `rkanoid_witness` (segmented at epochs 3..10 only) and for the prototype (segmented at 0..10) (VERIFIED-RUN).
**Example (prototype that produced the numbers; condensed):**
```c
/* Source: scratch prototype built against build/diagnostics-arm/libgamebloke_core.a;
 * run-primitive calls copied from tests/benchmarks/phase35_rkanoid.c (phase35_direct_frame). */
for (e = 0; e <= last_epoch && !fail; e++) {
    uint64_t deadline = (uint64_t)e * GBL_PPU_FRAME_CYCLES + 197384u; /* 197120 + 264, as rkanoid_witness */
    uint64_t slack = 0;
    gbl_audio_capture cap = { 0 };
    if (pcm && gbl_audio_capture_begin(m, &cap, pcmbuf, GBL_AUDIO_MAX_CAPTURE_BYTES) != GBL_TIME_STATUS_OK) { fail = 1; break; }
    while (m->master_cycles < deadline) {
        gbl_run_options o = { 0 };
        o.cycle_budget = deadline - m->master_cycles + slack;
        st = pcm ? gbl_cpu_run_audio(m, &o, &res, &cap, staging, sizeof staging, deadline + 512u)
                 : gbl_cpu_run(m, &o, &res);
        if (st != GBL_RUN_STATUS_OK || res.termination == GBL_RUN_STOPPED) { /* RECORD, do not refuse */ stopped_flag = 1; break; }
        if (res.cycles == 0u) slack++;           /* same widening rule as rkanoid_witness */
    }
    if (pcm) append(cap.destination, cap.bytes_written);
    if (hash) gbl_sha256_span(m->video_frame, sizeof m->video_frame, vh);   /* core-level analogue of retro-video-hash */
}
```
`GBL_PPU_FRAME_CYCLES` equals 280896 (CITED-SRC rkanoid_witness_oracle.cmake `WITNESS_FRAME_CYCLES`; the driver uses the macro). The final observation (`machine->cpu.stopped`, `machine->cpu.stop_reason`, `res.termination`, `res.reason`, `master_cycles`, `cpu.retired_instructions`, SHA-256 of `video_frame`, SHA-256 of IWRAM blocks+stack peek) is taken once after `t1`.

### Pattern 2: derive, do not copy, the schedule
`rkanoid_witness_oracle.cmake` defines the schedule inputs as `set(NAME value)` lines: `WITNESS_START_MASK 8`, `WITNESS_FRAME_CYCLES 280896`, `WITNESS_SAMPLE_OFFSET 197384`, `WITNESS_PRESS_CYCLE 1100000`, `WITNESS_HOLD_FRAMES 3`, `WITNESS_FIRST_EPOCH 3`, `WITNESS_EPOCHS 8`, `WITNESS_BLOCK_SIZE 40`, `WITNESS_BONUSX_OFFSET 34`, `WITNESS_STACK_ADDRESS 0x03007e00`, `WITNESS_STACK_LENGTH 256` (CITED-SRC, file read this session). `rkanoid_witness.cmake` line 441-442 builds the schedule as `release_cycle = press + HOLD_CYCLES` (`HOLD_CYCLES = HOLD_FRAMES * FRAME_CYCLES`) and `schedule = "0:0,${PRESS}:${MASK},${release}:0"`. The script parses the same `set(...)` lines with an anchored regex per name (refuse `schedule-constant-missing` if any is absent or non-numeric), computes `release = press + hold_frames*frame_cycles`, `last_epoch = first_epoch + epochs - 1` (= 10) and `deadline = last_epoch*frame_cycles + sample_offset` (= 3,006,344), and renders `0:0,1100000:8,1942688:0`. A unit test pins the rendered string and the three derived numbers as independent literals (they equal the build receipt `schedule=0:0,1100000:8,1942688:0`, VERIFIED-RUN from `build/diagnostics-arm/witness/rkanoid-witness-receipt.txt`). Facts for the oracle RAM sha (`gBlocks` 0x030003a8 size 6480 = 0x1950, stack window 0x03007e00 length 256) come from `tests/witness/rkanoid-witness-facts.txt` plus the same constants; note `rkanoid_witness` takes sizes of `--blocks-size` in hex (`0x1950`), a decimal value is refused `arguments-invalid: --blocks-size` (VERIFIED-RUN).

### Pattern 3: measured-window definition
Time only `[t0, t1]` = after `gbl_machine_set_input_timeline` returns, until the epoch-10 deadline is reached (excludes ROM read, SHA of the ROM, machine init). Record `CLOCK_MONOTONIC` start/end like `phase35_monotonic` (CITED-SRC phase35_rkanoid.c 529-543: the record carries `clock`, `start_ns`, `end_ns`, `elapsed_ns`). The script additionally records the launch/completion monotonic times per sample for launch-gap checking (as `phase37_compare.verify_pair` does: gap under 10 s). Clock resolution on this host is 1 microsecond (all observed `elapsed_ns` are multiples of 1000), negligible against a 1.4 s window.
FPS definition to use in the receipt: `guest_frames = cycles / 280896` (exact, 10.7027 for 3,006,347 cycles), `guest_fps = guest_frames * 1e9 / elapsed_ns`, `real_time_ratio = (cycles / 16,777,216 s) / elapsed_seconds`. Also state `real_time_fps = 59.7275` as context only (16,777,216 / 280,896).

### Anti-Patterns to Avoid
- **Hashing/capturing inside variant A:** A must call neither `gbl_audio_capture_begin` nor the SHA; do not hash "just to compare" inside the timed window.
- **Per-process cold-start effects as signal:** do not time the whole process; the window is in-process. (A whole-process wall time of the real `rkanoid_witness` was 1395-1405 ms, VERIFIED-RUN, i.e. the same order, but it includes ROM read and init.)
- **Speed verdicts:** no "faster/slower than X", no pass/fail on FPS; there is no baseline/candidate pair here.
- **Treating the frame sha as strong work equality:** the in-game scene is static (epoch-40 frame sha equals epoch-10), so equality of cycles and retired instructions is the discriminating check; keep frame/RAM sha as final-state checks.
- **Editing owner-pinned files or `phase35/36/37` scripts:** import helpers read-only.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Bounded subprocess with output cap and process-group kill | custom `subprocess` wrapper | `phase35_benchmark.run_bounded(argv, timeout=, check=False)` -> `(rc, stdout, stderr, elapsed)` | Handles non-blocking reads, output limit, timeout, descendant kill (CITED-SRC phase35_benchmark.py 376-466). Raises `BenchError` (wrap it). |
| Strict JSON (duplicate keys, NaN) | `json.loads` bare | `phase35_benchmark.strict_json_bytes(data, limit, label)` | Rejects duplicate keys / non-finite numbers / oversize (CITED-SRC 295-306). |
| Regular-file digest | ad hoc open/hash | `phase35_benchmark.sha_file(path, limit)` | Refuses symlink/non-regular (CITED-SRC 337-338). |
| Events text parsing | a new schedule grammar in C or Python | the exact `witness_events` canonical form (`"cycle:mask,cycle:mask"`; first event at cycle 0; non-decreasing; mask <= 0x3FF; count <= `GBL_INPUT_EVENT_CAPACITY - 1`) | CONTEXT D-01 says reuse; copy the function body from `rkanoid_witness.c` lines 252-302 verbatim into the new driver (do not edit `rkanoid_witness.c`). |
| ROM open/shape checks | new validation | copy `witness_read_rom` (O_NOFOLLOW, regular file, 0xC0 <= size <= 0x02000000, even) | Same refusals as the witness. |
| CPU stop naming | free-text from the driver | numeric `stop_reason` from the driver + a name table in Python cross-checked by a unit test that parses `include/gamebloke/gamebloke.h` | Header drift fails a test instead of silently mislabeling an SWI as something else. |
| Private-dir creation | `os.makedirs` | `phase37_arm.mkdir_private` style per-component 0700 lstat walk, or `phase35_benchmark.ensure_secure_directory` | Symlink-safe, mode 0700. (Do not import `phase37_arm.safe_receipt`; its permitted roots are hard-coded to the Phase 37 evidence dir.) |
| Atomic receipt write | plain write | temp + `os.O_EXCL` + fsync + `os.replace` as in `phase37_arm.save_receipt` | Never leaves a half receipt. |

**Key insight:** every measurement-integrity concern here (equal guest work, bounded children, strict parsing, private evidence) already has a tested helper from Phases 35-39; the new code is the schedule derivation, the stop recorder and the capture variants.

## Measurement facts (all VERIFIED-RUN, this host, `build/diagnostics-arm`, Release, retained fixture sha `b04e9232...`)

Host: Darwin arm64 (macOS 26.x), Python 3.15.2. Driver prototype linked against the existing Release `libgamebloke_core.a` with `-O3 -DNDEBUG`.

| Fact | Observation |
|------|-------------|
| Guest work to the epoch-10 deadline | cycles 3,006,347 (deadline 3,006,344 + 3 cycles of instruction in flight); retired instructions 335,358; frame sha `3f94b814cf212282e272f23da2281a66706d94b7538f2d153cb969524922a398`; oracle RAM sha (blocks+stack peek, same digest the witness reports) `08bea45a2f33a073f8bc572633b71edd90879db144c7dd93c81cc00512513e46`; these equal the Phase 40 receipt `transcript_frame_sha256_last` and the real witness output. |
| Wall time per run (core variant, in-process window) | 12 consecutive runs, ms: 1368 1387 1403 1421 1401 1409 1382 1399 1388 1388 1413 1434; min 1367.8, median 1399.9, max 1434.4, spread 66.6 ms (4.8% of median). |
| Whole-process wall of the real `rkanoid_witness` | 1398, 1395, 1405 ms (3 runs), includes ROM read and sha. |
| Guest throughput | 10.7027 guest frames / 1.400 s = about 7.65 FPS; real-time ratio about 0.128 (59.7275 FPS real time). Consistent with the landed Phase 36 candidate (4.31 -> 7.46 FPS median on the title fixture). |
| Work equality across variants | core, core-video-hash, core-pcm and both together: identical cycles, instructions, frame sha, RAM sha (VERIFIED-RUN, single run each and again across 6 ABBA pairs each: `unique-work 1`). core-pcm adds 23,484 PCM bytes, sha `1c41f99103b8ce6f07c27a397f4877708c5e2e4ba3b4ae087bea7c8534e0bec2`, deterministic across both variants that capture. |
| core vs core-pcm (6 ABBA pairs) | A (core) ms: 1421.7 1480.0 1475.4 1504.7 1476.1 1470.5 (median 1475.7, spread 83.0); B (core-pcm) ms: 1734.8 1732.6 1815.7 1777.0 1912.3 2101.3 (median 1796.3, spread 368.7); paired B-A ms: 313.1 252.6 340.3 272.3 436.2 630.8, median +326.7 (+22%), all positive. |
| core vs core-video-hash (6 ABBA pairs) | A median 1488.1 (spread 404.0); B median 1468.8 (spread 127.8); paired B-A ms: +80.8 -21.8 +15.1 -199.9 -230.1 -48.0, median -34.9: the 11 per-frame 76,800-byte SHA-256 calls are far below the noise floor. Report as "not separable from noise on this host", not as zero. |
| Host noise differs between series | A-spread was 66.6 ms in the isolated 12-run series and 83 to 404 ms inside the interleaved series: report the spread honestly and per series; do not pool series. |
| Longer scan (not part of the measured window) | to epoch 40: 11,433,224 cycles, 1,273,348 instructions, 6.44 s, `stopped=0`, `stop_reason=0`; frame sha and RAM sha equal the epoch-10 values (static in-game scene). Bonus evidence that no SWI/IRQ stop is met shortly after the window; the claim is limited to the measured path. |

**Variant recommendation (per-variant work):**

| Variant id | Mirrors | Per-frame work at each of the 11 deadlines | Guest-work check |
|------------|---------|---------------------------------------------|------------------|
| `core` (A) | Phase 35 `core` | `gbl_cpu_run` only | baseline for equality |
| `core-pcm` (B1) | Phase 35 `core-pcm` | `gbl_audio_capture_begin` then `gbl_cpu_run_audio` (staging `GBL_AUDIO_MAX_CAPTURE_BYTES`, capture end `deadline + 512`), append `capture.bytes_written` to a bounded buffer | cycles/instructions/frame/RAM equal to A; record pcm bytes and sha |
| `core-video-hash` (B2) | core-level analogue of Phase 35 `retro-video-hash` (label it so; it is NOT a libretro/frontend number) | SHA-256 of `machine->video_frame` after each deadline | equal to A; record hash count (11) |
| not feasible | `retro-min`, `retro-video-hash`, `retro-audio` | the adapter issues a one-event timeline at the current `master_cycles` on every `retro_run` (CITED-SRC `adapters/libretro/gamebloke_libretro.c` 451-454), so a press at cycle 1,100,000 cannot be expressed and work would differ | report "not measured: frontend path cannot reproduce the cycle-exact schedule" in the receipt |

Per-pair series: (core, core-pcm) and (core, core-video-hash), six pairs each = 24 launches, about 45 s at the observed 1.4 to 2.0 s per run. Order for pair `i`: `[A, B]` when `i` is even, `[B, A]` when odd (the Phase 37 balanced schedule, CITED-SRC phase37_compare.py 1142). Use a small launch gap (observed gap in v11 under 10 s is the accepted bound; the sleeps used in the prototype were 20-50 ms). Timeouts: per driver launch 30 s (about 20x headroom, like `witness_t30`), whole run 300 s.

## Stop surface (WIT-04)

How a driver reads it (CITED-SRC): `machine->cpu.stopped` and `machine->cpu.stop_reason` are public fields of `gbl_cpu_state` (header lines 716-717); `phase35_rkanoid.c` reads `machine->cpu.stopped` at line 609 for its record; the run result carries `termination` and `reason` (`gbl_run_result`, header line 822+). `gbl_cpu_stop_result` (src/cpu.c ~4053-4078) maps every `*_NO_BIOS` stop plus `STOP_REQUESTED` and `HALT_DEADLOCK` to run reason `GBL_RUN_REASON_GUEST_STOP`, so only `cpu.stop_reason` separates SWI from IRQ (CITED-SRC; matches CONTEXT D-04).

`gbl_cpu_stop_reason` (read from `include/gamebloke/gamebloke.h:598-616`, quoted verbatim):
`GBL_CPU_STOP_NONE = 0`, `GBL_CPU_STOP_UNSUPPORTED_INSTRUCTION = 1`, `GBL_CPU_STOP_BUS_ERROR = 2`, `GBL_CPU_STOP_COUNTER_OVERFLOW = 3`, `GBL_CPU_STOP_RESET_NO_BIOS = 4`, `GBL_CPU_STOP_UNDEFINED_NO_BIOS = 5`, `GBL_CPU_STOP_SWI_NO_BIOS = 6`, `GBL_CPU_STOP_PREFETCH_ABORT_NO_BIOS = 7`, `GBL_CPU_STOP_DATA_ABORT_NO_BIOS = 8`, `GBL_CPU_STOP_IRQ_NO_BIOS = 9`, `GBL_CPU_STOP_FIQ_NO_BIOS = 10`, `GBL_CPU_STOP_COPROCESSOR_NO_BIOS = 11`, `GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION = 12`, `GBL_CPU_STOP_LATER_ARCHITECTURE_INSTRUCTION = 13`, `GBL_CPU_STOP_INTERNAL_ERROR = 14`, `GBL_CPU_STOP_STOP_REQUESTED = 15`, `GBL_CPU_STOP_HALT_DEADLOCK = 16`.

`gbl_run_termination` (header 726-731): `GBL_RUN_PROGRESS = 0`, `GBL_RUN_TIMEOUT = 1`, `GBL_RUN_STOPPED = 2`, `GBL_RUN_TRACE_OUTPUT_FULL = 3`. `gbl_run_reason` (header 733-748): `NONE = 0`, `UNIT_LIMIT = 1`, `CYCLE_BUDGET = 2`, `UNSUPPORTED_INSTRUCTION = 3`, `BUS_ERROR = 4`, `COUNTER_OVERFLOW = 5`, `INVALID_CPU_STATE = 6`, `UNDEFINED_INSTRUCTION = 7`, `GUEST_STOP = 8`, `TRACE_OUTPUT_FULL = 9`, `UNPREDICTABLE_INSTRUCTION = 10`, `LATER_ARCHITECTURE_INSTRUCTION = 11`, `TIME_REFUSAL = 12`, `INTERNAL_ERROR = 13` (each prefixed `GBL_RUN_REASON_`).

**What the Phase 40 witness path ends with (VERIFIED-RUN, real `rkanoid_witness` JSON, epochs 3..10):** `final_cycles=3006347`, `last_termination=1` (`GBL_RUN_TIMEOUT`), `last_reason=2` (`GBL_RUN_REASON_CYCLE_BUDGET`), `stop":"samples-complete"`. The prototype additionally read `cpu.stopped=0`, `cpu.stop_reason=0 (GBL_CPU_STOP_NONE)`. The oracle IWRAM witnesses flip as the Phase 40 gate says: `menu_ret_count` 1 at epochs 3-4, `game_ret_count` 1 and `blocks_bonusx_nonzero` 162 from epoch 5 through 10, `capture_state` 2 at every sample. **No SWI/IRQ or other stop occurs on the path; `stops[]` is empty and the receipt must say so explicitly** ("no stop met; ended at cycle budget").

**Positive control for the recorder against a real stop (VERIFIED-RUN):** the diagnostics-arm build generates `build/diagnostics-arm/generated/fixtures/owned-arm-swi.gba`; run through the prototype with no input it stops after 29 cycles / 2 instructions with `cpu.stopped=1`, `cpu.stop_reason=6` (`GBL_CPU_STOP_SWI_NO_BIOS`), `termination=2` (`GBL_RUN_STOPPED`), `reason=8` (`GBL_RUN_REASON_GUEST_STOP`). `owned-arm-undefined.gba` gives `stop_reason=5` and `owned-arm-coprocessor.gba` gives `stop_reason=11`, with identical termination/reason: this proves both that the run reason collapses them and that `cpu.stop_reason` separates them. These generated fixtures live in the ignored build tree and exist only after a diagnostics-arm build, so they may be used for a LOCAL control (driver `--image-sha256` takes any digest) but not for the CI unit test (use stub drivers there).

**Driver contract for stops (D-01 "RECORD, do not refuse"):** the driver prints its JSON and exits 0 when the guest stops (JSON `stop` = `guest-stopped`, plus `cpu_stopped`, `cpu_stop_reason`, `last_termination`, `last_reason`, `final_cycles`, `epoch_reached`); exits 1 only for harness refusals (`rom-open-refused`, `rom-shape-refused`, `image-sha-mismatch`, `machine-initialize-or-load-failed`, `input-timeline-refused`, `run-failed`, `peek-failed` - the strings `rkanoid_witness` uses, CITED-SRC) with the reason on stderr and empty stdout; exits 2 for usage errors. The script maps any non-0 exit, malformed JSON, or non-empty `stops[]` entry into the `stops[]` table (kind `refusal` / `cpu-stop` / `run-termination`), with the cause text (name from the verified enum table plus the driver's own `stop` token).

### `stops[]` entry schema (recommended)
```json
{"sample_id":"core-pcm-pair3-b","kind":"cpu-stop","cpu_stop_reason":6,"cpu_stop_name":"GBL_CPU_STOP_SWI_NO_BIOS",
 "termination":2,"termination_name":"GBL_RUN_STOPPED","reason":8,"reason_name":"GBL_RUN_REASON_GUEST_STOP",
 "epoch_reached":6,"final_cycles":1796352,"class":"bios-none","cause":"guest executed SWI with BIOS none; machine stops"}
```
plus top-level `"stops": []` and `"stops_statement": "no stop met; ended at cycle budget"` when empty (validate refuses an empty `stops` without the exact statement, and refuses a non-empty `stops` with status `measured`).

**Classification (recommended):**
- `bios-none` family = stop reasons 4, 5, 6, 7, 8, 9, 10, 11 (`*_NO_BIOS`): exit code **3**, receipt status `owner-decision`, writes `OWNER-DECISION.md`.
- other non-zero stop (1, 2, 3, 12, 13, 14, 15, 16), run termination `STOPPED` with `cpu.stop_reason == 0`, any driver refusal, or timeout: exit code **4**, receipt status `stopped`, NO owner decision (a core capability gap or harness fault is recorded and triaged, not escalated as an authority question). Never silently skipped.
- exit 2 stays "refused" (usage, `private-evidence-missing`, digest mismatch, equality failure `guest-output-mismatch`, pair gap invalid).

## Owner-decision mechanism (D-05)

Distinct exit code 3 (`owner-decision`), receipt `status: "owner-decision"`, and a file `private/phase41-measurement/evidence/run-<id>/OWNER-DECISION.md`. The script prints on stderr: `phase41-measure: owner-decision bios-none-stop <name> (see <evidence-dir>/OWNER-DECISION.md); the GSD run must stop at a blocking-human gate` and no `measured` receipt is produced (the retained records and the owner-decision receipt are kept). `validate` refuses such a receipt with `receipt-owner-decision-open`. The executing agent that sees exit 3 must stop and surface the file to the owner; it must not add HLE, BIOS bytes, or a workaround (AGENTS.md owner-authority gates).

Exact text template (the script fills the `<...>` fields; keep the headings):

```markdown
# Owner decision required: BIOS-none stop met on the Arkanoid in-game path

Status: OPEN (blocking-human). Generated by tests/gates/phase41_measure.py. Do not work around.

## What was observed (measurement, not inference)
- Image: rkanoid-fast-smoke, sha256 <image_sha256> (patched fast-boot build), profile agb/direct-start/none/rom-only.
- Schedule: <schedule>. Sample <sample_id>, variant <variant>.
- CPU stop: <cpu_stop_name> (cpu.stop_reason = <n>), run termination <termination_name>, run reason <reason_name>.
- Guest progress when it stopped: <final_cycles> cycles, epoch <epoch_reached>, <instructions> retired instructions.
- Raw record: <relative path> (sha256 <digest>).

## Why this is an owner decision
The emulator runs BIOS-none. A guest SWI or IRQ needs BIOS services or a vector handler that does not exist in
this profile, so the core stops by design (stop reasons SWI_NO_BIOS / IRQ_NO_BIOS and the other *_NO_BIOS reasons).
Providing them means either BIOS bytes (owner-authorized, rights-bearing) or an authored HLE/BIOS-stub (a separate
authority gate in AGENTS.md). Neither is in scope for v12.0 and neither was attempted.

## Options
1. Authorize a BIOS or HLE route for this fixture (owner BIOS/HLE authority; opens BIOS-less SWI/IRQ handling as a new requirement).
2. Stay BIOS-none: record this stop as the in-game boundary of the patched fast-boot build and keep the measurement characterization limited to the path before it.
3. Defer: leave the stop open, mark MEAS-01 as measured only up to <epoch_reached>, and carry the question into the rolling roadmap.

## What was NOT done
No HLE, no BIOS bytes, no profile change, no retry that hides the stop.

## Next action
Owner: choose 1, 2 or 3 and record the decision in the Phase 41 SUMMARY. Until then the phase stays at a blocking-human gate.
```

If the path is clean (the observed case), no `OWNER-DECISION.md` is written and no owner action is needed: the SUMMARY records "no BIOS-none stop met on the measured path (observed stop_reason 0, termination TIMEOUT, reason CYCLE_BUDGET)".

## Phase 39 patterns to reuse

| Pattern | Facts (CITED-SRC unless noted) | Reuse for Phase 41 |
|---------|--------------------------------|--------------------|
| `require_private_evidence` | `phase37_arm.py` 1538-1554: list of `(path, is_dir)` checked, `fail("preflight", "private-evidence-missing", "private evidence missing: <path> (private/ is gitignored, so this route is local-only and cannot run from a fresh clone)")`; CLI main maps `ArmError` to `phase37-arm: refused <stage>: <code>: <detail>` on stderr and exit **2**. `PRIVATE_DEPENDENT_COMMANDS`/`PRIVATE_FREE_COMMANDS` classify every subcommand and a test asserts the union equals the parser's subcommands. | New script defines its own `private_evidence_paths(root)` = [retained fixture `private/phase35-matched-release-baseline/evidence/fixture/rkanoid-fast-smoke.bin`], same error text and exit 2, and the same dependent/free classification: `measure` is private-dependent, `validate` and `self-test` are private-free. The guard runs before any build or run (cheap deterministic first). Message must contain `private-evidence-missing` and `local-only`; stdout empty; no `private/` or `build/` created in a fresh clone (the Phase 39 test asserts all of this). |
| Fresh-clone test shape | `test_phase37_fresh_clone.py`: copy the scripts into a `tempfile` root (only `tests/gates/*.py` needed), run each dependent subcommand via `subprocess` with `cwd=root`, assert `returncode == 2`, `private-evidence-missing` and `local-only` in stderr, empty stdout, no `Traceback`, `not (root/"private").exists()`, `not (root/"build").exists()`. Plus a positive complete-fixture test and a per-missing-path test. | Clone the structure: copy `phase35_benchmark.py` + `phase41_measure.py` into the temp root; also a CLI-table test asserting dependent subcommands == `{"measure"}`. |
| Receipt `validate` | `phase37_arm.validate_receipt` (1682-1782): strict JSON (duplicate keys refused `report-malformed`), schema equality (`receipt-wrong-schema`), passing status (`receipt-not-passing`), required keys and types table (`receipt-malformed`), digest pin (`receipt-digest-mismatch` via `--expect-sha256`), `error` null and `owner_state.unchanged` true else `receipt-ceiling-violated`, stale driver `stale-driver` (task driver sha vs current script), retained reports (`path`+`sha256`, containment under the receipt dir / `build/` / `private/` else `receipt-path-escape`, byte or size change `stale-digest`, absent file `retained-report-absent` only with `--require-files`). CLI: `validate --kind K --receipt P [--expect-sha256 D] [--require-files]`, prints `... validate ok path=... sha256=... kind=... status=... retained-reports-absent=N`. | Mirror it for one kind with schema `gamebloke.phase41-measurement/1` (name confirmed by CONTEXT D-03/ask), passing status `measured`, extra ceiling checks (below). Do NOT extend `phase37_arm.py` (owner/task pinned; D-02). Reuse error-code vocabulary verbatim so tests read the same. |
| Retained-report digests | each retained report is `{"path": ..., "sha256": ..., "size": ...}`; `validate` re-hashes the bytes. | Retain every raw driver JSON line (`records/<variant>-<pair>-<slot>.json`), the schedule source files' digests (oracle cmake, facts file), the driver binary digest, the fixture digest. |
| Atomic private receipt | `save_receipt`: temp file 0600, `O_EXCL`, fsync, `os.replace`; dirs 0700 via per-component lstat walk (`mkdir_private`). | Copy the idea; refuse `receipt-already-exists`; runs get a fresh `run-<UTC>-<8 hex>` directory. |
| CTest wiring | `tests/ci_gates.cmake` 168-197 (ci lane only; hygiene lane has no Python guarantee): `find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)` then `foreach(module IN ITEMS arm compare fresh_clone receipts)` creating `gates.phase37.${module}.unit` with `COMMAND python -B -m unittest -v test_phase37_${module}`, `WORKING_DIRECTORY tests/gates`, `TIMEOUT 60`, `LABELS gate unit`. Mutation controls: `gates.python.nc.<case>` / `gates.python.pos.clean_copy` via `python_gate_controls.py`. | Add `gates.phase41.measure.unit` (label `gate unit`, TIMEOUT 60) with `COMMAND python -B -m unittest -v test_phase41_measure` in the same block. |
| Inventory | `tests/inventory/ci.txt` is checked exactly by the junit post step (`scripts/check-junit.sh`: reports `inventory: missing:`/`extra:`/`duplicate:` per test name; sorted file; `inventory.nc.unsorted` control exists). Phase 39 added the rows `gates.phase37.{arm,compare,fresh_clone,receipts}.unit gate,unit` and `gates.python.nc.* control,gate` / `gates.python.pos.clean_copy gate,positive` (ci.txt lines 970-980). | A new CI-registered test **requires** one new sorted row `gates.phase41.measure.unit gate,unit` placed after `gates.phase37.receipts.unit` and before `gates.python.nc.broken_arm` (`gates.ph...` < `gates.py...`). There is no inventory-free way to add a CI test; the only inventory-free alternative is to put the new test classes inside an existing module (not recommended: pollutes the Phase 37 fresh-clone/receipt modules and their mutation controls). |
| `ci.txt` pin status | `phase37_arm.py` 41-53: `OWNER_FILES` includes `tests/inventory/ci.txt`; `LIVE_UNCHECKED = frozenset({"AGENTS.md", "tests/inventory/ci.txt"})`: live drift is recorded, not refused. Ran `python3 -B tests/gates/phase37_arm.py preflight` against the current tree: `phase37-arm: preflight ok; 10 owner files checked; live-unchecked: AGENTS.md live differs, tests/inventory/ci.txt live differs`, exit 0 (VERIFIED-RUN). Phase 39 itself edited `ci.txt` under this rule (commit 37794a9 message: "exempt ci.txt from owner pin"). `phase37_compare.py` only fingerprints owner files before/after one run, it does not pin them. | Adding the single row is the sanctioned pattern and does not break preflight. `CMakeLists.txt` and the other eight owner files must stay untouched (their drift still refuses `owner-file-drifted`). Add a unit assertion (or reuse Phase 39's test) that the new row is present and sorted. |
| New python module in a pin/allow list? | `phase35_benchmark.py` has `SOURCE_OVERLAY_ALLOWLIST` and `POST_MEASUREMENT_METADATA_PATHS`, both about reconstructing Phase 35 source for baseline/candidate rebuilds (not relevant: Phase 41 does no reconstruction). `phase37_arm.TASK_FILES` lists files overlaid in the cost-measure clone (`.planning/config.json`, `scripts/verify-phase37-fast.sh`, `scripts/check-workflow.sh`, the two phase37 scripts, `.github/workflows/ci.yml`, `tests/ci/ci_cases.cmake`). `python_gate_controls.py` `COPY_GLOBS` copies only phase35/36/37 modules and `test_phase37_*.py`, and `CLEAN_TARGETS` runs only `test_phase37_*`. | No pin or allow list needs the new files for the measurement or CI to work (confirmed by reading the lists; not by running the full `measure-cost` route). Optional hardening only: if the planner adds a mutation control for the phase41 guard/validate, extend `COPY_GLOBS` (add `tests/gates/phase41_measure.py`, `tests/gates/test_phase41_*.py`), `CLEAN_TARGETS`, and add cases to `CASES`; each new `gates.python.nc.*` also needs its own `ci.txt` row. |

**Receipt schema `gamebloke.phase41-measurement/1` (recommended top-level keys; types in parentheses):** `schema` (str), `status` (str: `measured` | `owner-decision` | `stopped`), `created_utc` (str), `ceiling` (object), `workload` (object: `schedule`, `press_cycle`, `hold_frames`, `last_epoch`, `deadline_cycle`, `image_sha256`, `profile`, `schedule_source` {path, sha256 for `rkanoid_witness_oracle.cmake` and `rkanoid-witness-facts.txt`}), `host` (object: `system`, `machine`, `python`, `build_type`, `cflags_release`), `driver` (object: `path`, `sha256`, `target`), `task_driver_sha256` (str, the sha of `phase41_measure.py`), `series` (object: per series `variants`, `pairs`, `gaps_ns`, `order`), `variants` (object: per variant `elapsed_ns` list, `min/median/max/spread`, `fps` stats, `pcm_bytes`, `video_hashes`), `paired_deltas` (object: per pairing `delta_ns` list, median), `guest_work` (object: `equal: true`, `cycles`, `instructions`, `frame_sha256`, `ram_sha256`), `separation` (object), `stops` (list), `stops_statement` (str), `not_measured` (list: the `retro-*` modes and why), `followon` (list, see below), `retained_reports` (object of `{path, sha256, size}` entries), `owner_state` (object with `unchanged`: bool, same meaning as Phase 37), `error` (str or null), `total_elapsed_seconds` (number).
**Ceiling object (validate enforces exact values):** `scope` = "patched fast-boot build b04e9232..., one host, headless, BIOS-none, ROM-only", `real_time_claim: false`, `frontend_claim: false`, `audio_claim: false`, `adapter_claim: false`, `hardware_claim: false`, `hosted_claim: false`, `speed_verdict: null`, `kind: "characterization"`. A tampered receipt with any claim `true` or a non-null verdict fails `receipt-ceiling-violated`.
**Local layout:** `private/phase41-measurement/evidence/run-<UTC>-<8hex>/{measurement.json,records/*.json,OWNER-DECISION.md?}` (the whole `private/` tree is gitignored; CITED-SRC .gitignore line `/private/`). The directory is created 0700, files 0600.

**Does the fresh-clone refusal and validate negative testing need private/?** No: tests run in a temp root; `validate` unit tests build tiny synthetic receipts and retained files in a temp dir (like `test_phase37_receipts.py`, "Hermetic: temp directories only, no git, no private/").

## Registration

**Can the driver be built without touching CTest registration or the inventories? Yes (recommended).** `rkanoid_witness` and `phase35_rkanoid` are plain `add_executable` stanzas inside the `GBL_DIAGNOSTIC_STAGE STREQUAL "admitted" AND CMAKE_BUILD_TYPE STREQUAL "Release"` block of `tests/diagnostics.cmake` (CITED-SRC lines ~126-141); targets are not tests, so `tests/inventory/diagnostics-arm.txt` (a literal registration snapshot compared by `diagnostic-registration.txt`) is unaffected, as Phase 40 showed (its VERIFICATION compared the registration after adding `rkanoid_witness`). Add:
```cmake
add_executable(rkanoid_measure
  tests/witness/rkanoid_measure.c
  runner/sha256.c)
target_include_directories(rkanoid_measure PRIVATE include src runner)
target_link_libraries(rkanoid_measure PRIVATE gamebloke_core gbl_warnings)
```
immediately after the `rkanoid_witness` stanza. `tests/diagnostics.cmake` is not an owner file (not in `OWNER_FILES`) and Phase 40 edited it. The script builds the target itself: `cmake --preset diagnostics-arm` (configure, already done locally) then `cmake --build build/diagnostics-arm --target rkanoid_measure`; the built binary is hashed into the receipt (`driver.sha256`) and the script refuses `driver-missing` if the target is absent. The cheap alternative (compile with `cc` in the script) avoids `tests/diagnostics.cmake` but loses Release-flag identity with the v11 method; not recommended. No CTest registration for the measurement itself (local-only, no speed gate). In non-admitted/Debug configurations the target is simply absent (same as the witness); the script detects that and refuses with a clear code.

Build verification (VERIFIED-RUN): `cmake --build build/diagnostics-arm --target rkanoid_witness phase35_rkanoid` rebuilt cleanly with the existing Release configuration; the prototype linked against the same `libgamebloke_core.a`.

## Common Pitfalls

### Pitfall 1: B variant changes guest work through segmentation
**What goes wrong:** running A as one long `gbl_cpu_run` and B per-frame yields different final cycles by a few cycles (instruction in flight at each boundary), so "equal guest work" fails or, worse, passes with different work.
**How to avoid:** every variant uses the identical per-epoch deadline loop (Pattern 1); equality check includes `cycles` and `instructions`, not only frame sha (the scene is static, so frame/RAM sha are weak discriminators).
**Warning signs:** cycles differ by 1-3 between variants.

### Pitfall 2: video hash and PCM conflated
**What goes wrong:** reporting one "capture cost".
**How to avoid:** two separate B variants and two paired series; report PCM (+327 ms median, above noise) and video hash (not separable from noise) separately and say which is which.

### Pitfall 3: pooling noisy series / claiming a verdict
**What goes wrong:** spread was 66.6 ms in the isolated series and up to 404 ms inside interleaved series on the same host in the same minute.
**How to avoid:** report min/median/max/spread per variant per series; state deltas as paired medians with the sign list; no speedup/regression statement; label the document "characterization of this workload on this host".

### Pitfall 4: counting the first epochs as in-game
**What goes wrong:** the first in-game epoch is 5 (cycle 1,601,864) and the scene is static afterwards; the "in-game workload" includes menu time before the press (1,100,000 cycles) and the load. The measured window is "fresh state to the epoch-10 sample deadline", not "gameplay frames only".
**How to avoid:** state the window definition in the receipt `workload` object and in the SUMMARY.

### Pitfall 5: `--blocks-size` expects hex in the witness argument grammar
Passing `6480` is refused (`arguments-invalid: --blocks-size`, VERIFIED-RUN); `0x1950` works. The new driver may take decimal or hex but the unit test must pin the chosen grammar; do not copy witness arguments blindly from the gate's decimal variables.

### Pitfall 6: a stop recorded as a failure of the harness (or vice versa)
Driver must exit 0 with a recorded stop and let the script classify (otherwise the SWI evidence is a bare exit code and the cause text is lost). Harness refusals (bad ROM digest) exit 1 and still land in `stops[]` as `kind: refusal`.

### Pitfall 7: guard ordering and side effects on a fresh clone
The guard must run before directory creation and before the build; otherwise a fresh clone grows `private/` and `build/` (the Phase 39 test asserts neither exists).

### Pitfall 8: Python 3.8 floor in CI vs 3.15 locally
CI registers Python 3.8+. Use `from __future__ import annotations`, no `match`, no `X | Y` outside annotations, `typing.List` not required but avoid runtime generics like `list[str]` in non-annotation positions. Run the unit tests once under the oldest interpreter available if any (ASSUMED none installed locally).

### Pitfall 9: hygiene
New files must pass `sh scripts/hygiene.sh --tree` (Phase 40 verification ran it); no absolute home paths, no `*.bin`/`*.gba` committed. Not run in this research.

## Code Examples

### Stop classification and name table (pin with a header-parsing test)
```python
# Source: values copied verbatim from include/gamebloke/gamebloke.h:598-616 (read this session).
CPU_STOP = {0: "GBL_CPU_STOP_NONE", 1: "GBL_CPU_STOP_UNSUPPORTED_INSTRUCTION", 2: "GBL_CPU_STOP_BUS_ERROR",
    3: "GBL_CPU_STOP_COUNTER_OVERFLOW", 4: "GBL_CPU_STOP_RESET_NO_BIOS", 5: "GBL_CPU_STOP_UNDEFINED_NO_BIOS",
    6: "GBL_CPU_STOP_SWI_NO_BIOS", 7: "GBL_CPU_STOP_PREFETCH_ABORT_NO_BIOS", 8: "GBL_CPU_STOP_DATA_ABORT_NO_BIOS",
    9: "GBL_CPU_STOP_IRQ_NO_BIOS", 10: "GBL_CPU_STOP_FIQ_NO_BIOS", 11: "GBL_CPU_STOP_COPROCESSOR_NO_BIOS",
    12: "GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION", 13: "GBL_CPU_STOP_LATER_ARCHITECTURE_INSTRUCTION",
    14: "GBL_CPU_STOP_INTERNAL_ERROR", 15: "GBL_CPU_STOP_STOP_REQUESTED", 16: "GBL_CPU_STOP_HALT_DEADLOCK"}
BIOS_NONE = frozenset(range(4, 12))   # every *_NO_BIOS member
```
A unit test parses `include/gamebloke/gamebloke.h` with a regex over `typedef enum gbl_cpu_stop_reason { ... }` and asserts the parsed `{value: name}` equals `CPU_STOP` and that `BIOS_NONE` equals the set of names ending `_NO_BIOS` (independent oracle; fails on header drift). The test reads the repo header, which exists in a CI checkout.

### ABBA schedule and spread (mirror of Phase 37 shape, no verdict)
```python
# Source: shape of tests/gates/phase37_compare.py (pair order at ~1142; verify_pair gap rule ~867).
def abba(pair_count=6, a="core", b="core-pcm"):
    return [([a, b] if i % 2 == 0 else [b, a]) for i in range(pair_count)]
def stats(xs):  # xs: elapsed_ns list
    s = sorted(xs); n = len(s)
    med = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
    return {"min": s[0], "median": med, "max": s[-1], "spread": s[-1] - s[0]}
```
Guest-work equality: compare tuples `(cycles, instructions, frame_sha256, ram_sha256)` of ALL samples (both series); any difference raises `guest-output-mismatch` (code name from CONTEXT D-02/Phase 37). For the pcm variant additionally require identical `(pcm_bytes, pcm_sha256)` across all pcm samples.

### Receipt validate negatives (hermetic)
```python
# Source: structure of tests/gates/test_phase37_receipts.py. Each case builds a valid synthetic receipt in a temp dir, mutates ONE thing,
# and asserts the exact refusal code.
CASES = {"wrong-schema": "receipt-wrong-schema", "stale-retained-byte": "stale-digest",
         "stale-driver": "stale-driver", "claim-true": "receipt-ceiling-violated",
         "verdict-set": "receipt-ceiling-violated", "owner-decision-open": "receipt-owner-decision-open",
         "dup-key": "report-malformed", "missing-key": "receipt-malformed",
         "empty-stops-without-statement": "receipt-malformed", "stops-with-status-measured": "receipt-ceiling-violated",
         "path-escape": "receipt-path-escape", "digest-pin-mismatch": "receipt-digest-mismatch"}
```

## Follow-on performance options (D-06; recorded, NOT started)

All numbers are copied from retained project records (CITED-SRC) unless marked derived. None were re-run in this research.

| Option | Evidence now | Promote when | Defer because |
|--------|--------------|--------------|---------------|
| (a) Re-profile the in-game workload | Phase 36 profile (`36-PROFILE.json`, workload core/neutral, 120 measured frames after 24 warmup, `rkanoid-fast-smoke`): two independent captures, active-thread denominators 6847 and 6872 samples; dominant external leaf `_platform_memmove` (libsystem_platform.dylib) with 4495 and 4553 exclusive samples (derived share: 65.7% and 66.3% of active-thread samples); nearest source-backed caller `gbl_preview_advance_to` in `src/machine.c` (lines 3247 and 3367); top Gamebloke self stack `gbl_machine_commit_time_checked` `src/machine.c:4246`. The candidate was verified in Phase 37 (PERF-04): six balanced pairs, median 4.307 -> 7.457 FPS (+73.1%), every pair positive, min-max 4.172-4.464 vs 7.312-7.669, within-variant spread 0.292 / 0.357 FPS; landed in tracked `src/machine.c` in Phase 38 (commit `1126793`). The current build therefore already contains it: this research's 7.65 FPS in-game figure sits in the candidate range. | A fresh `/usr/bin/sample` capture of the in-game workload shows one leaf above ~20% of sampled time (roadmap threshold) and a second same-runner capture repeats it. | The re-profile has not been taken. Needs: a profile-capable (`-g`) build of the new driver with window markers on stderr, a window of at least several seconds (`phase36_profile.py` samples `SAMPLE_SECONDS = 8` at 1 ms; the 1.4 s epoch-10 window is too short, the static in-game scene runs about 6.4 s to epoch 40 / about 8 s to epoch 50), and a new harness: `phase36_profile.py` is owner-pinned and hard-wired to `phase35_rkanoid` (`--mode core --scenario neutral --window-markers`, symbol and argv validation), so it cannot be pointed at the new driver without editing it. Not run here. |
| (b) Hosted-runner cost and variance before any speed gate | Phase 37 CI disposition: characterization only, no speed threshold; local recurring-lane cost +1.180 s (+0.7%) on a 161.8 s critical path, inside baseline CTest spread of about 14 s (116.3, 129.9, 118.2 s); hosted cost unmeasured (`hosted_cost_proven: false`). This phase adds an in-game spread datum: isolated 12-run spread 4.8% of the median locally, interleaved series spread up to about 27% of the median for the same variant on the same host. | Hosted runs of a bounded measurement show repeatable variance far below the effect size one would gate. | Hosted variance is unmeasured; a threshold would flake on noise of this size. Defer. |
| (c) Real-time throughput toward ~59.7 FPS | Measured in-game workload about 7.65 FPS (real-time ratio about 0.128, i.e. about 7.8x slower than real time) on one host; PERF-04 4.31 -> 7.46 FPS; owner observed under 7 FPS in RetroArch (roadmap). | A profiled hotspot above ~20% of sampled time with same-runner repeatability, plus the owner's real-time requirement. | Future requirement; needs the (a) profile first. |
| (d) Capture-path cost (new, from this phase) | PCM capture adds about +327 ms (+22%) per 10.7 guest frames on this host; per-frame raw-video hash is not separable from noise. | Only if the frontend path with PCM is the bottleneck in a real session. | Characterization only; feeds (a). |

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Title/idle benchmark (Phase 35, mask 0, 24 + 120 frames) | In-game transition workload via cycle-exact schedule | v12.0 Phase 41 | Different work: includes menu time, the press edge, level load, then a static scene; not comparable to the Phase 35/37 FPS table. |
| Frontend-callback capture modes | Core-API capture variants (PCM, raw-video hash) | this phase | Headless and cycle-exact input; no frontend claim. |

**Deprecated/outdated:** none relevant.

## Runtime State Inventory

Not a rename/refactor/migration phase. Omitted.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The Python 3.8 CI floor is not exercised locally (no 3.8 interpreter available here); 3.8 compatibility of the new script is by construction only. | Pitfall 8 | CI unit test fails on 3.8-only syntax; low, caught on hosted CI/act. |
| A2 | `sh scripts/hygiene.sh --tree` will accept the new files unchanged. | Pitfall 9 | A hygiene rule rejects a path or string; low, run before PR. |
| A3 | Classifying exit 4 (non-BIOS stop, harness refusal) as non-owner is the right split; the owner may prefer any stop to escalate. | Stop surface | Over/under-escalation; low, trivially adjustable. |
| A4 | The hosted ARM lane (Linux) build of `rkanoid_measure` compiles under `gbl_warnings` unchanged (only darwin-arm64 was run; `src/audio_internal.h` is reachable via `src` include dir, identical to the existing driver). | Registration | Warning-as-error on another host; verify in the ARM lane. The target is only built when the script asks for it, not by the CI lane's `ctest`, unless the target is part of `all`; see Open Question 5 (RESOLVED). |
| A5 | The measured numbers (1.40 s, 7.65 FPS, +327 ms PCM) hold for the final committed driver; the prototype's loop is the planned loop but the real driver adds arg parsing and one final observation (outside the window). | Measurement facts | Slight shift; the receipt records the real driver's numbers anyway. |

## Open Questions (RESOLVED)

1. **What does one Phase 40 witness run cost, and how noisy is it?** RESOLVED (VERIFIED-RUN): about 1.40 s in-process (min 1367.8, median 1399.9, max 1434.4 ms over 12 runs, spread 66.6 ms); whole-process 1.40 s; 3,006,347 cycles, 335,358 instructions.
2. **Is an A/B (core only vs with capture) pair feasible headlessly, and is guest work provably equal?** RESOLVED (VERIFIED-RUN + CITED-SRC): yes via core-pcm and core-video-hash variants using the core API (`gbl_audio_capture_begin`, `gbl_cpu_run_audio`, `gbl_sha256_span` on `video_frame`); guest work identical across all variants and 12 interleaved pairs. `retro-*` modes are not feasible (frame-granular adapter input, CITED-SRC adapter 451-454) and are recorded as "not measured".
3. **How are `cpu.stopped`/`stop_reason` read and what does the witness run end with?** RESOLVED: struct access `machine->cpu.stopped`, `machine->cpu.stop_reason`; run result `termination`/`reason`; the witness path ends `stopped=0`, `stop_reason=0`, termination `1` (TIMEOUT), reason `2` (CYCLE_BUDGET); no SWI/IRQ stop on the path (also none to epoch 40). Recorder proven against a real SWI stop (`owned-arm-swi.gba` -> stop_reason 6, termination 2, reason 8).
4. **Do new `gates.*` registrations need `ci.txt` rows?** RESOLVED (CITED-SRC + VERIFIED-RUN): yes, exactly one row (`gates.phase41.measure.unit gate,unit`), because the junit inventory is an exact match. Phase 39 handled it by making `ci.txt` `LIVE_UNCHECKED` and adding its rows; the Phase 37 preflight passes with live drift (run). No inventory-free registration exists; no other pin/allow list needs the new modules.
5. **Does the driver need a CTest registration/inventory row?** RESOLVED: no. Add an `add_executable(rkanoid_measure ...)` stanza beside `rkanoid_witness` in the admitted/Release arm block of `tests/diagnostics.cmake` (not an owner file; targets do not change `tests/inventory/diagnostics-arm.txt`); the script builds the target on demand with `cmake --build build/diagnostics-arm --target rkanoid_measure`. The diagnostics-arm CI lane builds the default `all` target, so the driver will also compile there (a free hosted compile check); it is never executed in CI.
6. **Which private layout and schema?** RESOLVED: `private/phase41-measurement/evidence/run-<UTC>-<8hex>/` with `measurement.json`, `records/`, optional `OWNER-DECISION.md`; schema `gamebloke.phase41-measurement/1`.
7. **Are the `phase35_benchmark.py` helpers import-safe?** RESOLVED (VERIFIED-RUN): imported in a temp tree containing only that file (no `private/`, no other repo files) with `python3 -B`; `run_bounded`, `sha_file`, `strict_json_bytes`, `BenchError` resolve; no files created; module-level code is constants and defs, `__main__` guarded.
8. **How should an SWI/IRQ stop surface?** RESOLVED: exit code 3, receipt status `owner-decision`, `OWNER-DECISION.md` (template above), GSD `blocking-human` gate; other stops exit 4; refusals exit 2.
9. **Where do the follow-on numbers come from?** RESOLVED: Phase 36 profile JSON, Phase 37 comparison and CI-disposition documents (table above). A re-profile of the in-game workload is NOT cheap (needs a new profile harness and a longer window, since `phase36_profile.py` is owner-pinned and driver-specific); it was not run.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| CMake + Ninja, `diagnostics-arm` build dir | driver build | yes | existing `build/diagnostics-arm` (Release, admitted); `cmake --build` rebuilt cleanly | `cmake --preset diagnostics-arm` reconfigure (locked toolchain and network available per the task brief) |
| C compiler (`/usr/bin/cc`, AppleClang) | driver build | yes | `CMAKE_C_COMPILER=/usr/bin/cc` | - |
| Python 3 | script, unit tests | yes | 3.15.2 (CI floor 3.8) | - |
| Retained fixture `private/phase35-matched-release-baseline/evidence/fixture/rkanoid-fast-smoke.bin` | measurement | yes | sha256 `b04e9232...` verified (shasum prefix matched; driver pins the full digest) | rebuild via the Phase 40 witness gate in a scratch (needs locked toolchain); not needed locally |
| `/usr/bin/sample`, `/usr/bin/xctrace` | re-profile (follow-on only) | yes | present | not used in this phase |
| Locked ARM toolchain | only if the fixture must be rebuilt | not probed | - | - |

**Missing dependencies with no fallback:** none. **Missing with fallback:** none for this phase's scope.

## Validation Architecture

(`workflow.nyquist_validation` is `true` in `.planning/config.json`.)

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Python `unittest` (stdlib) run by CTest in the `ci` lane; C driver exercised locally against the real image; no new C unit-test framework |
| Config file | `tests/ci_gates.cmake` (one new `gbl_add_test`), `tests/inventory/ci.txt` (one new row) |
| Quick run command | `cd tests/gates && python3 -B -m unittest -v test_phase41_measure` |
| Full suite command | `cmake --workflow --preset ci` (the CI lane; includes `gates.phase41.measure.unit`) |
| Local measurement command | `python3 -B tests/gates/phase41_measure.py measure` (needs `private/` and the diagnostics-arm build; about 1 minute) |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| MEAS-01 | schedule derivation equals `0:0,1100000:8,1942688:0`, last epoch 10, deadline 3,006,344 (independent literals; and parse failure when a constant is missing/altered) | unit | `python3 -B -m unittest test_phase41_measure.ScheduleTests` | no, Wave 0 |
| MEAS-01 | ABBA order, six pairs per series, balanced (each variant first in half the pairs), launch gap < 10 s else `pair-gap-invalid` | unit | `... .PairTests` | no, Wave 0 |
| MEAS-01 | guest-work equality: all samples equal on cycles, instructions, frame sha, ram sha; negative controls: one sample with cycles+1, instructions+1, frame sha altered, ram sha altered each refuse `guest-output-mismatch`; pcm sample with different pcm sha refuses | unit (stub driver emitting canned JSON) | `... .EqualityTests` | no, Wave 0 |
| MEAS-01 | spread/median/min/max and paired-delta computation on known vectors (odd/even counts); no verdict field is ever emitted | unit | `... .StatsTests` | no, Wave 0 |
| MEAS-01 | real driver end to end: `measure` produces a receipt with equal guest work across 24 launches and a `measured` status; `validate` accepts it | local integration (not CI; needs private/ and build) | `python3 -B tests/gates/phase41_measure.py measure && python3 -B tests/gates/phase41_measure.py validate --kind measurement --receipt <path> --require-files` | no, Wave 0 |
| MEAS-01 | driver determinism: two launches give identical cycles/instructions/shas (already observed 12x) | local integration (inside `measure`, enforced by the equality check) | covered by `measure` | no |
| WIT-04 | empty `stops[]` serialized with the exact statement "no stop met; ended at cycle budget" for a clean stub run | unit | `... .StopTableTests` | no, Wave 0 |
| WIT-04 | stub driver emits `cpu_stop_reason` 6 (SWI): script exits 3, writes `OWNER-DECISION.md` containing `GBL_CPU_STOP_SWI_NO_BIOS` and the three options, receipt status `owner-decision`; same for 9 (IRQ) and each of 4,5,7,8,10,11 | unit (parametrized, subTest) | `... .OwnerDecisionTests` | no, Wave 0 |
| WIT-04 | stub with `cpu_stop_reason` 1/2/12/16, with termination 2 and reason 0, with exit 1 refusal, with garbage stdout, with a timeout: exit 4 (or 2 for malformed), recorded in `stops[]`, never silently skipped, no `OWNER-DECISION.md` | unit | `... .UnexpectedStopTests` | no, Wave 0 |
| WIT-04 | header drift control: parse `include/gamebloke/gamebloke.h` enum and equal the script's `CPU_STOP` table and `BIOS_NONE` set | unit (reads the repo header) | `... .HeaderTableTests` | no, Wave 0 |
| WIT-04 | positive control against a real stop: run the real driver on `owned-arm-swi.gba` (digest-agnostic `--image-sha256`) and expect `stop_reason == 6`, termination 2, reason 8, exit 0 JSON, script class `bios-none` (writes the owner-decision into a scratch evidence dir under `build/`, not `private/phase41-measurement`) | local integration (diagnostics-arm build present) | `python3 -B tests/gates/phase41_measure.py control-stop --build-dir build/diagnostics-arm` | no, Wave 0 (optional subcommand) |
| WIT-04 | real path has no stop: the real `measure` run records `stops: []` and the statement | local integration | covered by `measure` | no |
| MEAS-02 | ceiling fields in a generated receipt are exactly the locked values; `validate` refuses each of: any claim flag `true`, `speed_verdict` not null, `kind` != `characterization`, missing `not_measured` retro entries | unit | `... .CeilingTests`, `... .ValidateNegativeTests` | no, Wave 0 |
| MEAS-02 | `validate` negatives: wrong schema, wrong status, malformed/duplicate-key JSON, missing key, stale retained byte (`stale-digest`), stale task driver (`stale-driver`), path escape, `--expect-sha256` mismatch, `owner-decision` receipt (`receipt-owner-decision-open`) | unit (hermetic temp dir) | `... .ValidateNegativeTests` | no, Wave 0 |
| MEAS-02 | follow-on table present in the receipt/SUMMARY with promote-or-defer text and `started: false` for every item | unit (receipt) + review of SUMMARY | `... .FollowOnTests` | no, Wave 0 |
| D-03 | fresh clone: every private-dependent subcommand exits 2 with `private-evidence-missing`, `local-only`, empty stdout, no Traceback, no `private/` or `build/` created; CLI classification test (dependent = `{measure}`, free = `{validate, self-test}`); complete fixture passes the guard; each missing path is named | unit (temp root + subprocess) | `... .FreshCloneTests` | no, Wave 0 |
| D-03 | registration: `tests/inventory/ci.txt` contains `gates.phase41.measure.unit gate,unit` in sorted position and the name is registered in `tests/ci_gates.cmake`; no `tests/phase41` speed test exists | unit (text check) + `scripts/check-junit.sh` in the CI post step | `... .RegistrationTests` | no, Wave 0 |
| D-01 | Phase 35/36/37 scripts and owner files untouched | review/`git diff --stat` in the plan verification; existing `python3 -B tests/gates/phase37_arm.py preflight` still passes (ran: ok) | `python3 -B tests/gates/phase37_arm.py preflight` | yes |

### Negative controls (summary)
Equality (4 single-field mutations plus pcm sha), stop classification (SWI, IRQ and the six other `NO_BIOS` values escalate; non-BIOS stops, harness refusals and bad JSON do not escalate but are recorded), header-table drift, fresh-clone refusal, and validate (12 mutation cases listed above) each have a failing counterpart that must fail with the exact code. A wrong guard (guard removed or checking the wrong path) is caught by the fresh-clone test; optionally add `gates.python.nc.broken_measure_guard` via `python_gate_controls.py` (requires `COPY_GLOBS`/`CLEAN_TARGETS`/`CASES` edits and its own `ci.txt` row). The real-driver SWI control (`control-stop`) supplies an end-to-end positive control for the recorder that CI cannot (generated fixtures are build products).

### Sampling Rate
- **Per task commit:** `cd tests/gates && python3 -B -m unittest -v test_phase41_measure` (seconds, hermetic).
- **Per wave merge:** `ctest --test-dir build/ci -R '^gates\.'` equivalent for the ci lane, plus `python3 -B tests/gates/phase37_arm.py preflight` and `python3 -B tests/gates/phase37_arm.py self-test`.
- **Phase gate:** `cmake --workflow --preset ci` green (project rule: the full local CI workflow before the PR), then one local `phase41_measure.py measure` run and its `validate --require-files`.

### Wave 0 Gaps
- [ ] `tests/gates/phase41_measure.py` (measure/validate/self-test, guard, schedule derivation, stop recorder)
- [ ] `tests/gates/test_phase41_measure.py` (all classes above; stub drivers are tiny Python scripts written to a temp dir and passed as `--driver`)
- [ ] `tests/witness/rkanoid_measure.c` and the `tests/diagnostics.cmake` stanza
- [ ] `tests/ci_gates.cmake` registration + `tests/inventory/ci.txt` row
- [ ] a `--driver PATH` override so unit tests inject stubs (the real path default is `build/diagnostics-arm/rkanoid_measure`)
- [ ] docs: short section in `docs/verification.md` with the ceiling text and how to run locally
Framework install: none.

## Security Domain

`security_enforcement` is `true` in `.planning/config.json`, so this section is included. The phase has no network surface and no authentication; the relevant controls are input validation and local file safety.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | - |
| V3 Session Management | no | - |
| V4 Access Control | no (single-user local tool); rights-bearing inputs stay in ignored `private/` | `private/` is gitignored; never read `private/owner-roms`; evidence files 0600 / dirs 0700 |
| V5 Input Validation | yes | strict JSON (no duplicate keys, no NaN), bounded output (`run_bounded` limits), digest-pinned fixture, driver argument grammar (digits/hex only), `O_NOFOLLOW` regular-file ROM open, labels `[a-z0-9-]{1,32}` |
| V6 Cryptography | no hand-rolled | SHA-256 only via `hashlib` / `gbl_sha256_span` (existing helper) |
| V12 Files/Resources | yes | per-component lstat walk for private dirs (no symlink traversal), atomic `O_EXCL` writes, `receipt-already-exists`, containment of retained paths (`receipt-path-escape`) |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Tampered receipt claims a real-time/frontend result | Tampering / Repudiation | ceiling fields validated to exact values; retained-report digests; stale-driver digest |
| Receipt path escapes `private/`/`build/` or follows a symlink | Tampering | containment check and lstat-based directory creation (Phase 39 pattern) |
| Child process hangs or floods output | Denial of service | `run_bounded` timeout (30 s per launch) and output cap; process-group kill |
| Wrong image measured (stale/other ROM) | Spoofing | `--image-sha256` pin in the driver plus script-side `sha_file` check against `b04e9232...`; driver refuses `image-sha-mismatch` |
| Rights-bearing content leaks into the repo | Information disclosure | ROM and receipts only under ignored `private/` and `build/`; `.gitignore` covers `*.bin`, `*.gba`, `/private/`; receipt contains digests, not bytes |
| Owner-authority bypass (HLE/BIOS added to "make it pass") | Elevation of privilege (policy) | exit code 3 + `OWNER-DECISION.md`, no code path continues past a BIOS-none stop |

## Project Constraints (from CLAUDE.md / AGENTS.md)

- `.claude/CLAUDE.md` defers to root `AGENTS.md`; `.planning/bootstrap/` is dated input, verify against current sources (done: all measurement facts above were re-observed).
- Owner-pinned files and Phase 35/36/37 scripts must not be edited (D-02); `tests/inventory/ci.txt` is the one allowed owner-listed edit (one row, `LIVE_UNCHECKED` precedent).
- No ROM bytes, BIOS bytes, saves or credentials in source control or public CI; never read `private/owner-roms`.
- Describe results by exact machine, BIOS mode, cartridge, fixture and evidence: use "characterization of this workload on this host", never "performance"/"accuracy"/"compatibility".
- Keep guest progress, emulated time, logical input, raw video, raw audio and host presentation as separate observations (the receipt keeps `cycles`, schedule, `frame_sha256`, `pcm_sha256` separate).
- Target zero owner UAT for machine-checkable behavior; the only human gate is a BIOS-none stop (`blocking-human`), which did not occur on the observed path.
- Give gates a meaningful negative control; missing and skipped checks must be visible (hence `not_measured` entries and explicit `stops_statement`).
- Cheap deterministic checks before expensive ones: the fresh-clone guard and schedule derivation run before any build or launch.
- Run the canonical local workflow (`cmake --workflow --preset ci`) before waiting on hosted CI; one PR per phase with auto-merge on green CI (project PR policy); no commits or pushes from this research task.
- Benchmark emulator throughput separately from CI wait/processing time; hold correct output constant while measuring (equality check is the gate).

## Sources

### Primary (HIGH confidence; read or run this session)
- `tests/witness/rkanoid_witness.c` (events parser, deadline loop, JSON, refusal strings), `tests/benchmarks/phase35_rkanoid.c` (`phase35_direct_frame`, `phase35_print_record`, `cpu.stopped` read at 609), `tests/benchmarks/phase35_libretro.c`, `adapters/libretro/gamebloke_libretro.c` (input timeline at lines 451-454; read via grep, not edited)
- `tests/gates/rkanoid_witness.cmake`, `rkanoid_witness_oracle.cmake`, `tests/witness/rkanoid-witness-facts.txt`, `tests/diagnostics.cmake` (executable stanzas), `tests/ci_gates.cmake`, `tests/inventory/ci.txt`, `scripts/check-junit.sh` header
- `tests/gates/phase35_benchmark.py` (helpers; import test), `phase37_arm.py` (guard, validate, LIVE_UNCHECKED, preflight run), `phase37_compare.py` (ABBA/verify_pair), `python_gate_controls.py`, `test_phase37_fresh_clone.py`, `test_phase37_receipts.py`
- `include/gamebloke/gamebloke.h` lines 596-616 and 720-750 (enums quoted verbatim); `src/audio_internal.h`; `src/cpu.c` `gbl_cpu_stop_result`
- Runs: prototype driver and Python timing scripts under `/private/tmp/claude-501/s/598475269132/scratchpad/p41/` (probe.c, spread.py, pairs.py), real `rkanoid_witness` runs, `phase37_arm.py preflight`
- `.planning/workstreams/gba-runtime-performance/phases/36-*/36-PROFILE.json`, `37-*/37-COMPARISON.md`, `37-CI-DISPOSITION.md`; `.planning/workstreams/arkanoid-gameplay-witness/{REQUIREMENTS,ROADMAP,STATE}.md`; Phase 40 `40-VERIFICATION.md`; `AGENTS.md`

### Secondary (MEDIUM)
- Phase 37/38 summaries as cited inside the comparison and disposition documents (not independently re-run)

### Tertiary (LOW)
- none

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - stdlib plus existing in-repo helpers; import and build verified.
- Architecture: HIGH - prototype produced the exact Phase 40 digests; variant equality verified across 12 interleaved pairs.
- Pitfalls: HIGH for measurement/stop items (observed), MEDIUM for hygiene and Python 3.8 (A1, A2).
- Follow-on evidence: MEDIUM - copied from retained records, not re-profiled.

**Research date:** 2026-12-05
**Valid until:** 2026-12-19 for host timings (host noise changes); structure and wiring facts stay valid until Phase 39/40 files change.
