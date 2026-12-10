---
phase: 54-visible-retroarch-session-and-golden-sun-replay
verified: 2026-12-10T19:43:11Z
status: human_needed
score: 11/12 must-haves verified
covered_files:
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-01-PLAN.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-01-SUMMARY.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-02-PLAN.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-02-SUMMARY.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-03-PLAN.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-03-SUMMARY.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-04-PLAN.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-04-SUMMARY.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-05-PLAN.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-05-SUMMARY.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-06-PLAN.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-06-SUMMARY.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-OWNER-SESSION.md
  - .planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-REPLAY.md
  - CMakeLists.txt
  - adapters/libretro/gamebloke_libretro.c
  - adapters/libretro/gamebloke_libretro.info
  - contracts/hle-evidence.json
  - docs/phase54-owner-session-runbook.md
  - docs/verification.md
  - docs/verify.md
  - include/gamebloke/gamebloke.h
  - scripts/play-hle-session-local.sh
  - src/cpu.c
  - src/machine.c
  - tests/ci_gates.cmake
  - tests/core.cmake
  - tests/determinism_test.c
  - tests/fixtures/instruction_image.c
  - tests/gates/libretro_hle_session.cmake
  - tests/gates/libretro_hle_session_controls.cmake
  - tests/gates/libretro_hle_session_oracle.cmake
  - tests/gates/phase54_owner_session.py
  - tests/gates/phase54_replay.py
  - tests/gates/test_phase54_owner_session.py
  - tests/gates/test_phase54_replay.py
  - tests/inventory/ci.txt
  - tests/inventory/hygiene.txt
  - tests/libretro_hle_session.c
  - tests/state_check.h
covered_digest: "v4:sha256:1e7583291180e6716444460d226715b92eca7b3c18868373448a277192d14623"
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "On a permitted macOS host with RetroArch 1.22.2, build the `local-playable0` tree, run `sh scripts/play-hle-session-local.sh --check` and `--smoke`, then launch interactively with no input and again holding A (and Right). Fill `host`, `retroarch_version`, `core_version`, `frame_observation`, `input_response`, `save_evidence`, and `presentation` in `54-OWNER-SESSION.md` and set `status: observed`."
    expected: "The log contains `Gamebloke local BIOS-free .gba content loaded`, `Gamebloke marker hle-option value=agb-hle mask=0x0000003f boot_state=applied`, and at least one `Gamebloke marker frame-observation ... capture_state=2 captured_rows=160 fresh=1`; `saves/` and `states/` stay empty; the held-input marker visibly differs from the no-input marker; `presentation_claim` stays `blocking-human` and `playability`/`real_time` stay `not-claimed`."
    why_human: "Presentation and playability are subjective, authority-bearing judgments. The managed macOS host denies LaunchServices, so the agent must not launch RetroArch or bypass host policy; only the owner can record what a human saw on a permitted host."
---

# Phase 54: Visible RetroArch Session and Golden Sun Replay — Verification Report

**Phase Goal:** The Libretro adapter can install the HLE mask at runtime, a fresh valid frame and a guest-visible input response are proven rather than assumed, and an owner-run RetroArch session records the human-visible result — with presentation and playability left `blocking-human` and the Golden Sun replay kept local/private.
**Verified:** 2026-12-10T19:43:11Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | The adapter exposes `gamebloke_hle` (`none` default, `agb-hle`) as v2 with a `SET_VARIABLES` v0 fallback, installs the mask after load, re-applies mask + boot state after every reset, and leaves the `none` delivery path unchanged. | ✓ VERIFIED | `adapters/libretro/gamebloke_libretro.c:70-136,399,486-506,721-751`; `.info:18-19`; `hle.libretro-session` `hle-pass`/`hle-reset`/`mask0`/`fallback-v0`/`invalid-option` all PASS. `gbl_retro_copy_completed_frame`/`gbl_retro_record_video_delivery` have no diff. |
| 2 | `capture_epoch` counts published complete 160-row captures, increments once per INCOMPLETE/INVALID → VALID transition, is zero on fresh state/reset, and participates in equality and both digests. | ✓ VERIFIED | `include/gamebloke/gamebloke.h:187`; `src/machine.c:2465-2469`; `tests/state_check.h:100,827,1015`; `tests/determinism_test.c:4660,4894,5093,5527`; determinism/phase10/phase13/cpu.hle tests pass. |
| 3 | A per-run `frame-observation` marker distinguishes a fresh valid 160-row capture from retained pixels (`fresh` = `end_epoch > start_epoch && capture_state == VALID && captured_rows == 160`). | ✓ VERIFIED | `adapters/libretro/gamebloke_libretro.c:532,629-642`; gate `stale` and `epoch` scenarios PASS (runs 6-12 retained but not fresh). |
| 4 | No-input vs A-held proves a guest-visible input response (raw KEYINPUT and final frame hash differ), while the input-disabled control keeps the same frame hash. | ✓ VERIFIED | `tests/fixtures/instruction_image.c:262-266,342-368,897-914`; `tests/gates/libretro_hle_session.cmake:274-307`; `input-none`/`input-held`/`input-disabled-*` PASS. |
| 5 | Any other non-empty `gamebloke_hle` value refuses the load with the fixed text and no loaded state; a v0 frontend registers through `SET_VARIABLES`. | ✓ VERIFIED | `adapters/libretro/gamebloke_libretro.c:117-136,722-731`; `invalid-option` and `fallback-v0` PASS. |
| 6 | Every judge rule is proven able to fail with its exact stable reason by the offline controls twin. | ✓ VERIFIED | `ctest -R '^hle\.libretro-session-controls$'` reports `cases=58 all-ok`; includes the seven `session_epoch_verdict` reasons. |
| 7 | The owner launcher refuses when `CI` is set, detects LaunchServices denials, writes an isolated config with `core_options_path` = `agb-hle`, checks content-loaded/hle-option/fresh markers and empty save/state dirs, and the runbook documents it. | ✓ VERIFIED | `scripts/play-hle-session-local.sh` (`--check` exit 0 with `--config=`/`-L`/`--log-file=`; `CI=1` exit 2); `docs/phase54-owner-session-runbook.md`. |
| 8 | The owner record template and hermetic gate accept the unfilled `blocking-human` template and reject presentation/playability/real-time overclaims, 64-hex digests, private/home paths, BIOS/save filenames, and C0 controls; registered in ci+hygiene and both inventories. | ✓ VERIFIED | `54-OWNER-SESSION.md`; `tests/gates/phase54_owner_session.py`; 30 unit tests pass; `tests/ci_gates.cmake:91-95`; both inventory rows. |
| 9 | An owner-run RetroArch session records a fresh valid frame and input response on a permitted host; presentation and playability are not claimed from the automated proof. | ⚠️ PENDING HUMAN (not passed) | `54-OWNER-SESSION.md` is still `status: blocking-human` with `<owner fills>` placeholders. The automated lane proves machine behavior only; no human-visible observation exists. See Human Verification. |
| 10 | The local/private Golden Sun replay under `agb-hle` v2 records loader admission, the observed stop, frame validity, save access, and presentation separately; raw evidence stays ignored; no digest/private path; no compatibility/accuracy/playability claim. | ✓ VERIFIED | `private/phase54-golden-sun/result.json` (ignored) reports `ran=true`, `HARNESS_FAIL`/`cpu-time-refused`/`harness-failure`, frame `valid/none/epoch 2`, full six-service provider list, 759,909 cycles; `54-REPLAY.md` matches; gate `gates.phase54.replay.unit` passes. A fresh verification re-run reproduced the same termination and 759,909 cycles. |
| 11 | The replay gate is hermetic (ordered keys, fixed/observed values, required phrases, forbidden patterns) and registered in ci+hygiene and both inventories, with mutation coverage for every rule. | ✓ VERIFIED | `tests/gates/phase54_replay.py`; 36 unit tests pass; `tests/ci_gates.cmake:79-83`; both inventory rows. |
| 12 | The HLE session report and gate-wiring docs exist and are machine-checked for their ceiling, required fragments, and registration parity. | ✓ VERIFIED | `docs/verification.md:904`; `docs/verify.md:669`; `tests/gates/libretro_hle_session_controls.cmake:323-449`; `hle.libretro-session-controls` PASS. |

**Score:** 11/12 truths verified (0 present-but-behavior-unverified; 1 pending human)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `include/gamebloke/gamebloke.h` | `uint64_t capture_epoch` in `gbl_ppu_timing_state` | ✓ VERIFIED | Field after `frame_epoch` with publish-count comment. |
| `src/machine.c` | one-increment-per-publish transition | ✓ VERIFIED | Guarded increment at 2465-2469; commit at 4310. |
| `src/cpu.c` | preview/machine guard includes `capture_epoch` | ✓ VERIFIED | `src/cpu.c:5225` (WR-02 fix). |
| `tests/state_check.h` | equality + both digests include the field | ✓ VERIFIED | Lines 100, 827, 1015. |
| `tests/determinism_test.c` | mutation + reset/frame-end assertions | ✓ VERIFIED | Lines 4660, 4894, 5093, 5527. |
| `adapters/libretro/gamebloke_libretro.c` | option registration/read, install, reset re-apply, markers | ✓ VERIFIED | All three markers and cached-mask lifecycle present. |
| `adapters/libretro/gamebloke_libretro.info` | `core_options="true"`, `core_options_version="2.0"` | ✓ VERIFIED | `savestate`/`libretro_saves`/`needs_fullpath`/`is_experimental` unchanged. |
| `tests/fixtures/instruction_image.c` | boot-SP parameter and two HLE input fixtures | ✓ VERIFIED | 5-arg wrapper preserves existing digests. |
| `tests/libretro_hle_session.c` | consumer + schema-1 report | ✓ VERIFIED | dlopen, v2/v0 env, system RAM, frame hashing, JSON. |
| `tests/gates/libretro_hle_session*.cmake` | gate, judge, controls twin | ✓ VERIFIED | 13 scenarios PASS; `cases=58 all-ok`. |
| `scripts/play-hle-session-local.sh` | owner launcher `--check`/`--smoke` | ✓ VERIFIED | CI refusal, LaunchServices detection, isolated config. |
| `docs/phase54-owner-session-runbook.md` | owner runbook and ceiling | ✓ VERIFIED | No forbidden overclaim phrases. |
| `54-OWNER-SESSION.md` | `gamebloke.phase54-owner-session/1` template | ✓ VERIFIED (template) | `status: blocking-human`; owner fields unfilled by design. |
| `tests/gates/phase54_owner_session.py` | hermetic owner-record gate | ✓ VERIFIED | 30 unit tests pass. |
| `54-REPLAY.md` | `gamebloke.phase54-replay/1` sanitized record | ✓ VERIFIED | Matches raw result; `rom_digest: omitted`. |
| `tests/gates/phase54_replay.py` | hermetic replay gate | ✓ VERIFIED | 36 unit tests pass. |
| `docs/verification.md`, `docs/verify.md` | machine-checked HLE sections | ✓ VERIFIED | Ceiling sentence present; registration parity passes. |
| `contracts/hle-evidence.json` | registers `hle.libretro-session` | ✓ VERIFIED | `gates.hle.evidence.unit` passes. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `src/machine.c` | `include/gamebloke/gamebloke.h` | increment + `machine->ppu = preview->ppu` | WIRED | Include at line 1; increment 2467; commit 4310. |
| `tests/determinism_test.c` | `tests/state_check.h` | `gbl_test_time_preview_equal` compares `capture_epoch` | WIRED | Include at line 4; mutation at 4894 detected; tests pass. |
| `adapters/libretro/gamebloke_libretro.c` | `include/gamebloke/gamebloke.h` | `gbl_machine_set_hle_services` + `gbl_machine_apply_hle_boot_state` | WIRED | Calls at 490-500 and 733-744; include at line 1. |
| `adapters/libretro/gamebloke_libretro.c` | `include/gamebloke/gamebloke.h` | frame-observation reads `ppu.capture_epoch`/`capture_state`/`captured_rows` | WIRED | Lines 629-642. |
| `gamebloke_libretro.info` | `retro_set_environment` | `core_options` metadata advertises registered option | WIRED | `.info:18-19`; registration at 399. |
| `tests/gates/libretro_hle_session.cmake` | `tests/libretro_hle_session.c` | executes consumer, reads JSON via `string(JSON ... ERROR_VARIABLE)` | WIRED | `execute_process` at 45; JSON reads at 53/70. |
| `tests/libretro_hle_session.c` | `adapters/libretro/gamebloke_libretro.c` | dlopen + markers | WIRED | `dlopen` 808; marker parse 373-391. |
| `tests/libretro_hle_session.c` | `tests/fixtures/instruction_image.c` | loads owned fixtures by SHA-256 | WIRED | SHA check 802; fixtures generated and used by the gate. |
| `scripts/play-hle-session-local.sh` | `adapters/libretro/gamebloke_libretro.c` | smoke waits for content-loaded/hle-option/frame-observation markers | WIRED | Lines 198-204. |
| `tests/gates/phase54_owner_session.py` | `54-OWNER-SESSION.md` | ordered frontmatter and fixed values | WIRED | Gate passes on the real record. |
| `tests/gates/phase54_replay.py` | `54-REPLAY.md` | ordered frontmatter, fixed/observed values | WIRED | Gate passes on the real record. |
| `54-REPLAY.md` | `private/phase54-golden-sun/result.json` | sanitized transcription | WIRED | Field-by-field match against the raw JSON. |

> Note: `gsd-tools query verify.key-links` reported `Target not referenced in source` for these links because its heuristic looks for the literal target filename string. Manual inspection of includes, calls, `dlopen`, and marker parsing confirms every link is wired; the behavioral gates that exercise the links pass.

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| adapter `frame-observation` marker | `ppu.capture_epoch`, `capture_state`, `captured_rows` | live machine PPU after each run | Yes — gate `epoch`/`stale` observe real transition/retention | ✓ FLOWING |
| `libretro_hle_session` report | mailbox words, frame SHA-256, marker fields | `RETRO_MEMORY_SYSTEM_RAM` of the dlopened core; real delivered frames | Yes — gate asserts key/state/case/hash from the running module | ✓ FLOWING |
| `54-REPLAY.md` observations | loader admission, termination, frame, save, presentation | measured local runner `result.json` | Yes — matches the raw JSON and re-run | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Phase-54 gates (session, controls, owner, replay) | `ctest --test-dir build/ci -R '^(hle\.libretro-session|hle\.libretro-session-controls|gates\.phase54\.owner-session\.unit|gates\.phase54\.replay\.unit)$'` | 4/4 passed (session 2.87 s) | ✓ PASS |
| All HLE session scenarios | `ctest -R '^hle\.libretro-session$' -V` | `hle-pass`, `hle-reset`, `mask0`, `invalid-option`, `fallback-v0`, `stale`, `epoch`, `boot-sp-agb`, `boot-sp-none`, `input-none`, `input-held`, `input-disabled-none`, `input-disabled-held` all PASS; 3 negative controls failed as expected | ✓ PASS |
| Controls twin rule coverage | `ctest -R '^hle\.libretro-session-controls$' -V` | `cases=58 all-ok` | ✓ PASS |
| capture_epoch determinism | `ctest -R '^(determinism\.phase10|determinism\.phase10\.controls|determinism\.phase13|determinism\.phase13\.controls|cpu\.hle\.determinism)$'` | 27/27 passed | ✓ PASS |
| Supporting identity/package/hygiene/evidence | `ctest -R '^(libretro\.core\.identity|libretro\.package\.layout|hygiene\.tree|gates\.hle\.evidence\.unit)$'` | 4/4 passed | ✓ PASS |
| Launcher `--check` | `sh scripts/play-hle-session-local.sh --check` | exit 0; prints `--config=`, `-L`, `--log-file=`, option file, UI fallback | ✓ PASS |
| Launcher CI refusal | `CI=1 sh scripts/play-hle-session-local.sh --check` | exit 2, "refused because CI is set" | ✓ PASS |
| Replay reproducibility | fresh runner invocation to a temp dir (same ROM/profile/cycles) | reproduced `HARNESS_FAIL`/`cpu-time-refused` at 759,909 cycles, frame `valid/none/epoch 2` | ✓ PASS |
| Owner `--smoke` | not run | launches RetroArch; only the owner may run it on a permitted host | ? SKIP (human) |

### Probe Execution

N/A — no `scripts/*/tests/probe-*.sh` probes are declared or implied; this phase's runnable evidence is the CTest/CMake gate lane exercised above.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| HLE-23 | 54-02, 54-03, 54-06 | `gamebloke_hle` core option, install after load, re-apply after reset, `none` unchanged | ✓ SATISFIED | Adapter code + `hle-pass`/`hle-reset`/`mask0`/`fallback-v0`/`invalid-option`; `.info` metadata; docs. |
| HLE-24 | 54-01, 54-02, 54-03, 54-06 | Per-run frame epoch + capture completeness; no-input control + held-input proof | ✓ SATISFIED | `capture_epoch` + determinism tests; `frame-observation`; `epoch`/`stale`/`input-*` scenarios; docs. |
| HLE-25 | 54-04, 54-06 | Owner-run RetroArch session records fresh frame + input response; presentation/playability `blocking-human` | ⚠️ PENDING HUMAN | Gate/launcher/runbook/template landed and pass; the owner session was not run (`status: blocking-human`). REQUIREMENTS.md still marks HLE-25 `[ ]` / Pending — honest. |
| HLE-26 | 54-05, 54-06 | Local/private Golden Sun replay records loader admission, next stop, frame validity, save access, presentation separately; no claim | ✓ SATISFIED | `54-REPLAY.md` + raw ignored `result.json`; record pins the measured harness termination at 759,909 cycles and `next_stop_pc: not-recorded` (no guest stop was observed; no stop inferred); gate passes. |

No orphaned requirements: REQUIREMENTS.md maps only HLE-23..26 to Phase 54, and every ID is claimed by at least one plan.

### Test Quality Audit

| Test File | Linked Req | Active | Skipped | Circular | Assertion Level | Verdict |
|-----------|-----------|--------|---------|----------|-----------------|---------|
| `tests/gates/libretro_hle_session.cmake` | HLE-23/24 | 13 scenarios + 3 controls | 0 | No | Behavioral (markers, mailbox, frame hashes, reset) | ✓ Adequate |
| `tests/gates/libretro_hle_session_controls.cmake` | HLE-23/24 | 58 cases | 0 | No | Rule-level (exact reason per mutation) | ✓ Adequate |
| `tests/gates/test_phase54_owner_session.py` | HLE-25 | 30 | 0 | No | Value/behavioral (overclaim + forbidden patterns) | ✓ Adequate |
| `tests/gates/test_phase54_replay.py` | HLE-26 | 36 | 0 | No | Value/behavioral (per-field mutation) | ✓ Adequate |
| `tests/determinism_test.c` (phase 10/13) | HLE-24 | selected suite | 0 | No | Behavioral (state transition + mutation) | ✓ Adequate |

**Disabled tests on requirements:** 0
**Circular patterns detected:** 0 (the controls twin builds synthetic reports; expected values are not generated by the system under test)
**Insufficient assertions:** 0

### Decision Coverage

`gsd_run query check.decision-coverage-verify` reported `skipped: true`, reason `no trackable decisions` (CONTEXT.md has no trackable `<decisions>` entries). No decision-coverage count to report.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| — | — | No `TBD`/`FIXME`/`XXX`, no placeholder/empty-implementation stubs in phase-modified code | ℹ️ Info | None |

Review disposition: iteration-2 `54-REVIEW.md` left one Warning (WR-01, now fixed in `54-REVIEW-FIX.md` via a committed epoch negative control, `cases=58 all-ok`) and six Info items. IN-02 (`frame_epoch` wording), IN-03 (unused `frames_delivered` counter), and IN-05 (commercial ROM filename in `54-REPLAY.md`) remain recorded Info items; none is a must-have failure. IN-05 is an owner-policy question, and the filename is the plan's explicit fixed `rom_file` value with no ROM bytes or digest committed.

### Human Verification Required

#### 1. Owner RetroArch session (HLE-25)

**Test:** On a permitted macOS host with RetroArch 1.22.2, from the repo root:
1. `cmake -S . -B build/hle-session -DGBL_LANE=local-playable0 -DCMAKE_BUILD_TYPE=Release`
2. `cmake --build build/hle-session --target gamebloke_libretro gbl_instruction_image gbl_owned_instruction_images`
3. `sh scripts/play-hle-session-local.sh --check`, then `sh scripts/play-hle-session-local.sh --smoke`.
4. Launch interactively with no input, then holding A (and Right).
5. Fill the owner fields in `54-OWNER-SESSION.md` and set `status: observed`.

**Expected:** The log contains `Gamebloke local BIOS-free .gba content loaded`, `Gamebloke marker hle-option value=agb-hle mask=0x0000003f boot_state=applied`, and at least one `Gamebloke marker frame-observation ... capture_state=2 captured_rows=160 fresh=1`; `saves/` and `states/` stay empty; the held-input marker visibly differs; `presentation_claim` stays `blocking-human`, `playability`/`real_time` stay `not-claimed`, `claims` stays `none`. `gates.phase54.owner-session.unit` must still pass with `status: observed`.

**Why human:** Presentation and playability are subjective, authority-bearing judgments. The managed macOS host denies LaunchServices, so the agent must not launch RetroArch or bypass host policy; only the owner can record what a human saw on a permitted host. This is an intentional `blocking-human` gate, not an automated-lane gap.

### Gaps Summary

No code gaps: every machine-checkable must-have is implemented, wired, data-flowing, and exercised by a passing gate. The single unmet item is the owner's human-visible session (HLE-25), which is intentionally `blocking-human` and remains pending in `REQUIREMENTS.md`. The Golden Sun replay is honestly recorded: it reached loader admission and a valid frame but terminated in the harness at a pre-existing modeled DMA-destination refusal (`cpu-time-refused`, 759,909 cycles); the record states `next_stop_pc: not-recorded` and does not infer a guest stop. A fresh verification re-run reproduced the same termination and cycle count. Presentation and playability are not claimed from the automated lane.

---

_Verified: 2026-12-10T19:43:11Z_
_Verifier: Claude (gsd-verifier)_
