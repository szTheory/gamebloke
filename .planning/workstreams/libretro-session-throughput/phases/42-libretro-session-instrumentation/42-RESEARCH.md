# Phase 42: Libretro Session Instrumentation - Research

**Researched:** 2026-12-05
**Domain:** Libretro core consumer, session report JSON, CMake -P validator gate (C + CMake only; no new packages)
**Confidence:** HIGH for in-repo mechanics (all read this session and probed empirically); MEDIUM for hosted-runner timing (no hosted data yet)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions (verbatim)
### Decided autonomously
- [Consumer] Q: "Extend tests/libretro_frontend_test.c or add a new consumer?" → Selected: "New small consumer under tests/ reusing the dlopen pattern; the existing 1970-line test keeps its subcommands" — a new file is deletable without touching existing gates
- [Consumer] Q: "How does the consumer observe real time?" → Selected: "Monotonic host clock around retro_run calls; ratio = guest seconds (frames x 280896 cycles / 16777216 Hz) over wall seconds" — host observation reported as measurement, never as a gate threshold
- [Report] Q: "JSON shape?" → Selected: "One flat object with a schema_version string, build identity, fixture digest, and separate observation fields" — internal to the repo, the validator and consumer change together
- [Report] Q: "How are duplicate frames detected?" → Selected: "Consumer compares video-refresh frame hashes and the frame pointer NULL (dupe) callback signal separately and reports both" — read-only observation
- [Audio] Q: "Where do audio counters come from?" → Selected: "Consumer counts samples passed to audio_sample_batch; core-side produced/queue counters are read only if the adapter already exposes them, else produced is derived from frames x samples per frame and flagged derived" — avoids an adapter API change in this phase
- [Validator] Q: "Validator language and oracle reuse?" → Selected: "CMake script reusing tests/gates/rkanoid_witness_oracle.cmake constants, matching the existing gate style; no new Python" — consistent with sibling gates
- [Validator] Q: "How is IN_GAME reached in the session?" → Selected: "Consumer applies the Phase 40 START press schedule through retro_input_poll/input_state and the validator requires IN_GAME evidence from the session report's guest facts, not from video bytes alone" — separates guest progress from presentation
- [Control] Q: "Throttled or stalled control?" → Selected: "Stalled control withholds the START press (stays MENU) and a throttled control injects a fixed per-frame sleep; both must fail the validator" — deterministic, no network or timing threshold on the passing run
- [CI] Q: "Which lane and speed gating?" → Selected: "Same lane as homebrew.rkanoid.gameplay (needs the ARM-built fixture); ratio is recorded, never thresholded (PROF-04, hosted variance unknown)" — a lane move is a CMake edit
- [Docs] Q: "Where do slow-core semantics go?" → Selected (amended 2026-12-05, owner decision [O] in 42-CONTEXT.md: docs/retroarch-first-use.md stays pinned and untouched): "docs/verification.md and docs/verify.md sections describing: core runs frames as fast as the host calls retro_run, no internal pacing, audio queue behavior as measured" — docs only, reversible

### Claude's Discretion
File names, JSON field ordering, and test names follow existing repo conventions.

### Deferred Ideas (OUT OF SCOPE)
- Speed threshold in CI (needs hosted variance evidence)
- RetroArch frontend session, host audio and input pacing (blocking-human)
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| SESS-01 | Headless consumer runs Arkanoid via built core; JSON with real-time ratio, frames delivered, duplicate-frame count | Consumer design (dlopen + monotonic clock + video callback), empirical probe: 1 video callback per `retro_run`, 0 NULL dupes on a clean run |
| SESS-02 | Same JSON: audio frames produced vs consumed, queue underrun/overrun counters | Adapter has an 8192-frame queue and only a one-shot overflow warning, no counters; counters are consumer-derived (see Audio section); sink-starved probe shows overrun from run 16 |
| SESS-03 | Validator checks JSON against Phase 40 oracle; throttled/stalled control fails; both in CTest | Oracle classifier reusable, transition judge is NOT (cycle-keyed); needs adapter memory export for guest facts; control design below |
| SESS-04 | Docs state slower-than-real-time behavior; no playability/audio/frontend claim | Core behavior read from adapter source; doc placement and claim wording below |
</phase_requirements>

## Summary

The Libretro adapter (`adapters/libretro/gamebloke_libretro.c`, 663 lines) is a pure "run one frame per `retro_run`" core with no pacing, no host clock and no counters. Each `retro_run` advances guest cycles to a deadline (first run to 197120 cycles, then +280896 per run), delivers exactly one video callback, and pushes the audio captured in that window into an 8192-frame queue that it offers to `audio_sample_batch` every run. A consumer can therefore measure real-time ratio, frames delivered, NULL-dupe callbacks, frame-hash dupes, and audio offered/accepted entirely from the Libretro callbacks. It cannot see guest state: `retro_get_memory_data`/`retro_get_memory_size` return `NULL`/`0` for every id. **CONTEXT.md decision "IN_GAME evidence from the session report's guest facts" is infeasible without a small adapter change** (below). Everything else in CONTEXT.md is feasible, with two corrections (throttle design, oracle reuse).

I probed the real built path with a throwaway in-process driver (not committed; `retro_run` against the pinned image `b04e9232...`, press START for 3 runs). Result: with START held for runs 5-7 the Phase 40 facts classify MENU after run 4 (`menu=1 game=0 nz=0`) and IN_GAME after run 5 (`menu=0 game=1 nz=162`) and stay IN_GAME through run 14; `capture_state=2` after every run; one video callback per run; no NULL callbacks. Withholding START (or pressing before menu entry, run 4) stays MENU through run 11. Press at run 6 also reaches IN_GAME at run 6. Hold-3 starting at run 5 is robust to a one-run shift in either direction after menu entry.

**Primary recommendation:** Add one new consumer `tests/libretro_session.c` (dlopen, deterministic report + separate host-clock observations), one include-only validator `tests/gates/libretro_session_oracle.cmake` (includes the Phase 40 oracle, reuses its constants and `witness_classify_sample`, adds a run-index transition judge), one supervised gate `tests/gates/libretro_session.cmake` (copy the Phase 40 build stanza; rebuild ROM in scratch; run pass + stalled + throttled), and one offline controls twin. Make exactly one adapter change: export IWRAM through `retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM)` (~8 lines, reversible, standard Libretro API). Register in `tests/diagnostics.cmake` inside the existing `GBL_DIAGNOSTIC_GROUP STREQUAL "arm"` block and add the names to `tests/inventory/diagnostics-arm.txt`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Guest execution, frame deadlines, audio capture | Core (adapter + `gamebloke_core`) | — | Deterministic, clock-free; already done in `retro_run` |
| Real-time ratio, wall clock, throttle | Consumer (host side) | — | Host clock must stay out of the core (AGENTS.md: keep deterministic machine separate from host clocks) |
| Frame/audio delivery counting, dupe observation | Consumer callbacks | Core log markers | Only the consumer sees what was delivered/accepted |
| Guest facts (IWRAM) | Core (new SYSTEM_RAM export) | Consumer reads | Only the core owns the machine; Libretro memory API is the standard window |
| Pass/fail judgement of the JSON | CMake validator (`-P` script) | — | Sibling-gate style; no new Python; consumer never classifies (like `rkanoid_witness.c`) |
| ROM build + digest binding | Gate worker (supervised scratch) | Pinned toolchain | Fixture exists only in a per-run scratch dir |

## Standard Stack

No new packages, libraries or tools. All in-repo.

### Core
| Component | Version | Purpose | Why Standard |
|-----------|---------|---------|--------------|
| C11 + `third_party/libretro/libretro.h` | in tree | consumer compiled against same header as adapter | `libretro_frontend_test` uses `target_include_directories(... third_party/libretro)` [VERIFIED: CMakeLists.txt:284-286] |
| `runner/sha256.c` (`gbl_sha256_span`) | in tree | image digest in report, frame hashing option | `rkanoid_witness` links it with `include src runner` [VERIFIED: tests/diagnostics.cmake:137-141] |
| CMake 3.25 `string(JSON ...)` | floor 3.25 | strict report parsing | oracle and witness gate already do this |
| CTest via `gbl_add_test` | in tree | registration | house pattern |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Adapter SYSTEM_RAM export | `#include` the adapter `.c` into the consumer (the `tests/benchmarks/phase35_libretro.c` pattern) | No adapter change, but then the subject is the adapter *source* compiled into the driver, not the built `gamebloke_libretro` module; contradicts SESS-01 "through the built core". Use only if the owner rejects the 8-line export. |
| Consumer-derived audio counters | New exported adapter counter function | Exact produced/dropped counts, but a new adapter ABI; CONTEXT defers it. Record as follow-on. |
| New Python validator | — | Rejected by CONTEXT; CMake is house style for gates |

**Installation:** none. **Package Legitimacy Audit:** no external packages are installed by this phase; nothing to audit. Package name provenance rule: not applicable.

## Architecture Patterns

### System Architecture Diagram

```
 pinned source lock + fast-boot patch + locked ARM toolchain
        |  (supervised worker, scratch dir, Phase 40 build stanza copied)
        v
  rkanoid-fast-smoke.bin  --sha256 == b04e9232...--> refuse on mismatch
        |
        v
 libretro_session (consumer, host process)
   dlopen(gamebloke_libretro.{dylib,so}) -> retro_set_* callbacks -> retro_init -> retro_load_game
        |
   loop N runs:  input_state(START per schedule) -> t0 -> retro_run -> t1
        |            |                                        |
        |            +-- video_refresh: count, NULL?, frame hash vs previous
        |            +-- audio_sample_batch: offered frames, accepted (sink policy)
        |            +-- log cb: marker/overflow warning counters
        |            +-- after run: retro_get_memory_data(SYSTEM_RAM) -> IWRAM facts per run
        |            +-- throttle control: sleep k x (t1-t0)
        v
   one JSON line on stdout:  deterministic{} (guest/video/audio/facts)  +  observation{} (ns, ratio)
        |
        v
 libretro_session.cmake (validator): string(JSON) strict parse
   -> bind image sha + facts file -> classify each run sample with witness_classify_sample
   -> transition judge (MENU first, IN_GAME by bound, stable) -> audio/queue checks -> core_duty check
   PASS (real run)  /  FAIL (stalled: no-transition-observed)  /  FAIL (throttled: core-duty-low)
        |
        v
   local receipt under BIN/ (not committed)
```

### Recommended Project Structure
```
adapters/libretro/gamebloke_libretro.c   # +SYSTEM_RAM export only (retro_get_memory_*)
tests/libretro_session.c                 # new consumer (no existing file touched)
tests/gates/libretro_session_oracle.cmake    # include-only: constants + judge functions
tests/gates/libretro_session.cmake           # supervised gate: build ROM, run 3 variants, judge
tests/gates/libretro_session_controls.cmake  # offline synthetic-report controls (fast)
tests/diagnostics.cmake                  # register + DISABLED else-branch
tests/inventory/diagnostics-arm.txt      # +2 lines
docs/verification.md, docs/verify.md   # docs (docs/retroarch-first-use.md is NOT edited, owner decision [O])
```

### Pattern 1: Adapter memory export (the only adapter change)
`gbl_machine` has contiguous `uint8_t iwram[GBL_IWRAM_SIZE]` (declared `gamebloke.h:874`; `GBL_IWRAM_SIZE 0x8000u` at `gamebloke.h:20`, both grep-confirmed, not opened with Read: planner re-read before coding). Current stubs are at `gamebloke_libretro.c:653-663` [VERIFIED: read]:
```c
RETRO_API void *retro_get_memory_data(unsigned id)
{
    (void)id;
    return NULL;
}
RETRO_API size_t retro_get_memory_size(unsigned id)
{
    (void)id;
    return 0u;
}
```
Replace with `id == RETRO_MEMORY_SYSTEM_RAM && gbl_retro_loaded && gbl_retro_machine != NULL` returning `gbl_retro_machine->iwram` / `GBL_IWRAM_SIZE`, else NULL/0. `RETRO_MEMORY_SYSTEM_RAM` is `2` [VERIFIED: third_party/libretro/libretro.h:545, grep]. Existing test `libretro_frontend_test.c:1721-1722` asserts only `RETRO_MEMORY_SAVE_RAM` is NULL/0, so it stays green [VERIFIED: grep lines]. The pointer is stable across runs (machine is `calloc`ed once per load) but must be re-fetched after `retro_load_game`/`retro_reset`. Document that this is IWRAM only (not EWRAM) and says nothing about save support (retro_load_game message still says "saves and serialization are unsupported").

### Pattern 2: Report schema (flat, two blocks)
Keep guest-deterministic facts apart from host observations so a replay can compare byte-for-byte:
```
{"schema_version":"gamebloke.libretro-session/1",
 "build":{"core_version":"<retro_get_system_info library_version>","core_path_basename":"..."},
 "fixture":{"image_sha256":"...","bytes":182816},
 "profile":{"machine":"agb","boot":"direct-start","bios":"none"},
 "schedule":{"runs":N,"press_run":5,"hold_runs":3,"mask":8,"label":"..."},
 "deterministic":{ "frames_delivered":N, "video_null_callbacks":0, "video_hash_duplicates":D,
     "guest_cycles_nominal":..., "audio":{...}, "samples":[{run,capture_state,menu_ret_count,game_ret_count,blocks_total,blocks_bonusx_nonzero,frame_fnv|sha},...] },
 "observation":{ "clock":"CLOCK_MONOTONIC","wall_ns":..,"core_run_ns":..,"core_duty_permille":..,"ratio_ppm":.. } }
```
Only integers in JSON: CMake `math(EXPR)` has no floating point, so emit `ratio_ppm` (guest_s/wall_s x 1e6) and `core_duty_permille` as integers; a human-readable ratio may be printed separately to stderr.

### Pattern 3: How guest facts reach the oracle
`witness_classify_sample` needs `capture_state menu_ret_count game_ret_count blocks_total blocks_bonusx_nonzero` [VERIFIED: tests/gates/rkanoid_witness_oracle.cmake `set(fields capture_state menu_ret_count game_ret_count blocks_total blocks_bonusx_nonzero)`]. The consumer computes the same counts as `witness_count_word` and the bonusx loop in `tests/witness/rkanoid_witness.c:377-390, 505-515` from IWRAM, using arguments (not constants) copied from `tests/witness/rkanoid-witness-facts.txt`, quoted verbatim:
```
image_sha256=b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48
blocks_address=0x030003a8
blocks_size=6480
block_size=40
bonusx_offset=34
ret_menu=0x0800018c
ret_game=0x080001a8
stack_window_address=0x03007e00
stack_window_length=256
start_mask=8
```
IWRAM offset = address - `0x03000000`; check ranges against 32 KiB before reading (mirror `witness_iwram_span`). Pass these to the consumer as validated CLI args from the gate (gate reads facts file and binds via `witness_check_facts` with `image_sha256=${actual_rom_sha}`), exactly as `rkanoid_witness.cmake` does. `capture_state` is not exposed by Libretro: the consumer cannot read `machine->ppu.capture_state`. Emit it as `2` only when that run delivered a non-NULL video callback of 240x160 and `retro_run` raised no terminal log; label the field `video_frame_ok` (revised 2026-12-05, was capture_state_derived) and say in the report doc that it is frame delivery, not capture completeness, because the adapter delivers stale pixels when capture is incomplete, so nothing claims the PPU state or per-run capture completeness was read. [ASSUMED: acceptable to the owner; probe shows the real value was 2 after every run].

### Pattern 4: Transition judge keyed on run index (not cycles)
Do NOT call `witness_evaluate_transition` or `witness_check_sample_point`: they require `epoch/deadline/cycle` with deadline `epoch*280896+197384` and overshoot <= 64 [VERIFIED: oracle `witness_check_sample_point`], and Libretro never exposes `master_cycles`. After run k the machine sits at about `197120+(k-1)*280896` (+ up to ~12 cycles of instruction tail) [VERIFIED: probe: cyc=197124, 478020, 758916, 1039810, 1320717...], i.e. oracle epoch `k-1` minus ~260 cycles. So write a new `session_evaluate_transition` in `libretro_session_oracle.cmake` that: (1) classifies every run sample with `witness_classify_sample`; (2) any INVALID/ANOMALY/BOOT in the judged window fails (same stable reasons as the oracle: `invalid-frame`, `anomalous-sample`, `boot-in-window`); (3) the first judged sample (run 4, epoch 3, `WITNESS_FIRST_EPOCH`) must be MENU and precede the press run; (4) first IN_GAME run <= bound run = `WITNESS_BOUND_EPOCH + 1`; (5) all samples from first IN_GAME to the last must be IN_GAME and count >= `WITNESS_MIN_STABLE`. Reuse constants quoted from the oracle:
```
set(WITNESS_START_MASK 8)
set(WITNESS_FRAME_CYCLES 280896)
set(WITNESS_FIRST_EPOCH 3)
set(WITNESS_EPOCHS 8)
set(WITNESS_BOUND_EPOCH 8)
set(WITNESS_MIN_STABLE 3)
```
Judged runs 4..11 (8 samples) matches `WITNESS_EPOCHS`; run the consumer for 11 runs (CTest minimum) or more (see audio overrun below). Note ordering: oracle `WITNESS_PRESS_CYCLE 1100000` cannot be reproduced (input is applied at run boundary = cycle ~1039810 when press_run=5). State that the session schedule is "START held for 3 consecutive `retro_run` calls starting at run 5" and that it is a separate schedule, not the Phase 40 cycle schedule.

### Pattern 5: Controls (what must fail and for which reason)
| Control | How | Expected verdict |
|---------|-----|------------------|
| stalled | `--press-run 0` (no START) | `FAIL no-transition-observed` (all runs MENU) |
| early-press | press at run 4 (before menu entry) | `FAIL no-transition-observed` (probe: stays MENU) |
| throttled | consumer sleeps `K x` the just-measured `retro_run` time after each run (K=3) | `FAIL core-duty-low` |
| sink-starved (audio) | sink accepts 0 frames, >= 18 runs | `FAIL audio-queue-overrun` (probe: queue saturates 8192 from run 16; use 18+ runs for margin) |
| image tamper / wrong digest | wrong `--image-sha256` | consumer exits 1 `image-sha-mismatch`, no stdout |
| synthetic reports (offline) | mutate a captured good JSON: drop a field, wrong type, `blocks_total` mismatch, IN_GAME before press, regress to MENU, counters inconsistent (consumed > produced) | specific stable reasons; this is the controls twin, no ROM needed |

**Flag (CONTEXT infeasible as worded):** a "fixed per-frame sleep" throttle cannot be failed by a validator that has no speed threshold: measured ratio on this host is far below real time already (probe: ~0.29 s per `retro_run` vs 16.7 ms, i.e. ratio about 0.06; the Phase 41 doc records about 0.13 on its run), so a fixed sleep would not separate from the passing run. Use a **proportional** throttle plus a **self-relative** validator rule instead: the consumer reports `core_run_ns` (sum of time inside `retro_run`) and `wall_ns`; `core_duty_permille = core_run_ns*1000/wall_ns`. The passing run has duty ~1000 (overhead is only hashing 76800 pixels and a few IWRAM reads, microseconds against hundreds of ms); throttled K=3 has duty <= 250. Validator fails when duty < 500. This compares two spans of the same report, so it is host-speed independent and is not a speed threshold; the absolute ratio stays unthresholded (satisfies PROF-04 and the deferred "speed threshold" idea). State this honestly in docs: it detects "the consumer starved the core", not "the core is too slow". The single host-clock dependency in pass/fail is this duty rule; margins are about 2x on each side and no retry is allowed.

### Anti-Patterns to Avoid
- **Thresholding `ratio_ppm`:** forbidden (PROF-04, CONTEXT).
- **Classifying in the consumer:** keep it a recorder like `rkanoid_witness.c` ("It never classifies MENU or IN_GAME: the gate owns the oracle").
- **Deriving IN_GAME from frame hashes:** CONTEXT forbids; hash dupes are reported only.
- **Editing `libretro_frontend_test.c`, `rkanoid_witness*.cmake`, `homebrew_rkanoid.cmake`:** new files only (deletable).
- **Calling the ROM path by a tracked path:** the image exists only in the worker scratch.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| MENU/IN_GAME classification | New classifier | `witness_classify_sample` from the oracle | Same two-witness agreement rule as Phase 40 |
| Constants (mask, bound, stable) | Copy numbers | `include(rkanoid_witness_oracle.cmake)` | One source of truth |
| Facts/digest binding | Hard-code addresses | `witness_check_facts` + facts file | Binds to image digest |
| Build + supervise + scratch cleanup | New build harness | Copy the `rkanoid_witness.cmake` stanza (admission, toolchain check, import, patch, make, sha check) and `rkanoid_supervise.py` | Handles timeouts, signals, scratch removal; sibling gates copy rather than share |
| Frame/audio test callbacks, dlopen | Rewrite from scratch | Copy the small `load_symbol`/`load_api` pattern from `libretro_frontend_test.c:786-831` into the new file | File-local statics there; do not refactor the 1970-line file |
| JSON number parsing | Float math in CMake | Integers (`ppm`, `permille`) | `math(EXPR)` is integer-only |

## Runtime State Inventory

Not a rename/refactor/migration phase. Omitted.

## Common Pitfalls

### Pitfall 1: Hosted clock leaking into pass/fail
**What goes wrong:** a wall-time threshold flakes on hosted runners (v12.0 lesson, memory: calibrate to 1.5x observed, never retry).
**How to avoid:** only the relative `core_duty` rule consumes the clock; the passing run must not sleep; no `ratio` comparison; `deterministic{}` block is byte-compared across a replay (pass run twice in fresh processes, compare the `deterministic` text) to prove clock independence.
**Warning signs:** a control that passes/fails depending on machine load.

### Pitfall 2: ROM is only in the worker scratch
`rkanoid_supervise.py` creates `tempfile.TemporaryDirectory(prefix="homebrew-rkanoid-", dir=bin_dir)` and deletes it on exit [VERIFIED: tests/gates/rkanoid_supervise.py:34]. A second gate cannot see the first gate's ROM, so the new gate rebuilds. Measured locally: `homebrew.rkanoid.witness` (build + 8 driver runs) took 26.8 s wall. Budget the new gate similarly: build ~15 s + three variants. Pass run ~11-12 runs x ~0.3 s; throttled with K=3 ~4x that (~14 s); stalled ~4 s; sink-starved 18 runs ~6 s. Set `TIMEOUT 180` and a worker budget under it, mirroring `rkanoid_witness_oracle.cmake` (`WITNESS_WORKER_BUDGET 90`, supervisor 100 s, CTest 120 s) but raise to about 150/160/180 given the throttled run. Keep the throttled run short (stop it after the duty is measurable, e.g. 6 runs; it fails on duty regardless of transition).

### Pitfall 3: Run/epoch off-by-one and sample point
Run k corresponds to oracle epoch k-1, about 260 cycles earlier than the oracle sample point; the first run is a short frame (197120 cycles, 385 audio frames) [VERIFIED: probe `aframes=385` after run 1, then ~548/549 per run]. `guest_cycles_nominal = frames x 280896` over-counts by 83776 cycles (about 2.5% at 12 runs). Either report `guest_cycles_derived = 197120 + (frames-1) x 280896` (preferred, matches probe within 12 cycles) or keep CONTEXT's nominal formula and label it nominal; do not claim exactness. Ratio is context only so either is acceptable; label which.

### Pitfall 4: Press timing at the poll edge
Input changes land at the run boundary = exactly the line-160 poll window the oracle comment warns about (menu polls START once per frame near vblank). Probe shows press_run 5 and 6 reach IN_GAME and hold-3 covers a poll; a press at run 4 (before menu entry ~962000 cycles) is never a fresh edge and stays MENU. Do not shorten the hold below 3 runs. The press schedule is deterministic per run index, so this is stable, but add the early-press control so a future adapter timing change is noticed.

### Pitfall 5: Audio counters do not exist in the core
Facts [VERIFIED: gamebloke_libretro.c:13, 32-41, 113-133, 157-198]: queue is `GBL_RETRO_AUDIO_QUEUE_FRAMES 8192u`; on push when full it drops the oldest frame and warns once ("Gamebloke audio queue full; dropping oldest samples.", flag `gbl_retro_audio_overflow_reported`); each run it offers the *entire* queue to `audio_sample_batch` and consumes what the callback returns (over-consume is ignored with a one-time warning); with no audio callback set the queue is zeroed each run; `retro_get_system_av_info` reports `timing.sample_rate = 32768.0` and `fps = 16777216.0 / GBL_PPU_FRAME_CYCLES`. There is no underrun concept in a push core. Define the counters on the consumer and say so in the report and docs:
- `frames_offered_total`: sum of `frames` passed to `audio_sample_batch` (re-offers of unconsumed audio double count, so do not call this "produced").
- `frames_consumed`: sum of returned acceptances (sink policy: accept all in the pass run).
- `frames_produced_derived`: `consumed + frames still queued at the end`, where queued = last offered - last accepted; flagged `derived:true` (exact when no overrun occurred; with overrun drops the true produced count is higher and unobservable without an adapter counter).
- `queue_overrun_observed`: count of runs where `offered == 8192` (queue at capacity) plus the one-shot log warning seen (`overrun_warning_seen` boolean). Lower bound, flagged. Probe with a zero-accept sink: queue count 8065 after run 15 and 8192 from run 16.
- `queue_underrun_observed`: count of runs after run 1 where the core offered fewer than 548 frames when the sink had consumed everything the previous run (the core failed to supply a frame's worth); the pass run expects 0. Nominal frames per run = 32768 x 280896 / 16777216 = 548.625, i.e. 548 or 549 [VERIFIED: probe deltas 548/549]. Flag as consumer-defined. [ASSUMED: this definition satisfies "underrun" for SESS-02; confirm in plan review.]
Validator checks for the pass run: `consumed == derived_produced - queued_end`, `overrun == 0`, `underrun == 0`, `produced_derived` within +-1 frame per run of `32768 x guest_cycles / 16777216` is NOT required (do not over-claim exactness); only internal consistency and zero overrun/underrun. Overrun control uses the sink-starved variant.

### Pitfall 6: Duplicate-frame observation
The core emits a NULL (dupe) callback only when `gbl_retro_terminal_reported && gbl_retro_have_frame && gbl_retro_can_dupe` [VERIFIED: gamebloke_libretro.c:550-556]; the environment callback must answer `RETRO_ENVIRONMENT_GET_CAN_DUPE` true or the core never emits NULL. A clean run reports `video_null_callbacks = 0`. Frame-hash duplicates (consecutive non-NULL frames with equal pixels) are expected in MENU (static screen) and are reported separately, never gated. Count both; do not merge.

### Pitfall 7: Hygiene/signature gates and Python caching
`python -B` for any Python (project memory: "Run python with -B so no __pycache__ fails signature.tree"); new gate invokes `${PYTHON_EXECUTABLE} -I ... rkanoid_supervise.py` like the siblings. No ROM bytes, no receipts committed (the receipt stays under `BIN/`). Signature scan rejects ROM extensions and binary files not allowlisted [VERIFIED: docs/verify.md:441 `signature`: `rom-extension`, `binary-not-allowlisted`]: do not commit any `.gba`/`.bin`/captured report with binary payloads; reports are text JSON written only to ignored build dirs. Hygiene gates scan tracked files for secrets and absolute home paths (`hygiene_case.cmake` builds offending strings from fragments): write no `/Users/...` paths in docs, fixtures or comments. Also never `export GSD_WS`.

### Pitfall 8: DISABLED registration in non-admitted/non-Release configs
Registered ARM-group tests that need Release-only targets are marked `DISABLED TRUE` in the else-branch [VERIFIED: tests/diagnostics.cmake:150-156]. New executable and tests must follow that exact structure, add `set_tests_properties(<new> PROPERTIES DISABLED TRUE)` in the else-branch, and the inventory file lists the names even when disabled (the three rkanoid names appear at `tests/inventory/diagnostics-arm.txt:551-554`).

### Pitfall 9: CTest/CI time budget
ARM stage cap `MAX_STAGE_SECONDS` is 585 s after 390 s observed hosted CTest; lane cap 780 s; job budget 900 s [VERIFIED: docs/verify.md:49-72]. Adding ~40-60 s of local-equivalent work on a slower hosted runner could add 1-2x. Per the 1.5x-observed rule, do not pre-edit budgets; run the first hosted CI, read `gh run view` timings, and if CTest exceeds ~390 s x 1.0 headroom, recalibrate all values together (`tests/gates/phase37_arm.py`, `.github/workflows/ci.yml`, `cmake/CiJobBudgets.json`/`.cmake`, `cmake/CiPreflight.cmake`, `tests/ci/preflight_cases.cmake`, `tests/ci/job_budget_cases.py`, `docs/verify.md`) in a separate calibration PR. Make the throttled and starved controls short to limit added time.

## Code Examples

### Consumer essentials (sketch; callbacks and counters)
```c
// environment: answer exactly what the adapter asks
case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: return *(enum retro_pixel_format*)data == RETRO_PIXEL_FORMAT_XRGB8888;
case RETRO_ENVIRONMENT_GET_CAN_DUPE:     *(bool*)data = true; return true;
case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: ((struct retro_log_callback*)data)->log = session_log; return true;
case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS: return true;
// input_state(port 0, RETRO_DEVICE_JOYPAD, 0, id) -> (mask >> id) & 1 with START id 3 -> mask 8
// per run: poll; t0=CLOCK_MONOTONIC; api.run(); t1; then api.get_memory_data(RETRO_MEMORY_SYSTEM_RAM)
```
The pattern mirrors `phase35_rkanoid.c:209-243` environment/input handling and `libretro_frontend_test.c:293-392` callbacks [CITED: those files]. Joypad mapping: bit i of `pressed` corresponds to ids `{A,B,SELECT,START,RIGHT,LEFT,UP,DOWN,R,L}`, START is index 3 [VERIFIED: gamebloke_libretro.c:284-300], so mask 8 = `WITNESS_START_MASK`.

### Validator skeleton (CMake)
```cmake
include("${CMAKE_CURRENT_LIST_DIR}/rkanoid_witness_oracle.cmake")
function(session_evaluate_transition out report_json expected_blocks)
  # string(JSON ... ERROR_VARIABLE) on every field; booleans arrive as ON/OFF
  # classify each sample with witness_classify_sample(class "${sample}" "${expected_blocks}")
  # then judge MENU-first / first IN_GAME <= bound / stable >= WITNESS_MIN_STABLE
endfunction()
```

## State of the Art

| Old Approach | Current Approach | Impact |
|--------------|------------------|--------|
| Phase 40 witness: headless `gbl_machine_peek` driver, cycle-exact samples | Phase 42: Libretro-callback consumer, run-index samples, IWRAM via SYSTEM_RAM | Different boundary (adapter), different sampling (~260 cycles earlier); same oracle classifier |
| Phase 35/41: in-process adapter include / core driver | dlopen of the built module | Subject is the shipped artifact |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Exporting IWRAM as `RETRO_MEMORY_SYSTEM_RAM` is acceptable to the owner as the "smallest adapter change" (CONTEXT said avoid an adapter API change) | Pattern 1 | If rejected, fall back to the phase35 include-the-adapter pattern (weaker "built core" claim) |
| A2 | `video_frame_ok = 1` (mapped to oracle capture_state 2) when a non-NULL 240x160 frame was delivered with no ERROR log is acceptable; it is frame delivery, not capture completeness (renamed from capture_state_derived) | Pattern 3 | Oracle INVALID path unreachable from Libretro; probe showed real value 2 every run |
| A3 | Consumer-defined underrun/overrun semantics meet SESS-02 | Pitfall 5 | Requirement wording could be read as core-side counters (needs adapter ABI) |
| A4 | Proportional throttle + `core_duty` rule is an acceptable reading of "throttled control fails" | Pattern 5 | A fixed-sleep reading cannot be validated without a speed threshold |
| A5 | Hosted ARM-lane timing impact is modest (~40-60 s) | Pitfall 9 | May require a calibration PR after first hosted run |
| A6 | Linux/GCC and AppleClang both build the consumer identically (POSIX `clock_gettime`, `nanosleep`, `dlopen`, module suffix `.so`/`.dylib`) | Environment | Existing consumer already does so on both hosts in the ARM matrix; low risk |

**Assumption status (2026-12-05 revision):** A1 accepted (CONTEXT amendment, SYSTEM_RAM export). A2 accepted (CONTEXT amendment, `video_frame_ok`, delivery not capture completeness). A3 accepted (CONTEXT amendment, consumer-defined underrun/overrun). A4 accepted (CONTEXT amendment, proportional throttle with self-relative duty). A5 deferred to the post-first-CI calibration change (Open Question 3). A6 unchanged (low risk). Pitfall 5's `produced` definition is superseded by the CONTEXT amendment that derives `produced_derived` from guest cycles.

## Open Questions (RESOLVED)

1. **Adapter export vs. include-the-adapter** (A1). RESOLVED: take the small read-only SYSTEM_RAM export (CONTEXT amendment 2026-12-05, "Adapter exposes no memory"); the consumer asserts SYSTEM_RAM is NULL/0 before load and 32768 after load and SAVE_RAM stays NULL/0. The include-the-adapter alternative is not used.
2. **Where do the pass/stalled/throttled runs live relative to the existing witness gate?** RESOLVED by plan design: a separate supervised gate (`tests/gates/libretro_session.cmake`) with its own scratch rebuild, an offline controls twin, and no edit to any `rkanoid_witness*` or `homebrew_rkanoid` file, so every new file stays deletable.
3. **First-hosted timing** (A5). RESOLVED as deferred: no budget is pre-edited; local timings are recorded in the plan SUMMARY and any recalibration happens in a separate calibration change after the first hosted CI run, under the 1.5x-observed rule.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Locked ARM toolchain (`build/toolchains/arm-none-eabi/...`) | ROM rebuild in gate | yes (local, used by witness: 26.8 s run) | 15.2.1-1.1 | none; the ARM lane fetches it |
| `build/diagnostics-arm` (Release, admitted) | consumer + module | yes | CMake cache `CMAKE_BUILD_TYPE=Release`, `GBL_DIAGNOSTIC_STAGE=admitted` | — |
| python3, patch, make | supervisor/build | yes (witness ran) | — | — |
| Pinned fixture sources | ROM build | yes (lock + patch in tree) | commit `b61cb1e8...` | — |
| Local pre-built image `private/phase35-matched-release-baseline/evidence/fixture/rkanoid-fast-smoke.bin` | local-only quick probes | yes, sha matches `b04e9232...` | — | Never used by the gate/CI (ignored tree) |

Local verification commands: `cmake --build build/diagnostics-arm` then `ctest --test-dir build/diagnostics-arm -R "homebrew.rkanoid.libretro-session"`.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | CTest + CMake `-P` gate scripts (house style); consumer is a C executable |
| Config file | `tests/diagnostics.cmake` (registration), `tests/inventory/diagnostics-arm.txt` (literal inventory) |
| Quick run command | `ctest --test-dir build/diagnostics-arm -R "^homebrew.rkanoid.libretro-session-controls$"` (offline, seconds) |
| Full suite command | `cmake --workflow --preset diagnostics-arm` (CI runs it via `python3 -B tests/gates/phase37_arm.py lane`); targeted: `ctest --test-dir build/diagnostics-arm -R "homebrew.rkanoid.libretro-session"` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SESS-01 | JSON has ratio, frames delivered, dupe counts; pass run reports them | integration | `ctest -R "^homebrew.rkanoid.libretro-session$"` | Wave 0 |
| SESS-02 | audio produced/consumed + under/overrun fields present, consistent, pass run zero over/underrun; starved control overruns | integration + control | same gate (sink-starved variant) | Wave 0 |
| SESS-03 | pass run IN_GAME; stalled, early-press, throttled fail with named reasons; replay deterministic block equal | integration + offline controls | `ctest -R "libretro-session"` (both tests) | Wave 0 |
| SESS-04 | docs state slow-core behavior, no playability/audible/frontend claim | doc check | grep-style cmake control or hygiene claim-scan; at minimum a `libretro-session-controls` case asserting required docs sentences exist and forbidden words are absent | Wave 0 |

### Sampling Rate
- **Per task commit:** the controls test (offline) plus build of the consumer.
- **Per wave merge:** both new tests with the real ROM rebuild (~30-60 s local).
- **Phase gate:** `cmake --workflow --preset diagnostics-arm` green locally; hosted ARM jobs (linux-x64 and darwin-arm64) green; inventory post-check green.

### Wave 0 Gaps
- [ ] `tests/libretro_session.c`, CMake target inside the admitted+Release block
- [ ] `tests/gates/libretro_session_oracle.cmake`, `libretro_session.cmake`, `libretro_session_controls.cmake`
- [ ] adapter `SYSTEM_RAM` export + assertion in the new consumer (and one line in the controls: SAVE_RAM still NULL)
- [ ] `tests/inventory/diagnostics-arm.txt` +2 lines; DISABLED else-branch entries
- [ ] Negative controls listed in Pattern 5 (all with stable reason strings matched through `cmake/ExpectFail.cmake` or the `expect_fail` helper style)

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2/V3/V4 Auth/Session/Access | no | local test tooling |
| V5 Input Validation | yes | consumer validates every CLI arg like `witness_parse` (hex/decimal bounds, IWRAM span check, 64-hex digest, label charset); gate parses report only via `string(JSON)`, never evaluates it |
| V6 Cryptography | yes (digest only) | `gbl_sha256_span` from `runner/sha256.c`; no hand-rolled new hash (frame dupe hash may use the same SHA, or an FNV as `libretro_frontend_test.c` does for non-security equality only) |
| V12 Files | yes | open image `O_NOFOLLOW`, regular file, size bounds `0xC0..0x02000000`, even length (copy `witness_read_rom`); module path from build tree only |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Report/transcript injection into CMake | Tampering | `string(JSON)` data-only parsing (house rule, see oracle header) |
| Out-of-range memory read via `retro_get_memory_*` | Information disclosure | size from `retro_get_memory_size`; require `address+len <= size` before indexing |
| Copyrighted bytes leaking into public CI | Rights | only the licensed MIT homebrew rebuilt from pinned source; manifest/NOTICE admission copied from `rkanoid_witness.cmake` (`admit_manifest`); `permitted_use` includes `public-ci` [VERIFIED: rkanoid_witness.cmake `admission_expect(ARRAY "public-ci;local-only" permitted_use)`] |
| Scratch/process leak on timeout | DoS | supervised worker, process-group kill |

## Sources

### Primary (HIGH; read this session)
- `/Users/jon/projects/gamebloke/adapters/libretro/gamebloke_libretro.c` (all 663 lines)
- `/Users/jon/projects/gamebloke/tests/gates/rkanoid_witness_oracle.cmake` (all)
- `/Users/jon/projects/gamebloke/tests/gates/rkanoid_witness.cmake` (all), `homebrew_rkanoid.cmake` (lines 290-543), `rkanoid_supervise.py` (head)
- `/Users/jon/projects/gamebloke/tests/witness/rkanoid_witness.c`, `rkanoid-witness-facts.txt`
- `/Users/jon/projects/gamebloke/tests/diagnostics.cmake` (all), `CMakeLists.txt` lines 160-330, 700-730
- `/Users/jon/projects/gamebloke/tests/libretro_frontend_test.c` lines 20-160, 351-392, 720-790
- `docs/verify.md` (timeout calibration section), `docs/verification.md` (Arkanoid witness and in-game measurement sections), `tests/inventory/diagnostics-arm.txt` (rkanoid lines via grep)
- Empirical probe (scratchpad only, not committed): in-process run of the adapter against the pinned image; local `ctest -R ^homebrew.rkanoid.witness$` = 26.8 s

### Secondary / Tertiary
- None. No web research needed (no external libraries); Libretro API semantics taken from the in-tree `third_party/libretro/libretro.h`.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH (no new deps)
- Architecture: HIGH (probed on the real adapter; sample/run mapping measured)
- Pitfalls: HIGH for mechanics; MEDIUM for hosted timing
- Audio counter semantics: MEDIUM (consumer-defined by necessity)

**Research date:** 2026-12-05
**Valid until:** 30 days (stable in-repo mechanics); re-verify if the adapter or oracle files change.
