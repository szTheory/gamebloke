# Phase 54: Visible RetroArch Session and Golden Sun Replay - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-10
**Phase:** 54 - Visible RetroArch Session and Golden Sun Replay
**Areas discussed:** Core options API, unrecognized option value, owner-run session, owner host

---

## Core options API

| Option | Description | Selected |
|--------|-------------|----------|
| v2 with v1 fallback | Use SET_CORE_OPTIONS_V2 on RetroArch 1.22.2 and fall back to SET_VARIABLES on older frontends | ✓ |
| v2 only | Simpler adapter; older frontends see no option | |
| v1 only | Broadest compatibility, but deprecated and lacks typed defaults | |

**User's choice:** v2 with v1 fallback
**Notes:** Keeps the option key/values `gamebloke_hle=none|agb-hle` stable across frontends.

---

## Unrecognized option value

| Option | Description | Selected |
|--------|-------------|----------|
| Refuse the load | Empty/unset means `none`; any other non-empty value refuses `retro_load_game` with a logged stable reason | ✓ |
| Fall back to `none` with a warning | Session still runs; a typo silently disables HLE | |
| Refuse only when HLE is first needed | Load succeeds; the stop surfaces later and is harder to attribute | |

**User's choice:** Refuse the load
**Notes:** Prevents a misconfigured session from looking like a normal mask-0 run.

---

## Owner-run session

| Option | Description | Selected |
|--------|-------------|----------|
| Prepare runbook, leave blocking-human | Agent proves the automated frame/input lane; owner runs the visible session later | ✓ |
| Pause now for the owner to run it | Autonomous mode stops until the owner reports back | |
| Use the pinned Ubuntu container as proof | Machine-checked screenshot, but not an owner-visible session | |

**User's choice:** Prepare runbook, leave blocking-human
**Notes:** HLE-25 remains an explicit open gate; no presentation or playability claim from the automated lane.

---

## Owner host

| Option | Description | Selected |
|--------|-------------|----------|
| Owner's permitted macOS machine | Real RetroArch 1.22.2; requires a host where launch and key injection are permitted | ✓ |
| A permitted Linux desktop | RetroArch 1.22.2 with X11 key injection via xdotool | |
| Decide at run time | Runbook names both options; owner picks later | |

**User's choice:** Owner's permitted macOS machine
**Notes:** The managed macOS host denies LaunchServices; the runbook targets a permitted owner machine and does not retry or bypass the denial.

---

## Decided autonomously

[auto] [Install seam] — Q: "Where is the HLE mask installed and re-applied?" → Selected: "In `retro_load_game` after ROM load, and again in `retro_reset` from the cached selection" (reversible technical — decided autonomously: adapter-local)
[auto] [Option read] — Q: "Read the option once or per load?" → Selected: "Read at each `retro_load_game`; cache the selected mask for reset" (reversible technical — decided autonomously: adapter-local)
[auto] [Frame epoch] — Q: "Where does the per-run frame epoch live?" → Selected: "A monotonic capture epoch in the machine/PPU, surfaced to the adapter; the adapter records start/end epoch per run" (reversible technical — decided autonomously: additive field)
[auto] [Input proof] — Q: "How is guest-visible input proven?" → Selected: "Owned synthetic ROM writes a mailbox value when the held input is sampled; assert mailbox + frame-hash change with a no-input control" (reversible technical — decided autonomously: test-only)
[auto] [Test surface] — Q: "New consumer or extend `libretro_session`?" → Selected: "New HLE session consumer and gate; leave the Arkanoid session lane unchanged" (reversible technical — decided autonomously: test-only)
[auto] [Replay record] — Q: "How is the Golden Sun replay recorded?" → Selected: "Tracked `54-REPLAY.md` with no ROM digest; raw JSON/trace stays in ignored `private/`" (reversible technical — decided autonomously: docs-only)
[auto] [Owner artifact] — Q: "Commit a screenshot of the owner session?" → Selected: "No — owned synthetic content only; owner/GS artifacts stay local" (reversible technical — decided autonomously: docs-only)

## Claude's Discretion

- Exact core-option label and description text, frame-epoch field name, HLE session report schema version, runbook file name, and replay gate selector name.

## Deferred Ideas

- Real-time target and presentation qualification (owner gate).
- Any screenshot or commercial-content artifact in the repository.
- RetroArch in public CI, core registration/buildbot submission, and save/BIOS access.
