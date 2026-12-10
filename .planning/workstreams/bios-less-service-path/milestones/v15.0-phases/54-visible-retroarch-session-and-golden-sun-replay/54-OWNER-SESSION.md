---
schema: gamebloke.phase54-owner-session/1
phase: 54
status: blocking-human
host: <owner fills>
host_policy: permitted-owner-macos
retroarch_version: <owner fills; target 1.22.2>
core_version: <owner fills; Core Information>
core_option: gamebloke_hle=agb-hle
fixture: owned-hle-input.gba
fixture_class: owned-synthetic
frame_observation: <owner fills; capture_state=2 captured_rows=160 fresh=1>
input_response: <owner fills; held-input frame differs from the no-input frame>
save_access: none-observed
save_evidence: <owner fills; saves/ and states/ empty after the run>
presentation: <owner fills>
presentation_claim: blocking-human
playability: not-claimed
real_time: not-claimed
claims: none
---

# Phase 54 owner session record

This is a human-observed session on one permitted host/build using `owned
synthetic` content only. It makes no compatibility, accuracy, or real-time
claim. Presentation and playability remain `blocking-human`: this record makes
no presentation claim and no playability claim. It commits no screenshot,
digest, private path, or commercial-content artifact.

## What to record

- `host`, `retroarch_version`, and `core_version` identify the one permitted
  host and build that produced the observation.
- `frame_observation` records the observed `frame-observation` marker
  (`capture_state=2 captured_rows=160 fresh=1`).
- `input_response` records that the held-input frame visibly differs from the
  no-input frame.
- `save_evidence` records that the task-local `saves/` and `states/` directories
  stayed empty and contained no save or state file.
- `presentation` records only what the owner saw. It is never a playability or
  compatibility verdict.

Set `status: observed` only after the owner has run the permitted-host session
and filled every owner field. Until then this record stays `blocking-human`.
