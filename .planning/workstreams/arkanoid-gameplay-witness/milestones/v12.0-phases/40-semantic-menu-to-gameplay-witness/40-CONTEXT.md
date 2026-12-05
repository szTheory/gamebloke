# Phase 40: Semantic Menu-to-Gameplay Witness - Context

**Gathered:** 2026-12-05
**Status:** Ready for planning
**Mode:** autonomous discuss (--auto equivalent); decisions below are the fan-out recommendations. No owner-material question was open.

<domain>
## Phase Boundary

Show, with a source-grounded oracle, that a fixed timed-input schedule moves the patched `rkanoid` homebrew fixture (fast-boot patch, BIOS-none, ROM-only, headless) from the title menu to an in-game state, and that without that input the menu stays. Delivers WIT-01 (source-grounded oracle, or a labelled weaker frame-sequence fallback), WIT-02 (schedule reaches in-game within a cycle bound plus a valid frame), WIT-03 (no-transition control; fresh replay reproduces oracle result and frame digest). Both runs execute in CTest with the oracle as pass/fail. Measurement and stop-reason triage are Phase 41.

</domain>

<decisions>
## Implementation Decisions

### Evidence ceiling (locked)
- The receipt may claim only: on the patched fast-boot build, BIOS-none, headless, from fresh state, schedule S moves the oracle from MENU to IN_GAME by cycle C; the controls stay in MENU; a fresh replay reproduces the oracle result, transition cycle and frame digest.
- It must not claim compatibility, playability, original boot or splash timing, audio, real-time speed, RetroArch or controller behavior, or gameplay correctness beyond the entry state. Say "in-game entry state observed".
- Label the receipt `direct state oracle` or `frame-sequence fallback (weaker)`. Record the patch digest, image digest, profile and host.

### D-01 Oracle observable
- Primary: a guest game-state variable read from RAM, with the symbol and address derived from the pinned source and linker map for this exact image digest (never hardcoded without the digest binding). Corroborate with a second in-game witness (initialised paddle/ball/level variable or nonzero sprite count) and sanity conditions (stop reason ok or budget, valid frame, state inside the enum range).
- Predicate, not equality: MENU on the first sampled frame, IN_GAME afterwards, stable for N consecutive frame-boundary samples. Sample only at frame-completion cycles.
- Rejected: frame hash only (repeats `homebrew.rkanoid.gameplay`); OCR or tile matching (brittle).
- Read path: `gbl_machine_peek` covers IWRAM only. If the variable lives in IWRAM use it. If it lives in EWRAM, VRAM or OAM, add the smallest read-only inspection function with its own unit test; otherwise fall back to the weaker frame-sequence oracle and label it so. Choosing the fallback requires recording why the direct read was not feasible.

### D-02 Source grounding is the first task (spike)
- The pinned source and symbols are NOT on disk (only the lock `tests/fixtures/rkanoid-modern-source.lock`, the patch and a built image). Plan 1 must fetch the pinned files with the existing importer, apply the patch, build with the locked toolchain, and extract the state variable, the menu input handler (which KEYINPUT bit, edge or level, polling loop, debounce) and the start button. Keep any fetched source in scratch and delete it after; nothing but derived facts (symbol names, addresses bound to the image digest, button mask) enters the repo.
- The existing Start (8) / A (1) schedule is NOT assumed to start the game: a prior isolated libretro probe left the image on the menu. The schedule comes from the source's real handler.

### D-03 Schedule
- Defined in cycles (the runner's unit, `--input-script` lines `<cycle> <keymask>`) but generated from frames (1 frame = 280,896 cycles). Hold the press at least 3 frames, press with margin after the first frame and away from the VBlank edge, then release. Bound = several frames above the observed transition; record the observed transition cycle; the bound is a named constant with its rationale.
- Optional cheap jitter variant (press shifted a few thousand cycles) to show the result does not depend on one cycle; defer if it costs more than a few seconds.

### D-04 Controls
- Two controls with the same cycle bound, sample cycles and oracle: A = no input, B = wrong input (a button the menu ignores) held for the same duration. Both must read MENU at every sample.
- Gate negative controls (the gate must fail): wrong state address or expected value; press shortened below one frame or wrong bit; bound one frame short of the observed transition; one corrupted replay input byte or image; and a visible "skipped: toolchain missing" outcome on a host without the ARM toolchain (never a silent pass).

### D-05 Replay and digest policy
- Fresh process and fresh machine per run. The replay must match on: oracle verdict and transition cycle (exact), final cycles and stop reason, the oracle's RAM bytes, the frame digest at the sample cycle, input-timeline sha, image sha.
- Do not pin a frame digest in the repo (it breaks on any unrelated PPU change and a hash only proves repeatability). Pin only the transition-cycle upper bound in the repo; keep digests in the run-to-run comparison and the local receipt.

### D-06 Gate placement and cost
- CTest gate calling the runner or a small C driver (modelled on `tests/benchmarks/phase35_rkanoid.c`, linked to `gamebloke_core`) plus a CMake gate script reusing `homebrew_run` from `tests/gates/homebrew_rkanoid.cmake`. Oracle logic that is Python gets unit tests under the Phase 39 `gates.*` CTest wiring.
- Lane: the diagnostics ARM group (needs the ARM toolchain), inside the existing `GBL_DIAGNOSTIC_GROUP STREQUAL "arm"` block of `tests/diagnostics.cmake`, admitted-stage, Release only. Do NOT reuse the ROM from `homebrew.rkanoid.gameplay` (it lives in a deleted temp dir) and do NOT edit `homebrew_rkanoid.cmake` (the admission-controls mutation test and the phase36 allow-list depend on it): copy its build stanza into a new gate file and reuse `rkanoid_supervise.py` / `rkanoid_import.py` as-is. The rebuild costs about 3 s. Budget: a few seconds per run at ~5 guest FPS; set an explicit TIMEOUT (about 120 s).
- CI cost guard: the arm ctest stage runs about 290 s on hosted macOS against the recalibrated 450 s cap (PR #16). The planner must measure the added ctest seconds locally and record them; if the addition exceeds roughly 30 s, justify it or move it. No new CI job.
- Research corrections (40-RESEARCH.md): the source has no state variable (state is control flow, IWRAM only, no EWRAM); the oracle uses two IWRAM witnesses read with `gbl_machine_peek` (`gBlocks` at 0x030003a8 zero until `InitializeBlocksForLevel`, and the return-address stack word 0x03007EE4), so no inspection API addition and no weaker fallback are needed. The menu input is edge-triggered START (mask 8); hold START from cycle 1,100,000 for 3 frames; sample at `e*280896+197120+264`; first IN_GAME sample epoch 5; bound epoch 8. A missing toolchain is a visible FAIL (`locked-toolchain-missing`), because dedicated diagnostics inventories permit no skips. Two registrations: `homebrew.rkanoid.witness` and `homebrew.rkanoid.witness-controls` (canned transcripts).
- Registration constraints: the inventories under `tests/inventory/` are exact-match pinned (add the new rows in sorted order, `diagnostics-arm.txt`); do NOT edit `CMakeLists.txt`, `tests/gates/contract_case.cmake`, `tests/gates/phase35_benchmark.py`, `tests/gates/phase36_profile.py`. Document the gate in `docs/verification.md`.

### Claude's Discretion
File and function naming, the exact C driver versus runner-flag choice (prefer the driver; avoid touching `runner/main.c` unless unavoidable), unit-test structure, and the receipt field names, within the constraints above.

</decisions>

<code_context>
## Existing Code Insights

- Runner: `gamebloke-run` (`runner/main.c`), cycle-timed `--input-script` (max 256 records, 16 KiB; masks 1=A, 8=START, 16=RIGHT), JSON result with `phase10.frame.state`, `raw_video.sha256`, `phase8.keypad.*`, `claim.input_timeline.sha256`, `time.cycles`, `semantic.state` (absent for rkanoid: it reads the project mailbox, not rkanoid state).
- `homebrew.rkanoid.gameplay` (TIMEOUT 180, `tests/gates/homebrew_rkanoid.cmake`): fixed schedule, 6,096,200-cycle budget, compares frame hashes only; its no-right control still presses START so it is not a no-transition control. Its NOTICE (`tests/fixtures/rkanoid-homebrew-NOTICE.md`) records "no independent title-menu-to-gameplay witness".
- Image sha256 `b04e9232...97b48`, patch sha256 `dab456eb...`, MIT-licensed modern rebuild at pinned `gbadev` commit `b61cb1e8d664...`; upstream archival ROMs excluded.
- Inspection API: `gbl_machine_peek` (IWRAM 0x03000000-0x03007FFF only), `gbl_v1_observe`, `gbl_v1_read_video`; no EWRAM/VRAM/OAM read exists.
- Phase 39 delivered: the `gates.*` CTest wiring, `validate --kind` receipts, fresh-clone `private-evidence-missing` refusal, and the recalibrated hang-detector budgets.

</code_context>

<specifics>
## Specific Ideas

- Say "in-game entry state observed", never "gameplay verified".

</specifics>

<deferred>
## Deferred Ideas

- Matched Release measurement of the in-game workload and stop-reason triage: Phase 41.
- Exposing EWRAM/VRAM/OAM broadly as a public inspection API: only the smallest read-only addition justified by the oracle, otherwise a later phase.
- A pinned frame-digest regression gate: rejected for now (repeatability only).

</deferred>
