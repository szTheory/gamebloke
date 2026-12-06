# Phase 42: Libretro Session Instrumentation - Context

**Gathered:** 2026-12-05
**Status:** Ready for planning

<domain>
## Phase Boundary

A headless Libretro consumer loads the built `gamebloke_libretro` core, runs the patched Arkanoid fixture through `retro_run`, and prints one JSON session report: real-time ratio, frames delivered, duplicate-frame count, audio frames produced against consumed, and queue underrun/overrun counters. A validator checks that JSON against the Phase 40 IN_GAME oracle and fails a throttled or stalled control. Docs state what the core does when slower than real time. No playability, audible-output, or frontend-qualification claim.

</domain>

<decisions>
## Implementation Decisions

### Decided autonomously
- [Consumer] Q: "Extend tests/libretro_frontend_test.c or add a new consumer?" → Selected: "New small consumer under tests/ reusing the dlopen pattern; the existing 1970-line test keeps its subcommands" — a new file is deletable without touching existing gates
- [Consumer] Q: "How does the consumer observe real time?" → Selected: "Monotonic host clock around retro_run calls; ratio = guest seconds (frames x 280896 cycles / 16777216 Hz) over wall seconds" — host observation reported as measurement, never as a gate threshold
- [Report] Q: "JSON shape?" → Selected: "One JSON object (a schema_version string plus nested build, fixture, profile, schedule, deterministic and observation sections; amended 2026-12-05, replaces the earlier one-flat-object wording) with deterministic guest facts kept apart from host-clock observations" — internal to the repo, the validator and consumer change together
- [Report] Q: "How are duplicate frames detected?" → Selected: "Consumer compares video-refresh frame hashes and the frame pointer NULL (dupe) callback signal separately and reports both" — read-only observation
- [Audio] Q: "Where do audio counters come from?" → Selected: "Consumer counts samples passed to audio_sample_batch; core-side produced/queue counters are read only if the adapter already exposes them, else produced is derived from frames x samples per frame and flagged derived" — avoids an adapter API change in this phase
- [Validator] Q: "Validator language and oracle reuse?" → Selected: "CMake script reusing tests/gates/rkanoid_witness_oracle.cmake constants, matching the existing gate style; no new Python" — consistent with sibling gates
- [Validator] Q: "How is IN_GAME reached in the session?" → Selected: "Consumer applies the Phase 40 START press schedule through retro_input_poll/input_state and the validator requires IN_GAME evidence from the session report's guest facts, not from video bytes alone" — separates guest progress from presentation
- [Control] Q: "Throttled or stalled control?" → Selected: "Stalled control withholds the START press (stays MENU) and a throttled control injects a fixed per-frame sleep; both must fail the validator" — deterministic, no network or timing threshold on the passing run
- [CI] Q: "Which lane and speed gating?" → Selected: "Same lane as homebrew.rkanoid.gameplay (needs the ARM-built fixture); ratio is recorded, never thresholded (PROF-04, hosted variance unknown)" — a lane move is a CMake edit
- [Docs] Q: "Where do slow-core semantics go?" -> Selected (amended 2026-12-05 by [O] below): "docs/verification.md and docs/verify.md sections describing: core runs frames as fast as the host calls retro_run, no internal pacing, audio queue behavior as measured" - docs only, reversible; docs/retroarch-first-use.md is NOT edited (it stays pinned), replacing the earlier placement in that guide
- [Research amendment 2026-12-05] Q: "Adapter exposes no memory, so how does the consumer read guest facts?" -> Selected: "Add a read-only retro_get_memory_data/size for RETRO_MEMORY_SYSTEM_RAM returning IWRAM; every other memory id stays NULL/0 (no save access)" - small read-only export, removable in one commit
- [Research amendment] Q: "Oracle transition judge reuse?" -> Selected: "Reuse oracle constants and witness_classify_sample; write a run-index transition judge because Libretro does not expose master cycles" - validator-local
- [Research amendment] Q: "Throttled control without an absolute speed threshold?" -> Selected: "Proportional throttle (sleep K=3x measured retro_run time); validator rule is self-relative core_duty_permille >= 500; absolute ratio stays unthresholded" - validator-local, PROF-04 respected
- [Research amendment] Q: "Audio underrun/overrun semantics for a push core?" -> Selected: "Consumer-defined, reported as derived or lower-bound: overrun when offered equals the 8192-frame queue, underrun when offered is below nominal 548" - documented as derived in the report and docs
- [Research amendment] Q: "Guest-cycle formula?" -> Selected: "197120 + (frames-1) x 280896 because the first run is a short frame" - reporting formula only
- [Research amendment, revised 2026-12-05] Q: "Is capture_state derivable through Libretro?" -> Selected: "Report video_frame_ok = 1 only when that run delivered a non-NULL 240x160 pitch-960 video callback and no ERROR-level core log was seen in that run, else 0; the validator maps 1 to the oracle capture_state value 2 and 0 to 0. This is delivery of a frame, not capture completeness: the adapter delivers stale pixels when capture is incomplete, so per-run capture completeness is NOT observed and docs say so (the PPU state itself is not read either)" - report-only, reversible (research assumption A2 accepted; field renamed from capture_state_derived so its name does not claim more than it observes)
- [O] Owner decision 2026-12-05 (recorded through AskUserQuestion): "Narrow the guard" -> add ONLY adapters/libretro/gamebloke_libretro.c to LIVE_UNCHECKED in tests/gates/phase37_arm.py (with unit tests and mutation control), accepting that the local fast route no longer attests that one file; docs/retroarch-first-use.md stays pinned and UNTOUCHED, so the slow-core section moves into docs/verification.md and docs/verify.md. Precedent: 38-CONTEXT D-01 (AGENTS.md) and 39-01-PLAN (tests/inventory/ci.txt). 38-CONTEXT D-01's "do NOT exclude docs/*" concern is not engaged because no docs file is excluded. 38-CONTEXT D-02 (measure-cost copies live owner files) is a known gap that this phase notes and does not expand into.
- [Research amendment] Q: "Are consumer-defined underrun and overrun acceptable for SESS-02?" -> Selected: "Yes: overrun_runs counts runs where offered equals the 8192-frame queue (plus the one-shot warning flag) and underrun_runs counts runs from run 2 where the previous run was fully consumed and fewer than 548 frames were offered; both are reported as consumer-defined lower bounds" - no adapter ABI change (research assumption A3 accepted)
- [Research amendment] Q: "How is audio produced made independent of the consumer's own counters?" -> Selected: "produced_derived = floor(guest_cycles_derived x 32768 / 16777216) (flagged derived); the validator recomputes it from frames_delivered and requires consumed + queued_end within 2 frames of it, so a dropped-frame overrun falls short and fails as audio-queue-overrun; separate offered, overrun and underrun counters stay" - replaces the earlier consumed-plus-queued identity

### Claude's Discretion
File names, JSON field ordering, and test names follow existing repo conventions.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- adapters/libretro/gamebloke_libretro.c (663 lines): the core under test; tests/benchmarks/phase35_libretro.c includes it directly as a pattern
- tests/libretro_frontend_test.c: dlopen-based consumer with tracer/live/audio/duplicate subcommands
- tests/gates/rkanoid_witness_oracle.cmake: Phase 40 oracle constants and classifier (WITNESS_START_MASK, press cycle, IN_GAME bound)
- tests/witness/rkanoid_witness.c and rkanoid_measure.c: headless drivers for the same fixture

### Established Patterns
- Gates are CMake -P scripts with a controls twin; negative controls ship in the same lane
- Diagnostics lane `arm` group builds the Arkanoid image with the pinned toolchain

### Integration Points
- CMake registration in tests/diagnostics.cmake next to rkanoid_witness
- docs/verify.md lists each gate and its lane

</code_context>

<specifics>
## Specific Ideas

No specific requirements — open to standard approaches. Claims must match the workstream rule: patched Arkanoid fixture, one host, BIOS-none.

</specifics>

<deferred>
## Deferred Ideas

- Speed threshold in CI (needs hosted variance evidence)
- RetroArch frontend session, host audio and input pacing (blocking-human)

</deferred>
