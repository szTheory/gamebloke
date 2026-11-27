# Requirements: Gamebloke v7.0

**Defined:** 2026-11-26
**Status:** Approved 2026-11-26
**Milestone:** First Commercial Gameplay in RetroArch

Deliver one reproducible, normal-speed commercial gameplay scene in RetroArch
with the Gamebloke Libretro module. Use a second, historically difficult scene
to learn where the current machine profile succeeds or stops.

## v7.0 Requirements

### Content and gameplay evidence

- [x] **FIX-02** — A developer can preflight the approved local candidates and
  reproduce a run from the exact core build, title revision, input and machine
  profile. The private record identifies the image by digest and records its
  source, boot mode, backup-device status and permitted use. Missing or changed
  inputs are reported before a guest runs. Retail images, identifying private
  receipts, saves and captures stay in ignored local storage. Automated public
  checks, if added, use fixtures reviewed for that environment.
- [x] **PLAY-04** — From a fresh state, a developer can reproduce Hamtaro:
  Ham-Ham Heartbreak reaching the scene after new-game name entry, or reproduce
  the first blocker within a declared bound. The record identifies the nearest
  confirmed checkpoint and distinguishes admission, guest stop, stalled progress,
  timeout and host failure when applicable. It attributes causes only when the
  evidence supports them.
- [x] **PLAY-05** — A developer can run bounded local probes of the primary
  gameplay route and identify its first unmet prerequisite. Probe Mario Kart:
  Super Circuit first. Use WarioWare, Inc. as the approved alternate when the
  primary route has a documented blocker that makes it unsuitable for this
  milestone. Record the selected title, evidence and reason for any switch.

### Libretro behavior and throughput

- [ ] **RETRO-01** — A frontend can load valid content, reset it, unload and load
  again with clean session state, including after core deinit and reinit. Null,
  short, odd-sized and oversized content and unsupported frontend formats have
  bounded, observable refusal outcomes. A valid retry starts clean after a
  refusal. An early guest stop produces a distinguishable outcome and leaves
  teardown usable.
- [ ] **RETRO-02** — An original diagnostic uses timed press, hold and release
  through the real module to produce the expected guest response and complete
  frames. A neutral-input control distinguishes spontaneous progress from input
  response. Check all ten mappings, pixel-format negotiation, post-load A/V
  information, duplicate-frame capability and reset delivery at the ABI boundary.
- [ ] **RETRO-03** — A frontend receives signed 16-bit interleaved stereo derived
  from the canonical guest-time audio path at 32,768 samples per second per
  channel. Automated evidence checks independent left and right samples, the
  cumulative cadence across frames, reset and reload isolation, and bounded
  behavior for a missing callback or a frontend that cannot consume a full batch.
- [ ] **PERF-02** — A developer can reproduce a Release throughput measurement
  for the real module in a fixed gameplay workload with fresh state, a fixed
  input sequence and video and audio enabled. Record emulated time, wall time,
  completed frames and machine-output checks together. Use a cheaper original
  diagnostic for early measurements and report the selected retail workload
  separately. Retain equivalent work and correct output when comparing builds.
  Report frame-time variation and name the measured bottleneck before optimizing.

### Installed RetroArch acceptance

- [ ] **RETRO-04** — A user can run a local preflight and launch the exact
  Gamebloke module in an identified compatible RetroArch build using isolated
  configuration and output directories. The procedure verifies executable and
  module identity, content selection and target architecture before launch.
  Gameplay audio is enabled and the selected game's controls are usable. The
  result names a launch refusal and distinguishes it from guest failure. Private
  outputs and normal RetroArch settings and saves are protected.
- [ ] **PERF-03** — The selected gameplay segment runs at normal GBA speed on
  the permitted target host with ordinary audio and video enabled and frameskip,
  fast-forward and speed hacks disabled. Unpaced module throughput reaches at
  least 1× native speed over a representative gameplay interval. Measure paced
  guest time against wall time over the live gameplay segment and report it
  separately, with frame-time variation and a tolerance fixed before the run.
- [ ] **PLAY-03** — The owner accepts one completed fresh-start Peach Circuit
  Time Trial in Mario Kart: Super Circuit, or one first-stage clear in the
  original WarioWare, Inc. under the documented alternate decision. The recorded
  session uses the Gamebloke module in actual RetroArch and shows responsive
  controls, coherent video and audible game sound. Host access and subjective
  playability are `blocking-human` gates. Objective measurements and launch
  checks are agent-run wherever the host permits them.

## Future Requirements

- Expand retail coverage with one named scenario per distinct behavior, starting
  from observed failures or a missing hardware boundary. See the
  [rolling horizon](ROADMAP.md).
- Evaluate LibFuturo Player with the qualified profile, then Playstead reuse
  once both sides demonstrate the matching profile and persistence behavior.

## Out of Scope

| Feature | Reason |
|---|---|
| General BIOS and cartridge-save compatibility | Start on `agb` direct-start. A specific missing BIOS or backup behavior can enter the scope review when a trace shows the selected scenario depends on it. Existing BIOS authority gates apply. |
| Save states, rewind, multiplayer and special cartridges | One fresh-start, single-player scene defines this milestone. |
| Hardware accuracy and physical controller qualification | Each requires its own claim, oracle and human gate. |
| Retail assets, private captures and BIOS bytes in source control or public CI | The owner authorized local access for this work. |
| New package, dependency or public API version | The existing Libretro adapter, canonical machine, and verification paths are the starting point. A change to another boundary needs a demonstrated need. |
| Public release or publication | Exact package qualification, rights and publication authority are separate decisions. |

## Traceability

Each approved requirement has one owner phase.

| Requirement | Phase | Status |
|-------------|-------|--------|
| FIX-02 | Phase 24 | Complete |
| PLAY-04 | Phase 24 | Complete |
| PLAY-05 | Phase 24 | Complete |
| RETRO-01 | Phase 25 | Pending |
| RETRO-02 | Phase 25 | Pending |
| RETRO-03 | Phase 25 | Pending |
| PERF-02 | Phase 25 | Pending |
| RETRO-04 | Phase 26 | Pending |
| PERF-03 | Phase 26 | Pending |
| PLAY-03 | Phase 26 | Pending |

---
*Requirements defined and approved 2026-11-26.*
