# Milestones

## v13.0 Session Measurement and In-Game Throughput (Shipped: 2026-12-06)

**Phases completed:** 3 phases, 28 plans (PRs #21-#24, no tag)

**Key accomplishments:**
- Libretro session instrumentation: a headless consumer runs the Arkanoid fixture through the built core and prints a JSON session report (real-time ratio, frames delivered, duplicate frames, audio produced against consumed, queue underrun and overrun). A validator checks it against the Phase 40 oracle (IN_GAME) and fails stalled, throttled, sink-starved, early-press and corrupted-image controls, all in CTest. Docs state the slower-than-real-time behavior and make no playability, audible-output or frontend claim.
- In-game profile and two bounded fixes: a new non-owner-pinned harness took three 190-epoch captures bound to the driver and image digests; the decision record promoted `_platform_memmove` (about 40 percent) and `__bzero` (about 34 percent), both repeating across captures. Each got one bounded change with identical guest work: memmove median gain 33.07 percent and bzero 52.16 percent over 6 of 6 matched ABBA Release pairs, scoped to this fixture, Darwin arm64 and the Release core profile. CI stays characterization-only; no speed threshold.
- Golden Sun stop attribution: a local, owner-authorized, BIOS-none, host-save-denied run in a pinned container named the first stop as a Thumb SWI 0x0b at 0x08006864 (`no-bios-swi`) after 34935 cycles, with no backup-region access observed. Loader admission, guest stop, frame validity and presentation are recorded separately (presentation not observed). A decision note lists options S1-S4 for the owner's G4 choice; no BIOS or HLE code was added.
- Audit: status tech_debt, 11/11 requirements, no integration or flow gaps.
- Ceiling: patched fast-boot Arkanoid fixture, BIOS-none, headless, one host; the Golden Sun trace is one local file and one build. No real-time, speed-verdict, frontend, audio, compatibility or hardware claim. Tags and releases remain an owner decision; none was created.

**Open owner items:** G4 BIOS/HLE choice (`blocking-human`; see `44-G4-OPTIONS.md` in the Phase 44 directory), real-time target, license and release readiness.

**Deferred tech debt:** see the [audit](milestones/v13.0-MILESTONE-AUDIT.md) and the ROADMAP "Open items carried from v13.0".

---
