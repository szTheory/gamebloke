# Feature Landscape: Drill Dozer Startup Route

**Domain:** Evidence-backed commercial GBA startup through Gamebloke Libretro and RetroArch  
**Project:** Gamebloke  
**Researched:** 2026-12-01  
**Confidence:** MEDIUM — the project route/evidence contracts are well documented; Drill Dozer's guest path and first blocker remain unobserved.

## Scope and evidence labels

- **Owner decision:** Drill Dozer is the primary v9.0 route. Castlevania: Aria of Sorrow and Pokémon FireRed are follow-up candidates.
- **Owner report:** These titles display a black screen in RetroArch. This records a presentation outcome; it does not establish whether content was admitted, the guest progressed, a valid frame was produced, or RetroArch presented it.
- **Project evidence:** The Libretro adapter accepts in-memory `.gba` content and uses the canonical ROM loader. The `agb` profile is direct-start, BIOS-free, and ROM-only. A separate Mario Kart route stopped at Thumb SWI `0x0B` after 249,275 guest cycles and 479 instructions; its likely `CpuSet` meaning remains secondary-source inference and does not establish Drill Dozer's first blocker.
- **Owner authority:** Bounded local inspection/runs may use direct `.gba` files in `private/owner-roms/gameplay-test/`. The exact `gba_bios.bin` is permitted as a local runtime input after identity verification. These permissions do not authorize ROM/BIOS bytes in source control or public CI, redistribution, BIOS/profile implementation, or authored BIOS-stub work; G4 remains a separate gate.

## Table Stakes

| Feature | Why needed | Complexity | Evidence / dependency |
|---|---|---:|---|
| Exact, fresh route binding | A result must identify the local content, profile/version, BIOS mode, bounded logical input, and fresh initial state so a replay has a clear meaning. | Medium | Reuse the existing local manifest/receipt path. Keep commercial-content bytes out of artifacts; a digest binds identity but grants no rights. |
| Layered launch disposition | Explain the black-screen symptom by reporting loader admission/refusal, guest cycles/instructions and stop reason, raw valid-frame status, Libretro video callback status, and frontend presentation separately. | High | Requires per-content diagnostics across the existing loader, runner, Libretro boundary, and permitted RetroArch check. Libretro defines separate load/run and video callback boundaries; it does not make a frontend-visible black screen a guest diagnosis ([Core Development Overview](https://docs.libretro.com/development/cores/developing-cores/), [`libretro.h`](https://github.com/libretro/libretro-common/blob/master/include/libretro.h)). |
| One named interactive checkpoint | A title screen or boot alone is not enough. The route needs a repeatable, bounded checkpoint with a specified logical input and a semantic guest-visible response, plus valid-frame and presentation observations. | High | Select the checkpoint from the first Drill Dozer trace; it is currently unknown. Keep the success claim limited to this title/profile/BIOS mode. |
| Evidence-triggered BIOS decision | Record whether a run uses `bios_provider: none` or the exact authorized local BIOS. Consider a BIOS-backed route only after Drill Dozer evidence identifies a BIOS-dependent stop and the provider/profile decision is documented. | High | Depends on a route-bound baseline and the existing BIOS authority/source gates. The file-specific runtime authorization does not itself implement a provider, change the profile, or clear G4. |
| Same-route replay after each material fix | A fresh replay shows whether the named blocker was removed and identifies the next blocker without changing title or inputs mid-comparison. | Medium | Reuse existing deterministic bounds, input timing, and result binding; only add fields needed by the observed route. |
| Input response at the checkpoint | Prove that the expected GBA logical input reaches the guest and changes the named state. | Medium | The adapter already maps ten GBA buttons; verify only the route's needed input and actual permitted-host usability. Do not infer physical-controller behavior. |

## Differentiators

| Feature | Value | Complexity | Notes |
|---|---|---:|---|
| Machine-readable route disposition | Lets CI/local tools identify admission, progress/stop, frame validity, and the next action without interpreting a screenshot. | Medium | Use separate observations and explicit missing/skipped states. A repeated hash alone is repeatability, not an independent oracle. |
| Small original regression for the confirmed blocker | Preserves a fix against the behavior that actually stopped this route while keeping the commercial ROM local. | Medium | Add only after the trace names a separable behavior. Do not copy game code/data into a fixture. Review fixture source, license, digest, notices, BIOS requirements, and permitted use. |
| Comparison against an independent route only after the first fix | Can reveal whether a confirmed common startup defect affects a second title. | Medium/High | Castlevania and FireRed remain candidates; their black screens do not establish the same cause. Do not turn this milestone into an unbounded title matrix. |

## Anti-Features

| Avoid | Why | Use instead |
|---|---|---|
| Treating “black screen” as proof of a BIOS, renderer, or timing bug | It conflates loader, guest, frame, and host outcomes. | Capture the first confirmed boundary failure and advance from it. |
| Adding generic HLE/stub BIOS behavior before identifying the call and authorization | It risks incorrect machine behavior and can obscure a different first blocker. | Decode the route's exact stop; source-qualify the service where available; preserve G4 for authored stub code. |
| Broad BIOS/profile, save-device, rumble, RTC, or other peripheral support “for compatibility” | No Drill Dozer trace currently identifies any such need. | Promote only the first route-demonstrated prerequisite; keep provider, cartridge, and peripheral claims explicit. |
| Claiming broad GBA compatibility from one title checkpoint | A single route exercises only one exact title/profile/BIOS/input path. | State the result for that exact route and its next observed stop. |
| Adding commercial ROM/BIOS bytes to CI, commits, or shared research artifacts | Owner authority is local and file-scoped; hashes do not grant redistribution rights. | Keep input files ignored and local; use only separately reviewed, permitted original fixtures in automation. |
| Duplicating the existing generic Libretro lifecycle/input/video/audio qualification | It adds cost without proving a new boundary. | Reuse v7.0/v8.0 consumer and RetroArch evidence; add only a Drill Dozer-specific route assertion. |

## Feature Dependencies

```text
Fresh exact route binding
  -> admission + guest/stop + valid-frame + callback/presentation observations
  -> Drill Dozer first-blocker disposition
  -> evidence-backed provider/profile choice (only if required)
  -> smallest behavior fix and targeted original regression (if separable)
  -> fresh same-route replay
  -> named interactive checkpoint
```

Any BIOS provider/profile or authored stub implementation also depends on the applicable source/rights review and owner authority. An authored BIOS stub remains behind G4. A successful first checkpoint does not qualify save persistence, audio quality, rumble, physical input, hardware accuracy, other titles, or broad compatibility.

## MVP Recommendation

1. Establish one bounded Drill Dozer baseline with separate loader, guest-stop/progress, frame, callback, and host-presentation observations.
2. Advance only the first confirmed blocker, using the existing exact local BIOS input only if the trace and reviewed profile decision call for it.
3. Replay the same route from fresh state and stop at the next demonstrated prerequisite or the first named interactive checkpoint.

Defer Castlevania and Pokémon FireRed implementation/probes until the Drill Dozer route provides a useful checkpoint or its first blocker is shown to be shared. Defer broad BIOS, backup-device, accessory, audio, performance, and all-retail claims unless the chosen checkpoint requires a separately approved scope change.

## Open Questions

- What exact guest progress/stop does Drill Dozer produce under the current BIOS-free `agb` profile?
- Does it request a BIOS service before any valid frame, and what primary-source evidence describes that service?
- Which observable, input-responsive in-game checkpoint is both useful and bounded?
- Does any later stop demonstrate a cartridge backup device, rumble, audio, timing, or video behavior that belongs in scope?
- Which host observations can be automated locally without implying physical-controller or public-CI qualification?

## Sources

- Project-owned: [`NEXT-MILESTONE-COMPATIBILITY-SCOPE.md`](../NEXT-MILESTONE-COMPATIBILITY-SCOPE.md), [`PHASE24-SWI-SCOPE.md`](../PHASE24-SWI-SCOPE.md), [`PROJECT.md`](../../PROJECT.md), `profiles/agb.json`, and `adapters/libretro/gamebloke_libretro.c` (source observations and owner decisions; not independent hardware qualification).
- [Libretro Core Development Overview](https://docs.libretro.com/development/cores/developing-cores/) — official docs for content loading, `retro_run()`, input polling, and media callbacks.
- [libretro-common `libretro.h`](https://github.com/libretro/libretro-common/blob/master/include/libretro.h) — primary API declarations for load callbacks and frontend media interfaces.

---

This research records requirements and unknowns for the approved local route. It authorizes no implementation, new BIOS/profile mode, title probe beyond the approved v9.0 scope, public CI use, or redistribution.
