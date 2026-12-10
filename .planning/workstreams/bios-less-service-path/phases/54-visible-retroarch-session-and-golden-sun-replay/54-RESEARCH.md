# Phase 54: Visible RetroArch Session and Golden Sun Replay - Research

**Researched:** 2026-12-10
**Domain:** Libretro core options, HLE mask installation, PPU capture freshness, owned synthetic input proof, owner-run RetroArch, local/private replay evidence
**Confidence:** HIGH for the in-repo seams; MEDIUM for the owner-host session and the Golden Sun v2 stop (both measured/owner-gated)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Core option and install seam
- Implement the Libretro core-options API as v2 (`RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2`) with a v1 (`SET_VARIABLES`) fallback for frontends that do not report v2; the option key/values are fixed as `gamebloke_hle` = `none` (default) | `agb-hle`. — **Reversibility:** costly — the option key and accepted values are the frontend-facing contract, and `.info` `core_options = "true"` advertises it.
- Empty or unset `gamebloke_hle` means `none`; any other non-empty value refuses `retro_load_game` with a logged stable reason, so an HLE session never silently runs mask-0. — **Reversibility:** costly — a silent downgrade would make a misconfigured session look like a normal mask-0 run.
- Install the mask in `retro_load_game` after `gbl_load_rom`, and re-apply the mask and project-selected boot state in `retro_reset` from the cached selection; the default `none` path stays byte-identical.

#### Fresh frame and input proof
- Add a monotonic per-run frame epoch and capture-completeness observation to the machine/PPU and surface it through the adapter; a run is fresh only when a complete 160-row capture was produced in that run, not merely when a video callback fired.
- Prove input response with an owned synthetic ROM that writes a mailbox value when the held input is sampled; assert the mailbox and frame-hash change against a no-input control.
- Add a new HLE session consumer and gate; leave the existing Arkanoid `libretro_session` lane unchanged.

#### Owner-run session
- Prepare an owner runbook and a record template; the owner runs RetroArch 1.22.2 on their permitted macOS machine. Leave HLE-25 `blocking-human`; do not claim presentation or playability from the automated lane.
- The runbook covers: isolated config, `gamebloke_hle=agb-hle`, fresh 160-row frame, no-input vs held-input comparison, save denial (no `.srm`/savestate), exact host/build/core-option, and separate presentation observations.
- Do not commit an owner screenshot or any commercial-content artifact; owned synthetic content only.

#### Golden Sun replay
- Run the local/private Golden Sun replay under `agb-hle` v2, record loader admission, the next stop, frame validity, save access, and presentation separately in a tracked `54-REPLAY.md`; raw JSON/trace stays in ignored `private/`.
- Omit the ROM digest from the tracked record; make no compatibility, accuracy, or playability claim.

#### Decided autonomously
- [Install seam] Q: "Where is the HLE mask installed and re-applied?" → Selected: "In `retro_load_game` after ROM load, and again in `retro_reset` from the cached selection" — cheap to undo: adapter-local.
- [Option read] Q: "Read the option once or per load?" → Selected: "Read at each `retro_load_game`; cache the selected mask for reset" — cheap to undo: adapter-local.
- [Frame epoch] Q: "Where does the per-run frame epoch live?" → Selected: "A monotonic capture epoch in the machine/PPU, surfaced to the adapter; the adapter records start/end epoch per run" — cheap to undo: additive field.
- [Input proof] Q: "How is guest-visible input proven?" → Selected: "Owned synthetic ROM writes a mailbox value when the held input is sampled; assert mailbox + frame-hash change with a no-input control" — cheap to undo: test-only.
- [Test surface] Q: "New consumer or extend `libretro_session`?" → Selected: "New HLE session consumer and gate; leave the Arkanoid session lane unchanged" — cheap to undo: test-only.
- [Replay record] Q: "How is the Golden Sun replay recorded?" → Selected: "Tracked `54-REPLAY.md` with no ROM digest; raw JSON/trace stays in ignored `private/`" — cheap to undo: docs-only.
- [Owner artifact] Q: "Commit a screenshot of the owner session?" → Selected: "No — owned synthetic content only; owner/GS artifacts stay local" — cheap to undo: docs-only.

### Claude's Discretion
- Exact core-option label and description text, the frame-epoch field name, the HLE session report schema version, the runbook file name, and the replay gate selector name, following existing conventions.

### Deferred Ideas (OUT OF SCOPE)
- Real-time target and presentation qualification (owner gate).
- Any screenshot or commercial-content artifact in the repository.
- RetroArch in public CI, core registration/buildbot submission, and save/BIOS access.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| HLE-23 | The Libretro adapter exposes a `gamebloke_hle` core option (`none` default, `agb-hle`), installs the mask after load, and re-applies the mask and boot state after every reset; the default `none` path stays unchanged. | Pattern 1 (core option), Pattern 2 (install/reset), Code Examples 1-4, Validation Architecture |
| HLE-24 | A per-run frame epoch and capture-completeness observation distinguishes a fresh valid 160-row frame from stale pixels; a no-input control and a held-input session prove a guest-visible input response. | Pattern 3 (capture epoch), Pattern 4 (owned input ROM), Pattern 5 (consumer/gate), Validation Architecture |
| HLE-25 | An owner-run RetroArch session on a permitted host records a fresh valid frame and input response; presentation and playability remain `blocking-human` and are not claimed from the automated proof. | Pattern 6 (owner runbook), Validation Architecture (manual-only) |
| HLE-26 | A local/private Golden Sun replay under `agb-hle` records loader admission, the next stop, frame validity, save access, and presentation separately; it makes no compatibility, accuracy, or playability claim. | Pattern 7 (Golden Sun replay), Security Domain, Validation Architecture |
</phase_requirements>

## Summary

Phase 54 is an integration-and-evidence phase, not a new emulator subsystem. The machine already owns the HLE mask (`gbl_machine_set_hle_services`), the project-selected boot state (`gbl_machine_apply_hle_boot_state`), and a deterministic PPU capture state (`capture_state`, `captured_rows`, `frame_epoch`). The Libretro adapter already frame-paces `retro_run`, copies a complete 160-row frame to XRGB8888, and samples ten logical buttons. The missing pieces are: (1) a runtime core option that maps `gamebloke_hle=none|agb-hle` to the mask and re-applies it after reset, (2) a *published-capture* epoch that can distinguish "this run produced a fresh complete frame" from "the last valid frame is still sitting in the buffer", (3) an owned synthetic ROM that makes held input guest-visible through the mailbox and frame hash, (4) a new HLE session consumer/gate that leaves the existing Arkanoid session lane untouched, (5) an owner runbook/record for the human-visible session, and (6) a tracked `54-REPLAY.md` plus hermetic gate for the local/private Golden Sun replay.

The critical technical finding is that the existing `ppu.frame_epoch` is **not** sufficient for per-run freshness. It is the frame index and stays `0` through the first complete frame; it increments at line 0 of the *next* frame (cycle 280,896), while the first `retro_run` deadline is line 160 (cycle 197,120). A run whose capture completes in the first frame therefore has `capture_state=VALID`, `captured_rows=160`, and `frame_epoch` unchanged at `0`. Conversely, after a terminal stop the machine can retain `capture_state=VALID` and `captured_rows=160` from the last frame while no new frame is produced, which is exactly why `gbl_retro_copy_completed_frame` can copy stale pixels. The correct additive seam is a monotonic `capture_epoch` in `gbl_ppu_timing_state` that increments only when `gbl_ppu_publish_if_complete` transitions a complete 160-row capture to `GBL_VIDEO_CAPTURE_VALID`. The adapter records the start/end `capture_epoch` per run and emits a stable `frame-observation` marker; a fresh run is `end > start && capture_state == VALID && captured_rows == 160`.

The second critical finding is rights/evidence discipline. The new automated proof must use only owned synthetic fixtures generated from `tests/fixtures/instruction_image.c`. The Golden Sun replay is a local/private runner run; only a sanitized text record (`54-REPLAY.md`) is tracked, and the ROM SHA-256, input digest, trace, and raw JSON stay in ignored `private/`. The owner session uses the owned synthetic input ROM, not Golden Sun, and its screenshots/logs stay in ignored storage. Presentation, playability, and real-time behavior remain `blocking-human`.

**Primary recommendation:** Add one `capture_epoch` field and one adapter option/marker seam; build the automated proof on two owned synthetic fixtures (`owned-hle-cpuset.gba` for mask install/reset and `owned-hle-input.gba`/`owned-hle-input-disabled.gba` for input response); register a new ci-lane `hle.libretro-session` gate plus an offline controls twin; prepare the owner runbook/record and leave HLE-25 `blocking-human`; run the Golden Sun replay under `profiles/agb-hle.json` and pin the observed stop in `54-REPLAY.md` with a hermetic `gates.phase54.replay.unit`.

## Project Constraints (from CLAUDE.md)

`./.claude/CLAUDE.md` points to the root `AGENTS.md`; the following directives from it bind this phase:

- **Rights:** no commercial ROMs, Nintendo BIOS bytes, private saves, credentials, or unlicensed test content in source control or public CI. Record each fixture's source, revision, build recipe, digest, license, notices, BIOS requirements, and permitted use. A matching hash proves identity, not redistribution rights.
- **One canonical machine:** use one `gamebloke_core` with small adapters. Do not compile a second module or a compile-time HLE variant.
- **Dependency discipline:** prefer a small, flat dependency tree. This phase adds no new package or library.
- **Evidence separation:** keep guest progress, emulated time, logical input, raw video, raw audio, and host presentation as separate observations. Do not infer presentation, playability, real-time behavior, compatibility, accuracy, or BIOS equivalence from a boot, title, hash, or screenshot.
- **Verification:** target zero owner UAT for objectively machine-checkable behavior; automate the automated lane. Keep human verification for subjective/authority judgments (presentation, playability, physical hardware, rights, publication) as `blocking-human`.
- **Canonical lane:** use `cmake --workflow --preset ci` as the local gate. Give important gates a meaningful negative control; missing and skipped checks must be visible.
- **Owner-authorized local content:** the two supplied GBA files and `private/owner-roms/gba_bios.bin` are local runtime inputs only under the existing ignored `private/` authorization. Never stage, commit, upload, use in public CI, or redistribute them. The BIOS file is runtime input only; never disassemble or copy it.
- **Golden Sun:** the replay stays local/private. No ROM bytes, frames, saves, or commercial-content trace in the repository or public CI. The tracked record is a sanitized text record.
- **Owner session:** the managed macOS host denies LaunchServices; do not retry or bypass. The owner session is on a permitted host and remains `blocking-human`. Do not commit an owner screenshot or commercial-content artifact.
- **Evidence ceiling:** every result says exactly what it proves and what it does not. No compatibility, accuracy, playability, real-time, presentation, or Nintendo BIOS equivalence claim.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|--------------|----------------|-----------|
| Core option definition and value read | Libretro adapter (`retro_set_environment`, `retro_load_game`) | Frontend (RetroArch stores/provides the value) | The adapter owns the option key/values and reads `GET_VARIABLE`; the frontend owns persistence. |
| HLE mask and boot-state install | Adapter → machine (`gbl_machine_set_hle_services`, `gbl_machine_apply_hle_boot_state`) | Runner (profile-derived equivalent) | One canonical machine; the adapter maps `agb-hle` to the same all-services mask the runner derives from `profiles/agb-hle.json`. |
| Per-run capture freshness | Machine/PPU (`capture_epoch`, `capture_state`, `captured_rows`) | Adapter (records start/end epoch and emits marker) | Only the machine knows whether a complete 160-row capture was published in this run. |
| Guest-visible input proof | Owned synthetic ROM (guest samples `KEYINPUT`, writes mailbox, draws marker) | Adapter/consumer (installs input, reads IWRAM, hashes frame) | The guest must consume the input for the response to be guest-visible. |
| Automated session judgment | New HLE session consumer + CMake gate | CI lane | The consumer observes only the Libretro callback and exported IWRAM; the gate judges JSON. |
| Owner-visible presentation | Owner/host (human) | Adapter/RetroArch (configuration + markers) | Presentation and playability are human judgments and stay `blocking-human`. |
| Golden Sun replay | Runner (headless, local) | Tracked record + hermetic gate | The runner produces the result JSON; the record transcribes only sanitized fields. |
| Evidence/rights ceiling | Tracked Markdown records + Python/CMake gates | CI/hygiene lanes | Records are untrusted text; gates refuse private content and overclaims. |

## Standard Stack

### Core

| Library / Tool | Version | Purpose | Why Standard |
|----------------|---------|---------|--------------|
| C17 compiler | Apple clang 21.0.0 locally; lane-pinned GNU/Clang in CI | Adapter, machine, consumer, fixtures | Project standard (`CMAKE_C_STANDARD 17`). |
| CMake | 4.4.3 locally (minimum 3.25) | Build, presets, gate scripts | Project standard; gates are CMake `-P` scripts. |
| Ninja | 1.13.2 locally | Build backend | Project preset generator. |
| Python | 3.15.2 locally (minimum 3.8) | Hermetic record gates (`unittest`) | Existing Phase 45/48/49 gate pattern. |
| `third_party/libretro/libretro.h` | repo HEAD | Core options, environment callbacks, memory ids | The vendored authoritative API surface. |
| `gamebloke_core` | repo HEAD | One canonical machine | Existing adapter links it; no second machine/module. |
| `runner/sha256.c` | repo HEAD | Frame/fixture identity | Existing host-side SHA-256; do not hand-roll another. |

### Supporting

| Library / Tool | Version | Purpose | When to Use |
|----------------|---------|---------|-------------|
| RetroArch | 1.22.2 stable (2025-11-20) | Owner-visible session | Owner's permitted macOS host only; never public CI. |
| `gbl_instruction_image` | repo HEAD | Generate owned synthetic `.gba` fixtures | Build-time; default lane emits the new HLE input fixtures. |
| `prepare-retroarch.py` / `play-playable0-local.sh` patterns | repo HEAD | Isolated config, bounded `--max-frames`, log/screenshot checks | Reuse for the new HLE owner script; do not add a new launcher dependency. |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| New `capture_epoch` field | `ppu.frame_epoch` alone | Insufficient: first run ends at epoch 0 and a stopped machine retains a valid frame; cannot distinguish fresh from stale. |
| New HLE session consumer | Extend `tests/libretro_session.c` | Violates the locked decision and risks changing the existing Arkanoid lane. |
| Runtime core option | Compile-time HLE build or hard-coded mask | Breaks one-module/one-machine and the v7/v8 mask-0 evidence. |
| Owned synthetic input ROM | Golden Sun screenshot as input proof | Rights-bearing, non-reproducible, and not a measurement. |
| Log-marker observation | New Libretro memory id for PPU state | Not part of the Libretro contract; only SYSTEM_RAM is exported by design. |

**Installation:**

```bash
# No new packages. Use the existing canonical local lane:
cmake --workflow --preset ci
```

**Version verification:** No npm/pip/cargo dependency is added. Local tool versions were read this session: `cmake 4.4.3`, `ninja 1.13.2`, `Apple clang 21.0.0`, `Python 3.15.2`. RetroArch 1.22.2's 2025-11-20 release is confirmed from the GitHub release and the project's v15.0 STACK research; the installed macOS app is 1.22.2 per that research.

### Verbatim source values (read this session)

These are the discrete values the plan must not paraphrase; every one was read from the source-of-truth file this session.

```c
/* include/gamebloke/gamebloke.h:72-85 */
typedef enum gbl_time_status {
    GBL_TIME_STATUS_OK = 0,
    GBL_TIME_STATUS_INVALID_ARGUMENT = 1,
    GBL_TIME_STATUS_BACKWARD = 2,
    GBL_TIME_STATUS_CYCLE_OVERFLOW = 3,
    GBL_TIME_STATUS_SEQUENCE_EXHAUSTED = 4,
    GBL_TIME_STATUS_GENERATION_EXHAUSTED = 5,
    GBL_TIME_STATUS_EVENT_CAPACITY = 6,
    GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT = 7,
    GBL_TIME_STATUS_INPUT_CAPACITY = 8,
    GBL_TIME_STATUS_INPUT_OVERLAP = 9,
    GBL_TIME_STATUS_INPUT_MASK = 10,
    GBL_TIME_STATUS_AUDIO_CAPTURE_LIMIT = 11
} gbl_time_status;

/* include/gamebloke/gamebloke.h:141-145 */
typedef enum gbl_video_capture_state {
    GBL_VIDEO_CAPTURE_INVALID = 0,
    GBL_VIDEO_CAPTURE_INCOMPLETE = 1,
    GBL_VIDEO_CAPTURE_VALID = 2
} gbl_video_capture_state;

/* include/gamebloke/gamebloke.h:180-206 (field names verbatim; comments omitted) */
typedef struct gbl_ppu_timing_state {
    uint64_t line_origin;
    uint64_t generation;
    uint64_t frame_epoch;
    uint16_t line;
    uint16_t scheduled_line;
    uint16_t dispcnt;
    uint16_t dispstat;
    uint16_t compare;
    uint16_t captured_rows;
    uint32_t unsupported_register_bytes;
    uint8_t render_register_bytes[GBL_PPU_RENDER_REGISTER_BYTES];
    uint8_t bg_register_bytes[GBL_PPU_BG_REGISTER_BYTES];
    uint8_t window_register_bytes[GBL_PPU_WINDOW_REGISTER_BYTES];
    gbl_ppu_affine_state affine[GBL_PPU_AFFINE_BACKGROUND_COUNT];
    gbl_video_capture_state capture_state;
    gbl_video_invalid_reason capture_reason;
    bool next_boundary_hblank;
    bool frame_started;
    uint8_t row_coverage[GBL_PPU_ROW_COVERAGE_BYTES];
} gbl_ppu_timing_state;

/* include/gamebloke/gamebloke.h:634-643 */
#define GBL_HLE_SERVICE_CPUSET UINT32_C(1u << 0)
#define GBL_HLE_SERVICE_CPUFASTSET UINT32_C(1u << 1)
#define GBL_HLE_SERVICE_HALT UINT32_C(1u << 2)
#define GBL_HLE_SERVICE_INTRWAIT UINT32_C(1u << 3)
#define GBL_HLE_SERVICE_VBLANKINTRWAIT UINT32_C(1u << 4)
#define GBL_HLE_SERVICE_IRQ UINT32_C(1u << 5)
#define GBL_HLE_SERVICE_MASK_ALL \
    (GBL_HLE_SERVICE_CPUSET | GBL_HLE_SERVICE_CPUFASTSET | \
     GBL_HLE_SERVICE_HALT | GBL_HLE_SERVICE_INTRWAIT | \
     GBL_HLE_SERVICE_VBLANKINTRWAIT | GBL_HLE_SERVICE_IRQ)

/* include/gamebloke/gamebloke.h:652-656 */
#define GBL_HLE_BOOT_SP_IRQ UINT32_C(0x03007FA0)
#define GBL_HLE_BOOT_SP_SVC UINT32_C(0x03007FE0)
#define GBL_HLE_BOOT_SP_USR UINT32_C(0x03007F00)
#define GBL_HLE_BOOT_FLAG_WORD_ADDRESS UINT32_C(0x03007FF8)
#define GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS UINT32_C(0x03007FFC)

/* include/gamebloke/gamebloke.h:1072,1078-1086 */
void gbl_machine_reset(gbl_machine *machine);
gbl_time_status gbl_machine_set_hle_services(
    gbl_machine *machine, uint32_t service_mask);
gbl_time_status gbl_machine_apply_hle_boot_state(gbl_machine *machine);
```

```c
/* third_party/libretro/libretro.h */
#define RETRO_ENVIRONMENT_GET_VARIABLE 15                    /* line 998 */
#define RETRO_ENVIRONMENT_SET_VARIABLES 16                   /* line 1048 */
#define RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION 52        /* line 1898 */
#define RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2 67             /* line 2389 */
```

```json
// profiles/agb-hle.json:2-8
"profile_version": 2,
"contract_version": 16,
"id": "agb",
"machine": "agb",
"boot": "direct-start",
"bios_provider": "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq",
"hle": {
  "services": ["cpuset", "cpufastset", "halt", "intrwait", "vblankintrwait", "irq"]
}
```

```ini
# adapters/libretro/gamebloke_libretro.info:13,17-18
savestate = "false"
libretro_saves = "false"
core_options = "false"
```

```c
/* tests/fixtures/instruction_image.c:14-18 */
#define MAILBOX_ADDRESS UINT32_C(0x03007FC0)
#define MAILBOX_MAGIC UINT32_C(0x47424C4B)
#define MAILBOX_VERSION UINT32_C(1)
#define MAILBOX_COMPLETION UINT32_C(0x434F4D50)
```

## Package Legitimacy Audit

No external packages are installed by this phase. The phase uses only in-repo C/CMake/Python and the already-vendored `libretro.h`. No `package-legitimacy check` is applicable. No npm/PyPI/crates install, no postinstall script, and no new supply-chain surface.

## Architecture Patterns

### System Architecture Diagram

```
                         ┌─────────────────────────────────────────────┐
                         │ Frontend / consumer                         │
                         │  - core option: gamebloke_hle=none|agb-hle   │
                         │  - GET_VARIABLE / GET_CORE_OPTIONS_VERSION   │
                         │  - input_state (held buttons)                │
                         │  - log callback (parses markers)             │
                         └───────────────┬─────────────────────────────┘
                                         │ Libretro ABI
                                         ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ adapters/libretro/gamebloke_libretro.c                                        │
│  retro_set_environment: register option (v2 or SET_VARIABLES fallback)        │
│  retro_load_game: reset → gbl_load_rom → read option → set mask → boot state  │
│  retro_reset: gbl_machine_reset → re-apply cached mask + boot state           │
│  retro_run: sample input → run frame → record start/end capture_epoch         │
│             → emit frame-observation marker → deliver XRGB8888 frame          │
└───────────────────────────────┬──────────────────────────────────────────────┘
                                │
                                ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ One canonical machine (gamebloke_core)                                        │
│  gbl_machine_set_hle_services(mask)                                           │
│  gbl_machine_apply_hle_boot_state()   (only when mask != 0)                   │
│  gbl_ppu_publish_if_complete(): capture_epoch++ on complete 160-row publish   │
│  video_frame[240*160*2], iwram[0x8000], ppu.capture_state/captured_rows       │
└───────────────────────────────┬──────────────────────────────────────────────┘
                                │
              ┌─────────────────┴──────────────────┐
              ▼                                    ▼
┌───────────────────────────────┐    ┌───────────────────────────────────────┐
│ Automated proof (ci lane)     │    │ Owner / local evidence                │
│ owned-hle-cpuset.gba          │    │ scripts/play-hle-session-local.sh     │
│ owned-hle-input.gba           │    │ 54-OWNER-SESSION.md (blocking-human)  │
│ owned-hle-input-disabled.gba  │    │ screenshots/logs in ignored storage   │
│ libretro_hle_session consumer │    │                                       │
│ libretro_hle_session gate     │    │ runner replay under agb-hle v2        │
│ + offline controls twin       │    │ 54-REPLAY.md + phase54_replay.py      │
└───────────────────────────────┘    │ raw JSON/trace in private/            │
                                     └───────────────────────────────────────┘
```

### Recommended Project Structure (files to add/modify)

```
adapters/libretro/
├── gamebloke_libretro.c        # option registration/read, mask+boot install/reset, capture_epoch marker
└── gamebloke_libretro.info     # core_options="true", core_options_version="2.0"

include/gamebloke/
└── gamebloke.h                 # add uint64_t capture_epoch to gbl_ppu_timing_state

src/
└── machine.c                   # increment capture_epoch in gbl_ppu_publish_if_complete

tests/
├── fixtures/
│   └── instruction_image.c     # add owned-hle-input.gba / owned-hle-input-disabled.gba
├── libretro_hle_session.c      # new consumer (dlopen module; v2/v0 option; markers; mailbox; frame hashes)
├── gates/
│   ├── libretro_hle_session.cmake          # real ci-lane gate + negative controls
│   ├── libretro_hle_session_oracle.cmake   # include-only JSON judge
│   ├── libretro_hle_session_controls.cmake # offline synthetic-report mutations
│   ├── phase54_replay.py                   # hermetic 54-REPLAY.md validator
│   └── phase54_owner_session.py            # hermetic owner-record validator
├── core.cmake                  # register hle.libretro-session + controls (ci)
├── ci_gates.cmake              # register gates.phase54.replay.unit + gates.phase54.owner-session.unit (ci+hygiene)
└── inventory/
    ├── ci.txt                  # sorted rows
    └── hygiene.txt             # sorted record-gate rows

scripts/
└── play-hle-session-local.sh   # owner runbook launcher (check/smoke/interactive)

docs/
├── phase54-owner-session-runbook.md
├── verification.md             # new HLE Libretro session report section
└── verify.md                   # new HLE Libretro session gates section

.planning/workstreams/bios-less-service-path/phases/54-.../
├── 54-REPLAY.md                # tracked, sanitized Golden Sun replay record
└── 54-OWNER-SESSION.md         # tracked owner-session record/template (blocking-human)
```

### Pattern 1: Core option v2 with a SET_VARIABLES fallback

**What:** Register `gamebloke_hle` with the v2 API when the frontend reports version >= 2; otherwise call `RETRO_ENVIRONMENT_SET_VARIABLES` (API version 0) with a `retro_variable` array. Read the value at each `retro_load_game` with `RETRO_ENVIRONMENT_GET_VARIABLE`.

**When to use:** Always in `retro_set_environment`; the value read is load-scoped.

**Authoritative API shape (vendored `third_party/libretro/libretro.h`):**

- `RETRO_ENVIRONMENT_GET_VARIABLE` is 15; `RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION` is 52; `RETRO_ENVIRONMENT_SET_VARIABLES` is 16; `RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2` is 67. `[VERIFIED: third_party/libretro/libretro.h:998,1048,1898,2389]`
- `struct retro_variable { const char *key; const char *value; };` with the v0 value format `"Title; default|alternative"`. `[VERIFIED: third_party/libretro/libretro.h:7960-7997]`
- `struct retro_core_option_value { const char *value; const char *label; };` `[VERIFIED: third_party/libretro/libretro.h:8061-8129]`
- `struct retro_core_option_v2_category { const char *key; const char *desc; const char *info; };` `[VERIFIED: third_party/libretro/libretro.h:8177-8212]`
- `struct retro_core_option_v2_definition` fields in order: `key`, `desc`, `desc_categorized`, `info`, `info_categorized`, `category_key`, `struct retro_core_option_value values[RETRO_NUM_CORE_OPTION_VALUES_MAX]`, `default_value`. `[VERIFIED: third_party/libretro/libretro.h:8224-8341]`
- `struct retro_core_options_v2 { struct retro_core_option_v2_category *categories; struct retro_core_option_v2_definition *definitions; };`; `definitions` is required and terminated by a zeroed definition struct; values are terminated by `{ NULL, NULL }`. `[VERIFIED: third_party/libretro/libretro.h:8349-8370, 8329-8332]`
- Version-gating idiom from the official sample: `if (!environ_cb(GET_CORE_OPTIONS_VERSION, &version)) version = 0; if (version >= 2) SET_CORE_OPTIONS_V2; else if (version >= 1) SET_CORE_OPTIONS; else SET_VARIABLES;` `[CITED: github.com/libretro/libretro-common/blob/master/samples/core_options/example_categories/libretro_core_options.h]`
- The locked decision names the fallback "v1 (`SET_VARIABLES`)"; technically `SET_VARIABLES` is API version 0 and `SET_CORE_OPTIONS` is version 1. Implementing `version >= 2 ? SET_CORE_OPTIONS_V2 : SET_VARIABLES` satisfies the locked contract and remains valid for v1 frontends, which still accept the deprecated v0 call. Do not add a third branch unless the planner explicitly wants `SET_CORE_OPTIONS` for v1.

**Recommended definition (shape only; exact label text is discretion):**

```c
static struct retro_core_option_v2_definition gbl_retro_option_defs[] = {
    {
        "gamebloke_hle",
        "HLE services",
        "HLE services",
        "Install the project-selected HLE service mask after load; not Nintendo BIOS emulation. Restart content after changing.",
        "Install the project-selected HLE service mask after load; not Nintendo BIOS emulation. Restart content after changing.",
        NULL,
        {
            { "none", "None (BIOS-none)" },
            { "agb-hle", "agb-hle (HLE services)" },
            { NULL, NULL }
        },
        "none"
    },
    { 0 }
};
static struct retro_core_options_v2 gbl_retro_options = {
    NULL,
    gbl_retro_option_defs
};
static struct retro_variable gbl_retro_variables[] = {
    { "gamebloke_hle", "HLE services; none|agb-hle" },
    { NULL, NULL }
};
```

`[ASSUMED]` for the exact snippet; the struct field order and terminator rules are `[VERIFIED: third_party/libretro/libretro.h:8224-8370]`.

### Pattern 2: Install the mask after load; re-apply after reset

**What:** Cache the selected mask in a file-scope `uint32_t gbl_retro_hle_mask`. In `retro_load_game`, after `gbl_machine_reset` and `gbl_load_rom`, read the option, map it to a mask, call `gbl_machine_set_hle_services`, and (only when the mask is nonzero) `gbl_machine_apply_hle_boot_state`. In `retro_reset`, after `gbl_machine_reset`, re-apply the cached mask and boot state.

**Why this seam:** `gbl_machine_reset` calls `gbl_machine_clear_mutable_state`, which sets `machine->hle_service_mask = 0u` (`src/machine.c:5779`) and zeroes the PPU/CPU/IWRAM (`src/machine.c:5809-5859`). The adapter is the only place that knows the selected option across resets.

**Signatures/status (read this session):**

- `void gbl_machine_reset(gbl_machine *machine);` `[VERIFIED: include/gamebloke/gamebloke.h:1072]`
- `gbl_time_status gbl_machine_set_hle_services(gbl_machine *machine, uint32_t service_mask);`; refuses unknown bits without mutation; zero restores the no-BIOS path. `[VERIFIED: include/gamebloke/gamebloke.h:1078-1082; src/machine.c:5957-5966]`
- `gbl_time_status gbl_machine_apply_hle_boot_state(gbl_machine *machine);`; applies only when `retired_instructions == 0 && master_cycles == 0`, otherwise `GBL_TIME_STATUS_INVALID_ARGUMENT` without mutation. `[VERIFIED: include/gamebloke/gamebloke.h:1083-1086; src/machine.c:5982-6001]`
- `GBL_HLE_SERVICE_MASK_ALL` is bits 0-5 (`cpuset`, `cpufastset`, `halt`, `intrwait`, `vblankintrwait`, `irq`). `[VERIFIED: include/gamebloke/gamebloke.h:629-643]`
- Boot-state constants: `SP_irq=0x03007FA0`, `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`, flag word `0x03007FF8`, handler pointer `0x03007FFC`. `[VERIFIED: include/gamebloke/gamebloke.h:648-656]`

**Runner equivalence (for parity):** `runner/run.c` parses the `hle:` provider list into the mask, calls `gbl_machine_set_hle_services`, and applies the boot state only when `hle_mask != 0` before the run loop. `[VERIFIED: runner/run.c:2457-2519]` The adapter's `agb-hle` value should map to the same `GBL_HLE_SERVICE_MASK_ALL` (0x3F) that `profiles/agb-hle.json` declares via `"bios_provider": "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq"` and `"hle.services"`. `[VERIFIED: profiles/agb-hle.json:1-26]`

**Failure handling:** A setter refusal in `retro_load_game` must log a fixed stable reason, destroy the machine, and return `false`. A re-apply refusal in `retro_reset` (void API) must log an error and mark the session terminal (`gbl_retro_terminal_reported = true`) so `retro_run` does not silently continue mask-0. The cached mask is already validated, so a refusal is a harness failure, not a guest outcome. Reset `gbl_retro_hle_mask = 0u` and the per-load run counter in `gbl_retro_machine_destroy` (called by `retro_unload_game`/`retro_deinit` and by load failure), so a subsequent load cannot inherit a stale mask.

### Pattern 3: Published-capture epoch and per-run freshness

**What:** Add `uint64_t capture_epoch` to `gbl_ppu_timing_state`. Increment it in `gbl_ppu_publish_if_complete` only when a complete 160-row capture transitions to `GBL_VIDEO_CAPTURE_VALID`. The adapter records `start_epoch = machine->ppu.capture_epoch` at the start of each loaded `retro_run`, and `end_epoch` at `deliver`; it emits a stable marker and computes `fresh = end_epoch > start_epoch && capture_state == GBL_VIDEO_CAPTURE_VALID && captured_rows == GBL_PPU_VISIBLE_LINES`.

**Why `frame_epoch` is not enough:** `ppu.frame_epoch` starts at 0 and increments at the line-0 boundary of the *next* frame (`src/machine.c:2495-2503`). The first `retro_run` deadline is `GBL_PPU_VISIBLE_LINES * GBL_PPU_LINE_CYCLES = 197120` (line 160), where the 160-row capture publishes (`src/machine.c:2559-2560`). The first frame therefore ends with `frame_epoch == 0` and `capture_state == VALID`. A stopped machine also retains `capture_state == VALID` and `captured_rows == 160` from the last frame, while `frame_epoch`/`capture_epoch` do not advance. `capture_epoch` (published frames) increments at the first publish, so `0 -> 1` is observable on run 1.

**Exact code sites:**

- `gbl_ppu_capture_row` increments `captured_rows`, sets `INCOMPLETE`, and stores `capture->frame_epoch` (`src/machine.c:2375-2456`). `[VERIFIED: src/machine.c:2400-2455]`
- `gbl_ppu_publish_if_complete` is called at line 160 and sets `GBL_VIDEO_CAPTURE_VALID` when all 160 rows and all coverage bytes are present (`src/machine.c:2458-2474, 2559-2560`). `[VERIFIED: src/machine.c:2360-2373,2458-2474,2559-2560]`
- The frame-boundary reset clears `captured_rows`, sets `INCOMPLETE`, and increments `frame_epoch` (`src/machine.c:2495-2503`). `[VERIFIED: src/machine.c:2495-2503]`
- `machine->ppu = preview->ppu` commits the new field (`src/machine.c:4307`). `[VERIFIED: src/machine.c:4279-4310]`
- `gbl_machine_clear_mutable_state` zeroes the PPU struct at reset (`src/machine.c:5809-5812`); `capture_epoch` therefore starts at 0 on every reset. `[VERIFIED: src/machine.c:5809-5812]`

**Do not change the copy/delivery logic:** `gbl_retro_copy_completed_frame` currently copies when `capture_state == VALID && captured_rows == 160` (`adapters/libretro/gamebloke_libretro.c:237-262`). Keeping it unchanged preserves the default `none` path byte-identically. The new marker is the authority for freshness; the delivered frame may still be stale after a terminal stop, and the report must say so. This matches the existing docs statement that `video_frame_ok` observes delivery, not capture completeness (`docs/verification.md:844-848`).

**Recommended marker (one line per loaded `retro_run`, DEBUG level):**

```text
Gamebloke marker frame-observation run=<u> start_epoch=<u64> end_epoch=<u64> capture_state=<u> captured_rows=<u> fresh=<0|1>
```

The consumer parses `key=value` tokens; the existing Arkanoid consumer ignores unknown markers (its log callback only checks `audio queue full` and `ERROR`), so the existing lane is unchanged.

### Pattern 4: Owned synthetic input-proof ROM

**What:** Add two default owned fixtures generated by `tests/fixtures/instruction_image.c`:

- `owned-hle-input.gba`: the existing `make_playable0_image(..., continuous=true)` behavior, plus a one-time write of the guest's `sp` (System-mode r13) to mailbox offset `+0x24`. It draws a 240x160 mode-3 background and an 8x8 marker; the marker is green at `(64,80)` by default, red when A is held, and moves to `(128,80)` when Right is held.
- `owned-hle-input-disabled.gba`: the same image with `input_disabled=true`; it ignores the held input for drawing (always neutral marker) but still writes the raw `KEYINPUT` halfword. This is the negative control: the frame hash must not change under the same input.

**Why this ROM:** The existing Playable 0 generator already samples active-low `KEYINPUT` at `0x04000130` and writes the raw halfword to mailbox `0x03007FC0 + 0x18` (`tests/fixtures/instruction_image.c:299-338`). It draws the marker with the same A/Right logic (`tests/fixtures/instruction_image.c:344-353`). It is a host-generated, original, owned synthetic fixture; no ARM toolchain is required for the ci lane.

**Mailbox layout (existing `put_arm_mailbox` and Playable 0):** `+0x00` magic `0x47424C4B`, `+0x04` version 1, `+0x08` state (`1` running, `2` PASS, `3` FAIL), `+0x0C` case id, `+0x10` completion `0x434F4D50`, `+0x14` iteration, `+0x18` raw `KEYINPUT`, `+0x1C` x, `+0x20` color. `[VERIFIED: tests/fixtures/instruction_image.c:14-18,299-370,448-477]` The new `+0x24` boot-SP word is an additive test-only slot; it does not overlap `0x03007FF8`/`0x03007FFC`.

**Expected observations:**

| Scenario | Mailbox `+0x18` | Frame hash | `fresh` |
|----------|-----------------|------------|---------|
| no input | `0x03FF` | A | 1 |
| A held | `0x03FE` | B (B != A) | 1 |
| input-disabled, no input | `0x03FF` | C | 1 |
| input-disabled, A held | `0x03FE` | C (unchanged) | 1 |
| boot SP under `agb-hle` | `+0x24 = 0x03007F00` | — | — |
| boot SP under `none` | `+0x24 = 0` | — | — |

The guest-visible response is the **frame hash change** on the normal ROM and the **absence of a frame-hash change** on the input-disabled ROM. The raw mailbox word confirms the input reached the guest; it is not the sole proof.

**Implementation seam:** `make_playable0_image` has signature `(image, input_disabled, wrong_color, wrong_address, continuous)` (`tests/fixtures/instruction_image.c:238-240`). Add a `record_boot_sp` parameter or a small wrapper that emits `MOV r0, sp` (`0xE1A0000D`) and `STR r0, [r12, #0x24]` (`0xE58C0024`) after `MAILBOX_ADDRESS` is loaded. Pass `record_boot_sp=false` for the existing local Playable 0 fixtures so their digests and local gates are unchanged; pass `true` for the two new default HLE input fixtures. Add the names to `GBL_OWNED_FIXTURE_NAMES` (`CMakeLists.txt:409-426`) and generate them in the default `main` block (`tests/fixtures/instruction_image.c:840-866`). `[VERIFIED: tests/fixtures/instruction_image.c:238-426,840-866; CMakeLists.txt:409-453]`

### Pattern 5: New HLE session consumer and gate (ci lane)

**What:** A new `tests/libretro_hle_session.c` consumer that dlopens `gamebloke_libretro`, supplies a frontend environment that supports v2 core options (and a v0 mode), loads owned synthetic fixtures, runs `retro_run` schedules, parses the adapter markers, reads `RETRO_MEMORY_SYSTEM_RAM` for the mailbox, hashes the delivered XRGB8888 frames with `gbl_sha256_span`, and prints one JSON report per invocation.

**Why a new consumer:** The locked decision says leave the existing Arkanoid `libretro_session` lane unchanged. The existing consumer's environment returns `false` for core-option commands (`tests/libretro_session.c:607-626`), so it cannot exercise the new option. The new consumer can be simpler: no rkanoid ARM build, no audio schedule, no facts file; it takes the fixture path, expected SHA, option value, option API version, run count, hold-A flag, and reset point.

**Target and registration:**

- Add `libretro_hle_session` next to `libretro_frontend_test` in `CMakeLists.txt` (around lines 284-286): sources `tests/libretro_hle_session.c runner/sha256.c`; includes `runner third_party/libretro`; links `gbl_warnings ${CMAKE_DL_LIBS}`; `add_dependencies(libretro_hle_session gbl_owned_instruction_images)`.
- Register `hle.libretro-session` and `hle.libretro-session-controls` in `tests/core.cmake` inside `if(GBL_LANE STREQUAL "ci")` (the file is included for ci/asan; ci-only avoids an asan inventory row). Pass `-DSRC`, `-DBIN`, `-DMODULE=$<TARGET_FILE:gamebloke_libretro>`, `-DCONSUMER=$<TARGET_FILE:libretro_hle_session>`, `-DFIXTURES=${GBL_FIXTURE_DIR}`.
- Add sorted rows to `tests/inventory/ci.txt`: `hle.libretro-session gate,hle,integration,libretro` and `hle.libretro-session-controls control,hle,libretro`.

**Report schema recommendation (discretion):** `gamebloke.libretro-hle-session/1` with:

```json
{
  "schema_version": "gamebloke.libretro-hle-session/1",
  "label": "...",
  "build": { "core_version": "...", "module": "..." },
  "fixture": { "image_sha256": "...", "bytes": 0 },
  "core_option": { "key": "gamebloke_hle", "value": "agb-hle",
                   "api_version": 2, "registered": true,
                   "default": "none", "values": ["none", "agb-hle"] },
  "load": { "accepted": true, "refusal_reason": null },
  "hle": { "mask": "0x0000003f", "boot_state": "applied", "marker_seen": true },
  "runs": [
    { "run": 1, "epoch_start": 0, "epoch_end": 1,
      "capture_state": "valid", "captured_rows": 160,
      "capture_complete": true, "fresh": true,
      "video": { "kind": "fresh", "sha256": "..." } }
  ],
  "reset": { "performed": true, "mask_reapplied": true,
             "boot_state_reapplied": true, "post_reset_pass": true },
  "mailbox": { "present": true, "magic": "0x47424C4B", "version": 1,
               "state": "running", "case_id": 0,
               "keyinput": "0x03FF", "boot_sp_usr": "0x03007F00" },
  "memory": { "system_ram_size": 32768, "save_ram_size": 0 }
}
```

The gate reads it only through `string(JSON ... ERROR_VARIABLE)`; it never evaluates report text. This mirrors `tests/gates/libretro_session_oracle.cmake:43-65` and `tests/gates/libretro_session.cmake:478-484`.

**Gate scenarios (all owned synthetic):**

1. `hle-pass`: `owned-hle-cpuset.gba`, `gamebloke_hle=agb-hle`, 4 runs. Expect load accepted, mask `0x0000003f`, boot state applied, mailbox PASS case `4801`, every run `fresh=1`.
2. `hle-reset`: same ROM/option, reset after run 2, 4 runs. Expect `hle-reset` marker, mask/boot re-applied, second mailbox PASS.
3. `mask0`: same ROM, `none` or unset. Expect mask `0x00000000`, boot state not applied, mailbox absent, guest stop `no-bios-swi`, `fresh=0`.
4. `invalid-option`: `gamebloke_hle=bogus`. Expect `retro_load_game` false and the fixed refusal log.
5. `fallback-v0`: `--option-version 0`, `agb-hle`. Expect `SET_VARIABLES` registration, load accepted, mask `0x0000003f`, guest PASS.
6. `input-none` / `input-held`: `owned-hle-input.gba`, 8 runs, no input vs hold A. Expect `0x03FF` vs `0x03FE`, different frame SHA, `fresh=1`.
7. `input-disabled-none` / `input-disabled-held`: `owned-hle-input-disabled.gba`, same comparison. Expect the same frame SHA under both.
8. `boot-sp`: from the input scenarios, `+0x24` is `0x03007F00` under `agb-hle` and `0` under `none`.
9. `stale`: a ROM that stops immediately (e.g. `owned-arm-swi.gba` or `owned-hle-cpuset.gba` under `none`), 4 runs. Expect runs 2-4 `fresh=0`, repeated frame SHA, no `hle` advance.

**Negative controls inside the gate:** each of the above is itself a differential; additionally mutate one report field (mask, fresh, keyinput, frame SHA equality) and require the judge to fail with a stable reason. The offline controls twin (`libretro_hle_session_controls.cmake`) should mutate a synthetic baseline report for each judge rule, following `tests/gates/libretro_session_controls.cmake:121-320`.

### Pattern 6: Owner-run RetroArch session (blocking-human)

**What:** A tracked runbook (`docs/phase54-owner-session-runbook.md`), a launcher (`scripts/play-hle-session-local.sh`), and a tracked record/template (`54-OWNER-SESSION.md`). The owner runs RetroArch 1.22.2 on a permitted macOS host; the agent does not launch it on the managed host.

**Exact existing patterns to reuse:**

- `scripts/play-playable0-local.sh` refuses when `CI` is set, resolves the module/content, checks native architecture and the bounded CLI options (`--config=FILE`, `--max-frames=NUMBER`, `--max-frames-ss-path=FILE`, `--log-file=FILE`), writes an isolated config with task-local saves/states/system/history/screenshots/remaps/cache, disables audio/autosave/rewind/run-ahead, and detects `kLSNoLaunchPermissionErr` / `kLSNoExecutableErr`. `[VERIFIED: scripts/play-playable0-local.sh:1-220]`
- The bounded smoke launches with `--max-frames=120 --max-frames-ss --max-frames-ss-path=<screenshot> --verbose --log-file=<log>` and waits for `Gamebloke local BIOS-free .gba content loaded`. `[VERIFIED: scripts/play-playable0-local.sh:166-195]`
- `scripts/prepare-retroarch.py` writes a task-local `retroarch.cfg` with `savefile_directory`, `savestate_directory`, `core_options_path`, `system_directory`, etc., and refuses a non-empty task root, symlinks, parent traversal, and control characters. `[VERIFIED: scripts/prepare-retroarch.py:25-32,225-287,335-352]`
- `docs/retroarch-first-use.md` states the managed Mac denies RetroArch launch by host policy; do not launch or work around it. `[VERIFIED: docs/retroarch-first-use.md:90-142]`

**Owner config additions:**

```ini
# task-local retroarch.cfg
gamebloke_hle = "agb-hle"          # if the frontend reads core options from the main config
core_options_path = "<task>/core-options/gamebloke.opt"
```

Write `gamebloke_hle = "agb-hle"` into the `core_options_path` file as `key = "value"`; RetroArch stores core options in `retroarch-core-options.cfg` or a per-game `.opt` with exactly that format. `[CITED: docs.libretro.com/guides/overrides/; docs.libretro.com/library/beetle_psx_hw/]` The UI path is Quick Menu → Options → HLE services → `agb-hle`, then Restart Content. The option is read at `retro_load_game`, so a content restart is required.

**Owner run steps (recommended):**

1. Build on the permitted host: `cmake -S . -B build/hle-session -DGBL_LANE=local-playable0 -DCMAKE_BUILD_TYPE=Release`; `cmake --build build/hle-session --target gamebloke_libretro gbl_instruction_image gbl_owned_instruction_images`.
2. `sh scripts/play-hle-session-local.sh --check` — prints the exact config, module, content, and launch arguments; performs no launch.
3. `sh scripts/play-hle-session-local.sh --smoke` — bounded run; verifies the log contains the content-loaded marker, the `hle-option value=agb-hle mask=0x0000003f boot_state=applied` marker, and at least one `frame-observation ... fresh=1 capture_state=2 captured_rows=160`; verifies a screenshot exists; verifies `saves/` and `states/` contain no `.srm`/state files. The new markers are `RETRO_LOG_DEBUG`; the isolated config sets `log_verbosity = "true"` and the launch passes `--verbose`, matching `play-playable0-local.sh`. If a frontend build filters DEBUG, the owner can still record the content-loaded marker and the human observation; the automated ci gate supplies its own log callback and does not depend on frontend verbosity.
4. Interactive run: launch without `--max-frames`, hold Right or A, observe the marker move/change, quit; repeat with no input for the control.
5. Record `host`, `retroarch_version`, `core_version`, `core_option`, `frame_observation`, `input_response`, `save_access`, `presentation`, `playability`, and `claims: none` in `54-OWNER-SESSION.md`.

**Save denial evidence:** the `.info` declares `libretro_saves = "false"` and `savestate = "false"` (`adapters/libretro/gamebloke_libretro.info:12-18`); `retro_serialize`/`retro_unserialize` return `false` (`adapters/libretro/gamebloke_libretro.c:565-582`); `retro_get_memory_data(RETRO_MEMORY_SAVE_RAM)` returns `NULL` and size `0` (`adapters/libretro/gamebloke_libretro.c:653-674`). The runbook must still assert no `.srm`/state file appears in the task-local directories. `[VERIFIED: adapters/libretro/gamebloke_libretro.c:565-582,653-674; adapters/libretro/gamebloke_libretro.info:12-18]`

**Record template (tracked, no screenshots):**

```markdown
---
schema: gamebloke.phase54-owner-session/1
phase: 54
status: blocking-human
host: <owner fills>
host_policy: permitted-owner-macos
retroarch_version: <owner fills; target 1.22.2>
core_version: <owner fills from Core Information>
core_option: gamebloke_hle=agb-hle
fixture: owned-hle-input.gba
fixture_class: owned-synthetic
frame_observation: <owner fills; fresh=1 capture_state=2 captured_rows=160>
input_response: <owner fills; held-input frame differs from the no-input frame>
save_access: none-observed
save_evidence: <owner fills; saves/ and states/ empty after the run>
presentation: observed-by-owner
presentation_claim: blocking-human
playability: not-claimed
real_time: not-claimed
claims: none
---
```

The gate `tests/gates/phase54_owner_session.py` validates the ordered keys, the fixed values (`status` in `{blocking-human, observed}`, `core_option`, `fixture_class`, `save_access`, `presentation_claim`, `playability`, `real_time`, `claims`), requires the no-claim phrases, and forbids private paths/digests/BIOS/save filenames. It accepts the unfilled `blocking-human` template so the phase can be planned and executed before the owner runs it; it must fail if the record claims presentation/playability from the automated proof.

### Pattern 7: Local/private Golden Sun replay record and gate

**What:** Run the runner under `profiles/agb-hle.json` with a zero-event input script, capture the result JSON and exception trace in `private/phase54-golden-sun/`, and transcribe only sanitized fields into a tracked `54-REPLAY.md`. A hermetic `gates.phase54.replay.unit` validates the record.

**Exact command (Phase 48 precedent, updated to the current profile):**

```bash
rm -rf private/phase54-golden-sun && mkdir -p private/phase54-golden-sun
: > private/phase54-golden-sun/empty-input.txt
cmake --preset ci
cmake --build build/ci --target gamebloke-run
build/ci/gamebloke-run \
  --rom "private/owner-roms/gameplay-test/Golden Sun (USA, Europe).gba" \
  --profile profiles/agb-hle.json \
  --cycles 33707520 \
  --input-script private/phase54-golden-sun/empty-input.txt \
  --trace-mask 4 --trace-capacity 65536 \
  --trace-output private/phase54-golden-sun/trace.jsonl \
  > private/phase54-golden-sun/result.json
```

`[VERIFIED: .planning/workstreams/bios-less-service-path/milestones/v14.0-phases/48-golden-sun-route-replay-local-private/48-01-PLAN.md:113-125]` The runner CLI accepts `--rom`, `--cycles|--frames`, `--profile`, `--input-script`, `--trace-mask`, `--trace-capacity`, `--trace-output`, `--video-output`, `--audio-output`. `[VERIFIED: runner/main.c:127-133]` The input script grammar is one `cycle mask` line per event, mask `0..0x03FF`, non-decreasing cycles; zero bytes is a valid zero-event script. `[VERIFIED: runner/main.c:398-499]`

**Fields to inspect in `result.json`:** `fixture.ran`, `status`, `reason`, `termination`, `claim.bios_provider` (must be `hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq`), `claim.input_timeline.kind` (`script`), `time.cycles`, `phase10.frame.state`, `phase10.frame.reason`, `phase10.frame.epoch`, `semantic.state`, `phase8.irq`, `phase9.channels`. `[VERIFIED: private/phase48-golden-sun/result.json:1; runner/result.c:1510-1615,1853-1951]`

**Critical distinction:** `phase10.profile_version` in the runner result is the runner's `GBL_RUNNER_PROFILE_VERSION` (currently 16), not the `agb-hle` profile's `profile_version` (2). Do not record it as the profile version. Record `profile: agb-hle`, `profile_version: 2` from `profiles/agb-hle.json`, and optionally `contract_version: 16`. `[VERIFIED: profiles/agb-hle.json:2-4; runner/run.c:1801-1802]`

**Expected v2 behavior:** Phase 48 ran `hle:cpuset` and stopped `no-bios-irq` at PC `0x08006866` after `198,573` cycles (`48-REPLAY.md:11-23`). Under v2 the IRQ bit is set, so the same boundary IRQ enters the trampoline; the boot state installs a zero handler pointer, so the likely next stop is `hle-irq-handler-zero` (or a guest-handler stop if the guest installed one). **Do not assume this**; run it, record the observed `reason`/`termination`/`cycles`, and stop there. The record must not infer progress or compatibility from a new stop.

**Record schema recommendation (discretion):** `gamebloke.phase54-replay/1` with ordered keys:

```text
schema, phase, rom_file, profile, profile_version, contract_version,
bios_provider, input_timeline, build_commit, host, toolchain,
loader_admission, status, stop_reason, termination, next_stop_pc,
next_stop_cycles, frame_state, frame_reason, frame_epoch,
save_access, save_access_basis, presentation, presentation_reason,
rom_digest
```

Fixed values: `schema=gamebloke.phase54-replay/1`, `phase=54`, `rom_file=Golden Sun (USA, Europe).gba`, `profile=agb-hle`, `profile_version=2`, `contract_version=16`, `bios_provider=hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq`, `input_timeline=script-zero-events`, `loader_admission=admitted`, `save_access=none-observed`, `save_access_basis=rom-only runner; no backup device or save path configured`, `presentation=not-observed`, `presentation_reason=headless run, no frontend`, `rom_digest=omitted`. Observed values: `build_commit` (40 hex), `host`, `toolchain`, `status`, `stop_reason`, `termination`, `next_stop_pc`, `next_stop_cycles`, `frame_state`, `frame_reason`, `frame_epoch`. If the trace has no later exception record, `next_stop_pc=not-recorded` is honest and allowed. `[VERIFIED: 48-REPLAY.md:1-24; 48-01-PLAN.md:158-160]`

**Gate:** Copy the Phase 48 validator pattern (`tests/gates/phase48_replay.py:1-265`) to `tests/gates/phase54_replay.py`:
- `REPLAY_NAME="54-REPLAY.md"`, `PHASE_DIR="54-visible-retroarch-session-and-golden-sun-replay"`, `_resolve_phase_dir` active/archived resolution.
- Ordered `REQUIRED_KEYS`; `REQUIRED_VALUES` for the fixed values above; observed values pinned after the replay.
- `REQUIRED_PHRASES`: `one build/host`, `no compatibility, accuracy, or playability claim`, `no presentation claim`, `local/private`, `loader admission`, `next stop`, `frame validity`, `save access`, `presentation`.
- `FORBIDDEN_PATTERNS`: 64-hex digest (with whitespace-stripped evasion check), `/private/`, `/Users/`, `/home/<user>`, `~\`, Windows user paths, `gba_bios.bin`, `bios.bin`, `owner-roms`, `.sav`, `.srm`, `BIOS bytes`, `BIOS file`, NUL/C0 controls.
- Register `gates.phase54.replay.unit` in `tests/ci_gates.cmake` in the existing ci+hygiene block (after the Phase 48 gate) with labels `gate records unit`, `TIMEOUT 60`; add `gates.phase54.replay.unit gate,records,unit` to `tests/inventory/ci.txt` and `tests/inventory/hygiene.txt`.

### Anti-Patterns to Avoid

- **Hard-coding HLE on in the adapter:** breaks the v7/v8 mask-0 evidence and the one-module rule. Default `none`; require the option.
- **Compiling a second module for HLE:** two cores, drift, packaging cost. One module, one runtime option.
- **Using `frame_epoch` as the per-run freshness signal:** first run is epoch 0 and a stopped machine retains a valid frame. Use `capture_epoch`.
- **Treating a video callback as a valid frame:** the adapter delivers stale pixels when capture is incomplete or after a terminal stop. Use the marker.
- **Claiming input response from a key press alone:** the guest must consume it. Use the owned ROM, mailbox, frame hash, and input-disabled control.
- **Reusing the Arkanoid session consumer for the new proof:** it returns `false` for core-option commands and its lane is locked unchanged. Add a new consumer/gate.
- **Committing a Golden Sun frame, save, trace, or digest:** rights-bearing content stays local/private. Track only the sanitized text record.
- **Launching RetroArch on the managed Mac:** the host policy denies it. Owner-run on a permitted host; do not retry or bypass.
- **Weakening a gate to match an observation:** fix the record or the implementation, not the gate. The Phase 48 precedent pins observed values and keeps the negative controls red.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Core options API | Custom option storage or frontend-specific parsing | `libretro.h` v2 structs + `GET_CORE_OPTIONS_VERSION` fallback | The struct/terminator rules are easy to get wrong; the vendored header is authoritative. |
| HLE mask selection | Second module or compile-time HLE | One runtime option mapped to `GBL_HLE_SERVICE_MASK_ALL` | Violates one-canonical-machine and the mask-0 evidence. |
| Frame freshness | Heuristic from callback count or `video_frame_ok` | `capture_epoch` in the machine/PPU | Callbacks fire even when pixels are stale; only the machine knows a complete capture published. |
| Input proof | Screenshot-only or frontend key injection | Owned synthetic ROM + mailbox + frame hash + no-input/disabled controls | A screenshot does not prove the guest consumed the input. |
| SHA-256 | New hash implementation | `runner/sha256.c` `gbl_sha256_span` | Existing host-side implementation with a clear contract. |
| JSON parsing | Ad-hoc string splitting/eval | CMake `string(JSON ... ERROR_VARIABLE)` | The existing gates never evaluate report text. |
| Record sanitization | New parser from scratch | Phase 48 `phase48_replay.py` pattern | Ordered frontmatter, forbidden-pattern scan, mutation tests already proven. |
| RetroArch launcher | New frontend/driver | `play-playable0-local.sh` / `prepare-retroarch.py` patterns | Existing isolated-config, save-denial, and host-policy handling. |
| Owner presentation judgment | Automated "playable" verdict | Human record + `blocking-human` gate | Presentation/playability are subjective and authority-bearing. |

**Key insight:** Every missing capability in this phase already has a proven seam in the repo. The work is wiring the seams together and proving them with owned synthetic content, not inventing new emulator or frontend technology.

## Runtime State Inventory

Not a rename/refactor/migration phase. No stored data, live service config, OS-registered state, secrets, or build artifacts carry a renamed string. The only persistent state is the new `private/phase54-golden-sun/` evidence directory (ignored) and the tracked text records. State explicitly: **not applicable**.

## Common Pitfalls

### Pitfall 1: The adapter installs the mask but reset clears it (CP-10)

**What goes wrong:** `retro_load_game` installs the mask, but `retro_reset` calls `gbl_machine_reset`, which sets `machine->hle_service_mask = 0u` (`src/machine.c:5779`). The next frame silently runs mask-0 and stops at the first IRQ.

**Why it happens:** The mask is machine state; the adapter is the only component that knows the selected option across resets.

**How to avoid:** Cache `gbl_retro_hle_mask` at load; in `retro_reset`, re-apply the mask and boot state after `gbl_machine_reset`. Add a reset-then-run test that proves the guest still passes.

**Warning signs:** The HLE session passes on load but fails after a reset; `retro_reset` has no mask re-apply.

### Pitfall 2: "Frame delivered" counted as "valid frame" (CP-11)

**What goes wrong:** The report uses `frames_delivered`, `video_frame_ok`, or a screenshot as proof of a fresh frame. The adapter delivers a callback every run and can copy stale pixels when capture is incomplete or after a terminal stop.

**Why it happens:** The callback boundary is the only thing the consumer sees, and a visible image is persuasive.

**How to avoid:** Add `capture_epoch`; define fresh as `end_epoch > start_epoch && capture_state == VALID && captured_rows == 160`; emit the marker per run; assert a stale control with `fresh=0` and repeated hashes.

**Warning signs:** The report has no epoch/freshness field; the valid-frame assertion reads `frames_delivered`; no stale control.

### Pitfall 3: Input response assumed from a key press (CP-11)

**What goes wrong:** A screenshot after a key press is treated as proof the guest consumed the input; the frontend may have injected it after the last guest frame.

**How to avoid:** Use the owned synthetic ROM that samples `KEYINPUT` and draws the marker; compare no-input vs held-input frame hashes; add the input-disabled negative control; read the mailbox raw key word as corroboration.

**Warning signs:** No no-input control; no input-disabled control; the proof is a single screenshot.

### Pitfall 4: Rights/evidence laundering (CP-12)

**What goes wrong:** Committing a Golden Sun screenshot, `.srm`, trace, or ROM digest; using the owner BIOS as an oracle; describing local progress as compatibility.

**How to avoid:** Owned synthetic only in tracked/CI artifacts; Golden Sun raw evidence in ignored `private/`; tracked `54-REPLAY.md` omits the ROM/input digests; gates forbid 64-hex/private paths/BIOS/save filenames; no compatibility/accuracy/playability claim.

**Warning signs:** A `.png`/`.srm`/trace under version control contains commercial content; the record includes a 64-hex digest; the summary says "playable".

### Pitfall 5: RetroArch session bypasses host policy, creates saves, or commits commercial frames (MP-14)

**What goes wrong:** The agent launches the managed macOS RetroArch app, injects keys via Accessibility, or claims a session that was not run; RetroArch creates a `.srm`/savestate; a Golden Sun screenshot is committed.

**How to avoid:** Owner-run on a permitted host only; `blocking-human`; task-local saves/states dirs; post-run empty-directory check; owned synthetic content only; no screenshots committed.

**Warning signs:** A `srm`/state file appears; the session is described as automated on macOS; the summary claims playability.

### Pitfall 6: `frame_epoch` used for per-run freshness

**What goes wrong:** The first run ends with `frame_epoch == 0` and `capture_state == VALID`, so `end_frame_epoch > start_frame_epoch` is false even though a fresh frame was produced.

**How to avoid:** Use the new `capture_epoch` (published-frame count), which increments at the first publish. Keep `frame_epoch` for the runner's existing frame-index semantics.

### Pitfall 7: Option fallback mislabel

**What goes wrong:** Treating `SET_VARIABLES` as API version 1 and calling it only when `version >= 1`; or calling `SET_CORE_OPTIONS_V2` when the frontend reports version 1.

**How to avoid:** Follow the official version gate: `version >= 2` → V2; otherwise `SET_VARIABLES` (v0) is valid for v0/v1 frontends. If the planner wants the v1 `SET_CORE_OPTIONS` branch, add it explicitly and test it; the locked decision only requires V2 plus a `SET_VARIABLES` fallback.

### Pitfall 8: `.info` advertises options but not the version

**What goes wrong:** `core_options = "true"` without `core_options_version` leaves RetroArch's metadata inaccurate; some frontends use the version to choose the option UI.

**How to avoid:** Set `core_options = "true"` and `core_options_version = "2.0"` in `gamebloke_libretro.info`, matching the libretro-core-info template. `[CITED: github.com/libretro/libretro-core-info/blob/master/00_example_libretro.info]`

### Pitfall 9: Boot state applied on a running machine

**What goes wrong:** `gbl_machine_apply_hle_boot_state` refuses when `retired_instructions != 0` or `master_cycles != 0`; applying it after a run silently fails or refuses.

**How to avoid:** Apply only immediately after `gbl_machine_reset` + `gbl_load_rom` (load path) and immediately after `gbl_machine_reset` (reset path). Cache the mask; do not re-read the option on reset.

### Pitfall 10: Inventory canaries

**What goes wrong:** Adding a test registration without the sorted inventory row (or vice versa) fails the configure-time `gbl_inventory_compare`; adding a row in the wrong lane breaks a neighbor canary.

**How to avoid:** Add `hle.libretro-session` and `hle.libretro-session-controls` to `tests/inventory/ci.txt` only; add `gates.phase54.replay.unit` and `gates.phase54.owner-session.unit` to both `ci.txt` and `hygiene.txt`; keep rows sorted. `[VERIFIED: cmake/GblTests.cmake:64-69; tests/inventory/ci.txt:986-988]`

### Pitfall 11: Gate-only plans

**What goes wrong:** Adding a new gate without a behavior test that would fail if the feature regressed.

**How to avoid:** Each new gate scenario must include a positive path and a negative control (mask-0, invalid option, stale frame, input-disabled, v0 fallback, reset re-apply). The offline controls twin proves each judge rule can fail.

## Code Examples

### 1. Core option registration (v2 + fallback)

```c
/* In retro_set_environment, after the log/pixel-format setup. */
static void gbl_retro_register_hle_option(retro_environment_t callback)
{
    unsigned version = 0u;

    if (callback == NULL) return;
    if (!callback(RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION, &version)) {
        version = 0u;
    }
    if (version >= 2u) {
        (void)callback(RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2,
                       &gbl_retro_options);
    } else {
        (void)callback(RETRO_ENVIRONMENT_SET_VARIABLES,
                       gbl_retro_variables);
    }
}
```

Struct fields/terminators are `[VERIFIED: third_party/libretro/libretro.h:7960-7997,8061-8129,8177-8212,8224-8341,8349-8370]`; the version gate is `[CITED: github.com/libretro/libretro-common/blob/master/samples/core_options/example_categories/libretro_core_options.h]`; the function shape is `[ASSUMED]`.

### 2. Read the option and install the mask in `retro_load_game`

```c
static bool gbl_retro_hle_option_mask(uint32_t *mask_out)
{
    struct retro_variable variable = { "gamebloke_hle", NULL };
    const char *value = NULL;

    *mask_out = 0u;
    if (gbl_retro_environment == NULL) return true; /* none */
    if (gbl_retro_environment(RETRO_ENVIRONMENT_GET_VARIABLE, &variable)) {
        value = variable.value;
    }
    if (value == NULL || value[0] == '\0' || strcmp(value, "none") == 0) {
        *mask_out = 0u;
        return true;
    }
    if (strcmp(value, "agb-hle") == 0) {
        *mask_out = GBL_HLE_SERVICE_MASK_ALL;
        return true;
    }
    return false; /* invalid non-empty value: refuse the load */
}
```

`[VERIFIED: third_party/libretro/libretro.h:998,7960-7997; include/gamebloke/gamebloke.h:629-643]`; the exact helper shape is `[ASSUMED]`.

In `retro_load_game`, after `gbl_load_rom` succeeds:

```c
uint32_t hle_mask = 0u;
if (!gbl_retro_hle_option_mask(&hle_mask)) {
    gbl_retro_message(RETRO_LOG_ERROR,
        "Gamebloke refused load: gamebloke_hle value is not none or agb-hle.");
    gbl_retro_machine_destroy();
    return false;
}
if (gbl_machine_set_hle_services(gbl_retro_machine, hle_mask) !=
    GBL_TIME_STATUS_OK) {
    gbl_retro_message(RETRO_LOG_ERROR,
        "Gamebloke refused load: HLE service mask was refused.");
    gbl_retro_machine_destroy();
    return false;
}
if (hle_mask != 0u &&
    gbl_machine_apply_hle_boot_state(gbl_retro_machine) !=
        GBL_TIME_STATUS_OK) {
    gbl_retro_message(RETRO_LOG_ERROR,
        "Gamebloke refused load: HLE boot state was refused.");
    gbl_retro_machine_destroy();
    return false;
}
gbl_retro_hle_mask = hle_mask;
gbl_retro_message(RETRO_LOG_DEBUG,
    "Gamebloke marker hle-option value=%s mask=0x%08" PRIx32 " boot_state=%s",
    hle_mask != 0u ? "agb-hle" : "none", hle_mask,
    hle_mask != 0u ? "applied" : "not-applied");
```

`[VERIFIED: adapters/libretro/gamebloke_libretro.c:595-629; include/gamebloke/gamebloke.h:1078-1086; src/machine.c:5957-6001]`; the exact message text is `[ASSUMED]`/discretion.

### 3. Re-apply after reset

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
        /* existing audio/deadline/frame/pixel resets */
    }
}
```

`[VERIFIED: adapters/libretro/gamebloke_libretro.c:411-422; src/machine.c:5908-5914,5957-6001]`; the exact marker text is `[ASSUMED]`/discretion.

### 4. Capture epoch increment

```c
static void gbl_ppu_publish_if_complete(gbl_machine_time_preview *preview)
{
    if (preview->ppu.capture_state == GBL_VIDEO_CAPTURE_INVALID &&
        preview->ppu.capture_reason != GBL_VIDEO_INVALID_REASON_NONE) {
        return;
    }
    if (gbl_ppu_all_rows_captured(&preview->ppu)) {
        if (preview->ppu.capture_state != GBL_VIDEO_CAPTURE_VALID) {
            ++preview->ppu.capture_epoch;
        }
        preview->ppu.capture_state = GBL_VIDEO_CAPTURE_VALID;
        preview->ppu.capture_reason = GBL_VIDEO_INVALID_REASON_NONE;
    } else {
        preview->ppu.capture_state = GBL_VIDEO_CAPTURE_INCOMPLETE;
        if (preview->ppu.capture_reason == GBL_VIDEO_INVALID_REASON_NONE) {
            preview->ppu.capture_reason = GBL_VIDEO_INVALID_REASON_INCOMPLETE;
        }
    }
}
```

`[VERIFIED: src/machine.c:2458-2474]`; the added field/increment is `[ASSUMED]`/recommended.

### 5. Per-run freshness marker in `retro_run`

```c
uint64_t run_start_epoch = gbl_retro_machine->ppu.capture_epoch;
/* ... existing input install and run loop ... */
deliver:
    {
        const gbl_ppu_timing_state *ppu = &gbl_retro_machine->ppu;
        const bool fresh = ppu->capture_epoch > run_start_epoch &&
                           ppu->capture_state == GBL_VIDEO_CAPTURE_VALID &&
                           ppu->captured_rows == GBL_PPU_VISIBLE_LINES;
        ++gbl_retro_run_index;
        if (gbl_retro_log != NULL && gbl_retro_loaded) {
            gbl_retro_message(RETRO_LOG_DEBUG,
                "Gamebloke marker frame-observation run=%u start_epoch=%" PRIu64
                " end_epoch=%" PRIu64 " capture_state=%u captured_rows=%u fresh=%u",
                gbl_retro_run_index, run_start_epoch, ppu->capture_epoch,
                (unsigned)ppu->capture_state, (unsigned)ppu->captured_rows,
                fresh ? 1u : 0u);
        }
    }
    /* existing audio/video delivery */
```

`[VERIFIED: adapters/libretro/gamebloke_libretro.c:424-563; include/gamebloke/gamebloke.h:141-145,180-206; src/machine.c:2458-2474]`; the exact marker shape is `[ASSUMED]`/discretion.

### 6. Consumer mailbox read

```c
#define SESSION_IWRAM_BASE UINT32_C(0x03000000)
#define SESSION_MAILBOX_ADDRESS UINT32_C(0x03007FC0)
#define SESSION_MAILBOX_MAGIC UINT32_C(0x47424C4B)
#define SESSION_MAILBOX_KEYINPUT_OFFSET 0x18u
#define SESSION_MAILBOX_BOOT_SP_OFFSET 0x24u

const uint8_t *ram = (const uint8_t *)api->get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
const size_t size = api->get_memory_size(RETRO_MEMORY_SYSTEM_RAM);
if (ram != NULL && size == 0x8000u) {
    const size_t offset = SESSION_MAILBOX_ADDRESS - SESSION_IWRAM_BASE;
    const uint32_t magic = read_u32_le(ram + offset);
    const uint16_t keyinput = read_u16_le(ram + offset +
                                          SESSION_MAILBOX_KEYINPUT_OFFSET);
    const uint32_t boot_sp = read_u32_le(ram + offset +
                                         SESSION_MAILBOX_BOOT_SP_OFFSET);
    /* report magic, keyinput, boot_sp, state, case_id */
}
```

`[VERIFIED: tests/libretro_session.c:718-745; adapters/libretro/gamebloke_libretro.c:653-674; tests/fixtures/instruction_image.c:14-18,299-370,448-477]`; the exact consumer shape is `[ASSUMED]`.

### 7. Gate scenario run and JSON parse

```cmake
function(hle_run name out_json)
  execute_process(
    COMMAND "${CONSUMER}" --module "${MODULE}" --rom "${ROM}"
      --expect-sha "${ROM_SHA}" ${ARGN}
    RESULT_VARIABLE result OUTPUT_VARIABLE output ERROR_VARIABLE error
    TIMEOUT 30)
  if(NOT "${result}" STREQUAL "0")
    message(FATAL_ERROR "hle-libretro-session: ${name} exit ${result}: ${error}")
  endif()
  string(JSON schema ERROR_VARIABLE schema_error GET "${output}" schema_version)
  if(NOT schema_error STREQUAL "NOTFOUND" OR
     NOT schema STREQUAL "gamebloke.libretro-hle-session/1")
    message(FATAL_ERROR "hle-libretro-session: ${name} report malformed")
  endif()
  set(${out_json} "${output}" PARENT_SCOPE)
endfunction()

file(SHA256 "${FIXTURES}/owned-hle-cpuset.gba" ROM_SHA)
hle_run(hle_pass HLE_PASS --option agb-hle --runs 4)
string(JSON mask GET "${HLE_PASS}" hle mask)
if(NOT mask STREQUAL "0x0000003f")
  message(FATAL_ERROR "hle-libretro-session: mask ${mask}")
endif()
```

`[VERIFIED: tests/gates/libretro_session.cmake:468-484; tests/gates/libretro_session_oracle.cmake:43-65]`; the exact helper shape is `[ASSUMED]`.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `SET_VARIABLES` (v0) only | `SET_CORE_OPTIONS_V2` (v2) with `GET_CORE_OPTIONS_VERSION` fallback | Libretro API v2 | Structured values/defaults/categories; v0 fallback remains valid. |
| `video_frame_ok` delivery-only | Per-run `capture_epoch` + freshness marker | Phase 54 | Distinguishes a fresh complete frame from stale pixels. |
| Adapter never installs HLE | Runtime `gamebloke_hle` option + reset re-apply | Phase 54 | A RetroArch session can run the HLE path without a second module. |
| Golden Sun stop recorded as a narrative | Tracked sanitized `54-REPLAY.md` + hermetic gate | Phase 54 | Private evidence stays local; the public record is checked. |
| RetroArch smoke only | Owner-visible session + record template | Phase 54 | Presentation/playability remain human-gated, not inferred. |

**Deprecated/outdated:**
- `RETRO_ENVIRONMENT_SET_VARIABLES` is deprecated but intentionally retained as the fallback for frontends that do not report v2.
- `--frames` is a netplay option, not `--max-frames`; use `--max-frames` for bounded sessions. `[VERIFIED: .planning/research/v15.0-first-visible-session/STACK.md:142-146]`

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The owner has a permitted macOS host with RetroArch 1.22.2; the managed dev host denies LaunchServices. | Owner-run RetroArch | HLE-25 cannot be completed; it stays `blocking-human`. |
| A2 | Golden Sun under `agb-hle` v2 stops at a named stop; the exact stop is unknown until run. | Golden Sun replay | The record/gate values must be pinned after the run; do not guess. |
| A3 | RetroArch reads `gamebloke_hle` from the `core_options_path` file or the UI. | Owner-run RetroArch | The owner can use the UI fallback; the record captures the actual value. |
| A4 | `core_options_version = "2.0"` is the correct `.info` metadata value. | Standard Stack / Pitfall 8 | A wrong value is metadata-only; the runtime `GET_CORE_OPTIONS_VERSION` gate still works. |
| A5 | The owner can press Right/A manually during the bounded run. | Owner-run RetroArch | If not, use a longer `--max-frames` or the Linux xdotool container; the owner session remains human. |
| A6 | The new input ROM's frame hash changes on A and the disabled variant's does not. | Owned input-proof ROM | If the hash does not change, the marker/input schedule or the ROM's drawing logic must be fixed before claiming input response. |
| A7 | `capture_epoch` increments at the first publish and solves the first-run epoch-0 issue. | Capture epoch | If the increment is placed at the frame boundary instead, run 1 would not be fresh. |
| A8 | The adapter's DEBUG marker is visible to the consumer's log callback. | HLE session consumer | If the frontend supplies no log callback, the automated gate fails visibly; the owner session uses the log file. |
| A9 | The new ci-lane gate can build the owned fixtures without the ARM toolchain. | HLE session consumer/gate | The fixtures are host-generated by `gbl_instruction_image`; if a build dependency is missed, the gate fails with a clear missing-file message. |

## Open Questions (RESOLVED)

All five questions are resolved for planning; none blocks the plan set.

1. **What is the exact Golden Sun stop under `agb-hle` v2?**
   - What we know: Phase 48 under `hle:cpuset` stopped `no-bios-irq` at PC `0x08006866` after `198,573` cycles. v2 enables the IRQ trampoline and the boot state installs a zero handler pointer.
   - Resolution: **RESOLVED — defer to execution.** The stop is unknowable before the run and must not be guessed. Plan 54-05 runs the replay and pins the observed `status`/`stop_reason`/`termination`/`next_stop_cycles`/`frame_state` in `54-REPLAY.md` after observation; the hermetic gate pins those values and the record makes no inference from them.

2. **Does the owner have a permitted macOS host?**
   - What we know: the managed dev host denies LaunchServices; `docs/retroarch-first-use.md` says do not launch or work around it.
   - Resolution: **RESOLVED — keep HLE-25 `blocking-human`.** Plan 54-04 prepares the runbook and record template and leaves the checkpoint blocking-human. No headless or managed-host substitute is used; the owner runs on a permitted host.

3. **Does RetroArch 1.22.2 read a custom `core_options_path` file with `gamebloke_hle`?**
   - What we know: the docs say core options are `key = "value"` in `retroarch-core-options.cfg` or a per-game `.opt`; `prepare-retroarch.py` sets `core_options_path`.
   - Resolution: **RESOLVED — provide both paths.** Plan 54-04's launcher writes the isolated option file and the runbook documents the RetroArch UI fallback (`Settings > Core > Options > HLE services = agb-hle`). `--smoke` treats the `hle-option value=agb-hle` marker as the authority that the adapter read the value, so it does not depend on unverified frontend file handling.

4. **Should the new HLE session gate also run in the asan lane?**
   - What we know: `tests/core.cmake` is included for ci/asan; the existing `libretro.core.identity` is ci-only.
   - Resolution: **RESOLVED — ci-only first.** Plan 54-03 registers `hle.libretro-session` in the `ci` lane; add asan only if it proves a distinct failure class and the inventory cost is justified.

5. **Should the adapter stop copying stale pixels?**
   - What we know: the default `none` path must stay unchanged; the marker distinguishes fresh from stale.
   - Resolution: **RESOLVED — no.** Plan 54-02 keeps `gbl_retro_copy_completed_frame` and the delivery path byte-identical; the `frame-observation` marker and `capture_epoch` are the freshness authority. Revisit only if a later phase needs delivery-level freshness.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| CMake | Build/gates | ✓ | 4.4.3 (min 3.25) | — |
| Ninja | Build | ✓ | 1.13.2 | Makefiles |
| C17 compiler | Adapter/machine/consumer | ✓ | Apple clang 21.0.0 | Lane-pinned GNU/Clang |
| Python | Record gates | ✓ | 3.15.2 (min 3.8) | — |
| `libretro.h` | Adapter/consumer | ✓ | repo HEAD | — |
| RetroArch app | Owner session | ✓ installed, launch denied on managed host | 1.22.2 per STACK | Owner's permitted host; Linux Xvfb/xdotool container (not HLE-25) |
| `retroarch` on PATH | Owner script | ✗ | — | Set `RETROARCH_BIN=/Applications/RetroArch.app/Contents/MacOS/RetroArch` |
| Golden Sun `.gba` | HLE-26 replay | ✓ (local, authorized) | `private/owner-roms/gameplay-test/Golden Sun (USA, Europe).gba` | — |
| ARM toolchain 15.2.1-1.1 | Existing Arkanoid diagnostics gate only | not needed for the new ci gate | — | Existing diagnostics lane |
| Xvfb / xdotool / Mesa | Automated RetroArch input (optional) | ✗ on macOS | — | Owner manual input; pinned Ubuntu container if needed |

**Missing dependencies with no fallback:**
- A permitted RetroArch host is required for HLE-25. The managed host denial is a hard gate; do not bypass it.

**Missing dependencies with fallback:**
- `retroarch` on PATH → use the app-bundle executable path or the owner's installed path.
- Automated Linux input injection → the owner can press keys manually; the container is optional and not an owner-visible session.

## Validation Architecture

> `workflow.nyquist_validation` is `true` in `.planning/config.json`; this section is required.

### Test Framework

| Property | Value |
|----------|-------|
| Framework | CTest + CMake `-P` gate scripts; Python `unittest` for record gates |
| Config file | `CMakePresets.json` (`ci` preset; `tests/inventory/ci.txt`) |
| Quick run command | `ctest --test-dir build/ci -R '^(hle\.libretro-session|hle\.libretro-session-controls|gates\.phase54\.(replay|owner-session)\.unit)$' --output-on-failure` |
| Full suite command | `cmake --workflow --preset ci` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|--------------|
| HLE-23 | v2 option registered; `agb-hle` installs mask; reset re-applies; `none` unchanged | integration | `ctest --test-dir build/ci -R '^hle\.libretro-session$'` | ❌ Wave 0 |
| HLE-23 | Option judge rules can fail | unit (offline) | `ctest --test-dir build/ci -R '^hle\.libretro-session-controls$'` | ❌ Wave 0 |
| HLE-24 | Fresh vs stale frame; no-input vs held-input; input-disabled control | integration | `ctest --test-dir build/ci -R '^hle\.libretro-session$'` | ❌ Wave 0 |
| HLE-24 | Capture epoch/digest sensitivity | unit | `ctest --test-dir build/ci -R '^(bus|determinism)\.'` (existing PPU state tests + new mutation) | ✅ existing, add mutation |
| HLE-25 | Owner session record structure/no-claim | unit (hermetic) | `ctest --test-dir build/ci -R '^gates\.phase54\.owner-session\.unit$'` | ❌ Wave 0 |
| HLE-25 | Human-visible frame/input observation | manual-only | Owner runbook + record | ❌ blocking-human |
| HLE-26 | Replay record sanitized/no-claim | unit (hermetic) | `ctest --test-dir build/ci -R '^gates\.phase54\.replay\.unit$'` | ❌ Wave 0 |
| HLE-26 | Local replay | manual/local | `build/ci/gamebloke-run ... --profile profiles/agb-hle.json` | ✅ runner exists |

### Sampling Rate

- **Per task commit:** `cmake --preset ci && ctest --test-dir build/ci -R '^(hle\.libretro-session|gates\.phase54\.)' --output-on-failure`
- **Per wave merge:** `cmake --workflow --preset ci`
- **Phase gate:** Full ci suite green; the owner session remains `blocking-human`.

### Wave 0 Gaps

- [ ] `include/gamebloke/gamebloke.h` — add `capture_epoch` to `gbl_ppu_timing_state`
- [ ] `src/machine.c` — increment `capture_epoch` in `gbl_ppu_publish_if_complete`; add it to the state digest/mutation test
- [ ] `adapters/libretro/gamebloke_libretro.c` — option registration/read, mask/boot install, reset re-apply, per-run marker
- [ ] `adapters/libretro/gamebloke_libretro.info` — `core_options = "true"`, `core_options_version = "2.0"`
- [ ] `tests/fixtures/instruction_image.c` + `CMakeLists.txt` — `owned-hle-input.gba`, `owned-hle-input-disabled.gba`
- [ ] `tests/libretro_hle_session.c` — new consumer
- [ ] `tests/gates/libretro_hle_session.cmake`, `_oracle.cmake`, `_controls.cmake`
- [ ] `tests/core.cmake` + `tests/inventory/ci.txt` — register the new gate/controls
- [ ] `tests/gates/phase54_replay.py`, `test_phase54_replay.py`
- [ ] `tests/gates/phase54_owner_session.py`, `test_phase54_owner_session.py`
- [ ] `tests/ci_gates.cmake` + `tests/inventory/ci.txt` + `tests/inventory/hygiene.txt` — register the record gates
- [ ] `docs/phase54-owner-session-runbook.md`, `scripts/play-hle-session-local.sh`
- [ ] `54-REPLAY.md`, `54-OWNER-SESSION.md`
- [ ] `docs/verification.md`, `docs/verify.md` — new HLE session report/gates sections
- [ ] Framework install: none (existing CTest/CMake/Python)

### Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Human-visible frame and input response on a permitted host | HLE-25 | Presentation and playability are subjective/authority-bearing; the managed host denies launch | Owner runs `scripts/play-hle-session-local.sh`, holds Right/A, records the marker and screenshot observations in `54-OWNER-SESSION.md`; leave `blocking-human` until confirmed. |
| Golden Sun replay on the owner-authorized local file | HLE-26 | Rights-bearing content cannot run in public CI | Agent runs the local runner command; raw evidence stays in `private/`; only sanitized fields are transcribed to `54-REPLAY.md`. |

## Security Domain

> `security_enforcement` is `true` (ASVS level 1).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | No authentication surface. |
| V3 Session Management | no | No web/session surface. |
| V4 Access Control | yes | Only `RETRO_MEMORY_SYSTEM_RAM` is exported; `SAVE_RAM` is NULL/0; save denial is asserted at the Libretro boundary and by empty task-local save/state directories. |
| V5 Input Validation | yes | Loader length/extent checks; exact `gamebloke_hle` value match; input-script grammar; `string(JSON ... ERROR_VARIABLE)` for reports; record gates refuse private content/overclaims. |
| V6 Cryptography | yes (identity only) | Reuse `runner/sha256.c` for fixture/frame identity; it is not a secret-bearing or FIPS-validated module. No new crypto. |

### Known Threat Patterns for the Libretro/runner stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Malicious/oversized ROM | Tampering | Loader validates length/extents before allocation; bus masks addresses; no new load path. |
| Hostile core-option string | Tampering | Exact `strcmp` against `none`/`agb-hle`; fixed log text; refuse the load on any other non-empty value. |
| Report text injection/eval | Tampering | `string(JSON ... ERROR_VARIABLE)`; never evaluate report text; type-check every field. |
| Private evidence disclosure | Information disclosure | Raw Golden Sun evidence only in ignored `private/`; tracked records omit 64-hex digests and private/home paths; gates scan for forbidden patterns. |
| Save file creation | Tampering / Information disclosure | `.info` declares no saves/savestates; `retro_serialize` false; `SAVE_RAM` NULL/0; task-local saves/states dirs; post-run empty-directory check. |
| Presentation/playability overclaim | Repudiation | Record gates require the no-claim phrases; the owner session is `blocking-human`; the automated report is callback-boundary only. |
| macOS LaunchServices bypass | Elevation of privilege / policy | Do not launch on the managed host; owner-run on a permitted host; detect `kLSNoLaunchPermissionErr` and stop. |
| Inventory/gate bypass | Tampering | Configure-time `gbl_inventory_compare`; sorted rows; offline controls twin proves each judge rule can fail. |

## Sources

### Primary (HIGH confidence)

- `include/gamebloke/gamebloke.h` — HLE mask/boot-state API (1078-1086), mask bits (629-643), boot constants (648-656), capture state (141-145), PPU timing fields (180-206), machine video/iwram (902-947), load API (1198-1199). Read this session.
- `src/machine.c` — capture row/publish (2375-2474), frame boundary (2495-2503), materialize (4154-4178), commit (4279-4310), reset (5908-5914), HLE setters (5957-6001). Read this session.
- `adapters/libretro/gamebloke_libretro.c` — environment (303-329), reset (411-422), run (424-563), copy (237-262), markers (264-280), load (595-629), memory (653-674). Read this session.
- `third_party/libretro/libretro.h` — `GET_VARIABLE` 998, `SET_VARIABLES` 1048, `GET_CORE_OPTIONS_VERSION` 1898, `SET_CORE_OPTIONS_V2` 2389, structs 7960-8370. Read this session.
- `runner/run.c` — provider/mask (476-580), HLE install (2457-2519), phase10 observe (1792-1839). Read this session.
- `runner/result.c` — phase10 JSON (1510-1615), claim/time (1853-1951). Read this session.
- `tests/libretro_session.c` — video callback (512-545), environment (607-626), schedule/report (748-904). Read this session.
- `tests/gates/libretro_session.cmake`, `libretro_session_oracle.cmake`, `libretro_session_controls.cmake` — gate/judge/controls patterns. Read this session.
- `tests/fixtures/instruction_image.c` — Playable 0 (238-426), mailbox (448-477), HLE CpuSet (603-674), main (840-866). Read this session.
- `profiles/agb-hle.json` — profile v2, full provider list, boot state (1-26). Read this session.
- `tests/gates/phase48_replay.py`, `48-REPLAY.md`, `48-01-PLAN.md` — replay record/gate precedent. Read this session.
- `.planning/research/v15.0-first-visible-session/STACK.md`, `PITFALLS.md`, `ARCHITECTURE.md`, `SUMMARY.md` — RetroArch 1.22.2, host policy, CP-10/11/12, MP-14. Read this session.

### Secondary (MEDIUM confidence)

- Libretro core-options sample: `github.com/libretro/libretro-common/blob/master/samples/core_options/example_categories/libretro_core_options.h` — version-gated v2/v1/v0 pattern.
- Libretro docs overrides: `docs.libretro.com/guides/overrides/` — `retroarch-core-options.cfg` / per-game `.opt` locations and load order.
- Libretro core info template: `github.com/libretro/libretro-core-info/blob/master/00_example_libretro.info` — `core_options` / `core_options_version`.
- RetroArch 1.22.2 release: `github.com/libretro/RetroArch/releases/tag/v1.22.2` (2025-11-20).

### Tertiary (LOW confidence)

- None. The owner-host availability and the exact Golden Sun v2 stop are measured/owner-gated, not researched claims.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new dependency; all in-repo tools read directly.
- Architecture: HIGH — adapter/machine/runner seams read directly; the `capture_epoch` design is additive and code-grounded.
- Pitfalls: HIGH — CP-10/11/12/MP-14 are grounded in read code and the project's own research.
- Owner session: MEDIUM — RetroArch 1.22.2 and host policy are from project research/web; the owner's permitted host is unconfirmed.
- Golden Sun replay: MEDIUM — the runner command and schema are verified; the v2 stop is measured in-phase.

**Research date:** 2026-12-10
**Valid until:** 2027-01-09 for the in-repo seams (30 days); re-check the owner host/RetroArch availability within 7 days of the owner session.
