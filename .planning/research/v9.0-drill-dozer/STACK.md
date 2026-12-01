# Technology Stack: v9.0 Drill Dozer Startup Route

**Project:** Gamebloke
**Research date:** 2026-12-01
**Scope:** Advance one authorized local Drill Dozer `.gba` route through the existing Gamebloke core and RetroArch to a named interactive checkpoint. This is a route-specific stack recommendation, not a broad compatibility claim.

## Recommendation

Keep the existing C17/CMake implementation, deterministic machine core, runner, Libretro adapter, and RetroArch consumer. No new emulator framework, runtime library, package manager, or compiler toolchain is indicated. The incremental stack need is route evidence that links the existing boundaries together and reports their outcomes separately. Reuse the existing private local triage/receipt pattern, adapting it only where the new one-title route needs different evidence fields.

Do not add BIOS support or change profiles preemptively. The checked-in `agb` profile is direct-start and BIOS-free. If Drill Dozer evidence identifies a BIOS-dependent stop, treat the profile/provider decision as a separate scope gate. The owner's permission to use the exact ignored local `private/owner-roms/gba_bios.bin` as a runtime input does not itself authorize implementing a BIOS provider/profile or authored BIOS stub code; G4 remains uncleared.

## Recommended Stack

| Layer | Existing choice | Use for this route | Addition needed? |
|---|---|---|---|
| Machine implementation | C17 canonical Gamebloke core | Keep guest state, instructions, devices, cycle time, and PPU production in one implementation. | None. |
| Build | CMake 3.25+, Ninja, host C17 compiler; Release build for local route artifacts | Build the existing `gamebloke-run` and macOS Libretro `.dylib` targets with separate, recorded build directories. | None. |
| Headless machine observation | In-tree `gamebloke-run`, bounded cycle/frame execution, input script digest, trace and optional video capture | Establish loader result, guest cycle/instruction progress, stop reason, frame-validity/capture state, and input/time bindings without RetroArch. | No external tool. Add only route-specific fields to existing private receipt/helper if it cannot bind the full run tuple. |
| Frontend ABI | Existing Gamebloke Libretro core | Exercise the existing in-memory `.gba` load path, `retro_run`, input polling, video refresh, and terminal diagnostics. | None. |
| Frontend / visible output | Existing RetroArch macOS app and isolated task configuration | Separately observe whether the installed core/content route is visibly presented and responds to the mapped input. Bind the tested RetroArch build/version and video driver. | No new application if the existing installation is usable. |
| Evidence and privacy | Existing local triage helper, ignored private manifest/receipts, exact content digest, bounded logs/captures | Preserve the route tuple and outcomes privately; public CI receives generated fixtures only. | A Drill Dozer-specific private manifest/receipt is likely; do not place ROM/BIOS bytes or their private captures in Git, public logs, or CI. |

The existing RetroArch preparation guide documents the macOS `gamebloke_libretro.dylib` and matching `.info` layout and the current build requirements: CMake 3.25 or newer, a project-supported C17 compiler, Ninja, Python 3.8 or newer, and a POSIX shell. Its Python is used by existing local setup and evidence helpers; it does not imply a package download. These are already project tools, not new milestone dependencies. The guide is preparation-only and does not establish runtime presentation on this Mac.

## Evidence Boundaries the Stack Must Preserve

Keep these as separate recorded results; a black screen or a successful `retro_load_game` call cannot substitute for them.

1. **Loader admission:** Record whether the exact bound `.gba` was admitted by the canonical loader and Libretro adapter, including the refusal/failure reason. The current adapter receives in-memory content and calls the canonical loader; there is no evidence-based reason to build another ROM-loading path.
2. **Guest execution or stop:** Record guest cycles/instructions, bounded elapsed guest time, reached progress markers where available, and the exact terminal reason. A refusal before execution, a BIOS/SWI stop, a cycle timeout, and continued execution are different outcomes. Do not infer the guest stop from a frontend image.
3. **Valid frame:** Record the PPU frame epoch and whether a complete frame was published under the selected profile. The project profile defines validity as complete supported-row coverage in one frame epoch, published at line 160. A callback with a zero/old/partial buffer is not proof of a valid new frame.
4. **Frontend presentation:** Record callback delivery separately from an actual RetroArch image and visible interaction. Libretro specifies a video callback contract, but the frontend controls its display stack. A core callback is not proof that RetroArch displayed the image; a RetroArch screenshot is not proof of guest progress or input response.

The official Libretro core guide says `retro_load_game` can consume frontend-provided in-memory bytes when `need_fullpath` is false, and `retro_run` repeats for each emulated frame, polls input at least once, and calls the video refresh callback exactly once. The official input API defines abstract RetroPad controls sampled through frontend callbacks. Those API contracts support the boundary split above; they do not diagnose this title or prove its scene.

## Bind Every Attempt to One Route Tuple

Use the existing fresh-process/fresh-machine pattern and bind the following to each private baseline and replay:

- Exact local content path and digest, with the owner-authorized local-use receipt; keep bytes, digest-bearing private manifest, raw input, traces, and captures in ignored local storage.
- Core build identity and source revision, plus the Libretro module identity for frontend attempts.
- Machine profile ID and version, BIOS mode/provider, and any explicit refusal/stop policy. Current baseline is `agb`, profile version 16, direct-start, `bios_provider: none`; do not silently change that tuple between attempts.
- Input source and full logical schedule/digest for headless runs. For RetroArch, record the effective RetroPad mapping and the ordered controls used at the frontend boundary; physical-device discovery remains a host observation, not deterministic machine state.
- Guest cycle/frame bound and guest timestamp for every input event. Keep a host watchdog and wall-clock duration in separate fields from emulated time.
- RetroArch version/build, OS/architecture, active video driver, isolated configuration identity, and whether a valid callback was received versus an image actually presented.
- The named checkpoint predicate: the title-specific scene/state expected, the input action that demonstrates interactivity, and the evidence source used to recognize both. Keep component-level checks, a frame hash, or a title/logo screen from being promoted into a gameplay checkpoint by themselves.

Re-run the same content/profile/input/time tuple from fresh state after each material fix, then advance only the first blocker shown by that result. The prior Mario Kart SWI `0x0B` stop is not evidence of Drill Dozer's first blocker. Reuse the known SWI research only if Drill Dozer itself reaches and reports a corresponding stop; the service name remains unverified against a primary AGB per-call reference. The named route must also distinguish `ADMITTED`, guest stop/progress, valid-frame state, and frontend presentation.

## Alternatives Considered

| Choice | Recommendation | Why |
|---|---|---|
| Add a new emulator or Libretro framework | Do not add | Gamebloke already has a canonical machine implementation and working Libretro adapter/consumer contracts. Replacing them would add integration uncertainty without resolving the current attribution gap. |
| Add a new diagnostic/test dependency | Do not add initially | The in-tree runner already captures bounded execution, input timeline digest, traces, and video validity/capture metadata. Reuse it; add only a small in-tree receipt/diagnostic field if a specific missing boundary prevents the route decision. |
| Treat RetroArch as the only diagnostic | Do not use alone | It combines loader, guest, callback, input mapping, and host display effects. Use the deterministic runner to narrow machine behavior, then RetroArch to verify the installed consumer and visible/input experience. |
| Add BIOS implementation before evidence | Defer | The current profile and route are BIOS-free. The new title's observed stop must justify any provider/profile design; current local BIOS permission and G4 do not remove that decision gate. |

## Installation / Dependency Changes

None recommended. Reuse the local CMake/Ninja/C17 toolchain, Python helper scripts, installed RetroArch, and existing core/runner. Do not fetch a third-party ROM, BIOS, core, or emulator dependency for this route. If RetroArch is missing or its build is incompatible, record that as a host prerequisite and resolve it as a distinct user-authorized installation decision instead of adding it silently to the project stack.

## Sources and Confidence

- **High, project observation:** [`docs/retail-triage.md`](../../../docs/retail-triage.md), [`runner/run.h`](../../../runner/run.h), [`runner/run.c`](../../../runner/run.c), [`adapters/libretro/gamebloke_libretro.c`](../../../adapters/libretro/gamebloke_libretro.c), [`profiles/agb.json`](../../../profiles/agb.json), [`docs/profile-agb.md`](../../../docs/profile-agb.md), and [`docs/retroarch-first-use.md`](../../../docs/retroarch-first-use.md) describe the existing loader, runner, capture, profile, adapter, and setup boundaries.
- **High, owner decisions:** [provisional next-milestone compatibility scope](../NEXT-MILESTONE-COMPATIBILITY-SCOPE.md) and [Phase 24 SWI scope](../PHASE24-SWI-SCOPE.md) record the route-first direction, limited BIOS permission, unresolved primary SWI reference, and explicit gates. These are project decisions/evidence records, not third-party claims.
- **Medium, cross-checked official API guidance:** [Libretro core development overview](https://docs.libretro.com/development/cores/developing-cores/), [Libretro input API](https://docs.libretro.com/development/input-api/), and [RetroArch CLI guide](https://docs.libretro.com/guides/cli-intro/) describe the core callbacks, abstract input boundary, and macOS direct-load command. The official [core installation guide](https://docs.libretro.com/guides/download-cores/) documents `.dylib` as the macOS core module extension. These documents do not establish which RetroArch build is installed here or whether this title displays correctly.

## Unknowns for Route Planning

- Which blocker Drill Dozer actually reaches under the current `agb` profile and the authorized content/input tuple.
- Whether its next named checkpoint needs a BIOS provider, additional cartridge behavior, or only an existing core-path fix.
- Whether the currently installed RetroArch build, active video driver, and input mappings can deliver and display the valid frame on this host. This needs the separate permitted frontend route check; no such check was performed for this stack research.
