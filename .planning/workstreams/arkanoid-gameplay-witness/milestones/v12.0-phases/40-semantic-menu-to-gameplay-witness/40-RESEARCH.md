# Phase 40: Semantic Menu-to-Gameplay Witness - Research

**Researched:** 2026-12-05
**Domain:** Source-grounded RAM oracle for the pinned, patched MIT `rkanoid` GBA fixture (BIOS-none, headless), plus CTest/inventory registration
**Confidence:** HIGH (every central claim below was reproduced by running code this session; labels per claim)

Confidence labels used below: **VERIFIED-RUN** (I ran it this session), **CITED-SRC** (read in the pinned source or repo file this session, quoted), **ASSUMED** (not checked here). All fetched upstream content was treated as untrusted data and lives only in scratch (`/private/tmp/claude-501/s/598475269132/scratchpad/work/`); nothing was added to the repo. `git status --short` at the end shows only the pre-existing `?? .planning/sessions/`.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Evidence ceiling (locked)
- The receipt may claim only: on the patched fast-boot build, BIOS-none, headless, from fresh state, schedule S moves the oracle from MENU to IN_GAME by cycle C; the controls stay in MENU; a fresh replay reproduces the oracle result, transition cycle and frame digest.
- It must not claim compatibility, playability, original boot or splash timing, audio, real-time speed, RetroArch or controller behavior, or gameplay correctness beyond the entry state. Say "in-game entry state observed".
- Label the receipt `direct state oracle` or `frame-sequence fallback (weaker)`. Record the patch digest, image digest, profile and host.

#### D-01 Oracle observable
- Primary: a guest game-state variable read from RAM, with the symbol and address derived from the pinned source and linker map for this exact image digest (never hardcoded without the digest binding). Corroborate with a second in-game witness (initialised paddle/ball/level variable or nonzero sprite count) and sanity conditions (stop reason ok or budget, valid frame, state inside the enum range).
- Predicate, not equality: MENU on the first sampled frame, IN_GAME afterwards, stable for N consecutive frame-boundary samples. Sample only at frame-completion cycles.
- Rejected: frame hash only (repeats `homebrew.rkanoid.gameplay`); OCR or tile matching (brittle).
- Read path: `gbl_machine_peek` covers IWRAM only. If the variable lives in IWRAM use it. If it lives in EWRAM, VRAM or OAM, add the smallest read-only inspection function with its own unit test; otherwise fall back to the weaker frame-sequence oracle and label it so. Choosing the fallback requires recording why the direct read was not feasible.

#### D-02 Source grounding is the first task (spike)
- The pinned source and symbols are NOT on disk (only the lock `tests/fixtures/rkanoid-modern-source.lock`, the patch and a built image). Plan 1 must fetch the pinned files with the existing importer, apply the patch, build with the locked toolchain, and extract the state variable, the menu input handler (which KEYINPUT bit, edge or level, polling loop, debounce) and the start button. Keep any fetched source in scratch and delete it after; nothing but derived facts (symbol names, addresses bound to the image digest, button mask) enters the repo.
- The existing Start (8) / A (1) schedule is NOT assumed to start the game: a prior isolated libretro probe left the image on the menu. The schedule comes from the source's real handler.

#### D-03 Schedule
- Defined in cycles (the runner's unit, `--input-script` lines `<cycle> <keymask>`) but generated from frames (1 frame = 280,896 cycles). Hold the press at least 3 frames, press with margin after the first frame and away from the VBlank edge, then release. Bound = several frames above the observed transition; record the observed transition cycle; the bound is a named constant with its rationale.
- Optional cheap jitter variant (press shifted a few thousand cycles) to show the result does not depend on one cycle; defer if it costs more than a few seconds.

#### D-04 Controls
- Two controls with the same cycle bound, sample cycles and oracle: A = no input, B = wrong input (a button the menu ignores) held for the same duration. Both must read MENU at every sample.
- Gate negative controls (the gate must fail): wrong state address or expected value; press shortened below one frame or wrong bit; bound one frame short of the observed transition; one corrupted replay input byte or image; and a visible "skipped: toolchain missing" outcome on a host without the ARM toolchain (never a silent pass).

#### D-05 Replay and digest policy
- Fresh process and fresh machine per run. The replay must match on: oracle verdict and transition cycle (exact), final cycles and stop reason, the oracle's RAM bytes, the frame digest at the sample cycle, input-timeline sha, image sha.
- Do not pin a frame digest in the repo (it breaks on any unrelated PPU change and a hash only proves repeatability). Pin only the transition-cycle upper bound in the repo; keep digests in the run-to-run comparison and the local receipt.

#### D-06 Gate placement and cost
- CTest gate calling the runner or a small C driver (modelled on `tests/benchmarks/phase35_rkanoid.c`, linked to `gamebloke_core`) plus a CMake gate script reusing `homebrew_run` from `tests/gates/homebrew_rkanoid.cmake`. Oracle logic that is Python gets unit tests under the Phase 39 `gates.*` CTest wiring.
- Lane: the diagnostics ARM group (needs the ARM toolchain), inside the existing `GBL_DIAGNOSTIC_GROUP STREQUAL "arm"` block of `tests/diagnostics.cmake`, admitted-stage, Release only. Reuse the ROM built by `homebrew.rkanoid.gameplay`; do not rebuild. Budget: a few seconds per run at ~5 guest FPS; set an explicit TIMEOUT (about 120 s).
- CI cost guard: the arm ctest stage runs about 290 s on hosted macOS against the recalibrated 450 s cap (PR #16). The planner must measure the added ctest seconds locally and record them; if the addition exceeds roughly 30 s, justify it or move it. No new CI job.
- Registration constraints: the inventories under `tests/inventory/` are exact-match pinned (add the new rows in sorted order, `diagnostics-arm.txt`); do NOT edit `CMakeLists.txt`, `tests/gates/contract_case.cmake`, `tests/gates/phase35_benchmark.py`, `tests/gates/phase36_profile.py`. Document the gate in `docs/verification.md`.

### Claude's Discretion
File and function naming, the exact C driver versus runner-flag choice (prefer the driver; avoid touching `runner/main.c` unless unavoidable), unit-test structure, and the receipt field names, within the constraints above.

### Deferred Ideas (OUT OF SCOPE)
- Matched Release measurement of the in-game workload and stop-reason triage: Phase 41.
- Exposing EWRAM/VRAM/OAM broadly as a public inspection API: only the smallest read-only addition justified by the oracle, otherwise a later phase.
- A pinned frame-digest regression gate: rejected for now (repeatability only).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| WIT-01 | Source-grounded semantic oracle (menu vs in-game), else labelled weaker fallback | Section "Source grounding": the image has no menu/in-game variable, but two IWRAM-resident, source-derived observables exist (`gBlocks` in `.bss`, and the C_Entry return-address word on the stack). Both are readable with the existing `gbl_machine_peek`. No inspection API addition needed. Direct oracle is feasible; the frame-sequence fallback is NOT needed. |
| WIT-02 | Fixed timed schedule moves menu to in-game within an explicit cycle bound, ending in a valid frame | Section "Experiments": START (mask 8) pressed at cycle 1,100,000, held 3 frames, gives first IN_GAME sample at epoch 5 (cycle 1,601,864, frame state valid). Recommended bound: epoch 8. |
| WIT-03 | No-transition control stays MENU; fresh replay reproduces oracle result and frame digest | No-input and A-held controls read MENU at all 10 samples; two fresh-process replays were byte-identical (VERIFIED-RUN). Controls and replay fit in about 10 s of added test time. |
</phase_requirements>

## Summary

The pinned `rkanoid` source has **no menu/in-game state variable**. State is encoded in control flow: `C_Entry` calls `RunMainMenu()` (blocks in a polling loop until START is pressed on option 1 or 2) and then `RunGame(players)`. The oracle therefore has to be derived from RAM that the source (and the linker map) ties to each state. Two such observables, both in IWRAM and both readable with the existing `gbl_machine_peek`, were found and verified by running the pinned, rebuilt image: (1) the global `gBlocks[162]` (`.bss`, `0x030003a8`, 6480 bytes, `sizeof(Block)==40`) which is all-zero until `InitializeBlocksForLevel(1)` runs inside `RunGame`, after which every block has `bonusX == 248` (and 17 blocks have `x != 0`), plus the 324-byte `gActiveTileMap` (`0x03000260`) going from all-zero to fully nonzero; and (2) the word at stack address `0x03007EE4`, which holds C_Entry's return address into the current callee: `0x0800018C` (return after `bl RunMainMenu`) while in the menu and `0x080001A8` (return after `bl RunGame`) once in game. Both observables flip in the same frame, and both are derived from `nm` / `objdump` of the ELF built from the digest-pinned image. No EWRAM/VRAM/OAM access is needed, so **no new inspection API and no weaker fallback**.

The existing START (8) schedule does start the game on the direct core (the "prior probe left the menu" note in CONTEXT D-02 does not reproduce on the direct core; see Experiments). The menu detects START as an edge, polls only once per frame (in the VCOUNT==160 window), and only starts reading after it is entered at about cycle 962,000, so a press must come after that and hold at least one frame. Press at 1,100,000 for 3 frames, release at 1,942,688, first IN_GAME sample at epoch 5. No-input and A-held controls stay MENU.

Two CONTEXT assumptions need correction for the plan: (a) `homebrew.rkanoid.gameplay` builds its ROM in a `TemporaryDirectory` that its supervisor deletes on exit, so a separate CTest cannot "reuse" that ROM; rebuilding is cheap (import 2.1 s + `make check` 0.2 s + `make` 0.6 s, measured) and is the recommended path; (b) the test registration for the existing route lives in `CMakeLists.txt`, not `tests/diagnostics.cmake`, but a new test can still be registered in the `tests/diagnostics.cmake` arm block with `gbl_add_test`.

**Primary recommendation:** Add a new CTest `homebrew.rkanoid.witness` (arm group, admitted stage, Release) that rebuilds the pinned image in its own supervised scratch, derives `gBlocks` and the two C_Entry return addresses from `nm`/`objdump` of the built ELF (bound to the pinned image sha), and runs a small C driver (`gamebloke_core` + `runner/sha256.c`) once per variant (schedule, no-input control, A-held control, schedule replay) in fresh processes. Do not edit `homebrew_rkanoid.cmake`; put the new logic in new files.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Build pinned patched image + ELF | Test harness (CMake gate in scratch) | Locked ARM toolchain | Same import/patch/make recipe as `homebrew_rkanoid.cmake`; digest check binds ELF to image |
| Symbol / return-address derivation | Test harness (`nm -S`, `objdump -d` from locked toolchain) | - | Source-grounded, bound to image sha, avoids hardcoding |
| Timed input + guest execution + RAM peek | C driver on `gamebloke_core` | `gbl_machine_peek` (IWRAM) | Needs machine access the runner CLI lacks (no peek flag) |
| Verdict, bounds, controls, replay compare | CMake gate script | Driver JSON | Mirrors existing gate style; control mutations done on recorded transcripts |
| Frame validity and digest | Driver (`machine->ppu.capture_state`, `video_frame`, `gbl_sha256_span`) | Runner JSON as optional cross-check | Matches phase35 driver pattern; runner digest equals driver digest (VERIFIED-RUN at epoch 5) |
| Registration / inventory | `tests/diagnostics.cmake` arm block + `tests/inventory/diagnostics-arm.txt` | - | Exact-match pinned inventory |

## Source grounding (Ask 1) - CITED-SRC, pinned commit `b61cb1e8d664...`

Import: `python3 -I tests/gates/rkanoid_import.py tests/fixtures/rkanoid-modern-source.lock 0a9af9e2...8403 https://github.com/benoror/gbadev b61cb1e8d6646789c833522a7d3d64adda27581a @rkanoid/current-modern <scratch>/source` printed `source_commit=b61cb1e8d6646789c833522a7d3d64adda27581a source_tree=8fc54fe184e973394384883e1f69dfb143569b84 source_files=84 source_bytes=349148 source_lock_sha256=0a9af9e29254d100338050d0eb5a98c597d004c88e0d7a806a10143dbb5a8403` [VERIFIED-RUN]. The importer verifies size and Git blob id per file against the lock, rejects redirects (per NOTICE and `rkanoid_import.py`).

Files read (all under `@rkanoid/current-modern/`): `app_flow.c`, `menu.c`, `gba_input.h`, `gba_registers.h`, `gba_wait.h`, `wait_vbl_done.s`, `game_loop.c`, `serve_state.c`, `level_state.c`, `levels.h`, `levels_data.c`, `linker.ld`, `start_gnu.s`, `Makefile`.

**Flow (`app_flow.c`):**
```
 25     players = RunMainMenu();
 27     FadeOut(7, TRUE, FALSE);
 28     LoadGameplayBackground();
 29     LoadSpriteGraphics();
 30     RunGame(players);
```
With the fast-boot patch the splash/fade/`WaitVBlanks` are skipped (the patch calls `InitializeDisplay(); InitAudio(); ShowTitleScreen(); ClearAllSprites(); LoadSpriteGraphics();`, then `RunMainMenu()`).

**Menu input (`menu.c`):**
```
 21     prevRaw = ReadJoypad();
 22     while (1) {
 31         buttons = ReadJoypad();
 32         curDown = (~buttons) & 0x03FFU;
 33         prevDown = (~prevRaw) & 0x03FFU;
 34         hit = (u16)((curDown ^ prevDown) & curDown);
 35         prevRaw = buttons;
 46         if (hit & J_START) {
 47             if (optionIndex == 1)
 48                 return MENU_PLAYER_ONE;
 49             if (optionIndex == 2)
 50                 return MENU_PLAYER_TWO;
 51         }
 53         wait_vbl_done();
```
- Register: `#define P1 *(volatile u16 *)0x04000130` (KEYINPUT) (`gba_registers.h:14`), `#define J_START 0x0008` (`:28`), `#define J_A 0x0001` (`:30`).
- Edge, not level: `hit` = newly pressed bits since the previous poll. `prevRaw` is captured when the menu is entered, so **a START already held at menu entry never produces an edge** (VERIFIED-RUN: START held from cycle 0 for 3,000,000 cycles never starts the game).
- Start condition: START edge while `optionIndex` is 1 or 2. `optionIndex` initialises to 1 (`menu.c` line 13: `u16 optionIndex = 1;`), so **START alone starts a one-player game**; no menu selection is needed. DOWN would move to option 2 (players=2); option 3 ignores START.
- `ReadJoypad` (`gba_input.h:6-11`) reads `P1`, then `P1 |= 0x03FF` and returns the first read. The write goes to the read-only KEYINPUT register; in Gamebloke it has no observable effect (the press works in all runs below; `src/bus.c` keypad read path returns `~pressed_keys & 0x03FF`).
- Debounce: none besides the edge detector.
- Polling cadence: the loop ends each iteration with `wait_vbl_done()` (`wait_vbl_done.s`: spins until `VCOUNT (0x04000006) == 160`). While VCOUNT stays 160 (1232 cycles) the loop re-runs without waiting, so **the keypad is effectively sampled only inside the line-160 window of each frame**: `[197120 + k*280896, +1232)`. A press shorter than a frame can be missed (VERIFIED-RUN: a 1232-cycle press and a 100-cycle press at cycle 1,000,000 did not start the game).

**Menu entry time (VERIFIED-RUN):** bisecting the press cycle (hold 840,000) shows presses at 955,000 and 960,000 fail and 965,000 succeeds, so `prevRaw` is captured between **960,000 and 965,000 cycles** (fast-boot display init copies 19,200 tile halfwords before the menu loop).

**First in-game path (`game_loop.c`):** `RunGame` calls `InitializeBlocksForLevel(session.level)` (line 75) with `session.level = 1`, then `ClearAllSprites()`, `UpdateLevelDisplay`, `InitializeRuntime`, and `RunServeState(...)` (`serve_state.c`: loops `while (buttons & J_A)`; ReadJoypad bit set means A released, so the serve state waits for A and the game sits in the serve state). So "in-game entry state observed" means: blocks initialised, paddle/ball sprites placed, waiting for A. Paddle/ball/OAM state is NOT peekable (OAM at `0x07000000`).

**State storage (VERIFIED-RUN, `arm-none-eabi-nm -S -n rkanoid-modern.elf`):**
```
03000000 D __data_start__
03000000 00000259 D gBackgroundMap
0300025c D __data_end__
03000260 B __bss_start__
03000260 00000144 b gActiveTileMap
030003a8 00001950 B gBlocks
03001cf8 B __bss_end__
```
`linker.ld` places `.data` and `.bss` in `iwram (rwx): ORIGIN = 0x03000000, LENGTH = 32K`; there is no EWRAM region in the linker script at all. `start_gnu.s` zeroes `.bss` (`__bss_start__`..`__bss_end__`) before `b C_Entry`. Hence `gBlocks` is a global, `.bss`, IWRAM, zero at start. `Block` is declared in `levels.h:43-58` (six `int`, one `boolean` (typedef int), `u8`, then five `u16`); `0x1950 / 162 = 40` bytes; `bonusX` is the `u16` at offset 34. `ResetBlock` (`level_state.c:20`: `block->bonusX = OFFSCREEN_X + 8;`, with `#define OFFSCREEN_X 240`) sets it to 248 for every block, so `bonusX != 0` for all 162 blocks after `InitializeBlocksForLevel` (VERIFIED-RUN: `bonusX!=0:162`, `x!=0:17`).

**Call-return witness (VERIFIED-RUN, `objdump -d --disassemble=C_Entry`):**
```
 8000188: eb00001d  bl 8000204 <RunMainMenu>
 80001a4: eb000722  bl 8001e34 <RunGame>
```
`_start` sets the USR stack to `0x03007F00` (`start_gnu.s`: `.equ Cpu_Stack_USR, 0x03007F00`). Reading `0x03007E00..0x03007EFF` while in menu shows `0800018c` at `0x03007EE4`; in game, `080001a8` at the same address. The expected values are `bl address + 4`; they must be derived from `objdump` of the built ELF, not hardcoded; the slot may be found by scanning the 256-byte window, as I did (slot index 57 -> `0x03007E00 + 57*4 = 0x03007EE4`).

**Conclusion:** direct state oracle: `MENU` = (`0x0800018C` present in stack window) AND (`gBlocks` bytes all zero); `IN_GAME` = (`0x080001A8` present) AND (every `gBlocks[i].bonusX == 248`... or simply nonzero, and `gActiveTileMap` nonzero). Before the menu is entered (epochs 0-2, cycle < 962,000) neither return address is present and `gBlocks` is zero, which is the BOOT/pre-menu state; D-01's "MENU on the first sampled frame" must therefore be phrased as "NOT_IN_GAME on all samples, with MENU positively observed from epoch 3" or the first sample must be taken at epoch >= 3.

## Standard Stack

No third-party packages are installed or recommended by this phase; the stack is the repo's own and the locked toolchain.

| Component | Version | Purpose | Provenance |
|-----------|---------|---------|-----------|
| xPack GNU Arm Embedded GCC | 15.2.1-1.1 (`darwin-arm64-15.2.1-1.1` present locally, plus `linux-arm64-15.2.1-1.1`) | build ELF/BIN; `nm`, `objdump` | `toolchain/arm-none-eabi.lock`; `scripts/fetch-toolchain.sh --check` passed [VERIFIED-RUN] |
| `gamebloke_core` + `runner/sha256.c` | in repo | driver link set (same as `phase35_rkanoid`) | `tests/diagnostics.cmake:110-118` |
| CMake `string(JSON)` | floor 3.25 | parse driver JSON in gate | already used by `homebrew_rkanoid.cmake` |

**Package Legitimacy Audit:** not applicable, no external packages are installed. (Toolchain archive is already SHA-pinned in `toolchain/arm-none-eabi.lock`.)

## Symbols (Ask 2) - VERIFIED-RUN

The locked toolchain is installed locally: `build/toolchains/arm-none-eabi/darwin-arm64-15.2.1-1.1` (also `linux-arm64-15.2.1-1.1`). `sh scripts/fetch-toolchain.sh --check --host darwin-arm64 --root build/toolchains --lock toolchain/arm-none-eabi.lock` passed (0.04 s). I then reproduced the recipe in scratch:
```
python3 -I tests/gates/rkanoid_import.py <lock> <lock_sha> https://github.com/benoror/gbadev b61cb1e8d6646789c833522a7d3d64adda27581a @rkanoid/current-modern <scratch>/source
cd <scratch>/source/@rkanoid/current-modern
patch --batch --forward -p1 -i tests/fixtures/rkanoid-fast-boot.patch    # patch sha256 dab456eb1e2c3e781c183ed5481dc21db53aebc3197abdab208fa9b99a4bc701 (checked)
make clean && make check                                                   # "Tests: 117 checks, 0 failures"
make DEVKITARM=<root>/build/toolchains/arm-none-eabi/darwin-arm64-15.2.1-1.1 CPPFLAGS='-I. -DGBL_TEST_FAST_BOOT=1'
shasum -a 256 rkanoid-modern.bin
```
Result: `b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48  rkanoid-modern.bin`, **equal to the pinned image sha**. The `Makefile` also emits `rkanoid-modern.elf` and `rkanoid-modern.map` (`LDFLAGS := -T linker.ld ... -Wl,-Map,$(TARGET).map`), so symbols come for free in the same scratch tree the gate already builds. Measured build costs (second run): import 2.11 s, `make clean check` 0.24 s, `make` 0.59 s. `nm -S` line format is `<addr> <size> <type> <name>`; `objdump -d --disassemble=C_Entry` lines look like `8000188:<TAB>eb00001d <TAB>bl<TAB>8000204 <RunMainMenu>`. The same toolchain layout (`bin/arm-none-eabi-nm`, `-objdump`) on `linux-x64` is ASSUMED (xPack packaging; the Darwin one was verified).

## Experiments (Ask 3) - all VERIFIED-RUN

Setup: throwaway C programs in scratch (`/private/tmp/claude-501/s/598475269132/scratchpad/drv/{wit.c,fine.c,probe.c,stk.c}`), compiled with `cc -O1 -Iinclude -Irunner ... build/diagnostics-arm/libgamebloke_core.a`. They use only the public API quoted below. No repo file was changed.

APIs used (CITED-SRC, `include/gamebloke/gamebloke.h`):
```
typedef struct gbl_input_event {
    uint64_t cycle;
    uint16_t pressed_mask;
} gbl_input_event;                                  /* :236-239 */
gbl_time_status gbl_machine_set_input_timeline(
    gbl_machine *machine, const gbl_input_event *events, size_t count);   /* :1012 */
gbl_peek_status gbl_machine_peek(const gbl_machine *machine,
                                uint32_t address, void *out, size_t length); /* :1060 */
gbl_run_status gbl_cpu_run(gbl_machine *machine,
                           const gbl_run_options *options,
                           gbl_run_result *result);   /* :1082 */
#define GBL_PPU_LINE_CYCLES UINT64_C(1232)
#define GBL_PPU_FRAME_CYCLES (GBL_PPU_LINE_CYCLES * (uint64_t)GBL_PPU_TOTAL_LINES)
```
(`GBL_PPU_TOTAL_LINES 228u`, so one frame = 280,896 cycles; `GBL_INPUT_EVENT_CAPACITY 256u`.) `gbl_machine_peek` doc: "Copies only a contiguous, byte-aligned-or-unaligned span from physical IWRAM (0x03000000 through 0x03007FFF)". Init pattern copied from `tests/benchmarks/phase35_rkanoid.c` (`gbl_machine_init`, `gbl_load_rom`).

Sample cycles: `C_e = e*280,896 + 197,120 + 264` (the repo's completion cycle plus the existing route's 264-cycle margin: `frame_budget 6096200` vs `expected_completion_cycle 6095936`). Sampling exactly at `197,120` is **too early**: the PPU capture is still `INCOMPLETE` (`capture_state == 1`) at cycle 197,110; at `+264` it is `VALID` (2) for epochs 0-9 in every run.

**Schedule S**: `0 0`, `1100000 8`, `1942688 0` (START, hold 842,688 = 3 frames). Output (per frame-completion sample):
```
e=3 cyc=1040064 bonusX_nz=0   stack=0800018c (menu) frame=584c848f4a97
e=4 cyc=1320968 bonusX_nz=0   stack=0800018c            frame=d019495a0849
e=5 cyc=1601864 bonusX_nz=162 stack=080001a8 (game)     frame=ac40b2f0ba58   <- first IN_GAME
e=6 cyc=1882760 bonusX_nz=162 stack=080001a8            frame=3f94b814cf21
e=7..9                                                  frame=3f94b814cf21
```
Both witnesses flip together. The first IN_GAME sample is epoch 5; the game state then persists (serve state). Line-by-line (1232-cycle) probing shows the data actually flips about **113k cycles after the poll window** that sees the press (press 1,000,000: poll window starts 1,039,808, `gBlocks` first nonzero at ≤1,153,857; presses between 1,050,000 and 1,320,000: poll at 1,320,704, flip at ≤1,433,949). That latency is `FadeOut` (no-op), `LoadGameplayBackground` and `LoadSpriteGraphics` DMA, then `InitializeBlocksForLevel`.

**Controls** (same sample cycles, 9-10 epochs): no input: MENU at all samples; frame digest `d019495a0849` is stable from epoch 4. A (mask 1) held 3 frames at the same press cycle: identical to no-input at every sample. Separately via the finer probe: B (2), SELECT (4), RIGHT (16), DOWN (128), R (512) held 840,000 at 1,000,000 all stay in the menu; mask 0 stays in the menu; START+A (9) starts the game (START present). START held from cycle 0 for the whole run: stays in the menu (edge semantic).

**Press-timing sensitivity** (fine probe, hold 840,000 unless noted): press at 100k-960k: no start (before menu entry); 965k-1,000,000: starts, first flip 1,153,857; 1,050,000-1,320,000: flip 1,433,949; 1,330,000 (just after the second poll window ends at 1,321,936): next frame. Hold 1,232 or 100 at 1,000,000: no start. Hold 100,000, 200,000, 280,896, 561,792 at 1,000,000: start. The pre-existing route's schedule (START at 2,500,000, release 2,750,000) does start the game (first IN_GAME sample at epoch 10, cycle 3,006,341), as does its no-right control (it presses START too).

**Replay** (two fresh processes, identical args): `cmp` of the full 9-line output (cycle, capture state, epoch, RAM summaries, bg-map digest, frame digest prefix) was identical [VERIFIED-RUN]. **Runner cross-check:** `gamebloke-run --rom <image> --fixture rkanoid-fast-smoke --cycles 1602000 --input-script <S>` reported `status=TIMEOUT reason=cycle-budget`, `time.cycles=1601998`, frame `state=valid epoch=5 completion_cycle=1601600` and `raw_video.sha256` prefix `ac40b2f0ba58`, equal to the driver's epoch-5 digest. The no-input run at the same budget gave `d019495a0849`, also equal to the driver. So the driver's frame digest is the same frame the runner reports (runner exit code for the budget stop is 1, as in the existing route).

**Timing:** a 9-12 epoch run takes about 1.3-1.6 s (user time) in a Release core build.

**EWRAM:** not involved; the linker script allocates nothing outside IWRAM (CITED-SRC `linker.ld`). No inspection API addition is needed; do not add one.

## Architecture Patterns

### System Architecture Diagram
```
CTest (arm group, admitted, Release)  homebrew.rkanoid.witness
        |
        v
CMake gate (new file) --admission + toolchain check (same as homebrew_rkanoid.cmake)--> FAIL visibly if toolchain absent
        |
        v  supervised scratch (rkanoid_supervise.py: TemporaryDirectory under BIN, killed + removed on timeout)
 import(84 files, blob-verified) -> patch(sha-pinned) -> make -> image.bin + image.elf
        |                                     |
        |                          sha256(image) == b04e9232...97b48 ?  (else FAIL)
        v
 nm -S : gBlocks addr/size (+ gActiveTileMap)      objdump -d C_Entry : ret(RunMainMenu), ret(RunGame)
        |                                                      |
        +------------------------- args --------------------------+
                                  v
   driver (fresh process per variant) <- image, schedule events, sample epochs, symbol args
     run to each C_e = e*280896+197384 ; require ppu.capture_state==VALID
     peek gBlocks, gActiveTileMap, stack window ; frame sha256 ; classify BOOT/MENU/IN_GAME
     emit JSON {verdict, first_in_game_epoch, sample table, raw RAM digests, cycles, stop reason, input sha, image sha}
                                  |
   variants: S (schedule) | A (no input) | B (A held) | S-replay
                                  v
 gate compares: S: MENU then IN_GAME by bound, stable N; A,B: MENU at all samples;
                S vs S-replay: identical on every recorded field;  controls mutate the recorded transcripts
```

### Recommended structure (names are discretionary)
```
tests/witness/rkanoid_witness.c        # driver (modelled on phase35_rkanoid.c; links gamebloke_core, runner/sha256.c)
tests/gates/rkanoid_witness.cmake      # gate script: admission, build, symbol derivation, variants, compare, receipt
tests/gates/rkanoid_witness_controls.cmake   # optional: canned-transcript negative controls (no network, no guest)
tests/diagnostics.cmake                # add_executable + gbl_add_test inside the arm block (admitted, Release); else DISABLED
tests/inventory/diagnostics-arm.txt    # +1 or +2 sorted rows
docs/verification.md                   # document gate and ceiling
```
Do **not** edit `tests/gates/homebrew_rkanoid.cmake`: `rkanoid_admission_case.cmake` text-mutates a copy of it (`gbl_text_mutate("${gate}" ...)`) and `phase36_profile.py` lists it in `ALLOWED_POST_MEASUREMENT`; a new file avoids both couplings. Re-use the stanza by copying lines ~192-318 of `homebrew_rkanoid.cmake` (admission, toolchain check, import, patch, make, digest) into the new script (or a new include used only by the new script) and re-use `tests/gates/rkanoid_supervise.py` as-is for the scratch lifecycle (`run_worker(bin_dir, timeout, cmake, worker_args)`).

### Pattern: derive, do not hardcode
Gate extracts `gBlocks` address and size with `nm -S` regex `^([0-9a-f]{8}) ([0-9a-f]{8}) [Bb] gBlocks$`, asserts size == `0x1950` and address inside `0x03000000..0x03007FFF`, and extracts `bl` return addresses from `objdump -d --disassemble=C_Entry` (`([0-9a-f]+):\t[0-9a-f]+ \tbl\t[0-9a-f]+ <RunMainMenu>` -> `+4`). Pass them to the driver as arguments. The sha check on the built image is what binds them to the digest. The only constants kept in the repo: symbol names, struct offset (`bonusX` at 34), stack window `0x03007E00..0x03007F00` (justified by `Cpu_Stack_USR`), START mask 8, press/hold/bound cycles.

### Anti-patterns
- Pressing START before cycle ~962,000, or holding it across menu entry (no edge).
- Hold shorter than one frame (can land outside the line-160 poll window).
- Sampling at `197,120` exactly (capture still INCOMPLETE).
- Pinning a frame digest in the repo (rejected by D-05).
- Treating a zero `gBlocks` as proof of MENU: it is also true before menu entry. Use the C_Entry return-address word for positive MENU.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Scratch lifecycle, timeout, process-group kill | custom cleanup | `tests/gates/rkanoid_supervise.py` | already handles SIGTERM/SIGKILL and TemporaryDirectory removal |
| Pinned source fetch | new downloader | `tests/gates/rkanoid_import.py` | verifies size + blob id per locked file, rejects redirects |
| ELF symbol parsing | custom ELF reader in C | `arm-none-eabi-nm -S` / `objdump -d` from the locked toolchain | text output is stable; ELF reader is risk and cost |
| SHA-256 | new hash | `runner/sha256.c` `gbl_sha256_span` | already linked by phase35 driver |
| Machine bring-up | new harness | copy `phase35_direct_initialize` pattern | known good |
| Registration | ad hoc ctest add | `gbl_add_test(NAME ... LABELS ... COMMAND ...)` | feeds the inventory comparison |

## Runtime State Inventory
Not a rename/refactor/migration phase. Omitted.

## Common Pitfalls

### Pitfall 1: "MENU" indistinguishable from "not yet booted"
**What goes wrong:** `gBlocks == 0` also holds for epochs 0-2 before the menu runs. **How to avoid:** positive MENU = C_Entry return-address word `0x0800018C` in the stack window (present from epoch 3 on, VERIFIED-RUN); first sample epoch >= 3 or treat earlier samples as BOOT. **Warning sign:** an oracle that passes with a ROM that never reaches the menu.

### Pitfall 2: Edge detection and menu entry
**What goes wrong:** START pressed before ~962,000 cycles, or held through menu entry, never produces an edge. **How to avoid:** press at 1,100,000, i.e. 138k cycles after entry and 59k after the previous poll window (ends 1,041,040) and 220k before the next (starts 1,320,704). The press cycle should not sit within `[197120 + k*280896, +1232)`.

### Pitfall 3: Sub-frame holds and poll window
**What goes wrong:** the menu samples the keypad only during VCOUNT==160. A hold below one frame may or may not cover it (the pre-existing 250,000-cycle hold happens to). **How to avoid:** hold >= 3 frames (842,688).

### Pitfall 4: Sampling before the frame is complete
**What goes wrong:** at cycle 197,120 the capture is `INCOMPLETE`; the `valid frame` condition fails. **How to avoid:** sample at `+264` (as the existing route's budget does) and assert `capture_state == GBL_VIDEO_CAPTURE_VALID`.

### Pitfall 5: Stale/overlapping evidence in the stack
**What goes wrong:** a stale return-address word can persist on the stack after a function returns. **How to avoid:** use both witnesses together and require the two return addresses be mutually exclusive in the window; in the verified runs they were. If a plan wants an exact slot, derive it per image (slot `0x03007EE4` for this image) and keep window scan as the primary check.

### Pitfall 6: Cannot reuse the existing test's ROM
**What goes wrong:** the ROM and ELF live only inside `homebrew-rkanoid-*` scratch removed on exit. **How to avoid:** rebuild in the new gate (about 3 s).

### Pitfall 7: `ctest` registration site
`homebrew.rkanoid.gameplay` is registered in `CMakeLists.txt:718-725` (not editable by D-06). Register the new test in `tests/diagnostics.cmake` (included at `CMakeLists.txt:936`), arm block only.

## Code Examples

Sketch of the driver's per-sample core (adapted from the throwaway probe; short excerpt, repo-original code):
```c
/* press: events {0,0} {1100000,8} {1942688,0}; sample deadline per epoch e */
uint64_t dl = (uint64_t)e * GBL_PPU_FRAME_CYCLES + 197120u + 264u;
while (m->master_cycles < dl) {
    gbl_run_options o = {0}; gbl_run_result r;
    o.cycle_budget = dl - m->master_cycles;
    if (gbl_cpu_run(m, &o, &r) != GBL_RUN_STATUS_OK || r.termination == GBL_RUN_STOPPED) return fail("stop");
    if (r.cycles == 0u) break;   /* last sub-unit cycles: the machine cannot step further */
}
gbl_machine_peek(m, gBlocks_addr, blocks, gBlocks_size);       /* IWRAM only */
gbl_machine_peek(m, 0x03007E00u, stack, 256);
/* valid frame: m->ppu.capture_state == GBL_VIDEO_CAPTURE_VALID ; digest: gbl_sha256_span(m->video_frame, sizeof m->video_frame, hex) */
```
Gotchas found: `cycle_budget` of a few cycles returns `cycles == 0` (the loop must not spin forever); the keypad event list must start with `{0, 0}` as the existing route does; `gbl_machine_set_input_timeline` is called once, before the run. The machine can stop a few cycles short of or past a deadline (observed sample cycles such as 1,601,864 vs deadline 1,601,864+/-3); record the actual `master_cycles` in the transcript and compare replays on it exactly (it was identical across replays).

## State of the Art
Not applicable (project-internal evidence mechanism).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `arm-none-eabi-nm`/`objdump` exist at the same relative path in the `linux-x64` xPack archive (hosted Linux arm job) | Symbols | Gate fails on Linux CI; planner should add a check or run it locally in the Docker lane if available |
| A2 | The CI hosted macOS cost is roughly 2x the local cost (local added test time about 10-15 s) | Validation / cost | Might approach the 30 s guard on hosted runners; measure after first CI run |
| A3 | `phase36_profile.py`/`phase37_arm.py` retained-receipt validators are not run in CI against new files (they check retained private receipts) | Open Questions | New files under `tests/gates/` or an edit to `tests/inventory/diagnostics-arm.txt` could be flagged as measurement-affecting if someone re-validates an old receipt; low risk, Phase 41 will re-measure |
| A4 | The legitimacy of the "prior libretro probe left the menu" note is not reproduced; it likely used a press shorter than the poll window or a path that held START at menu entry. Not investigated further. | Summary | None for the plan; the schedule is derived from source here |

## Open Questions (RESOLVED)

Orchestrator dispositions for the items marked OPEN: (3) two registrations, `homebrew.rkanoid.witness` and `homebrew.rkanoid.witness-controls`; (4) the plan must include a configure-only proof-stage check that the DISABLED pattern passes the inventory comparison; (5) the gate writes a JSON receipt under the build tree, not a `validate --kind` receipt (out of scope).

1. **Share the build stanza or copy it? (RESOLVED, recommendation)**
   - `homebrew_run` is defined inside a script whose top-level code runs on include, so it cannot be reused by `include()`. Copy the build stanza into the new gate (or a new include used only by the new gate); do not edit `homebrew_rkanoid.cmake` (admission-controls mutation test and phase36 allow-list depend on it).
2. **"Visible skipped: toolchain missing" control (RESOLVED, recommendation)**
   - Dedicated diagnostic inventories "permit no skips at all" (`tests/diagnostics.cmake` comment; `docs/verify.md`), and the existing route fails with `locked-toolchain-missing`. Registering the new test only in the arm group means a missing toolchain is a visible FAIL, never a silent pass. The control: point `TOOLCHAIN_ROOT` at an empty directory and expect `locked-toolchain-missing`. If the owner wants a literal SKIPPED outcome, that conflicts with the no-skip policy and needs an owner decision (not recommended).
3. **One test or two? (OPEN, planner discretion)**
   - Recommended: `homebrew.rkanoid.witness` (needs network+toolchain, runs guest) and an optional `homebrew.rkanoid.witness-controls` (canned transcripts, about 0.1 s, no network) so most negative controls do not need guest runs. Each adds one sorted inventory row; sorting is byte-order (`witness ` before `witness-`).
4. **Proof-stage and non-Release configs (OPEN, verify at plan time)**
   - The existing route is `DISABLED` outside admitted+Release (`tests/diagnostics.cmake:119-125`); `scripts/check-junit.sh` reports `inventory: disabled: <name>` as a failure, so the new test must follow the identical pattern and the planner should confirm a `proof`-stage configure passes the inventory comparison (configure-only check).
5. **Receipt persistence (OPEN, small)**
   - D-05 says digests stay out of the repo and live in the "local receipt". The driver/gate can write a JSON receipt under `${BIN}/witness/` (as phase35 writes `phase35-armed/collection.json`); whether it must also be `validate`-able (Phase 39 `validate --kind`) is not required by WIT-01..03 and is left to the planner.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Locked ARM toolchain | build image + ELF | yes | xPack GCC 15.2.1-1.1, darwin-arm64 (+linux-arm64) | none (hard FAIL in arm lane) |
| `patch`, `make`, host `gcc` (for `make check`), `python3` | importer/build | yes | system | - |
| Network to `raw.githubusercontent.com` | importer (84 files) | yes (import took 2.1 s) | - | none; same dependency as the existing route |
| `build/diagnostics-arm` (Release, admitted) | driver link, ctest | yes | CMakeCache: `CMAKE_BUILD_TYPE:STRING=Release`, `GBL_DIAGNOSTIC_STAGE:STRING=admitted` | rebuild preset |
| `gamebloke-run` | optional digest cross-check | yes (`build/diagnostics-arm/gamebloke-run`) | - | not required |

## Validation Architecture

Test framework: CTest via the `diagnostics-arm` preset (`jobs: 2`, `stopOnFailure`), inventory pinned. Quick run: `ctest --test-dir build/diagnostics-arm -R '^homebrew\.rkanoid\.witness' --output-on-failure`. Full: `cmake --workflow --preset diagnostics-arm`.

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| WIT-01 | Oracle derived from pinned source/map: `gBlocks` address/size from `nm`, `bl` return addresses from `objdump`, bound to image sha `b04e9232...97b48`; receipt labelled `direct state oracle` | integration | `ctest -R '^homebrew\.rkanoid\.witness$'` | Wave 0 (new) |
| WIT-02 | S: samples at epochs 0..N; MENU from epoch 3; first IN_GAME at epoch 5 (observed), bound = epoch 8 (constant with rationale), stable >= 3 consecutive samples, every sample frame VALID, stop reason is the budget/TIMEOUT | integration | same | Wave 0 |
| WIT-03 | Control A (no input) and B (A held) read MENU at every sample; S replay in a fresh process identical on verdict, first-IN_GAME epoch/cycle, final cycles, stop reason, RAM digests, frame digest, input-timeline sha, image sha | integration | same | Wave 0 |
| D-04 negatives | each must make the gate FAIL | control | `ctest -R '^homebrew\.rkanoid\.witness-controls$'` (comparator mutations on recorded transcripts) plus guest-level ones listed below | Wave 0 |

### Negative controls and how each is checked
| Control | Check | Evidence it works |
|---------|-------|-------------------|
| Wrong state address/expected value (e.g. `gBlocks`+8 or expecting `bonusX == 0` as in-game) | comparator mutation: S transcript never satisfies the mutated predicate | S has `bonusX_nz=162` from epoch 5; shifting offset changes the predicate |
| Press shortened below one frame (hold 1,232) | guest run: stays MENU, gate expects IN_GAME and fails | VERIFIED-RUN: hold 1,232 and 100 -> no start |
| Wrong bit (RIGHT=16, SELECT=4, B=2) | guest run | VERIFIED-RUN: stays MENU |
| Bound one frame short (epoch 4) | comparator mutation | first IN_GAME is epoch 5 for press 1,100,000, so a bound of epoch 4 fails |
| Corrupted replay input byte (e.g. change the press mask 8 to 16, or shift the press cycle) | replay compare on input-timeline sha, verdict and digests | timeline sha differs (and mask 16 stays MENU, VERIFIED-RUN), so the replay compare fails |
| Corrupted image byte | image sha check refuses before any run | pinned sha |
| Toolchain missing | `TOOLCHAIN_ROOT` -> empty dir; expect `locked-toolchain-missing` FAIL | existing gate code path |
| START held from cycle 0 | guest run stays MENU (edge semantic) | VERIFIED-RUN; optional extra control that documents the pitfall |

### Sampling rate (Nyquist)
The oracle observes at frame-completion cycles (one per 280,896 cycles). The state transition is a single step after the press: worst-case latency = wait for the next poll window (<= 1 frame) + about 114k cycles of load + <= 1 frame to the next sample, about 2.4 frames. Bound epoch 8 allows about 4.8 frames from press (1,100,000 -> 2,444,552), enough slack and still a tight regression guard (a drift of more than 3 frames fails). "Stable for N=3 consecutive IN_GAME samples" (epochs 5-7 observed).
- **Per task commit:** driver unit smoke + `ctest -R '^homebrew\.rkanoid\.witness'` (about 10-15 s).
- **Per wave merge:** `ctest --test-dir build/diagnostics-arm` full arm set.
- **Phase gate:** `cmake --workflow --preset diagnostics-arm` green, inventory post step green.

### Cost estimate (measured pieces)
Existing: `homebrew.rkanoid.admission-controls` 6.09 s, `homebrew.rkanoid.gameplay` 46.16 s (local, via `ctest -R '^homebrew\.rkanoid\.(admission-controls|gameplay)$'`, 52.26 s total). New test (est.): import 2.1 + make 0.8 + 4 runs x ~1.2 s (8-9 epochs) + overhead = about 8-10 s local (below the 30 s guard); the canned-controls test about 0.1-0.5 s. Use `TIMEOUT 120`, set the supervised worker timeout below it (the existing route uses 150 s worker vs 180 s TIMEOUT). Record the measured `ctest` seconds in the summary as D-06 requires.

### Wave 0 Gaps
- [ ] `tests/witness/rkanoid_witness.c` (driver), `tests/gates/rkanoid_witness.cmake` (+ optional controls script)
- [ ] `tests/diagnostics.cmake` arm-block additions; `tests/inventory/diagnostics-arm.txt` rows; `docs/verification.md` entry
- [ ] No new test framework needed.

## Registration and inventory (Ask 4) - CITED-SRC / VERIFIED-RUN

- Existing route registration: `CMakeLists.txt:718-725` (`gbl_add_test(NAME homebrew.rkanoid.gameplay LABELS core game guest homebrew integration COMMAND "${CMAKE_COMMAND}" "-DBIN=${CMAKE_BINARY_DIR}" "-DMANIFEST=..." "-DTOOLCHAIN_ROOT=${GBL_TOOLCHAIN_ROOT_ABSOLUTE}/arm-none-eabi/${GBL_DIAGNOSTIC_HOST}-15.2.1-1.1" -P ...)`, then `set_tests_properties(... TIMEOUT 180)`). D-06 forbids editing that file; `tests/diagnostics.cmake` is included at `CMakeLists.txt:936` and already has the arm block (`if(GBL_LANE STREQUAL "diagnostics" AND GBL_DIAGNOSTIC_GROUP STREQUAL "arm")`, lines ~107-126) that adds `phase35_rkanoid` only when `GBL_DIAGNOSTIC_STAGE STREQUAL "admitted" AND CMAKE_BUILD_TYPE STREQUAL "Release"` and otherwise `set_tests_properties(homebrew.rkanoid.gameplay PROPERTIES DISABLED TRUE)`. Mirror this: executable target in the admitted+Release branch; `DISABLED TRUE` for the new test in the else branch; register the test itself in the arm block.
- Inventory: `cmake/GblTests.cmake` sets `GBL_INVENTORY_LANE diagnostics-arm` for the arm group and compares every registered `"<name> <sorted,labels>[ skip-ok]"` line against `tests/inventory/diagnostics-arm.txt` at configure (`gbl_inventory_compare`: byte-order sort check, then set equality) and the `inventory.junit` post step (`scripts/check-junit.sh`: reasons `missing`, `extra`, `failed`, `disabled`, `skipped-not-allowed`). Current rows 551-553:
```
homebrew.rkanoid.admission-controls control,homebrew
homebrew.rkanoid.gameplay core,game,guest,homebrew,integration
inventory.junit post
```
New rows go between `...gameplay` and `inventory.junit`, in byte order: `homebrew.rkanoid.witness <labels>` then (if used) `homebrew.rkanoid.witness-controls <labels>` (a space sorts before `-`). File grows from 555 to 556 or 557 lines.
- Other exact-match counters: searched the repo (excluding `build/`, `.planning/`): the only inventories naming these tests are `tests/inventory/diagnostics-arm.txt`; `ci.txt`, `diagnostics.txt` and the thumb inventory contain no `homebrew` rows (VERIFIED-RUN grep). There is no hardcoded total in `check-junit.sh` (it computes `expected N, ran M`). Tests that name `homebrew.rkanoid.gameplay` literally (`phase37_arm.py:29,550,690`, `phase36_profile.py`) use anchored regexes (`^homebrew\.rkanoid\.gameplay$`), so a new `homebrew.rkanoid.witness` is not pulled into those selections. `docs/verify.md` line ~533 names `tests/inventory/diagnostics-arm.txt` generically. If Python unit tests are added for oracle logic (not recommended: the logic fits CMake plus C), they would register in `tests/ci_gates.cmake` (ci lane) and need `tests/inventory/ci.txt` rows (and maybe asan); the CMake-only design avoids this.
- `homebrew_run` reuse: not importable (top-level script code), see Open Questions 1. The relevant reusable pieces are the admission function (`admit_manifest` via `rkanoid_admission_row.py`), toolchain check (`fetch-toolchain.sh --check`), import/patch/make, digest check, and `rkanoid_supervise.py`.
- Test parallelism: arm preset runs `jobs: 2`; scratch dirs are `tempfile.TemporaryDirectory(prefix="homebrew-rkanoid-", dir=bin_dir)` (unique), so the new test can run concurrently with `homebrew.rkanoid.gameplay`; no `RUN_SERIAL` needed. CI arm job is `python3 -B tests/gates/phase37_arm.py lane --receipt build/phase37-arm/arm-lane.json` (`.github/workflows/ci.yml:197-198`), which runs `ctest --preset diagnostics-arm` for all tests.

## Security Domain

`security_enforcement` is true in `.planning/config.json`.

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V5 Input Validation | yes | importer verifies size + Git blob id against the lock, rejects redirects; driver validates ROM size/sha before load, caps input events (<= 256), validates addresses/lengths before `gbl_machine_peek` |
| V10 Malicious code / supply chain | yes | toolchain archive SHA-pinned (`toolchain/arm-none-eabi.lock`), patch sha-pinned, image sha-pinned; no new dependency |
| V12 Files | yes | scratch under `BIN`, supervised cleanup; never write into the repo tree or read `private/` |
| V2/V3/V4/V6 | no | no auth, session, access control or crypto surface |

### Known Threat Patterns
| Pattern | STRIDE | Mitigation |
|---------|--------|------------|
| Tampered upstream file | Tampering | blob-id check by importer (VERIFIED-RUN) |
| Substituted toolchain | Tampering | `fetch-toolchain.sh --check` against lock before use |
| Fetched text parsed by the gate (`nm`/`objdump` output) | Tampering | derived from a locally built, sha-checked ELF, not from the network; regexes anchored; assert address in IWRAM range and size 0x1950 |
| Wrong-evidence claim (hash = proof) | Repudiation/spoofing of evidence | independent RAM oracle plus two controls; receipt ceiling text |

## Sources

### Primary (HIGH)
- Pinned upstream source `benoror/gbadev` @ `b61cb1e8d6646789c833522a7d3d64adda27581a`, scope `@rkanoid/current-modern`, fetched with the repo's importer (blob ids verified) and read: `app_flow.c`, `menu.c`, `gba_input.h`, `gba_registers.h`, `gba_wait.h`, `wait_vbl_done.s`, `game_loop.c`, `serve_state.c`, `level_state.c`, `levels.h`, `levels_data.c`, `linker.ld`, `start_gnu.s`, `Makefile` (MIT, see `tests/fixtures/rkanoid-MIT-LICENSE.txt`).
- Repo files read: `tests/fixtures/rkanoid-modern-source.lock`, `rkanoid-homebrew-NOTICE.md`, `rkanoid-fast-boot.patch`, `tests/gates/rkanoid_import.py`, `homebrew_rkanoid.cmake`, `rkanoid_supervise.py`, `rkanoid_admission_case.cmake` (partial), `tests/diagnostics.cmake`, `CMakeLists.txt:690-730`, `cmake/GblTests.cmake`, `cmake/InventoryCompare.cmake`, `scripts/check-junit.sh`, `tests/benchmarks/phase35_rkanoid.c` (lines 1-520), `include/gamebloke/gamebloke.h` (selected), `src/bus.c` (keypad paths), `CMakePresets.json`, `.github/workflows/ci.yml`, `docs/verify.md`.
- Executed this session: importer, patch, `make check`, `make` (image sha equals the pin), `nm -S`, `objdump`, throwaway drivers against `build/diagnostics-arm/libgamebloke_core.a`, `gamebloke-run`, `ctest -R '^homebrew\.rkanoid\.(admission-controls|gameplay)$'` (both passed).

### Secondary / Tertiary
- None. No web search or third-party documentation was used.

## Metadata

**Confidence breakdown:**
- Source grounding and oracle viability: HIGH (source read, image rebuilt with equal sha, behavior reproduced twice and cross-checked against the runner).
- Schedule/bound: HIGH for the recorded values, MEDIUM for hosted-runner timing (cycle counts are deterministic; only wall time varies).
- Registration/inventory: HIGH (read the comparison code and rows; not yet exercised by an actual edit).
- Cost estimate: MEDIUM (local measurement of components, not of the finished test).

**Research date:** 2026-12-05
**Valid until:** until the pinned source lock, the patch, or the PPU capture/sample semantics change (stable; about 30 days).

**Scratch artifacts left outside the repo (may be deleted):** `/private/tmp/claude-501/s/598475269132/scratchpad/work/` (fetched source, patched, built ELF/map/bin) and `/private/tmp/claude-501/s/598475269132/scratchpad/drv/` (probe programs `wit.c`, `fine.c`, `probe.c`, `stk.c`, `dbg.c`). Repo `git status --short` unchanged: `?? .planning/sessions/`.

## Erratum (orchestrator, plan iteration 2)

The sampling window is epochs 3..10 (8 samples) per 40-CONTEXT.md and the plans; earlier mentions of 10 samples, 9-10 epochs or epochs 0..N in this file predate that decision. The plans and CONTEXT are authoritative.
