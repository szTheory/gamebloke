# Provisional next-milestone compatibility scope

**Status:** The owner authorized research and scope definition on 2026-11-27.
This is not approval of a successor milestone, new requirements set, or
implementation. v7.0 must be explicitly retained, resequenced, or closed before
a successor milestone starts.

## What we know

- The Libretro adapter accepts in-memory `.gba` content and calls Gamebloke's
  canonical ROM loader. Commercial content is not waiting on a separate loader
  path.
- The current `agb` profile is direct-start, BIOS-free, and ROM-only.
- Phase 24 verified a BIOS-dependent software-interrupt blocker on the
  selected Mario Kart route. The CPU stops before BIOS vector execution under
  this profile. This is the first confirmed blocker, not the full gameplay
  delta or a title-wide finding.
- Nintendo's AGB Programming Manual describes SWI-numbered Monitor ROM calls
  and refers to a separate AGB System Call Reference Manual. The accessible
  copy is a mirror, not an official-hosted source:
  [AGB Programming Manual, §17](https://mutantstargoat.com/~nuclear/tmp/gba_prog_manual.pdf).
- The tracked Phase 24 baseline does not name the SWI. A separate fresh,
  trace-only replay, admitted against the current Release runner and the same
  approved primary route/profile, observed Thumb SWI `0x0B` followed by
  `no-bios-swi`. It stopped at 249,275 guest cycles (479 instructions), well
  before its 120-frame bound, and produced one complete exception record.
  The raw instruction, PC, receipt, input, and content digest remain local.
  See [Phase 24 SWI research](PHASE24-SWI-SCOPE.md).
- The numeric SWI is identified; the primary-source service-name mapping and
  meaning is still unverified. The owner authorized one-purpose instrumentation
  and a fresh replay of the same primary route. It captured pre-entry R0-R2 in
  the ignored trace. Under the secondary `CpuSet` interpretation, those
  values describe 224 incrementing 32-bit units (candidate 896-byte spans)
  from ROM address space to IWRAM. The exact values and addresses remain
  private, and no guest memory was read. This is conditional arithmetic, not
  proof of the SWI's identity or actual accesses. The Nintendo Programming
  Manual confirms the general R0-R3 convention but points to a separate AGB
  System Call Reference for per-call details. A targeted search found only a
  secondary inventory that reports the reference exists; the call reference
  itself remains unlocated. The replay reproduced the same BIOS stop, and
  `verify --case primary` remains `EVIDENCE_INCOMPLETE` because the
  one-purpose receipt lacks the full route disposition/handoff.
- The alternate WarioWare route did not establish its endpoint. Hamtaro's
  separate probe recorded a first blocker without reaching the named scene.
- RetroArch black-screen reports do not distinguish a guest stop, missing
  valid frame, or frontend presentation failure. The adapter does not expose
  enough per-content diagnosis to make that attribution.
- Libretro audio is a known gap: the canonical core produces guest-time stereo
  PCM, but the adapter discards the frontend audio callbacks. The adapter has
  logical mappings for all ten GBA buttons; actual host usability still needs
  the approved live check. The prior ~15 FPS figure is from a different
  diagnostic and is not a current retail measurement.

## What remains unknown

- The Nintendo-qualified name/semantics of SWI `0x0B` (likely `CpuSet`),
  whether the conditional candidate spans match actual service accesses, and
  whether any authorized handler/provider would fit the existing profile.
- The next blocker after that service, and whether the same route reaches an
  interactive checkpoint after each fix.
- Which PPU, DMA, timer/IRQ, I/O, or cartridge backup behaviors that route
  exercises.
- Whether the accepted route needs persistent cartridge saves, and its current
  performance with correct audio and video enabled.
- Whether any reported RetroArch black screen was caused by guest execution,
  frame production, or host presentation.

## Recommended outcome

Advance the exact approved commercial route from the first confirmed blocker
to a named, repeatable interactive checkpoint under a rights-reviewed,
explicitly identified machine profile. Record progress, stop reason, valid
frame status, input response, audio, and exact content/profile/input bindings.
After each material fix, replay the same route from fresh state and scope only
the next demonstrated prerequisite. This would improve confidence for that
route and profile; it would not establish broad GBA compatibility.

## Minimal evidence ladder

1. Run the original project-authored diagnostic through the core and real
   Libretro ABI for deterministic session, input, and frame behavior. Verify
   audio delivery separately with deterministic known PCM and callback/cadence
   checks; do not assume the gameplay diagnostic emits a useful audio signal.
2. Keep the existing local-only jsmolka ARM, Thumb, and memory cases as the
   focused CPU/bus floor. Their binary fixtures stay out of source control and
   public CI under the existing fixture notice.
3. Select an mGBA suite case or another focused diagnostic only when it tests
   the behavior named by the observed blocker. Do not import a whole test
   framework or treat suite pass counts as a compatibility score. Keep results
   machine-readable where possible; a test that paints its own result depends
   on the renderer being tested.
4. Re-probe the approved commercial route after each blocker fix. This is the
   only rung that directly exercises that game's interactions.

See [the test-ROM research note](GBA-TEST-ROM-LADDER.md) for upstream sources,
fixture caveats, and the limits of each suite.

## Scope alternatives and promotion evidence

| Option | Use when | Tradeoff |
| --- | --- | --- |
| Keep the work inside v7.0 | Later scope review shows a narrow correction within the accepted profile and route, and the owner separately approves implementation with rights settled. | Preserves the current end-to-end milestone objective and avoids duplicating Phase 25/26. |
| Create a successor milestone after v7.0 disposition | The blocker requires a new BIOS provider/boot profile, a broader exception model, or materially expanded requirements. Carry unfinished v7.0 acceptance explicitly. | Gives the machine-profile work a reviewed scope, but does not itself satisfy the existing RetroArch goal. |
| Retain current scope and defer | Rights, profile choice, or route authority is unresolved. | Safely preserves the current result as unqualified; commercial gameplay remains unproven. |

The owner resolved D-06 for investigation/scope work and separately authorized
one-purpose register/extent instrumentation. A fresh trace-only replay
identified Thumb SWI `0x0B` and captured pre-entry R0-R2. mGBA and GBATEK map
that number to `CpuSet`, but the primary AGB call reference remains
unlocated. The recorded 224-unit/896-byte extents are only a secondary-source
interpretation; exact values and addresses stay in ignored local evidence, and
no memory bytes were read. The replay reproduced the BIOS stop and did not
close Phase 24. Do not infer save-device, PPU, timing, or performance work from
the first blocker alone. Any BIOS use, implementation, profile change, new
title probe, or public fixture remains behind its existing scope and authority
gates.

## Explicit exclusions

- No broad compatibility claim from test ROMs, hashes, another emulator's
  behavior, a boot, or a title screen.
- No new title probes, BIOS binary use, BIOS-stub implementation, public CI
  fixtures, or redistribution without the applicable existing scope and rights
  review.
- No speculative save-device, peripheral, or renderer expansion.
- No duplication of v7.0's real Libretro audio/input/video, throughput, and
  live RetroArch acceptance criteria; carry or reuse those criteria according
  to the eventual v7.0 disposition.
- LibFuturo Player remains the following adopter check with the demonstrated
  profile; Playstead evaluation follows after both sides support the matching
  profile and persistence behavior.

## Evidence references

- [Phase 24 public result](../workstreams/drill-dozer-startup-route/STATE.md#phase-24-local-evidence-and-efficiency)
- [Phase 24 D-06 stop](../workstreams/drill-dozer-startup-route/STATE.md#session-continuity)
- [Current profile](../../profiles/agb.json)
- [Libretro loader and callback behavior](../../adapters/libretro/gamebloke_libretro.c)
- [v7.0 requirements](../milestones/v7.0-REQUIREMENTS.md)

## Owner clarification — 2026-11-30

- **Local observation:** `private/owner-roms/gba_bios.bin` is a regular 16,384-byte file. Its CRC-32 and SHA-1 match the GBA BIOS row in [libretro-database](https://github.com/libretro/libretro-database/blob/master/dat/System.dat); its SHA-256 matches the published [DS-Homebrew BIOS fingerprint](https://github.com/DS-Homebrew/wiki/blob/main/pages/_en-US/gbarunner2/bios.md). This is strong identity evidence for the standard GBA BIOS image, not evidence of how it was obtained.
- **Owner decision:** The owner authorized local inspection and use of this exact file as a BIOS runtime input. It remains ignored and must not be staged, committed, uploaded, used in public CI, or redistributed.
- **Scope limit:** The current `agb` profile still has `bios_provider: none`, and the core does not load this file. The authorization does not implement BIOS support, change the profile, authorize another title probe, or clear G4 for authored BIOS-stub code. The selected v8.0 RetroArch setup milestone remains BIOS-free; BIOS-aware machine support is a separate future scope decision.
- This clarification supersedes the earlier no-BIOS-use statement only for this exact ignored file and local runtime use. Other BIOS/save files and all publication or redistribution remain outside the authorization.
