# Phase 54: Visible RetroArch Session and Golden Sun Replay - Pattern Map

**Mapped:** 2026-12-10
**Files analyzed:** 25 (13 modified, 12 new)
**Analogs found:** 25 / 25

Every analog path below is git-tracked source (verified with `git ls-files --`). No gitignored mirror path is used.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `adapters/libretro/gamebloke_libretro.c` (mod) | adapter | request-response / frame-driven | itself: `retro_set_environment` 303-329, `retro_load_game` 595-629, `retro_reset` 411-422, `retro_run` 424-563 | exact |
| `adapters/libretro/gamebloke_libretro.info` (mod) | config | static metadata | itself 1-26 | exact |
| `include/gamebloke/gamebloke.h` (mod) | public header | state struct | `gbl_ppu_timing_state` 180-206 | exact |
| `src/machine.c` (mod) | machine/PPU | state transition | `gbl_ppu_publish_if_complete` 2458-2474, reset 5809-5812 | exact |
| `tests/fixtures/instruction_image.c` (mod) | fixture generator | transform (build-time) | `make_playable0_image` 238-426, `generate_all` 827-977 | exact |
| `CMakeLists.txt` (mod) | build config | batch | libretro test target 284-290; fixture names 409-455 | exact |
| `tests/determinism_test.c` (mod) | test | state-diff | preview mutation block 4881-4922 | role-match |
| `tests/core.cmake` (mod) | build/test config | batch | ci gate block 122-143 | exact |
| `tests/ci_gates.cmake` (mod) | build/test config | batch | Phase 48/49 block 51-73 | exact |
| `tests/inventory/ci.txt` (mod) | config | static list | rows 996-1014, 987-988, 1065-1067 | exact |
| `tests/inventory/hygiene.txt` (mod) | config | static list | rows 40-55 | exact |
| `docs/verification.md` (mod) | docs | prose | `## Libretro session report` 806-880 | role-match |
| `docs/verify.md` (mod) | docs | prose | `### Libretro session gates` 637-690 | role-match |
| `tests/libretro_hle_session.c` (new) | consumer/test harness | event-driven + file-I/O | `tests/libretro_session.c` | role-match |
| `tests/gates/libretro_hle_session.cmake` (new) | gate | batch (CMake -P) | `tests/gates/libretro_session.cmake` | role-match |
| `tests/gates/libretro_hle_session_oracle.cmake` (new) | gate judge | transform (JSON) | `tests/gates/libretro_session_oracle.cmake` | role-match |
| `tests/gates/libretro_hle_session_controls.cmake` (new) | gate controls | batch (CMake -P) | `tests/gates/libretro_session_controls.cmake` | role-match |
| `tests/gates/phase54_replay.py` (new) | record gate | file-I/O (text) | `tests/gates/phase48_replay.py` | exact |
| `tests/gates/test_phase54_replay.py` (new) | unit test | file-I/O | `tests/gates/test_phase48_replay.py` | exact |
| `tests/gates/phase54_owner_session.py` (new) | record gate | file-I/O (text) | `tests/gates/phase48_replay.py` | role-match |
| `tests/gates/test_phase54_owner_session.py` (new) | unit test | file-I/O | `tests/gates/test_phase48_replay.py` | role-match |
| `scripts/play-hle-session-local.sh` (new) | script | batch / process launch | `scripts/play-playable0-local.sh` | exact |
| `docs/phase54-owner-session-runbook.md` (new) | docs | prose | `docs/retroarch-first-use.md` | role-match |
| `54-REPLAY.md` (new, phase dir) | record | static text | `48-REPLAY.md` | exact |
| `54-OWNER-SESSION.md` (new, phase dir) | record | static text | `48-REPLAY.md` frontmatter shape + research template | role-match |

## Pattern Assignments

### `adapters/libretro/gamebloke_libretro.c` (adapter, frame-driven request-response)

**Analog:** itself. Add four seams; do not restructure existing code.

**Imports / message helper** (lines 1-9, 70-84) — copy the existing `gbl_retro_message` for every new log line:
```c
static void gbl_retro_message(enum retro_log_level level, const char *format, ...)
{
    char message[256];
    ...
    if (gbl_retro_log != NULL) gbl_retro_log(level, "%s", message);
    else if (gbl_retro_environment != NULL) { /* SET_MESSAGE */ }
}
```
New markers use `gbl_retro_message(RETRO_LOG_DEBUG, "Gamebloke marker ...")` and refusal text uses `RETRO_LOG_ERROR` with the stable prefix `Gamebloke refused load: ...` (same shape as existing `"Gamebloke requires frontend XRGB8888 support."`, line 325).

**Option registration** — hook into `retro_set_environment` (303-329). The existing callback-resolution order is: store `gbl_retro_environment`, clear `gbl_retro_log`, then `GET_CAN_DUPE` → `GET_LOG_INTERFACE` → `SET_PIXEL_FORMAT` → `SET_INPUT_DESCRIPTORS`. Register the core option after `SET_PIXEL_FORMAT` and before/after `SET_INPUT_DESCRIPTORS`:
```c
RETRO_API void retro_set_environment(retro_environment_t callback)
{
    ...
    gbl_retro_pixel_format_ready =
        callback(RETRO_ENVIRONMENT_SET_PIXEL_FORMAT, &pixel_format);
    ...
    (void)callback(RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS,
                   gbl_retro_input_descriptors);
    gbl_retro_register_hle_option(callback);   /* new */
}
```
Use the version gate from RESEARCH Pattern 1 (`GET_CORE_OPTIONS_VERSION` → `version >= 2 ? SET_CORE_OPTIONS_V2 : SET_VARIABLES`). Struct field order and terminator rules are in `third_party/libretro/libretro.h:7960-8370`; do not invent a layout.

**Load seam** (lines 595-629). Current order is: marker flags reset → validation → `gbl_retro_machine_create` → `gbl_machine_reset` → `gbl_load_rom` → loaded flags → INFO message. Insert the option read + mask install after `gbl_load_rom` succeeds and before `gbl_retro_loaded = true`:
```c
    gbl_machine_reset(gbl_retro_machine);
    load = gbl_load_rom(gbl_retro_machine, game->data, game->size);
    if (load.status != GBL_LOAD_STATUS_OK) {
        gbl_retro_machine_destroy();
        return false;
    }
    /* new: exact match, refuse unknown non-empty value */
    if (!gbl_retro_hle_option_mask(&hle_mask)) { log; destroy; return false; }
    if (gbl_machine_set_hle_services(gbl_retro_machine, hle_mask) !=
        GBL_TIME_STATUS_OK) { log; destroy; return false; }
    if (hle_mask != 0u &&
        gbl_machine_apply_hle_boot_state(gbl_retro_machine) !=
            GBL_TIME_STATUS_OK) { log; destroy; return false; }
    gbl_retro_hle_mask = hle_mask;
    gbl_retro_loaded = true;
```
Match the existing failure style exactly: every load-path failure calls `gbl_retro_machine_destroy()` and returns `false` with no mutation left behind.

**Reset seam** (lines 411-422). `retro_reset` is void and currently calls `gbl_machine_reset` then clears audio/deadline/frame/pixels. Re-apply the cached mask + boot state after `gbl_machine_reset`, before the audio clear:
```c
RETRO_API void retro_reset(void)
{
    if (gbl_retro_loaded && gbl_retro_machine != NULL) {
        gbl_machine_reset(gbl_retro_machine);
        if (gbl_retro_hle_mask != 0u) {
            if (gbl_machine_set_hle_services(gbl_retro_machine,
                                             gbl_retro_hle_mask) !=
                    GBL_TIME_STATUS_OK ||
                gbl_machine_apply_hle_boot_state(gbl_retro_machine) !=
                    GBL_TIME_STATUS_OK) {
                gbl_retro_message(RETRO_LOG_ERROR,
                    "Gamebloke HLE reset re-apply was refused; session marked terminal.");
                gbl_retro_terminal_reported = true;
            } else {
                gbl_retro_message(RETRO_LOG_DEBUG,
                    "Gamebloke marker hle-reset mask=0x%08" PRIx32
                    " boot_state=applied", gbl_retro_hle_mask);
            }
        }
        gbl_retro_audio_clear(false);
        ...
```
`gbl_retro_terminal_reported` is the existing sticky failure flag used at 456-460 and 513-519; reuse it rather than adding a new one.

**Run/freshness seam** (lines 424-563). Capture `run_start_epoch` at the top of the loaded path (after the `!gbl_retro_loaded` early return at 438-445), and emit the marker in the `deliver:` block (540) before/with video delivery:
```c
uint64_t run_start_epoch = gbl_retro_machine->ppu.capture_epoch;  /* after load guard */
...
deliver:
    {
        const gbl_ppu_timing_state *ppu = &gbl_retro_machine->ppu;
        const bool fresh = ppu->capture_epoch > run_start_epoch &&
                           ppu->capture_state == GBL_VIDEO_CAPTURE_VALID &&
                           ppu->captured_rows == GBL_PPU_VISIBLE_LINES;
        ++gbl_retro_run_index;
        gbl_retro_message(RETRO_LOG_DEBUG,
            "Gamebloke marker frame-observation run=%u start_epoch=%" PRIu64
            " end_epoch=%" PRIu64 " capture_state=%u captured_rows=%u fresh=%u",
            gbl_retro_run_index, run_start_epoch, ppu->capture_epoch,
            (unsigned)ppu->capture_state, (unsigned)ppu->captured_rows,
            fresh ? 1u : 0u);
    }
```
Keep `gbl_retro_copy_completed_frame` (237-262) and `gbl_retro_record_video_delivery` (264-280) unchanged: the default `none` path must stay byte-identical, and the marker — not the delivered frame — is the freshness authority.

**Teardown seam** (lines 216-230). `gbl_retro_machine_destroy` is the one place that clears per-load state (`gbl_retro_loaded`, deadline, frame, terminal flag, pixels, audio). Add `gbl_retro_hle_mask = 0u;` and the per-run counter reset there, so `retro_unload_game` / `retro_deinit` / a failed load cannot inherit a stale mask.

**Conventions to copy:** file-scope `static` state next to the existing block (15-41); `PRIu64`/`PRIx32` from `<inttypes.h>`; marker grammar `Gamebloke marker <name> key=value ...` (existing `video-delivery`, `complete-frame`); one-shot markers use a `gbl_retro_*_reported` bool.

---

### `adapters/libretro/gamebloke_libretro.info` (config, static metadata)

**Analog:** itself, lines 12-23. Fields are one `key = "value"` per line, no blank lines, grouped logically.
```ini
savestate = "false"
cheats = "false"
input_descriptors = "true"
memory_descriptors = "false"
libretro_saves = "false"
core_options = "false"
load_subsystem = "false"
```
Change `core_options = "true"` and add `core_options_version = "2.0"` adjacent to it. Leave `savestate`, `libretro_saves`, `needs_fullpath`, `is_experimental` untouched — the owner-run save-denial evidence depends on them. `tests/gates/libretro_package.cmake` copies the `.info` verbatim (line 75) but does not parse `core_options`; no package-gate edit is needed.

---

### `include/gamebloke/gamebloke.h` (public header, state struct)

**Analog:** `gbl_ppu_timing_state` lines 180-206. Add one additive field next to the existing epoch:
```c
typedef struct gbl_ppu_timing_state {
    uint64_t line_origin;
    uint64_t generation;
    uint64_t frame_epoch;
    uint64_t capture_epoch;   /* new: count of published complete 160-row captures */
    uint16_t line;
    ...
```
Copy the comment convention: the struct has a block comment above it (177-179) and each non-obvious field carries a short comment (e.g. 190-199). `capture_epoch` must be documented as "published captures", distinct from `frame_epoch` (frame index). HLE constants and setters at 629-656 and 1072-1086 are unchanged but are the contract the adapter maps `agb-hle` onto (`GBL_HLE_SERVICE_MASK_ALL` = 0x3F).

---

### `src/machine.c` (machine/PPU, state transition)

**Analog:** `gbl_ppu_publish_if_complete` lines 2458-2474.
```c
static void gbl_ppu_publish_if_complete(gbl_machine_time_preview *preview)
{
    if (preview->ppu.capture_state == GBL_VIDEO_CAPTURE_INVALID &&
        preview->ppu.capture_reason != GBL_VIDEO_INVALID_REASON_NONE) {
        return;
    }
    if (gbl_ppu_all_rows_captured(&preview->ppu)) {
        preview->ppu.capture_state = GBL_VIDEO_CAPTURE_VALID;   /* add: ++capture_epoch on transition */
        preview->ppu.capture_reason = GBL_VIDEO_INVALID_REASON_NONE;
    } else {
        ...
    }
}
```
Increment `capture_epoch` only inside the `all_rows_captured` branch when the state was not already `VALID` (so a re-publish of an unchanged valid capture does not double count). Do not touch the frame-boundary reset at 2495-2503 (that is `frame_epoch`) or the `capture_state = INCOMPLETE` reset at 2503. `machine->ppu = preview->ppu` (line 4307) commits the field automatically. `gbl_machine_clear_mutable_state` zeroes the PPU struct at 5809-5812, so `capture_epoch` restarts at 0 on every reset — required behavior.

**Conventions:** all HLE behavior stays gated on `machine->hle_service_mask`; `gbl_machine_set_hle_services` (5957-5966) and `gbl_machine_apply_hle_boot_state` (5982-6001) are unchanged. The boot-state apply guard is `retired_instructions == 0 && master_cycles == 0`.

---

### `tests/determinism_test.c` (test, state-diff)

**Analog:** the Phase 10 preview mutation block at 4881-4922 and `gbl_test_ppu_equal` in `tests/state_check.h:94-124`.
```c
#define GBL_PHASE10_PREVIEW_MUTATION(label, statement) \
    do { *mutant = *first; statement; \
         if (gbl_test_time_preview_equal(first, mutant)) { \
             *failure = (label); goto done; } } while (0)
    GBL_PHASE10_PREVIEW_MUTATION("phase10-preview-frame-epoch-accepted",
                                 mutant->ppu.frame_epoch++);
```
Add `left->capture_epoch == right->capture_epoch &&` to `gbl_test_ppu_equal` (state_check.h, after line 99), and add one mutation line:
```c
    GBL_PHASE10_PREVIEW_MUTATION("phase10-preview-capture-publish-epoch-accepted",
                                 mutant->ppu.capture_epoch++);
```
This proves the new field participates in the deterministic state digest. If you add the field to the equality helper but forget the mutation, the test still passes; the mutation is what proves sensitivity.

---

### `tests/fixtures/instruction_image.c` (fixture generator, build-time transform)

**Analog:** `make_playable0_image` (238-426) and `generate_all` (827-977). The generator already samples active-low `KEYINPUT` and writes the mailbox:
```c
/* signature (238-240) */
static bool make_playable0_image(uint8_t image[PLAYABLE0_IMAGE_SIZE],
                                 bool input_disabled, bool wrong_color,
                                 bool wrong_address, bool continuous)
```
Mailbox init at 264-270 (`+0x00` magic, `+0x04` version, `+0x08` state), `KEYINPUT` sample + raw word store at 311-325 (`STR r1, [r12, #0x18]` = `0xE58C1018`), input-disabled branch at 326-338, A/Right marker-color logic at 344-353, mailbox case-id/iteration/x/color writes at 357-370, completion at 389-406.

Add a `record_boot_sp` parameter (or a thin wrapper) and, after `MAILBOX_ADDRESS` is loaded into r12 (line 260), emit:
- `MOV r0, sp` = `0xE1A0000D`
- `STR r0, [r12, #0x24]` = `0xE58C0024`

Pass `record_boot_sp=false` for every existing Playable 0 fixture so their digests and local gates are unchanged; pass `true` only for the two new default fixtures. Then in `generate_all` (after the HLE fixtures at 854-866, outside the `include_local_*` blocks) add:
```c
    if (!make_playable0_image(playable0_image, false, false, false, true, true)) {
        fputs("instruction-image: could not assemble HLE input guest\n", stderr);
        return false;
    }
    okay = write_image_sized(directory, "owned-hle-input.gba",
                             playable0_image, PLAYABLE0_IMAGE_SIZE) && okay;
    if (!make_playable0_image(playable0_image, true, false, false, true, true)) {
        fputs("instruction-image: could not assemble input-disabled HLE control\n", stderr);
        return false;
    }
    okay = write_image_sized(directory, "owned-hle-input-disabled.gba",
                             playable0_image, PLAYABLE0_IMAGE_SIZE) && okay;
```
**Conventions:** mailbox slots are fixed: `+0x18` raw KEYINPUT, `+0x1C` x, `+0x20` color; `+0x24` is the new boot-SP slot and does not overlap the boot-state words at `0x03007FF8`/`0x03007FFC`. Use `write_image_sized` for the 0x800-byte Playable 0 image and `write_image` for the 0x1000-byte `IMAGE_SIZE` images. Failing assembly prints `instruction-image: could not assemble ...` to stderr and returns `false`.

---

### `CMakeLists.txt` (build config, batch)

**Analogs:** libretro test target at 284-290; owned fixture names at 409-426; fixture custom command/target at 444-453.
```cmake
  add_executable(libretro_frontend_test tests/libretro_frontend_test.c)
  target_include_directories(libretro_frontend_test PRIVATE third_party/libretro)
  target_link_libraries(libretro_frontend_test PRIVATE gbl_warnings ${CMAKE_DL_LIBS})
```
Add the consumer **after** `add_custom_target(gbl_owned_instruction_images ...)` (line 452), because `add_dependencies` requires the dependency target to already exist:
```cmake
    add_executable(libretro_hle_session
      tests/libretro_hle_session.c
      runner/sha256.c)
    target_include_directories(libretro_hle_session PRIVATE runner third_party/libretro)
    target_link_libraries(libretro_hle_session PRIVATE gbl_warnings ${CMAKE_DL_LIBS})
    add_dependencies(libretro_hle_session gbl_owned_instruction_images)
```
Add `owned-hle-input.gba` and `owned-hle-input-disabled.gba` to `GBL_OWNED_FIXTURE_NAMES` (409-426). This list drives the custom command output list and `gbl_owned_instruction_images`; the default `main` block of the generator (outside `--include-local-*`) must emit them, or the build fails with a missing output.

**Conventions:** the target block sits inside the `ci/asan/local` lane guard at 176; `gbl_add_test` registrations live in `tests/core.cmake`, not here (except the existing `libretro.core.identity` block). No new dependency, no new preset.

---

### `tests/libretro_hle_session.c` (new consumer, event-driven + file-I/O)

**Analog:** `tests/libretro_session.c` (whole file). Copy the skeleton and delete what this phase does not need (rkanoid facts, audio schedule, Arkanoid classifier).

**Header/imports** (1-35): feature-test macros first, then `libretro.h` + `sha256.h`, then system headers. File-scope constants are `SESSION_*` uppercase (37-57).

**dlopen ABI** (59-93, 628-663): typedef the exact exported entry points, load with `dlsym` through a size-checked `memcpy`:
```c
static bool session_load_symbol(void *library, const char *name, void *function,
                                size_t function_size)
{
    void *symbol = dlsym(library, name);
    if (symbol == NULL || function_size != sizeof(symbol)) return false;
    memcpy(function, &symbol, function_size);
    return true;
}
```
Extend the `core_api` struct with `retro_reset_fn` and `retro_get_memory_*` (already present) so the reset scenario can call `retro_reset`.

**Environment callback** (607-626). The existing one returns `false` for every unknown command, which is exactly why the Arkanoid lane cannot exercise a core option. The new one must handle the option commands and a v0/v2 switch:
```c
static bool RETRO_CALLCONV session_environment(unsigned command, void *data)
{
    switch (command) {
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: ...
    case RETRO_ENVIRONMENT_GET_CAN_DUPE: ...
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: ...
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS: return true;
    /* new */
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION:
        if (data == NULL) return false;
        *(unsigned *)data = g_state.option_version;
        return true;
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2:
        g_state.option_registered_v2 = true;  /* record, return true */
        return true;
    case RETRO_ENVIRONMENT_SET_VARIABLES:
        g_state.option_registered_v0 = true;
        return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE:
        /* fill struct retro_variable with gamebloke_hle=value */
        ...
    default: return false;
    }
}
```

**Log callback / marker parsing** (589-605). The existing callback only matches `"audio queue full"` and `RETRO_LOG_ERROR`. Add a strict parser for `Gamebloke marker frame-observation ...` and `Gamebloke marker hle-option ...` / `hle-reset ...` using `sscanf` on `key=value` tokens; ignore unknown markers. Report only values the adapter actually emitted — never synthesize.

**Mailbox read** (718-745). Re-fetch the pointer after every run and after load; never cache across load/reset:
```c
const uint8_t *ram = (const uint8_t *)api->get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
const size_t size = api->get_memory_size(RETRO_MEMORY_SYSTEM_RAM);
if (ram == NULL || size != SESSION_IWRAM_SIZE) return false;
const size_t offset = SESSION_MAILBOX_ADDRESS - SESSION_IWRAM_BASE;
```
Read `+0x18` KEYINPUT (u16 LE), `+0x24` boot SP (u32 LE), plus magic/version/state/case-id. Define the constants locally (`0x03007FC0`, `0x47424C4B`, offsets) exactly as the consumer does at 50-57 — the consumer includes no gamebloke header by design.

**Video callback** (518-545). Copy the hash-on-callback shape; the new report distinguishes `fresh` (from the marker) from `video_frame_ok` (delivery). Never infer freshness from the callback.

**Schedule/report** (748-815, 843-904). One JSON object per invocation, printed with `printf` and `session_json_string` for escaped strings. Refusals are lowercase hyphenated to stderr with exit 1 (`session_refuse`, 168-172); usage errors exit 2 (`session_usage`, 162-166). Copy the exact refusal vocabulary (`rom-open-refused`, `rom-shape-refused`, `image-sha-mismatch`, `module-open-refused`, `abi-symbol-missing`, `load-refused`, `system-ram-unexpected`) and add `option-refused` / `option-unregistered`.

**Report schema:** `gamebloke.libretro-hle-session/1` (RESEARCH Pattern 5). Every field the gate reads must be a JSON number/string/bool of a stable type; no computed field may be a string.

---

### `tests/gates/libretro_hle_session.cmake` (new gate, CMake -P batch)

**Analog:** `tests/gates/libretro_session.cmake` (the run/parse helper and negative-control style), simplified — no ARM toolchain, no manifest, no source rebuild.

**Gate helper** (468-485):
```cmake
function(session_run out label runs)
  execute_process(
    COMMAND "${consumer}" --module "${MODULE}" --rom "${rom}" --facts "${facts_file}"
      --runs "${runs}" --label "${label}" ${ARGN}
    RESULT_VARIABLE run_result OUTPUT_VARIABLE run_text ERROR_VARIABLE run_error
    TIMEOUT ${session_t30})
  if(NOT "${run_result}" STREQUAL "0")
    session_fail("consumer-refused: ${label} ${run_result} ${run_error}")
  endif()
  string(JSON run_schema ERROR_VARIABLE schema_error GET "${run_text}" schema_version)
  ...
endfunction()
```
Replace the facts-file binding with `file(SHA256 "${FIXTURES}/owned-hle-cpuset.gba" ROM_SHA)` and pass `--expect-sha`. Add the stage bookkeeping pattern from 49-57 (`set(stage ...)`, `session_fail` prints `checks_not_run=...`) if the gate has more than a couple of stages; it is the project's way of making a skipped check visible.

**Negative controls** (550-560): each scenario is a differential. For each mutated report field, require `FAIL <stable-reason>`:
```cmake
function(session_negative name verdict reason_regex)
  if(verdict STREQUAL "PASS")
    session_fail("negative-control-unexpectedly-passed: ${name}")
  endif()
  if(NOT verdict MATCHES "^FAIL (${reason_regex})$")
    session_fail("negative-control-wrong-reason: ${name} got '${verdict}'")
  endif()
  ...
endfunction()
```
Scenarios (RESEARCH Pattern 5): `hle-pass`, `hle-reset`, `mask0`, `invalid-option`, `fallback-v0`, `input-none`/`input-held`, `input-disabled-none`/`input-disabled-held`, `boot-sp`, `stale`. The expectation is never edited to match an observation.

**Timeout convention:** a worker budget + CTest timeout one step above it (existing 150 s worker / 180 s CTest; 60 s controls). The new gate is cheap; still set explicit `TIMEOUT` at registration.

---

### `tests/gates/libretro_hle_session_oracle.cmake` (new judge, JSON transform)

**Analog:** `tests/gates/libretro_session_oracle.cmake`. Include-only file: constants and functions only; the including gate decides when to run.

**Field checker** (43-65) — copy verbatim in shape:
```cmake
function(session_check_fields out json)
  foreach(spec IN LISTS ARGN)
    if(NOT spec MATCHES "^([A-Z]+):(.+)$") ... endif()
    set(wanted_type "${CMAKE_MATCH_1}")
    set(dotted "${CMAKE_MATCH_2}")
    string(REPLACE "." ";" path "${dotted}")
    string(JSON actual_type ERROR_VARIABLE type_error TYPE "${json}" ${path})
    ...
  endforeach()
  set(${out} PASS PARENT_SCOPE)
endfunction()
```
**Judge** (71-311): stage 1 shape/type for every field; stage 2 binding (`schema_version`, fixture SHA, `core_option`, mask/boot); stage 3 per-run rules (fresh, epoch monotonic, capture_state/rows, keyinput, frame-hash equality/inequality); stage 4 reset re-apply; stage 5 stale control. Verdicts are `PASS` or `FAIL <one stable reason>`. Read report text only through `string(JSON ... ERROR_VARIABLE)`; never `eval` report text. NUMBER specs are additionally required to match `^[0-9]+$` so later `math()` cannot misread them.

**Rule ordering matters:** report the first failing rule in the documented order; the controls twin asserts exact reasons, so a reordering breaks it visibly.

---

### `tests/gates/libretro_hle_session_controls.cmake` (new offline controls, CMake -P batch)

**Analog:** `tests/gates/libretro_session_controls.cmake` (whole file). Needs only `-DSRC`; no ROM, module, or scratch directory.

**Baseline report builder + one-field mutation** (41-119):
```cmake
function(ctl_set out json value)
  string(JSON result SET "${json}" ${ARGN} "${value}")
  set(${out} "${result}" PARENT_SCOPE)
endfunction()
function(ctl_remove out json)
  string(JSON result REMOVE "${json}" ${ARGN})
  set(${out} "${result}" PARENT_SCOPE)
endfunction()
```
Build a synthetic schema-1 report with `string(SHA256 ...)` digests, then for each judge rule mutate exactly one field and require the exact `FAIL <reason>` (27-39). Include a nominal PASS case first. Count cases with a global property and print `cases=${total} all-ok` at the end (14, 432-433). A rule that cannot fail must be caught here.

---

### `tests/gates/phase54_replay.py` (new record gate, file-I/O)

**Analog:** `tests/gates/phase48_replay.py` (whole file; 265 lines). Copy the structure, change the names/values.

**Constants** (19-21):
```python
REPLAY_NAME = "54-REPLAY.md"
PHASE_DIR = "54-visible-retroarch-session-and-golden-sun-replay"
```
**Phase-dir resolution** (23-44): copy `_resolve_phase_dir` verbatim; it resolves the active phase dir first, then the single archived match under `milestones/*-phases/<dir>`. Use the same `.planning/workstreams/bios-less-service-path` root.

**Ordered keys / fixed values / phrases / forbidden patterns** (46-105): keep the same shape.
- `REQUIRED_KEYS` ordered; the header must match the set exactly (`parse_frontmatter`, 141-163).
- `REQUIRED_VALUES` for fixed fields; Phase 54 values: `schema=gamebloke.phase54-replay/1`, `phase=54`, `rom_file=Golden Sun (USA, Europe).gba`, `profile=agb-hle`, `profile_version=2`, `contract_version=16`, `bios_provider=hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq`, `input_timeline=script-zero-events`, `loader_admission=admitted`, `save_access=none-observed`, `save_access_basis=rom-only runner; no backup device or save path configured`, `presentation=not-observed`, `presentation_reason=headless run, no frontend`, `rom_digest=omitted`.
- Observed values (`status`, `stop_reason`, `termination`, `next_stop_pc`, `next_stop_cycles`, `frame_state`, `frame_reason`, `frame_epoch`) are pinned after the replay; do not guess them.
- `REQUIRED_PHRASES`: `one build/host`, `no compatibility, accuracy, or playability claim`, `no presentation claim`, `local/private`, `loader admission`, `next stop`, `frame validity`, `save access`, `presentation`.
- `FORBIDDEN_PATTERNS` (80-97): keep the 64-hex digest lookaround, `/private/`, `/Users/`, `/home/<user>`, `~\`, Windows user paths, `gba_bios.bin`, `bios.bin`, `owner-roms`, `.sav`, `.srm`, `BIOS bytes`, `BIOS file`. Add the whitespace-stripped digest evasion check (229-232) and the C0 control check (104-105, 170-171).

**`describe` redaction** (128-138): a wrong-value finding must not republish a forbidden value (e.g. the ROM SHA); copy this exactly.

**Exit/print** (248-265): findings to stderr prefixed `phase54-replay: `, return 2; success prints `phase54-replay ok`. Accept a positional path and `--replay` so tests can point at temp copies.

---

### `tests/gates/test_phase54_replay.py` (new unit test, file-I/O)

**Analog:** `tests/gates/test_phase48_replay.py` (1-80+). Import the gate module, read the real tracked record, and mutate temp copies:
```python
import phase48_replay as replay
REPLAY_PATH = replay.DEFAULT_REPLAY_PATH

def real() -> str: return REPLAY_PATH.read_text(encoding="utf-8")
def edit(text, old, new): ...
def drop_line(text, prefix): ...
```
Required cases: real record passes; missing key; wrong value; 64-hex digest; split digest; `/private/`; `/Users/`; `/home/`; BIOS filename; save filename; control char; missing file. Each asserts a specific finding substring. Add a case for each Phase 54-specific fixed value and for a present `rom_digest`.

---

### `tests/gates/phase54_owner_session.py` (new record gate, file-I/O)

**Analog:** `tests/gates/phase48_replay.py` structure; the record content is RESEARCH Pattern 6's template, not a replay.

Validate ordered frontmatter keys, fixed values, required no-claim phrases, and forbidden content. Accept the unfilled `blocking-human` template (so the phase can be planned/executed before the owner runs it) while failing any record that claims presentation/playability from the automated proof. Fixed values: `schema=gamebloke.phase54-owner-session/1`, `phase=54`, `host_policy=permitted-owner-macos`, `core_option=gamebloke_hle=agb-hle`, `fixture_class=owned-synthetic`, `save_access=none-observed`, `presentation_claim=blocking-human`, `playability=not-claimed`, `real_time=not-claimed`, `claims=none`; `status` in `{blocking-human, observed}`. Reuse the same forbidden-pattern list and redacting `describe`.

**Conventions:** stable reason strings in the finding text; no path or digest ever reprinted from the record.

---

### `tests/gates/test_phase54_owner_session.py` (new unit test, file-I/O)

**Analog:** `tests/gates/test_phase48_replay.py`. Same `real()`/`edit()`/`drop_line()` helpers; cases for every fixed field, the allowed unfilled template, a `status: observed` variant, and the overclaim failures (a record that says playable/presented from the automated lane).

---

### `scripts/play-hle-session-local.sh` (new launcher, process batch)

**Analog:** `scripts/play-playable0-local.sh` (1-212). Copy the whole guard sequence, changing only the fixture and adding the option file.

**Guards (copy in order):**
```sh
#!/bin/sh
set -eu
if [ -n "${CI:-}" ]; then
  printf '%s\n' 'play-hle-session-local: refused because CI is set' >&2
  exit 2
fi
```
Then: resolve `source_dir` with `CDPATH= cd ... && pwd -P`; pick `core`/`default_bin` per `uname -s`; honor `RETROARCH_BIN`; check the module and content exist; `file`-check native Mach-O/ELF; arch-check against `uname -m`; `strings`-check `--config=FILE`, `--max-frames=NUMBER`, `--max-frames-ss-path=FILE`, `--log-file=FILE`; run `bash "$verify_script"`.

**Isolated config** (109-138): create `saves states system history screenshots remaps cache` under the task dir and write `retroarch.cfg` with `config_save_on_exit=false`, `audio_enable=false`, `log_verbosity="true"`, `rewind_enable=false`, `run_ahead_enabled=false`, `savestate_auto_save=false`, `autosave_interval="0"`, and task-local `savefile_directory`/`savestate_directory`/`system_directory`/etc. Add `core_options_path = "<task>/core-options/gamebloke.opt"` and write `gamebloke_hle = "agb-hle"` into that file (format per `scripts/prepare-retroarch.py:32,44`).

**Modes** (150-212): `--check` prints config/module/content/launch args and exits; `--smoke` launches with `--max-frames=120 --max-frames-ss --max-frames-ss-path=<png> --verbose --log-file=<log>`, waits for `Gamebloke local BIOS-free .gba content loaded`, and additionally requires the `hle-option value=agb-hle mask=0x0000003f boot_state=applied` marker and at least one `frame-observation ... fresh=1 capture_state=valid captured_rows=160`; asserts `saves/` and `states/` contain no `.srm`/state files; default mode launches interactively. Detect `kLSNoLaunchPermissionErr` / `kLSNoExecutableErr` and stop — never bypass host policy.

**Conventions:** refusal messages are `play-hle-session-local: ...` to stderr; use `open -n -g -j -a` for bounded macOS smoke and `open -n -a` for interactive (the existing script's split).

---

### `docs/phase54-owner-session-runbook.md` (new docs, prose)

**Analog:** `docs/retroarch-first-use.md` (1-146) for tone and structure: purpose, host matrix table, exact commands in fenced `sh` blocks, "what this evidence establishes" with an explicit ceiling, and a "do not launch on the managed host" statement (90-142). Include the RESEARCH Pattern 6 steps: build command, `--check`, `--smoke`, interactive no-input vs held-input comparison, save-denial assertion, and the record fields to fill. State explicitly that presentation/playability remain `blocking-human` and that no screenshot or commercial-content artifact is committed.

**Docs-claim convention:** the `libretro_session_controls.cmake` docs check (324-430) scopes a fixed heading and requires the exact ceiling sentence `This is not a playability, audible-output, or RetroArch frontend-qualification claim.` and forbids phrases like `is playable`, `plays correctly`, `meets real time`. If this new doc is added to that check, keep the same heading/ceiling shape.

---

### `docs/verification.md` and `docs/verify.md` (modified docs, prose)

**Analog:** `## Libretro session report` (verification.md 806-880) and `### Libretro session gates` (verify.md 637-690). Copy the structure: subject sentence naming the module/consumer/fixture/host; "This is not a playability... claim."; report-shape section; counters bullet list; controls table with mutation → expected reason; "Running it locally" with lane/config.

Add a new `## HLE Libretro session report` section (verification) and `### HLE Libretro session gates` section (verify) documenting: the v2 option + fallback, mask install/reset re-apply, `capture_epoch` freshness vs stale, input proof with the disabled control, the new gate names/labels/timeouts, and the record gates. The offline controls twin's doc-claim check (324-430) reads these headings if the planner wires it; keep the exact heading strings stable once chosen.

---

### `54-REPLAY.md` (new tracked record, static text)

**Analog:** `.planning/workstreams/bios-less-service-path/milestones/v14.0-phases/48-golden-sun-route-replay-local-private/48-REPLAY.md` (1-51). Copy the shape exactly:
```markdown
---
schema: gamebloke.phase48-replay/1
phase: 48
rom_file: Golden Sun (USA, Europe).gba
...
rom_digest: omitted
---

# Phase 48 Golden Sun replay record

One fresh-state, zero-event timed-input local replay ...

## Observations
| observation | result | detail |
...
## Scope
The evidence ceiling is one build/host ...
This record makes no playability, compatibility, accuracy, or presentation claim
and no Nintendo BIOS equivalence claim. The ROM SHA-256 and the input digest stay
only in ignored private evidence and are not reproduced here.
```
Phase 54 differences: `schema: gamebloke.phase54-replay/1`, `profile_version: 2`, `contract_version: 16`, full provider list, and the observed v2 stop pinned after the run. Keep `rom_digest: omitted` and no 64-hex strings anywhere.

**Conventions:** frontmatter keys are lowercase snake_case in the exact order the gate pins; body prose is one build/host and states the ceiling; the raw result JSON/trace stay in ignored `private/phase54-golden-sun/`.

---

### `54-OWNER-SESSION.md` (new tracked record, static text)

**Analog:** the frontmatter shape of `48-REPLAY.md` (1-24) plus the RESEARCH Pattern 6 template. Ordered keys, fixed values, `status: blocking-human` initially, owner-filled fields left as placeholders. No screenshots, no digests, no private paths, no BIOS/save filenames.

---

## Shared Patterns

### Refusal and reason vocabulary
**Source:** `tests/libretro_session.c:162-172` (consumer), `tests/gates/libretro_session.cmake:51-57` (gate), `tests/gates/libretro_session_oracle.cmake` (`FAIL <reason>`), `tests/gates/phase48_replay.py` (`<gate>: <finding>`).
**Apply to:** new consumer, gate, oracle, controls, both record gates.
- Consumer: exit 2 for usage, exit 1 for refusal, lowercase hyphenated code on stderr.
- Gate: `FAIL <one stable reason>`; stage bookkeeping prints `checks_not_run=...`; a wrong control reason is a failure, never an edit.
- Record gate: findings prefixed with the gate name; return 2 on findings; return 0 with `<gate> ok`.

### Marker grammar
**Source:** `adapters/libretro/gamebloke_libretro.c:264-280`.
**Apply to:** all new adapter markers.
`Gamebloke marker <name> key=value ...` at `RETRO_LOG_DEBUG`, one line, stable token order. One-shot markers are guarded by a `gbl_retro_*_reported` bool; per-run markers are not.

### JSON read discipline
**Source:** `tests/gates/libretro_session_oracle.cmake:43-65`, `tests/gates/libretro_session.cmake:478-484`.
**Apply to:** every gate that reads a report.
`string(JSON ... ERROR_VARIABLE)` only; type-check before use; NUMBER values must also be unsigned-decimal text; never evaluate report text.

### HLE mask gating
**Source:** `src/machine.c:5957-6001`, `runner/run.c:2457-2519`.
**Apply to:** adapter load/reset and any machine change.
Mask 0 is the unchanged no-BIOS path; boot state is applied only when mask != 0 and only immediately after reset+load (`retired_instructions == 0 && master_cycles == 0`). The adapter maps `agb-hle` to `GBL_HLE_SERVICE_MASK_ALL` (0x3F), the same mask the runner derives from `profiles/agb-hle.json`.

### Test registration and inventory
**Source:** `cmake/GblTests.cmake:19-69`, `tests/core.cmake:122-143`, `tests/ci_gates.cmake:51-73`, `tests/inventory/ci.txt`, `tests/inventory/hygiene.txt`.
**Apply to:** every new test.
- `gbl_add_test(NAME ... LABELS ... COMMAND ...)`; labels are sorted and comma-joined in the inventory.
- Register ci-lane integration gates inside `if(GBL_LANE STREQUAL "ci")`; register hermetic record gates in the existing `ci OR hygiene` block.
- Add the matching sorted inventory row. New rows: `hle.libretro-session gate,hle,integration,libretro` and `hle.libretro-session-controls control,hle,libretro` in `ci.txt` only (between `hle.determinism` and `hle.lint`); `gates.phase54.owner-session.unit gate,records,unit` and `gates.phase54.replay.unit gate,records,unit` in both `ci.txt` and `hygiene.txt` (after `gates.phase49.evidence.unit`, before `gates.python.*`). Configure-time `gbl_inventory_compare` fails on a missing/unsorted row.

### Record sanitization
**Source:** `tests/gates/phase48_replay.py:80-105,128-138,225-232`.
**Apply to:** both Phase 54 records.
Forbid 64-hex digests (including whitespace-split), private/home paths, BIOS and save filenames, and C0 controls; redact forbidden values from findings; require the no-claim phrases.

### Evidence ceiling
**Source:** `docs/verification.md:815-820`, `docs/verify.md:686-690`, `tests/gates/libretro_session_controls.cmake:322-430`.
**Apply to:** every new doc and record.
State exactly what is proved and what is not; presentation, playability, real-time, compatibility, accuracy, and BIOS equivalence remain unclaimed. The owner session stays `blocking-human`.

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| — | — | — | Every new file has a close in-repo analog. The only genuinely new artifact is the `capture_epoch` field itself, which is an additive field on an existing struct and follows the `frame_epoch` pattern. |

## Metadata

**Analog search scope:** `adapters/libretro/`, `include/gamebloke/`, `src/`, `runner/`, `tests/`, `tests/gates/`, `tests/fixtures/`, `scripts/`, `docs/`, `cmake/`, `CMakeLists.txt`, `.planning/workstreams/bios-less-service-path/`
**Files scanned:** ~30 (all named analog paths verified git-tracked with `git ls-files --`)
**Pattern extraction date:** 2026-12-10
