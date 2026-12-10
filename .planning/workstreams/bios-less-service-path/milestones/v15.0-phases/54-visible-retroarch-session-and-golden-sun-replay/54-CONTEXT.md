# Phase 54: Visible RetroArch Session and Golden Sun Replay - Context

**Gathered:** 2026-12-10
**Status:** Ready for planning

<domain>
## Phase Boundary

The Libretro adapter gains a runtime `gamebloke_hle` core option (`none` default,
`agb-hle`), installs the HLE mask after load, and re-applies the mask and boot
state after every reset. A per-run frame epoch and capture-completeness
observation distinguish a fresh valid 160-row frame from stale pixels, and a
no-input control plus a held-input session prove a guest-visible input response.
An owner-run RetroArch session on a permitted macOS host records the
human-visible result, with presentation and playability left `blocking-human`.
A local/private Golden Sun replay under `agb-hle` records loader admission, the
next stop, frame validity, save access, and presentation separately. This phase
makes no compatibility, accuracy, playability, real-time, or presentation claim.

</domain>

<decisions>
## Implementation Decisions

### Core option and install seam
- Implement the Libretro core-options API as v2 (`RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2`) with a v1 (`SET_VARIABLES`) fallback for frontends that do not report v2; the option key/values are fixed as `gamebloke_hle` = `none` (default) | `agb-hle`. — **Reversibility:** costly — the option key and accepted values are the frontend-facing contract, and `.info` `core_options = "true"` advertises it.
- Empty or unset `gamebloke_hle` means `none`; any other non-empty value refuses `retro_load_game` with a logged stable reason, so an HLE session never silently runs mask-0. — **Reversibility:** costly — a silent downgrade would make a misconfigured session look like a normal mask-0 run.
- Install the mask in `retro_load_game` after `gbl_load_rom`, and re-apply the mask and project-selected boot state in `retro_reset` from the cached selection; the default `none` path stays byte-identical.

### Fresh frame and input proof
- Add a monotonic per-run frame epoch and capture-completeness observation to the machine/PPU and surface it through the adapter; a run is fresh only when a complete 160-row capture was produced in that run, not merely when a video callback fired.
- Prove input response with an owned synthetic ROM that writes a mailbox value when the held input is sampled; assert the mailbox and frame-hash change against a no-input control.
- Add a new HLE session consumer and gate; leave the existing Arkanoid `libretro_session` lane unchanged.

### Owner-run session
- Prepare an owner runbook and a record template; the owner runs RetroArch 1.22.2 on their permitted macOS machine. Leave HLE-25 `blocking-human`; do not claim presentation or playability from the automated lane.
- The runbook covers: isolated config, `gamebloke_hle=agb-hle`, fresh 160-row frame, no-input vs held-input comparison, save denial (no `.srm`/savestate), exact host/build/core-option, and separate presentation observations.
- Do not commit an owner screenshot or any commercial-content artifact; owned synthetic content only.

### Golden Sun replay
- Run the local/private Golden Sun replay under `agb-hle` v2, record loader admission, the next stop, frame validity, save access, and presentation separately in a tracked `54-REPLAY.md`; raw JSON/trace stays in ignored `private/`.
- Omit the ROM digest from the tracked record; make no compatibility, accuracy, or playability claim.

### Decided autonomously
- [Install seam] Q: "Where is the HLE mask installed and re-applied?" → Selected: "In `retro_load_game` after ROM load, and again in `retro_reset` from the cached selection" — cheap to undo: adapter-local.
- [Option read] Q: "Read the option once or per load?" → Selected: "Read at each `retro_load_game`; cache the selected mask for reset" — cheap to undo: adapter-local.
- [Frame epoch] Q: "Where does the per-run frame epoch live?" → Selected: "A monotonic capture epoch in the machine/PPU, surfaced to the adapter; the adapter records start/end epoch per run" — cheap to undo: additive field.
- [Input proof] Q: "How is guest-visible input proven?" → Selected: "Owned synthetic ROM writes a mailbox value when the held input is sampled; assert mailbox + frame-hash change with a no-input control" — cheap to undo: test-only.
- [Test surface] Q: "New consumer or extend `libretro_session`?" → Selected: "New HLE session consumer and gate; leave the Arkanoid session lane unchanged" — cheap to undo: test-only.
- [Replay record] Q: "How is the Golden Sun replay recorded?" → Selected: "Tracked `54-REPLAY.md` with no ROM digest; raw JSON/trace stays in ignored `private/`" — cheap to undo: docs-only.
- [Owner artifact] Q: "Commit a screenshot of the owner session?" → Selected: "No — owned synthetic content only; owner/GS artifacts stay local" — cheap to undo: docs-only.

### Claude's Discretion
- Exact core-option label and description text, the frame-epoch field name, the HLE session report schema version, the runbook file name, and the replay gate selector name, following existing conventions.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `adapters/libretro/gamebloke_libretro.c`: `retro_load_game` (595), `retro_reset` (411), `retro_run` (424), `gbl_retro_copy_completed_frame` (237), and the `video-delivery` / `complete-frame` markers (264).
- `include/gamebloke/gamebloke.h`: `gbl_machine_set_hle_services`, `gbl_machine_apply_hle_boot_state`, `GBL_HLE_SERVICE_MASK_ALL`, and the boot-state constants.
- `tests/libretro_session.c`: existing session consumer with per-run frame shape/hash, press/hold schedule, and JSON report.
- `tests/gates/libretro_session.cmake`, `libretro_session_controls.cmake`, `libretro_session_oracle.cmake`: gate patterns.
- `adapters/libretro/gamebloke_libretro.info`: `core_options = "false"` must become `"true"`.
- `private/phase48-golden-sun/result.json` and `48-REPLAY.md`: replay record shape.

### Established Patterns
- Every HLE branch is gated on the mask so mask 0 stays byte-identical.
- Named terminal stops; a refusal writes nothing.
- One canonical local lane: `cmake --workflow --preset ci`.
- The evidence ceiling stays explicit; no claim beyond the measured build/host.

### Integration Points
- Libretro adapter → machine HLE mask/boot state → runner-equivalent behavior.
- Session consumer → report → gate; owner session → runbook/record → `blocking-human`.
- Golden Sun replay → tracked record + ignored raw evidence.

</code_context>

<specifics>
## Specific Ideas

- `.planning/research/v15.0-first-visible-session/STACK.md` is authoritative for RetroArch 1.22.2, the `--max-frames` options, the Xvfb/xdotool lane, and the owner host policy.
- `.planning/research/v15.0-first-visible-session/PITFALLS.md` CP-10, CP-11, CP-12, and MP-14 are this phase's anti-patterns.
- Phase 48's `48-REPLAY.md` is the replay record precedent.

</specifics>

<deferred>
## Deferred Ideas

- Real-time target and presentation qualification (owner gate).
- Any screenshot or commercial-content artifact in the repository.
- RetroArch in public CI, core registration/buildbot submission, and save/BIOS access.

</deferred>
