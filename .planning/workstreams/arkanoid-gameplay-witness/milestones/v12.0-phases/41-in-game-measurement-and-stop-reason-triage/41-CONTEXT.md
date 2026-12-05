# Phase 41: In-Game Measurement and Stop-Reason Triage - Context

**Gathered:** 2026-12-05
**Status:** Ready for planning
**Mode:** autonomous discuss; decisions are fan-out recommendations from a read-only mapping of the v11 measurement machinery and the stop-reason surface. The only owner-material event is a BIOS-none SWI/IRQ stop, which must stop the run.

<domain>
## Phase Boundary

Measure the exact Phase 40 in-game workload (the WIT-02 schedule from fresh state to the in-game state) with the v11 matched-pair Release method on one host, reporting spread, guest-work equality and capture-versus-guest separation (MEAS-01). Record every stop, refusal or unsupported-behavior event met on the path with its cause; a BIOS-none SWI/IRQ stop is escalated to the owner and not worked around (WIT-04). State the ceiling and record follow-on performance work with promote-or-defer evidence, not started (MEAS-02). No emulator speed work, no new CPU/bus capability, no CI speed gate.

</domain>

<decisions>
## Implementation Decisions

### Evidence ceiling (locked, MEAS-02)
- Patched fast-boot build (`b04e9232...`), one host, headless, BIOS-none, ROM-only. No frontend, audio, adapter, hardware or real-time claim (measured throughput is far below 59.7 FPS and is reported as such, not as a pass or fail). Any speed number is "this workload, this host, this build".

### D-01 Workload and driver
- The workload is the Phase 40 schedule (START mask 8, hold 3 frames from cycle 1,100,000) run from fresh state through the in-game transition to the bound sampled window (epochs 3..10). Reuse the Phase 40 `--events` parsing and schedule constants; do not duplicate the schedule definition by hand (derive from the same constants or the witness facts).
- The existing `tests/benchmarks/phase35_rkanoid.c` driver is title/idle only and has no input-schedule or run-to-state mode; do NOT edit it. Add a NEW driver (for example `tests/witness/rkanoid_measure.c`) built like `rkanoid_witness`, which runs the schedule, times the measured window with a monotonic clock, and emits JSON: guest cycles, retired instructions, frame sha, oracle RAM sha, `cpu.stopped`, `cpu.stop_reason`, last termination and reason, elapsed ns. It must RECORD a stop instead of refusing it, so WIT-04 captures it.

### D-02 Matched pair, spread, separation
- Mirror the v11 shape: six adjacent balanced pairs in ABBA order with a small launch gap, per-variant min/median/max/spread of elapsed and FPS, paired deltas, and a guest-work equality check (cycles, instructions, frame sha, oracle RAM sha equal across all samples; refuse `guest-output-mismatch` otherwise).
- Variants separate guest work from capture: A = core only (no video/audio capture), B = the same workload with the capture path the v11 Phase 35 modes use (core, core-pcm and the video-hash mode as available in the driver without frontend code). Capture-versus-guest separation is the B-minus-A delta in elapsed and frame/PCM bytes. If a mode would need frontend/libretro code that cannot run headless in the new driver, report only the modes that can and say so; do not claim a frontend number.
- Report spread honestly; do not state a speedup or regression verdict (there is no baseline/candidate revision pair in this phase); this is a characterization.
- The measurement script is new (for example `tests/gates/phase41_measure.py`); it may import read-only helpers (`run_bounded`, strict JSON, `sha_file`) from `phase35_benchmark.py` but must not edit it. Do NOT edit `phase35_benchmark.py`, `phase36_profile.py`, `phase37_arm.py` or `phase37_compare.py` or any `OWNER_FILES` entry in `phase37_arm.py` (AGENTS.md, CMakeLists.txt, `adapters/libretro/gamebloke_libretro.c`, `cmake/CheckContract.cmake`, `contracts/evidence.json`, `docs/evidence-contract.md`, `docs/retroarch-first-use.md`, `tests/gates/contract_case.cmake`, `tests/inventory/ci.txt`, `tests/libretro_frontend_test.c`).

### D-03 Local-only evidence, no CI speed gate
- Measurement is local-only with receipts under the ignored `private/phase41-measurement/evidence/` tree, following the Phase 39 contract: on a fresh clone without `private/` the measurement command exits 2 with `private-evidence-missing` (add the same guard and a unit test). Hosted CI gets only cheap deterministic checks: unit tests for the script's parsing, validation and refusal paths, registered under the Phase 39 `gates.*` CTest wiring (and its `tests/inventory/ci.txt` rows only if truly required; `ci.txt` is an owner-pinned snapshot recorded-but-unchecked since Phase 39, check `LIVE_UNCHECKED` behavior and the preflight before editing; prefer an inventory-free approach if one exists). No speed threshold in CI (characterization only, per the Phase 37 CI disposition).
- Add a `validate` path for the new receipt kind following the Phase 39 pattern (schema, digest, stale-driver, ceiling fields, negative controls).

### D-04 Stop-reason recorder (WIT-04)
- The script collects every record's CPU stop (`cpu.stopped`/`stop_reason`), run termination and reason, and any refusal string into a `stops[]` table in the receipt with the cause text. An empty table must be stated explicitly ("no stop met; ended at cycle budget"). Unexpected stops fail the measurement (never silently skip).
- Telling SWI from IRQ requires `machine->cpu.stop_reason` (`SWI_NO_BIOS`, `IRQ_NO_BIOS`); the run-level reason alone collapses them to `GUEST_STOP`.

### D-05 Owner decision on SWI/IRQ (blocking-human)
- If any run stops on `SWI_NO_BIOS` or `IRQ_NO_BIOS` (or another BIOS-none stop), the script exits with a distinct code, writes `OWNER-DECISION.md` into the evidence dir (cause, the BIOS-none boundary, options: owner BIOS/HLE authority, stay BIOS-none, defer), and the GSD run must STOP at a `blocking-human` gate for the owner. Do not implement HLE, add BIOS bytes or work around it. Absent such a stop, no owner action is needed. Phase 40 evidence suggests none occurs (VCOUNT polling), but that is an inference to be measured.

### D-06 Follow-on performance work (recorded, not started)
- Record in the phase SUMMARY/ROADMAP rolling horizon, with promote-or-defer evidence and without starting: (a) re-profile the in-game workload; the Phase 36 leaf was `_platform_memmove` in `machine.c` (about 4.5k samples, candidate gave +73%, 4.31 to 7.46 FPS on the title/neutral fixture); promote only if a leaf is above ~20% of sampled time and same-runner repeatability holds; (b) hosted-runner variance measurement before any speed gate (defer); (c) real-time throughput toward ~59.7 FPS (future requirement).

### Claude's Discretion
Driver and script names, the exact variant set that is feasible headlessly, receipt field names, unit-test structure, and whether the measurement is exposed through a small shell wrapper, within the constraints above.

</decisions>

<code_context>
## Existing Code Insights

- Phase 35 `phase35_benchmark.py` (owner-pinned): modes core, core-pcm, retro-min, retro-video-hash, retro-audio; 5 samples per mode, 24 warmup + 120 measured frames; `guest_fps = 120*1e9/elapsed_ns`; strict-path helpers. Phase 37 `phase37_compare.py`: six adjacent ABBA pairs, `guest_work_equal`/`outputs_equal`, spread `max-min`, 25 minute budget.
- Phase 40 delivered `tests/witness/rkanoid_witness.c` (sampling driver), `tests/gates/rkanoid_witness*.cmake` (gate/oracle/controls), facts file, docs/verification.md witness section, and the arm lane budget recalibration (hang-detector caps ~1.5x observed).
- Receipts for v11 live under ignored `private/phase3x-*/evidence/`; Phase 39 added `validate --kind fast|lane|cost` in `phase37_arm.py` and the `private-evidence-missing` guard.
- Runner stop surface: `gbl_cpu_stop_result` maps all `*_NO_BIOS` stops to run reason `GUEST_STOP`; `cpu.stop_reason` distinguishes them.

</code_context>

<specifics>
## Specific Ideas

- Say "characterization of this workload on this host", not "performance".

</specifics>

<deferred>
## Deferred Ideas

- CI speed threshold, hosted-runner variance study, real-time throughput work, BIOS-less SWI/IRQ handling, frontend (RetroArch) session measurement: all roadmap items, not in this phase.

</deferred>
