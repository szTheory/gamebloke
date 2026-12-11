# Gamebloke

## What This Is

Gamebloke is a new, owner-controlled Game Boy Advance emulator. It aims to be
high-quality, accurate, deterministic, and observable. Its canonical machine
core is portable and has no host dependencies. A deterministic headless runner
and small host adapters sit around it. It is for the owner's emulator portfolio
and for developers and integrators who need a GBA machine they can test,
trace, and embed. Every compatibility claim names an exact machine profile,
BIOS mode, cartridge and save device, and the evidence behind it.

## Core Value

A fresh Gamebloke instance, given a named GBA profile, content, and timed
logical input, produces deterministic, observable, evidence-backed machine
behavior. That behavior covers guest progress, machine time, CPU/device
effects, raw video, and raw audio, all observed separately, and every result
says exactly what it proves and what it does not.

## Current State

The latest completed milestone is v15.0 First Visible Session, shipped
2026-12-10 (PR #28, tag `v15.0`) with a recorded override closeout: the owner
deferred HLE-25, the owner-run RetroArch session, which remains
`blocking-human`. Its audit scored 19/20 requirements with cross-phase
integration fully wired ([v15 audit](workstreams/bios-less-service-path/milestones/v15.0-MILESTONE-AUDIT.md)).
It shipped the six-service HLE batch (CpuSet, CpuFastSet, Halt, IntrWait,
VBlankIntrWait, IRQ trampoline), the `gamebloke_hle` Libretro core option with
`capture_epoch` freshness, an evidence ceiling, a post-fix re-profile
(20.37–23.86 guest FPS, no threshold), and the first public software
prerelease `v0.2.0-alpha.1` (Linux x86_64 Libretro core). It establishes no
BIOS equivalence, compatibility, accuracy, playability, real-time behavior, or
presentation.

v14.0 BIOS-Less Service Path completed and archived 2026-12-09 (PRs #26, #27).
Its evidence ceiling is the named `hle:cpuset` subset for owned synthetic ROMs
plus one local Golden Sun replay that reached `no-bios-irq` at 198,573 cycles.

The owner is testing `v0.2.0-alpha.1` on a Steam Deck through ES-DE and will
report per-game results. v16.0 is being scoped from that feedback loop;
performance remains characterization-only until the owner sets a real-time
target.

v11.0 GBA Runtime Performance shipped 2026-12-05 (merged as 6af8857, no tag;
[v11 roadmap](workstreams/gba-runtime-performance/ROADMAP.md)). On the exact
pinned, patched MIT Arkanoid title-screen fixture, six same-session paired
Release runs measured a median 4.31 to 7.46 FPS (+73%, roughly ten times the
spread) after the preview-copy patch in `gbl_preview_advance_to`. The claim is
limited to that fixture, host, and core/neutral profile. It is no gameplay,
adapter, audio, frontend, or hardware claim, and real time (~59.7 FPS) is still
far off. The owner's 2026-12-05 RetroArch smoke test saw Golden Sun still black
(consistent with the BIOS-none SWI stop) and Arkanoid under 7 FPS (owner
report, not instrumented). CI keeps characterization only, with no speed
threshold.

v12.0 Arkanoid Gameplay Witness shipped 2026-12-05 and v13.0 Session Measurement
and In-Game Throughput shipped 2026-12-06 (see below). The v14.0 G4 decision
(S1, authored HLE for `cpuset`) was recorded 2026-12-08; v14.0 completed
2026-12-09. For v15.0 the owner kept performance characterization-only; a
real-time target remains an open owner decision for a later milestone.

v9.0 Drill Dozer was closed/rescoped at the prelaunch boundary with
`gaps_found`, not completed. No Drill Dozer load, guest progress or stop reason,
presentation, or interactive checkpoint occurred. If resumed, first prove
OS-enforced save denial on the selected RetroArch host; only then can the
existing owner-authorized local regular-`.gba`, BIOS-none, no-save smoke-test scope proceed.
See the [v9 gaps-found audit](milestones/ws-drill-dozer-startup-route-2026-12-03/v9.0-MILESTONE-AUDIT.md)
and [updated startup disposition](milestones/ws-drill-dozer-startup-route-2026-12-03/phases/28-drill-dozer-startup-diagnosis/28-STARTUP-DISPOSITION.md).

BIOS/profile authority, save access, commercial routes, frontend qualification,
LibFuturo/Playstead reuse, publication, and physical qualification remain
behind their existing evidence and owner-authority gates. No software release
or hardware qualification is claimed.

## Completed Milestone: v13.0 Session Measurement and In-Game Throughput

Shipped 2026-12-06 (PRs #21-#24, no tag). A headless Libretro session report
and validator for the Arkanoid fixture; an in-game profile that promoted two
leaves and landed two bounded, guest-work-identical speedups (6 of 6 matched
pairs each, this fixture, Darwin arm64, Release core profile); and a local
Golden Sun trace that names the first stop (Thumb SWI 0x0b, BIOS-none) with no
save-device access observed before it. Ceiling: no real-time, frontend, audio,
compatibility or hardware claim; CI stays characterization-only. Open owner
gate: G4 BIOS/HLE choice (`blocking-human`, `44-G4-OPTIONS.md`)
([audit](workstreams/libretro-session-throughput/milestones/v13.0-MILESTONE-AUDIT.md)).

## Completed Milestone: v12.0 Arkanoid Gameplay Witness

Shipped 2026-12-05 (PRs #15-#20, no tag). The patched fast-boot Arkanoid
fixture reaches an in-game state from fresh state under timed input (semantic
oracle plus no-transition control), and the in-game workload is characterized at
about 7 FPS on one host. No BIOS-none SWI/IRQ stop was met. Ceiling: patched
build, BIOS-none, headless; no speed, frontend, audio or hardware claim
([audit](workstreams/arkanoid-gameplay-witness/milestones/v12.0-MILESTONE-AUDIT.md)).

## Earlier Completed Milestone: v8.0 RetroArch Core Setup and First-Launch Readiness

**Goal:** Make the Gamebloke Libretro core and its matching metadata installable
and explicitly selectable through an isolated RetroArch setup, with automated
proof through the relocated module and clear limits on what that proves.

**Delivered:**
- The paired core and `.info` metadata install through a default-excluded,
  relocatable CMake component; package and relocated-consumer checks passed on
  Ubuntu x86_64 and macOS arm64 in the authorized hosted run.
- The setup helper prepares and validates task-local RetroArch paths and an
  explicit direct-load command without changing the normal user configuration
  or creating a persistent playlist association.
- The first-use guide documents supported platforms, setup steps, unsupported
  persistence features, and the evidence limits.
- On 2026-12-01, the owner ran the prepared diagnostic in RetroArch on a
  permitted macOS arm64 host, saw the marker, and confirmed that it responds to
  a held Right Arrow key. The app identified `Gamebloke 0.0.0`.

This is a GSD milestone closeout, not a software release. The observation does
not establish menu enumeration, `.info`-only field rendering, audio quality,
commercial compatibility, physical-controller behavior, or hardware accuracy.

## Current Milestone: v15.0 First Visible Session

**Goal:** Advance the owner-authorized Golden Sun route past `no-bios-irq` with
one bounded, specification-based HLE batch, then end the milestone on a real
RetroArch session with a valid frame and input response — a human-visible
result, not only headless JSON.

**Target features:**
- **HLE batch:** the BIOS IRQ trampoline plus `VBlankIntrWait`/`IntrWait`,
  `Halt`, and `CpuFastSet`, behind the closed `agb-hle` registry with semantic
  and refusal controls.
- **Visible session:** a real RetroArch session with a valid frame and input
  response; presentation, playability, and real-time stay `blocking-human`.
- **Post-fix re-profile:** characterization only; no speed gate.
- **jsmolka external-oracle local lane:** report pass counts; not a CI gate.
- **libfuturo adapter prototype:** thin BGR555-to-RGB24 shim validated against
  the archived Phase 21 proof bytes; no extension-request filing.

**Key context:** Performance stays characterization-only; the owner has not set
a real-time target, so the measured ~7 FPS against 59.737 Hz remains an
observation, not a gate. Research runs before requirements. The Golden Sun
replay stays local/private under the existing authorization. The rolling
horizon is refreshed in
[the v15.0 roadmap](workstreams/bios-less-service-path/ROADMAP.md).

**After v15.0:**
- **Near term:** Process brakes: cap planning-document gates, require a behavior
  test with each new gate, keep STATE short, one squash PR per phase, and prune
  stale branches, the worktree and the build directory.
- **Mid term:** Qualify RetroArch presentation only after a valid frame and a
  real-time target; owner `blocking-human` session for visible/audible/
  playability.
- **Long term:** A bounded retail route first requires OS-enforced save denial
  on the selected host. Evaluate LibFuturo Player, then Playstead reuse through
  LibFuturo, only after the core and consumer support the same named GBA
  profile and persistence behavior. BIOS work, save access, publication, and
  physical qualification retain their separate owner gates.

The owner's supplied `private/owner-roms/gba_bios.bin` is authorized for local
runtime input only. It must not be committed, uploaded, used in public CI, or
redistributed. Its identity does not establish acquisition provenance, and
this file-scoped permission does not add BIOS support or change the profile;
the separate G4 gate remains open.

## Previous Completed Milestone: v6.0 Public API Host Session Readiness

Phases 22 and 23 completed locally with all six v6.0 requirements satisfied.
The archived Phase 21 witness now has a fixture-free preflight, and an
independently built C17 consumer proves a bounded public API session, semantic
guest progress, literal raw video/audio, refusal-safe retry, and teardown. The
Playstead assessment maps six host capabilities to the exact inspected
snapshot and preserves its unknowns.

The milestone audit found no unsatisfied requirements, broken integration
links, or broken end-to-end flows. Its remaining evidence limits are the
historical Playstead snapshot and macOS-only execution of the host snapshot
helper. The full canonical CMake workflow and optional diagnostics lane passed
locally. The later hosted run passed on Linux and macOS, including sanitizers
and diagnostic toolchain checks. Software release, package publication, and
physical qualification are separate gates.

<details>
<summary>Previous completed milestone: v5.0 Deterministic Core API and Installed Consumer Proof</summary>

Phases 20 and 21 completed locally with all nine v5.0 requirements satisfied.
Gamebloke now exposes a versioned opaque C API for the supported `agb`
direct-start, ROM-only profile and an installed static component. A relocated
public-only C consumer reproduced guest semantics and literal raw video/audio
observations from the original BIOS-free diagnostic. The LibFuturo assessment
found no current GBA route or contract that carries the measured timed-input
schedule and caller-selected cycle ceiling, so adoption and contract changes
remain deferred.

The milestone audit found no unsatisfied requirements or broken flows. It
records one non-blocking evidence-breadth limit: the relocated consumer does
not repeat reset, unload, and unsupported-request refusals, though Phase 20 API
tests cover them. The diagnostic remains authorized for local Phase 21 use
only, with redistribution rights unknown. Hardware qualification is UNKNOWN.
This GSD milestone is complete locally; no software release, package
publication, hardware qualification, or Playstead route change is claimed.

</details>

<details>
<summary>Previous completed milestone: v4.0 Audio</summary>

v4.0 added guest-time behavior for PSG channels 1–4 and Direct Sound FIFO A/B,
integrated with the canonical machine clock, timers, and shared DMA arbitration.
The `agb` profile declares deterministic six-source stereo mixing and a
bounded pre-PWM S16LE capture grid. The production runner reports guest,
capture, and artifact outcomes independently. Literal PCM, replay, refusal,
profile/result, and source-bound local guest checks passed; the full v4.0
requirements and cross-phase flows were verified locally.

The output is a digital software model, not PWM or analog playback, and does
not establish physical audio accuracy or broad retail compatibility. Hardware
qualification remains UNKNOWN. The original diagnostic is permitted for local
verification; redistribution remains unknown. No hosted run, publication,
release package, or replacement of Playstead's managed mGBA route was claimed.

</details>

<details>
<summary>Previous completed milestone: v3.0 PPU Modes and Composition</summary>

v3.0 extended the canonical raw-video path into a deterministic software model
for display modes 0–5: text, affine, and bitmap backgrounds; regular and affine
objects; shared priorities; windows; color effects; mosaic; and forced blank.
Semantic pixel expectations and a bounded production-runner scene passed the
local canonical verification path. The selected 1006-cycle HBlank policy and
HBlank-edge, DMA-latch, and within-line visibility disputes remain open;
hardware qualification is UNKNOWN. The generated guest remains local-only
with redistribution rights unknown, and v1.0 `DIAG-04`/`DET-02` remain open
carryovers.

</details>

## Previous Completed Milestone: v7.0 Retail Route Triage and Diagnostic Libretro Foundation

**Delivered:** Bounded evidence for the approved local game probes and verified
Libretro lifecycle, input, video, and audio behavior through the real module
and original project diagnostic.

Both in-scope phases passed verification, and all six in-scope requirements
are satisfied. The Mario Kart route stopped at a BIOS-dependent SWI; WarioWare
has no verified endpoint. No commercial game was confirmed playable, and no
retail speed or actual RetroArch gameplay result was established. The owner
approved this scope change on 2026-11-29. See the [milestone archive](milestones/v7.0-ROADMAP.md)
and [audit](milestones/v7.0-MILESTONE-AUDIT.md).

The authorized `.gba` gameplay files remain local-only under
`private/owner-roms/gameplay-test/`. This permission does not cover BIOS or save
files, other extensions or locations, public CI, commit, upload, or
redistribution. The SWI interpretation and BIOS G4 gates remain open.
The [rolling horizon](ROADMAP.md) retains the commercial route as a later
option; v8.0 now covers the independent first-launch boundary.

## Requirements

### Validated

- ✓ **SETUP-01, DOC-01, APP-01:** The isolated direct-load setup and guide are
  complete; the owner opened the generated diagnostic through the installed
  Gamebloke core and observed visible, keyboard-responsive output in RetroArch
  on a permitted macOS arm64 host — v8.0 Phases 26–27. This does not establish
  menu enumeration, commercial compatibility, or host-audio quality.

- ✓ **PKG-01, SMOKE-01:** The opt-in Libretro module/metadata component installs
  as a relocatable pair, and the relocated module passes the generated
  no-BIOS diagnostic consumer checks. Ubuntu x86_64 and macOS arm64 package
  checks plus all required hosted jobs passed in run 46575650653 — Phase 25.

- ✓ Named `agb` machine profile with direct-start/no-BIOS boot policy, ROM-only cartridge scope, and explicit evidence labels — Phase 3, extended through Phase 10. The profile does not claim backup devices or hardware-qualified timing.
- ✓ Portable canonical machine core with caller-owned deterministic state and host services kept behind adapters — Phase 3 and Phases 7–10.
- ✓ A deterministic headless runner reports guest semantics, machine time, device/CPU observations, and supported raw video and audio separately — Phases 4, 7, and 10; raw audio was added in v4.0.
- ✓ One canonical local verification command (`cmake --workflow --preset ci`), identical to the required `CI required` check, with a negative control for every gate — Phase 1 (verified 2026-11-10: 120 tests ran/2 visible skips locally and on Linux GCC + macOS arm64; ASan/UBSan lane; hygiene and rights-signature scans; ruleset requires the check). The manifest-lint clause joins in Phase 2.

- ✓ Caller-owned deterministic machine state, timing-bearing checked bus, declared GBA map/mirror/width policies, and transactional copied-ROM loading with bounded advisory diagnostics — Phase 3. Timing/fill/latch policies are not hardware qualification.
- ✓ Owner-authorized logo-window authority and normal/sanitized production-header comparison witnesses — Phase 3. Only the digest is published; no provenance, redistribution or game-compatibility claim follows.

- ✓ Bus-backed bounded ARM/Thumb subset, explicit pipeline/modes/exceptions, neutral mailbox inspection, category traces, exact machine-time JSON results and installed CLI relocation — Phase 4. Full ISA diagnostics remain Phase 5; timing/latch policies are unverified and trace writes currently retain the bus result zero.
- ✓ Profile version 4 names the direct-start/no-BIOS CPU policy and implemented/excluded operand scope; actual producer results preserve dispute disclosure — Phase 4.
- ✓ One shared machine-time path, four timers, explicit bus/internal cycle accounting, and an original BIOS-free Timer 0 polling guest — Phase 7. Selected timing costs remain project-model evidence, not hardware qualification.
- ✓ Device IRQ requests, CPU eligibility/acceptance/entry, HALT wake, and timestamped logical keypad input remain separately observable — Phase 8. These deterministic policies do not establish GBA IRQ latency or physical-controller behavior.
- ✓ WAITCNT-aware bus costs, four-channel DMA arbitration, CPU pause/resume, and device events on the shared clock — Phase 9. Startup and latch policies remain project-selected or disputed, not hardware qualification.
- ✓ Deterministic PPU line events and raw mode-3 BGR555 frames with semantic pixel checks, complete-frame validity, and explicit latch/dispute evidence — Phase 10. Other display modes and effects remain out of scope.
- ✓ Original BIOS-free Playable 0 diagnostic guest runs through the Gamebloke Libretro module and a dependency-free terminal host; the owner accepted the visible local demo — Phase 10. This is not retail compatibility, hardware qualification, or redistribution approval.
- ✓ The Libretro adapter uses the official ABI header and canonical machine implementation; the terminal fallback adds no runtime dependency or second emulator core — Phase 10.
- ✓ Cheap event-boundary and exact test-selection checks run before dependent longer suites, with negative controls for missing or empty selection — Phase 7 and the current Phase 9/10 fast paths.
- ✓ Text, affine, and bitmap backgrounds render semantic pixels across modes 0–5 through canonical video memory, with profile/runner capability agreement and bounded address behavior — Phase 12. The renderer remains a deterministic software model; layer composition and display effects are later phases.
- ✓ Regular and affine OBJ rendering compose with backgrounds and backdrop through a shared priority policy, with bounded object work and semantic pixel evidence — Phase 13. Mode capabilities remain partial; priority and timing behavior are deterministic software policy, not hardware qualification.
- ✓ Window masks, color effects, mosaic, and forced blank produce declared semantic raw pixels with deterministic region and boundary behavior — Phase 14. This remains a software model, not hardware qualification.
- ✓ CPU/DMA video-memory accesses retain the selected existing bus behavior, while a bounded production-runner scene reports semantic pixels, machine time, guest progress, complete-frame status, and capability evidence — Phase 15. HBlank, DMA-latch, and within-line visibility disputes remain open.
- ✓ Guest-time PSG 1–4 and Direct Sound FIFO A/B behavior, fixed-grid six-source pre-PWM stereo mixing, and bounded production-runner PCM evidence — v4.0 Audio (2026-11-23). The diagnostic is local-only with redistribution unknown; hardware qualification remains UNKNOWN.
- ✓ **API-01–API-05:** Versioned opaque Gamebloke C API v1 for the supported `agb` direct-start, ROM-only machine, with caller allocator callbacks, extensible sized structs, bounded advancement, caller-owned outputs, and documented refusal postconditions — Phase 20. This records the source contract; it does not claim a separately versioned binary package or release.
- ✓ **CONS-01, EVID-01, EVID-02:** Relocated public-only C consumer and local original BIOS-free diagnostic proof with semantic guest checks, literal raw A/V observations, provenance, refusal controls, and retry evidence — Phase 21. The diagnostic and generated ROM remain authorized for this local phase only; redistribution rights and hardware qualification remain unknown.
- ✓ **INT-01:** LibFuturo fit assessed against the measured installed consumer — Phase 21. Gamebloke v1 remains the only demonstrated GBA route; adoption, contract changes, and Playstead integration remain separate decisions.
- ✓ **EVID-03:** The archived installed-consumer witness can be located and preflighted using metadata only, with missing records refused before fixture setup — v6.0 Phase 22.
- ✓ **FIX-01, CONS-02, CONS-03, API-06:** A rights-bounded fixture and relocated C17 consumer establish one deterministic public-API session, literal machine outputs, and failure-atomic retry behavior — v6.0 Phase 23.
- ✓ **INT-02:** A source-cited report maps the measured host boundary to one exact Playstead snapshot while preserving unsupported behavior and unknowns — v6.0 Phase 23. The current live checkout has since changed; the report is historical.
- ✓ **FIX-02, PLAY-04, PLAY-05:** Bounded local candidate admission, first-blocker evidence, and a non-ready route handoff with the independent Hamtaro result — v7.0 Phase 24. The primary route remains blocked; this does not establish commercial compatibility.
- ✓ **RETRO-01–RETRO-03:** The real Libretro module passes a scripted dynamic-consumer check for lifecycle and content refusals, timed logical input, complete-frame and duplicate-frame behavior, and bounded canonical stereo PCM — Phase 24.1. The generated diagnostic and check remain local-only; this does not establish retail compatibility, physical hardware behavior, or RetroArch presentation.

### Active

- **PERF-01–PERF-05:** v11.0 fixture-specific Release measurement, timing
  separation, profile-confirmed bottleneck attribution and improvement, and a
  measured CI disposition. Full wording is in the [v11 requirements](workstreams/gba-runtime-performance/REQUIREMENTS.md).
- **v15.0 HLE batch and visible session:** a closed-registry HLE batch (IRQ
  trampoline, `VBlankIntrWait`/`IntrWait`, `Halt`, `CpuFastSet`), a real
  RetroArch session with a valid frame and input response, a characterization
  re-profile, a jsmolka local pass-count lane, and a thin libfuturo adapter
  prototype. Full wording will be in the v15.0 requirements.

The v9.0 **DRILL-01–DRILL-07** route requirements remain incomplete and
deferred after its `gaps_found` closeout: the audit found none fully satisfied,
four partial, and three unsatisfied. They do not represent completed gameplay;
resume only after the selected RetroArch host proves OS-enforced save denial.
See the [v9 audit](milestones/ws-drill-dozer-startup-route-2026-12-03/v9.0-MILESTONE-AUDIT.md).

Fixture provenance remains required for every added test image; a digest proves identity, not redistribution rights.

### Future

- [ ] Expand ARM7TDMI ARM/Thumb coverage and source-qualified timing beyond the implemented subset; prefetch and incomplete hardware cost mappings remain explicit gaps
- [ ] Explicitly modeled cartridge backup devices, selected from a real consumer need. Save type is never inferred from a filename or title.
- [ ] Complete per-fixture rights review for any scenario intended for redistribution; the current generated guest remains local-only
- [ ] Named benchmark workloads measured only after a correctness baseline exists
- [ ] **PERF-02, RETRO-04, PERF-03, PLAY-03:** The original v7.0 commercial workload measurement, commercial-content launch, normal-speed segment, and owner-accepted gameplay requirements. They remain deferred until SWI meaning, profile/BIOS authority, and a rights basis for the selected content are settled. The v8.0 host permission and generated-diagnostic launch do not authorize commercial-content use. Full wording is preserved in the [v7.0 requirements](milestones/v7.0-REQUIREMENTS.md).

### Out of Scope

These are deferred, not abandoned. Each records what evidence would promote it.

- Bundling Nintendo BIOS bytes, commercial ROMs, private saves, or unlicensed fixtures. Rights boundary; never in source control or public CI.
- GB/CGB backward-compatibility mode. It is a distinct machine/CPU mode, and GabbaBoy owns the separate GB/CGB core. Promote only with an explicit owner decision and a profile.
- Link cable multiplayer, Wireless Adapter, e-Reader, and other accessories. Deferred profiles. Promote when a concrete user outcome and test evidence exist.
- Specialty cartridge devices (RTC, solar, tilt/gyro, rumble). Deferred until a cartridge profile requires them and fixtures exist.
- Universal "all retail games" compatibility claims. Compatibility is stated per profile, per evidence.
- Physical hardware qualification and physical controller qualification. Human gate; needs owner hardware and authority.
- Public binary releases and announcements. Repo visibility is settled (public), but publishing release artifacts stays an owner gate.
- Retail workload throughput and commercial-game playability. The approved route stopped at a BIOS-dependent SWI and the alternate has no verified endpoint; revisit only after SWI/profile authority and content rights are resolved and a new scope is approved. The v8.0 host permission is limited to the generated diagnostic.
- Automatic replacement of Playstead's managed mGBA route. Not assumed; any Playstead integration needs its own decision.
- Choosing the project license. Owner gate (see Key Decisions).

## Context

- **Portfolio:** The owner keeps several emulator projects, all C/CMake with MIT licenses where present (GabbaBoy GB/CGB, Nesturbator, Cogmaster, Muhtari, Glueyneo, Superfriendo, DuoSpool, Lynxplosion, iamverysmartvision, Schwaystation). These are engineering lessons only. Their hardware, APIs, gates, and stops do not transfer.
- **Playstead:** It currently uses a managed mGBA process adapter for GB/GBC/GBA (pinned macOS 26/arm64). Its persistent-save qualification is GB/GBC-focused, and its GBA regression is limited to restore/Continue-menu. Gamebloke must find its own value beside this route.
- **LibFuturo** (`~/projects/libfuturo`): an experimental synchronous C API (frame-oriented advance, logical buttons, bounded work, caller-owned software A/V buffers, profile-defined media/state). It has no GBA profile. It is a candidate integration, not an accepted dependency.
- **Historical reach:** Nintendo reports 81.51M GBA units and 377.42M software units. This is distribution history, not current demand.
- **Hardware references:** AGB Programming Manual (mirror), ARM7TDMI TRM, GBATEK, Tonc/gbadoc. Candidate test suites: mGBA suite, jsmolka gba-tests, NanoBoyAdvance hw-test. Each needs a per-fixture rights/BIOS/output review.
- **Bootstrap pack:** `.planning/bootstrap/` (dated 2026-11-09) is research input, not specification.
- **Repository state at init:** No source code. Public GitHub repo `szTheory/gamebloke` was created on 2026-11-09 at the owner's direction so CI can run early.
- **Current implementation:** C17/CMake core, deterministic headless runner, Libretro module, dependency-free terminal frontend, and versioned opaque C API with an installed static component. The v6.0 relocated consumer demonstrates guest semantics, timed input, literal raw video/audio, and refusal/retry behavior. The shared machine-time path drives timers, CPU IRQ/HALT sampling, WAITCNT-aware bus costs, DMA arbitration, PPU boundaries, PSG/Direct Sound, and raw media capture. PPU modes 0–5 and the six-source audio mixer retain semantic, replay, and production-runner evidence. Selected timing remains project-model policy: Game Pak prefetch is unmodeled; DMA-latch, HBlank, and within-line visibility disputes remain open; hardware qualification is UNKNOWN. Phase 21 and 23 diagnostics have separate local-use grants; neither implies redistribution. LibFuturo adoption and contract changes are deferred; Phase 6 `DIAG-04` and `DET-02` remain open.
- **v7.0 result:** The retail triage path records its first blocker and keeps the alternate unselected without a verified endpoint. The real Libretro consumer now checks session lifecycle, timed input, complete and duplicate frames, and bounded stereo PCM with a local-only diagnostic. No BIOS provider or BIOS content was used.
- **v8.0 result:** The paired core/metadata install, relocated consumer, isolated setup, and first-use guide passed their checks. The owner confirmed the generated diagnostic opens through the installed core and responds to keyboard input in RetroArch on a permitted macOS arm64 host. The direct-load observation is diagnostic evidence, not commercial-game, menu-discovery, audio-quality, or hardware-accuracy evidence.
- **v6.0 verification and integration:** Six requirements and two phases passed local verification. The Playstead report describes its captured historical source state. The integration PR and two CI follow-ups are on `main`, and the latest required hosted check passed. [Hosted CI](https://github.com/szTheory/gamebloke/actions/runs/45755215519)

## Constraints

- **Rights:** No Nintendo BIOS, commercial ROMs, private saves, or unlicensed fixtures in source control or public CI. A matching hash proves identity, not redistribution rights.
- **Portability:** The canonical core is independent of host files, wall-clock scheduling, device discovery, UI, A/V devices, and durable save policy.
- **Determinism:** Fresh isolated state plus explicit timed input must produce repeatable results. Hashes alone prove repeatability, not accuracy.
- **Dependencies:** Keep the tree small and flat. Each dependency needs a documented reason (lifetime, platform, license, supply chain).
- **Security:** ROMs, BIOS, saves, and metadata are untrusted input. Validate lengths and extents before allocation or mutation. Refused operations have documented postconditions.
- **Evidence:** Owner decisions, source facts, observations, measurements, inferences, recommendations, and unknowns are labeled distinctly.
- **Human gates:** Publication, copyrighted content, physical qualification, licensing, and subjective product review stay explicit owner gates.
- **Performance:** Establish correctness and named workloads first. Never trade correct output for speed.

## Verification and Iteration Policy

- **Owner preference (2026-11-24):** Aim for zero owner UAT on objective behavior. The agent should run useful local CLI/API checks and inspect their results, then add distinct integration or smoke checks where they provide more evidence. Keep throwaway checks local when they have no recurring CI value. Ask the owner only for subjective judgment, physical access, rights, publication authority, credentials, or another action that genuinely requires them. Explain why each remaining human check cannot be automated and preserve it as a `blocking-human` gate.
- Shift verification left. For each requirement, automate observable behavior at the smallest useful seam, then add integration, end-to-end, or smoke coverage only when it proves a distinct cross-component risk. Use deterministic inputs, semantic assertions, and meaningful negative controls for important gates.
- Prefer useful automated evidence over manual UAT for repeatable behavior. Before handing work to the owner, inspect the actual local result and its limits. Convert repeatable manual checks into automated checks when they provide trustworthy feedback. Keep owner-only decisions—rights, physical hardware, subjective playability, product preference, and publication—explicit; automation must not impersonate owner acceptance.
- Do not put every check in CI. Add or retain CI work when it catches a distinct recurring failure class at worthwhile runtime and maintenance cost. Keep one-off or exploratory checks local when they provide useful feedback without recurring CI value.
- Put cheap static consistency checks, including repository-wide shell signal-handler scans, in the existing pre-compiler CMake preflight when they can prevent expensive build/test work. Retain the in-suite gate and its negative controls.
- In GitHub Actions, make required fast checks explicit prerequisites of expensive build, sanitizer, diagnostics, packaging, or release jobs when the workflow semantics allow it. Keep the required-check aggregator and failure visibility intact, and test the dependency with a negative control so a cheap-gate regression cannot silently launch the full matrix.
- Before waiting on a long or costly hosted CI/CD run, run the useful canonical local checks and cheap deterministic consistency/selection gates first. Use `act` to reproduce GitHub Actions behavior when it supports the workflow path and materially shortens feedback; record unsupported runner, service, secret, or event differences. Local emulation does not replace host-specific or hosted qualification.
- For Docker or `act` runs, use identifiable `gamebloke-<task>-` names for task-owned images, containers, networks, and temporary volumes, with project/task labels where supported. After the run, inspect and remove only its disposable containers, networks, images, and volumes; never run broad prune commands that can delete shared caches or owner data. Record resources intentionally retained for reuse.
- After verification or other long-running work, stop task-owned jobs and processes and release their CPU, memory, disk, ports, database connections, and other temporary resources. Remove scratch outputs once compact evidence is captured; retain only artifacts needed for reproducibility or an explicit later check. Scope cleanup to resources created for the task and do not disturb shared caches or owner data.
- After every CI or release (CD) run, inspect measured critical-path time across setup, configure, build, test, packaging, and artifact steps. Look for duplicate work and low-risk changes that shorten the next feedback loop; move cheap deterministic rejection checks before long suites. Preserve negative controls, required coverage, evidence quality, and release authority. Keep emulator throughput separate from CI/CD wait and processing time.
- For expensive serial CI test presets, stop scheduling tests after the first failure. A red run cannot become green from later checks; preserve complete required coverage on passing runs, then use focused selectors to diagnose and verify fixes before rerunning CI.
- Reuse valid results when their source, configuration, fixture, and toolchain inputs are unchanged. Refresh only affected evidence; do not rerun a whole matrix by habit. Record what each result proves, skips, and leaves unknown.
- Record recurring bottlenecks and effective low-disruption remedies as project lessons. Prefer measured changes; do not add caches, dependencies, or concurrency solely on intuition, and do not trade correct output or trustworthy evidence for speed.
- At verification checkpoints, first determine whether a human-needed item has a useful local, deterministic, or contract-level check. Run and inspect that check when authorized, persist the evidence, and ask the owner only for a remaining material judgment or authority gate. Do not reopen a resolved judgment without new evidence.
- Keep GSD's `end-of-phase` verification mode to batch any unavoidable human review. Do not ask for routine acknowledgements or repeat a human check when existing machine evidence already covers it; give unavoidable judgments an explicit `blocking-human` gate so autonomous mode cannot auto-approve them.
- Apply the same cost and evidence discipline to release checks: run cheap integrity, rights, and package-consistency checks before expensive workflows; measure release/CI critical paths; keep publication and release authority with the owner.

## Milestone and Phase Scoping Policy

- At each new-milestone boundary, refresh the rolling roadmap across near-, mid-, and long-term horizons, then start from a concrete recommended next scope with alternatives. Do not restart with an open-ended “what next?” question when the roadmap and current evidence already support a recommendation. Surface a material choice only when it changes product direction, rights, authority, risk, cost, or an irreversible action.
- Apply the same evidence-first discovery to phase discussions. Identify the actual decision, then use only the relevant technical, product, QA, security, performance, design, and operations lenses for it. Fan out read-only research with subagents when independent work saves time or context; include an adversarial review and stop when another pass is unlikely to change the recommendation, material risk, or evidence plan.
- Prefer primary and authoritative sources, and inspect current repository evidence. Keep owner decisions, source facts, project observations, measured results, inferences, recommendations, and unknowns distinct. Capture provenance and the practical limit of each source; agreement with another emulator or repeatable output alone is not hardware truth.
- Return one recommended path, the scope and exclusions, main tradeoffs, a verification direction, and near-/mid-/long-term roadmap alternatives. Update the rolling roadmap and retain high-signal lessons in `.planning/` with provenance so future discussions can start from them without repeating settled discovery. Once the owner confirms a scope, carry it through formal requirements and roadmap creation; leave per-phase discussion, planning, execution, and verification to their OpenGSD workflows.
- This upstream scoping supports OpenGSD; it does not replace its formal requirements, roadmap validation, phase planning, execution, or verification workflows.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Project name "Gamebloke" (owner) | Owner reviewed the old Apple IIe name collision and accepted reuse. Not trademark clearance. | ✓ Settled |
| Build a new GBA emulator (owner) | Broad console coverage with an owner-controlled core | ✓ Settled |
| Autonomous OpenGSD with a rolling roadmap (owner) | Routine reversible work proceeds; material choices are surfaced | ✓ Settled |
| Automate objective verification by default (owner, 2026-11-24) | Prefer useful local and CI automation; leave only genuine subjective or authority decisions for owner review, with explicit human gates | ✓ Adopted in Verification and Iteration Policy |
| Gamebloke does not assume it replaces Playstead's mGBA route (owner) | Value beside mGBA must be identified and measured | ✓ Settled |
| Differentiator beside managed mGBA (owner, 2026-11-23) | Prove a deterministic, inspectable, embeddable core through a real installed consumer; do not claim a compatibility advantage or replace the route | ✓ Accepted as v5.0 scope |
| First machine profile (model/region/BIOS mode) | Phase 3 established `agb`, direct-start/no-BIOS, and ROM-only scope; later profiles require separate evidence | ✓ Initial profile established; no broad compatibility claim |
| BIOS and boot policy | Phase 3/4 selected direct-start with no bundled BIOS; G4 still gates any authored stub | ✓ No-BIOS policy is explicit; other boot modes remain future scope |
| CPU/system timing architecture | Phases 7–10 use one machine-owned event/time path and shared bus accounting | ✓ Architecture established; exact hardware timing and prefetch remain incomplete or unqualified |
| Cartridge format and backup-media scope | Current profile accepts ROM-only content; backup devices remain deferred | ✓ Current scope documented; CART-01 and other save media remain future work |
| First diagnostic and playable fixture | Phase 10 original BIOS-free demo ran locally and was accepted under G6; manifest keeps it local-only | ✓ Scoped demo accepted; redistribution rights remain unknown |
| Implementation language, build, API/ABI | C17/CMake core; official Libretro ABI adapter; versioned opaque Gamebloke API v1 delivered in Phase 20 | ✓ The public source contract and its installed component are verified; package publication and long-term binary compatibility remain separate |
| Host platform and installed consumer | Phase 10 local terminal host runs the Libretro module; Phase 21 adds a relocated public-only C consumer | ✓ Both host paths are locally verified within their stated scopes |
| API v1 evolution and allocation (owner, 2026-11-24) | Use `gbl_v1_*` symbols and sized extensible structs; let the caller choose allocation through callbacks | ✓ Implemented in Phase 20; API revisions and callback lifetime remain explicit |
| LibFuturo fit | Compare the current contract to the real Gamebloke consumer before adoption | ✓ Assessed in Phase 21; no current GBA route or matching single-advance timed-input/caller-cycle-budget contract was demonstrated. Defer adoption and contract changes pending a GBA-specific proof. |
| Public GitHub repo `szTheory/gamebloke` (owner, 2026-11-09) | Owner wants CI running early. No PII or credentials committed; noreply git identity. | ✓ Settled |
| Required check `CI required` on `ubuntu-26.04` + `macos-26` (arm64), actions SHA-pinned, `main` protected by a PR-only ruleset with no bypass actors (owner-authorized, 2026-11-10) | One command, same verdict locally and in CI; nothing reaches main except through a green PR | ✓ Good (Phase 1) |
| Standing PR policy for Phases 2-6: one PR per phase, squash-merged through the ruleset when CI required is green; stop on red; no bypass or settings changes (owner, 2026-11-10) | Ruleset only accepts PRs; keeps CI proof per phase | Remains the policy; Phase 6 is local and incomplete, with hosted evidence still open |
| Owner-authorized logo authority (2026-11-10) | Owner supplied two existing local files and delegated ignored copies, hashing and checks; only the shared digest is published | Verified, owner-accepted and activated on main through PR #6. No rights/provenance inference. |
| Canonical CPU/runner evidence boundary (Phase 4) | One bus-backed interpreter, whole-unit budget/trace preflight, distinct status/semantic/time/claim/limits, build-time fixture authority | Verified in local/hosted checks and independent reviews; later diagnostic evidence remains scoped, with DIAG-04/DET-02 open as recorded in Phase 6 |
| IRQ, HALT, and timestamped input boundary (Phase 8) | Keep device requests separate from CPU sampling/entry and HALT wake; keep input deterministic and model-scoped | Verified locally; no BIOS handler, hardware latency, physical-controller qualification, or carryover closure is claimed |
| WAITCNT and DMA evidence boundary (Phase 9) | Route bus costs and DMA through shared machine time; label selected startup/latch behavior and preserve disputes | Verified locally; no hardware timing, latch qualification, hosted evidence, or fixture-rights conclusion is claimed |
| Time and timer evidence boundary (Phase 7) | Keep one-cycle non-ROM costs and timer edge choices project-selected; separate semantic guest completion, IF request, and model cycles | Verified locally as model evidence; no GBA timing qualification is claimed |
| IRQ/HALT and logical input boundary (Phase 8) | Keep device IF, CPU eligibility/entry, HALT wake, and timestamped host-neutral input distinct | Verified locally; no BIOS handler, hardware IRQ latency, or physical-controller behavior is claimed |
| PPU and Playable 0 boundary (Phase 10) | Use explicit PPU events, complete supported mode-3 frame capture, semantic pixel checks, and a local host; preserve HBlank evidence and dispute labels | Verified locally; the owner accepted the original diagnostic demo only; no hardware, retail-game, audio/save, or redistribution claim is implied |
| v4.0 Audio scope and raw capture policy (owner, 2026-11-22) | Add PSG 1–4 and Direct Sound FIFO A/B on guest time, with bounded pre-PWM capture at fixed 32,768 Hz stereo S16LE and explicit model-policy labels | ✓ Completed locally 2026-11-23; no host playback, publication, redistribution, PWM/analog-output, or hardware qualification claim |
| Local interactive host boundary (Phase 10) | Reuse the canonical machine through the official Libretro ABI; use a dependency-free terminal fallback after managed RetroArch launch denial | Verified locally; no policy bypass, second core, or runtime dependency was added |
| v2.0 owner judgment (2026-11-19) | The owner ran the terminal demo and accepted the visible original BIOS-free diagnostic behavior | ✓ Accepted for scoped Playable 0 demo; broader compatibility, hardware, physical-controller, and rights decisions remain open |
| v3.0 PPU scope (owner-prepared recommendation; 2026-11-19) | Extend the mode-3 path to functional modes 0–5 and common composition through raw video, preserving explicit project-model and hardware-evidence limits | ✓ Completed across Phases 11–15; deterministic model and local production-runner evidence only; hardware qualification remains UNKNOWN |
| Background rendering and CI iteration (Phase 12) | Keep sampled-row rendering bounded, validate semantic colors and address edges, and run cheap exact-selection checks before longer suites | Verified locally; review fixes passed focused and full canonical checks. Retain two-worker CTest because this run did not support a safe faster setting |
| OBJ composition and bounded work policy (Phase 13) | Preserve source identity and transparency through one shared comparator; use explicit within-class ties, document OBJ-over-BG equal-priority behavior as project policy, and bound each row to 1,226 abstract work units | Verified locally with semantic pixels and causal controls; deterministic software behavior only, hardware ordering and timing remain UNKNOWN |
| Display effects and production access (Phases 14–15) | Compose windows/effects/mosaic/forced blank over sampled rows; keep current VRAM/palette/OAM bus access behavior and label unresolved timing disputes | Verified locally through semantic vectors and a bounded production runner scene; no access denial/stalls were introduced and no hardware qualification is claimed |
| Evidence guide clarity (owner, 2026-11-11) | Owner explicitly accepted the explanation after software-evidence and rights/qualification limits were stated | ✓ Accepted; no rights grant or hardware/game claim |
| v6.0 host-session fixture authority | Use a distinct project-authored fixture only under its recorded local Phase 23 authority; bind source, notice, image, and receipt before accepting evidence | ✓ Verified locally; no upload, public CI use, or redistribution authorized |
| v6.0 Playstead fit evidence | Bind the fit report to an exact read-only source snapshot and refuse when live fingerprints change | ✓ Implemented; report remains historical until an owner selects a clean current baseline |
| v6.0 CI iteration gate | Make the measured fast hygiene job prerequisite to expensive CI jobs; keep required-check visibility and mutation controls | ✓ Local workflow policy, missing-gate control, hygiene, and diagnostics passed; no hosted run claimed |
| v6.0 archive-aware report lookup | Resolve one active or archived Phase 23 report and fail when both or neither path exists | ✓ Four local path controls passed; report remains available after milestone archival |
| Automation-first verification and CI efficiency (owner, 2026-11-16) | Shift repeatable verification left; minimize UAT through useful automated evidence; use CI for recurring value; preflight long work and inspect measured critical paths without weakening checks | ✓ Adopted as the default in Verification and Iteration Policy above |
| Evidence-first milestone and phase discussions (owner, 2026-11-19) | Start from roadmap recommendations and options; use relevant parallel research, primary sources, an adversarial pass, provenance, and a diminishing-returns stop; apply the same approach to milestone and phase scope | ✓ Adopted in Milestone and Phase Scoping Policy above |
| Carry v1.0 Phase 6 evidence gaps into v2.0 (owner, 2026-11-15) | Archive v1.0 while preserving ARM/Thumb source-bound evaluation (`DIAG-04`) and hosted Linux x64 GCC/Clang (`DET-02`) as open; do not relabel local results as passes for those claims | Recorded in `.planning/STATE.md` and the archived v1.0 audit; no hosted run or publication authorized |
| First commercial-game evidence (owner, 2026-11-26) | Combine a short, acclaimed baseline with a named hard scene. Use one representative per distinct technical problem as later coverage expands. | Original v7.0 plan; the route is unresolved and no gameplay claim was made. |
| v7.0 scope revision (owner, 2026-11-29) | Close the milestone at route triage and the diagnostic Libretro foundation; move throughput and actual commercial gameplay to future scope. | Approved. No playable commercial game, retail-speed result, software release, or hardware qualification is claimed. |
| Diagnostic Libretro session boundary (Phase 24.1) | Keep the generated diagnostic in the local-only lane; send NULL duplicate frames only after an accepted affirmative frontend capability query | Lifecycle, input, video, and audio behavior verified through the real module. Commercial route and BIOS G4 remain open. |
| Local gameplay file boundary (owner, 2026-11-26) | Permit local bounded use of regular `.gba` entries directly in `private/owner-roms/gameplay-test/`; exclude subdirectories and other extensions. Phase 24 stays limited to its three approved candidate roles. | Local use only; no BIOS/save expansion, commit, public CI, or redistribution |
| v8.0 RetroArch setup scope (owner, 2026-11-30) | Promote core+metadata installation, isolated explicit selection of the generated diagnostic, and relocated-module proof. Do not add persistent playlist association; actual application launch remains gated on a permitted host. | ✓ Completed locally; owner confirmed the direct diagnostic launch on a permitted macOS arm64 host. No commercial-content authority, software release, or hardware qualification follows. |
| Owner-supplied `gba_bios.bin` (owner, 2026-11-30) | The exact local file may be used as runtime input, but its bytes stay out of Git, uploads, public CI, and redistribution. Identity is not provenance; no profile or BIOS-support change follows. | Local-only file permission; G4 remains open |
| OSS/homebrew evidence ladder (owner, 2026-12-02) | Continue with source-built OSS/homebrew routes until distinct evidence reaches diminishing returns; retain exact profile, fixture rights, no-save, and evidence-ceiling gates. | v10.0 approved; no commercial-compatibility-gap estimate follows |
| Phase 31 rkanoid recurring test disposition | Keep the admitted source-built input-to-frame/replay route in the existing ARM lane based on measured local value and cost; do not add a lane. | Verified locally at fixed revision; semantic gameplay witness and hosted timing remain unestablished |
| v11 measurement authority (Phases 35–36, 2026-12-04) | Use unprofiled Release receipts for throughput and repeated native samples only for attribution; keep the workload, input, and output boundaries receipt-bound. | Phase 36 identified the leading source-backed caller and retained one bounded candidate; Phase 37 must prove any gain beyond baseline variation |
| Phase 36 preview candidate boundary (2026-12-04) | Remove only `gbl_preview_advance_to`'s helper-local copy while keeping each caller's private transaction candidate for refusal atomicity. | Patch remains in ignored local evidence until Phase 37 reconstructs and measures it |
| Project license | Owner authority. The repo is public with no LICENSE file yet, so default copyright applies until the owner chooses one. | — Pending (owner gate) |

## Evolution

This document evolves at phase transitions and milestone boundaries. The
project core value and product description remain accurate. v14.0 BIOS-Less
Service Path is the latest completed internal milestone, v15.0 First Visible
Session is active, and v9.0 is closed with gaps at the prelaunch boundary. The
rolling roadmap keeps the bounded HLE batch and the first human-visible session
first, then RetroArch/retail, LibFuturo/Playstead, BIOS, save, publication, and
physical qualification behind their stated evidence and owner-authority gates.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check: still the right priority?
3. Audit Out of Scope: reasons still valid?
4. Update Context with current state

---
*Last updated 2026-12-09 after starting v15.0 First Visible Session; no software release or hardware qualification is claimed.*
