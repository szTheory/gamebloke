# Architecture Patterns

**Domain:** Evidence-driven commercial-game startup through Gamebloke Libretro and RetroArch  
**Researched:** 2026-12-01  
**Confidence:** MEDIUM. The current project boundaries and Libretro contracts are clear. Drill Dozer’s first blocker, any required BIOS path, and the exact interactive checkpoint remain unobserved.

## Recommended Architecture

Keep one canonical machine and treat the Drill Dozer attempt as a route across four observable boundaries: content admission, guest execution, valid frame production, and RetroArch presentation. The deterministic runner diagnoses guest behavior with bounded cycles and timed input; the installed Libretro core provides the actual RetroArch route. Bind both to the same local content identity, profile, and core build, but retain their observations as separate executions.

```text
authorized local content + isolated RetroArch setup
                  │
          ┌───────┴────────┐
          ▼                ▼
  deterministic runner   Libretro core in RetroArch
  loader + guest trace    retro_load_game → retro_run
          │                │
          └───────┬────────┘
                  ▼
      route evidence receipt
  admission · guest progress/stop · valid frame
       · input response · host presentation
```

The first-run receipt should not collapse these facts into a single “black screen” result. A successful `gbl_load_rom` establishes loader admission only. Guest cycles, instructions, and an explicit termination reason establish whether the machine advanced and why it stopped. `GBL_VIDEO_CAPTURE_VALID` plus the complete visible-row count establishes that the core produced a frame. A Libretro video callback establishes delivery to the frontend. Only an observation in the actual RetroArch window establishes presentation there.

### Component Boundaries

| Component | Responsibility | Evidence boundary |
| --- | --- | --- |
| Route launcher and isolated RetroArch runtime | Select the permitted local content, installed core, isolated config, and bounded writable paths | Exact app/core/config/content identities and actual frontend presentation |
| Canonical Gamebloke machine | Deterministic CPU, bus, cartridge, PPU, and audio behavior under one explicit profile | Guest cycles/instructions, semantic progress, stop reason, capture state |
| Deterministic runner | Fresh state, bounded cycle/frame execution, timed logical input, selected trace, and machine-readable result | Repeatable diagnostic execution; not proof of Libretro or RetroArch presentation |
| Libretro adapter | Pass in-memory content to `gbl_load_rom`, advance the canonical machine, translate logical input, and deliver video/audio callbacks | Content admission and callback delivery; not proof that RetroArch visibly presented the output |
| Route receipt | Bind observations to the exact artifacts and configuration that produced them | Auditable relationship between route, build, profile, input, and observations |

### Data Flow and Evidence Contract

1. **Record route identity before execution.** Bind the receipt to the permitted content role and local content digest, Gamebloke build identity, installed module identity, RetroArch/app version, isolated config identity, and named route/checkpoint. Keep owner-ROM and BIOS bytes out of version control and public CI; keep sensitive local digests and raw traces in ignored local evidence. A digest proves identity, not acquisition rights.
2. **Report loader admission separately.** Libretro’s `retro_load_game` receives the already-loaded content bytes when `need_fullpath` is false. Gamebloke currently validates the in-memory span and calls `gbl_load_rom`. Record that result, including rejection reason; do not treat the frontend opening a file or the core accepting it as guest progress. The deterministic runner also loads through the canonical loader, but it is a different execution.
3. **Capture guest progress from a fresh bounded run.** Use the canonical runner with deterministic initial state, a fixed cycle/frame bound, and an explicitly hashed input timeline. Capture cycles, instructions, guest stop/termination, and only the trace categories needed by the observed blocker. Preserve its status vocabulary (`GUEST_STOP`, timeout, harness failure, and so on); do not translate every stop into a BIOS diagnosis.
4. **Capture valid-frame state independently.** Record frame epoch, capture state/reason, completed visible rows, and—when requested—the raw frame digest. An invalid or absent capture points to the guest/PPU path. A valid frame can still be black, so the receipt should distinguish “valid frame captured” from a semantic or visual claim that its pixels are useful.
5. **Exercise the actual adapter and frontend.** Run the installed core through the existing task-local RetroArch setup, recording whether `retro_load_game` succeeds, whether `retro_run` reaches a frame callback, and whether the real window shows the expected checkpoint and responds to the named input. A callback and a visible, input-responsive checkpoint are different observations. Reuse the isolated launch pattern and receipt discipline from Phase 27; its generated diagnostic result does not qualify a commercial route.
6. **Stop at the first confirmed blocker.** If admission fails, fix/diagnose content admission first. If the guest stops, use the bounded runner’s reason and relevant trace. If guest progress occurs but capture is invalid, investigate the demonstrated video path. If a valid callback frame exists but RetroArch remains black, investigate adapter conversion/config/presentation. If frames appear but the named scene does not progress, use the timed input and guest-state evidence to choose the next machine behavior. Replay the same route from fresh state after each material change.
7. **Keep the end claim narrow.** A successful checkpoint is specific to the recorded `agb` profile, BIOS mode, ROM-only cartridge, build, input, and RetroArch host. It does not generalize to Castlevania, FireRed, other cartridges, or broad GBA compatibility.

## BIOS Provider Options

The current profile is `agb`, version 16, `boot: direct-start`, `bios_provider: none`, and ROM-only. The profile validator currently accepts only the direct-start boot policy, and the runner’s contract distinguishes BIOS-required fixtures from routes it can execute with no BIOS. These facts make BIOS work a profile/contract change, not a hidden RetroArch setting.

| Option | Architectural shape | Gate and tradeoff |
| --- | --- | --- |
| **Keep `bios_provider: none` for initial diagnosis (recommended)** | Use the current deterministic machine and direct-start policy; let the Drill Dozer route establish whether a BIOS-related stop is actually first. | Smallest scope and no change to established profile semantics. If evidence reaches a no-BIOS exception/SWI stop, stop there and decide what provider is justified. Phase 24’s separate Mario Kart trace is not evidence that Drill Dozer has the same blocker. |
| **User-official BIOS runtime provider (conditional)** | If route evidence requires it and the source/authority gate is cleared, let the host boundary obtain the explicitly authorized local bytes, verify the exact identity, then provide an immutable byte span and identity to the canonical machine. Keep file access out of the deterministic machine. Bind provider identity, boot policy, and exact BIOS digest into the local receipt. | The owner authorized use of exactly `private/owner-roms/gba_bios.bin` as a local runtime input after identity verification. That does not establish acquisition provenance, authorize provider/profile implementation, or permit committing/uploading/public-CI use. Adding bytes alone may not suffice: if the route depends on executing BIOS code, CPU exception/vector handling and boot semantics must be specified and supported by primary evidence. Current `direct-start` policy does not claim BIOS boot behavior. |
| **Authored project stub (conditional, not selected)** | Implement only a named deterministic service in the canonical machine, selected through a distinct provider identity and included in the profile/result claim. Keep the stub bounded to source-qualified behavior and test it independently before replaying the route. | No stub implementation is approved by the existing owner direction; authored BIOS-stub code retains its separate G4 gate. A stub’s output would be project behavior, not official BIOS execution or hardware qualification. Phase 24 did not resolve the primary per-call source, and this milestone must not re-run that generic SWI investigation. |

Do not infer BIOS necessity from a black screen. If Drill Dozer reaches a BIOS-related stop, use the observed instruction/termination as the trigger for a focused source and authority decision. Do not assume that Phase 24’s Mario Kart SWI number, the secondary `CpuSet` interpretation, or its candidate extents apply to this title.

## Patterns to Follow

### 1. One machine, two bounded execution surfaces

**What:** Keep guest behavior in the canonical machine. Let the runner supply deterministic bounds, trace, and structured results; let Libretro adapt the same machine to frontend callbacks. Bind the two route executions to the same machine profile and source/build revision.

**Why:** This preserves deterministic guest behavior while separating host clocks, file access, controller discovery, windowing, and presentation. It also prevents a runner success from being mistaken for RetroArch success.

**When:** Use the runner to attribute a guest-side blocker, then the installed Libretro/RetroArch route to prove the real consumer path and named checkpoint.

### 2. Record each boundary as its own observation

**What:** Use explicit receipt fields for admission, guest progress/stop, frame capture, Libretro callback, and frontend presentation/input response. Include profile ID/version, boot policy, BIOS provider, cartridge kind, content/build/config identities, input timeline, bounds, and evidence references.

**Why:** The current adapter logs a guest stop and preserves/duplicates its last complete frame in some cases; an old or black displayed image does not reveal whether current guest execution stopped or produced a frame. A boundary-oriented receipt makes that distinction reviewable.

**When:** Every bounded commercial route run and every replay after a material change. Keep raw owner content and sensitive digests in the authorized ignored local evidence area.

### 3. Keep host providers outside deterministic machine logic

**What:** If a later approved design needs a file-backed BIOS, resolve and identity-check it in the host/runner boundary. Pass explicit immutable data and provider metadata into the machine; never have CPU or bus code open a host path or read a host clock.

**Why:** Deterministic state must be replayable from explicit inputs, and host I/O remains a separate effect.

**When:** Only after route evidence, primary-source behavior, profile requirements, and the applicable rights/authority gates justify BIOS-backed behavior.

## Anti-Patterns to Avoid

### Treating a black screen as a BIOS diagnosis

It merges loader refusal, guest stop, no valid frame, black pixels, callback failure, and frontend presentation into one symptom. Capture each boundary and follow the first confirmed failure instead.

### Making a runner report stand in for the installed consumer

The runner does not exercise Libretro callbacks or RetroArch window presentation. Use it for reproducible guest diagnosis, then bind the actual installed core and live frontend observation separately.

### Expanding the machine before route evidence identifies a need

Do not add BIOS support, save devices, PPU timing, input changes, or broad adapter diagnostics speculatively. Preserve the existing profile and use the first blocker to select a small next slice.

## Sources and Evidence Labels

### Project observations

- [`profiles/agb.json`](../../../profiles/agb.json): profile version 16, `agb`, direct-start, no BIOS, ROM-only.
- [`cmake/CheckProfile.cmake`](../../../cmake/CheckProfile.cmake): profile validation currently rejects a boot policy other than `direct-start`.
- [`adapters/libretro/gamebloke_libretro.c`](../../../adapters/libretro/gamebloke_libretro.c): `retro_load_game` calls `gbl_load_rom` on Libretro content bytes; adapter frame copy requires valid capture and all visible rows; `retro_run` calls the video callback and logs guest stop separately.
- [`runner/run.c`](../../../runner/run.c), [`runner/main.c`](../../../runner/main.c): bounded execution, timed input/trace options, structured status and termination, guest stop names, and frame capture observations.
- [`docs/evidence-contract.md`](../../../docs/evidence-contract.md): profile/result claim fields and BIOS-provider grammar; grammar acceptance does not mean a provider is implemented or authorized.
- [`PHASE24-SWI-SCOPE.md`](../PHASE24-SWI-SCOPE.md): the Mario Kart `no-bios-swi` observation, its incomplete route handoff, and explicit limits. It is not transferable to Drill Dozer.
- [Phase 27 launch receipt](../../milestones/v8.0-phases/27-permitted-host-retroarch-first-launch/27-LAUNCH-RECEIPT.md): isolated RetroArch artifact/config binding and actual owner-observed diagnostic presentation; this is a setup pattern, not commercial compatibility evidence.

### Primary external API source

- [Libretro core development documentation](https://docs.libretro.com/development/cores/developing-cores/): describes content passed to `retro_load_game`, the `need_fullpath` distinction, and the `retro_run` frame/callback lifecycle.
- [Libretro upstream ABI header](https://github.com/libretro/libretro-common/blob/master/include/libretro.h): defines the core and frontend callback contracts.

### Owner decisions, inferences, and unknowns

- **Owner decision:** Drill Dozer is the first commercial route for v9.0; Castlevania and Pokémon FireRed remain follow-up candidates. Exact local BIOS use is authorized only under the existing file-specific rules above.
- **Source observation:** The current machine profile is no-BIOS direct-start; Phase 24’s separate route stopped on a no-BIOS SWI; Phase 27 proved a generated diagnostic could appear in the local RetroArch setup.
- **Inference:** If the Drill Dozer route stops at a no-BIOS exception, that observation may justify a focused provider/profile evaluation. It does not by itself select official BIOS execution or a stub.
- **Unknown:** Drill Dozer’s admission result, first guest stop/progress, valid-frame behavior, whether any BIOS service is required, the required CPU/vector semantics, and the named interactive checkpoint.

