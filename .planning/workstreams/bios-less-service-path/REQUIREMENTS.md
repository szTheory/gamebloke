# Requirements: Gamebloke v15.0 First Visible Session

**Defined:** 2026-12-09
**Core Value:** Deterministic, observable, evidence-backed machine behavior
where every result says exactly what it proves and what it does not.

## v1 Requirements

### Contract, registry, and boot state

- [x] **HLE-11**: The closed HLE registry gains an explicit `kind` (`swi` |
  `irq`) and the named services `cpufastset`, `halt`, `intrwait`,
  `vblankintrwait`, and `irq`; unknown, empty, duplicate, or misspelled names
  are refused at profile time; the `agb` v16 profile and its pins remain
  unchanged.
- [x] **HLE-12**: The runner accepts a bounded comma-separated provider list and
  maps it to the HLE mask; unknown or malformed tokens refuse the run with a
  stable result; the mask-0 no-BIOS path stays byte-identical.
- [x] **HLE-13**: The `agb-hle` profile v2 declares the full provider/service
  list and an explicit project-selected BIOS boot state (`SP_irq=0x03007FA0`,
  `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`, `0x03007FF8=0`, `0x03007FFC=0`),
  applied once after reset and ROM load and re-applied after every reset; the
  state is labeled project-selected, not BIOS equivalence.

### IRQ trampoline

- [x] **HLE-14**: When the IRQ HLE bit is set and a boundary IRQ is accepted, the
  machine enters IRQ mode, pushes `{r0-r3,r12,lr}` to the IRQ stack, loads the
  ARM handler at `0x03007FFC`, and returns through a sentinel; with the bit
  clear, the `no-bios-irq` stop remains byte-identical.
- [x] **HLE-15**: The trampoline does not acknowledge `IF`, does not write
  `0x03007FF8`, does not set `IME` or `IE`, and does not install a default
  handler; the guest handler owns those effects.
- [x] **HLE-16**: Handler pointers that are zero, in BIOS/unused/I-O space,
  unaligned, or unmapped produce a named terminal HLE stop with a distinct
  reason; all four documented return forms are intercepted; a nested entry is
  refused or bounded with a named stop.
- [x] **HLE-17**: Unit tests cover the trampoline matrix (four return forms,
  pointer classes, Thumb bit, nested policy) and a mask-0 negative control; trace
  and instruction counts remain stable.

### Wait services

- [x] **HLE-18**: `Halt` maps to the existing HALTED state, wakes on
  `(IE & IF) != 0` independent of `IME` and `CPSR.I`, returns immediately when an
  interrupt is already pending, and does not clear `IF`.
- [x] **HLE-19**: `IntrWait` preserves the caller's `CPSR.I`, does not set `IE`,
  forces `IME=1`, waits on the 16-bit flag word at `0x03007FF8` while the guest
  handler runs, clears matched bits on return, and completes the `r0=0`
  immediate case; `VBlankIntrWait` is `IntrWait(1,1)`.
- [x] **HLE-20**: Per-service SWI planner dispatch replaces the hardcoded CpuSet
  planner; tests prove each service gets its own plan/executor and `cpuset`
  stays byte-identical.

### CpuFastSet and integration

- [x] **HLE-21**: `CpuFastSet` uses its own decode: 32-bit units,
  `count = r2 & 0x1FFFFF`, fill bit 24, no bit-26, count rounded up to 8-word
  blocks with documented overshoot, source guard on the rounded 32-bit-wrapped
  span, and count 0 aborts; register effects follow the recorded policy.
- [x] **HLE-22**: Owned synthetic service ROMs and evidence rows cover the batch
  in public CI; an installed-consumer/relocation check proves the profile and
  claim survive install; public CI uses only owned synthetic content.

### Visible session

- [x] **HLE-23**: The Libretro adapter exposes a `gamebloke_hle` core option
  (`none` default, `agb-hle`), installs the mask after load, and re-applies the
  mask and boot state after every reset; the default `none` path stays unchanged.
- [x] **HLE-24**: A per-run frame epoch and capture-completeness observation
  distinguishes a fresh valid 160-row frame from stale pixels; a no-input control
  and a held-input session prove a guest-visible input response.
- [ ] **HLE-25**: An owner-run RetroArch session on a permitted host records a
  fresh valid frame and input response; presentation and playability remain
  `blocking-human` and are not claimed from the automated proof.
- [x] **HLE-26**: A local/private Golden Sun replay under `agb-hle` records loader
  admission, the next stop, frame validity, save access, and presentation
  separately; it makes no compatibility, accuracy, or playability claim.

### Local lanes and evidence

- [x] **HLE-27**: A post-fix re-profile reuses the existing harnesses and reports
  the measured rate against 59.737 Hz, bound to the exact fixture, build,
  profile, and guest-work counters; there is no speed threshold.
- [x] **HLE-28**: A jsmolka local lane reports pass counts derived from a
  source-bound table ("passed before a named profile stop"), not a full-suite
  pass, and is not a CI gate.
- [x] **HLE-29**: A thin libfuturo adapter prototype converts BGR555LE to RGB24
  (stride 720, extent 115,200) and validates against the archived Phase 21
  literals after restoring the archive; no link, vendored header, GBA profile, or
  extension-request filing.
- [x] **HLE-30**: Docs and the milestone record state the exact evidence ceiling,
  keep the `agb` v16 evidence, and claim no Nintendo BIOS equivalence,
  compatibility, accuracy, playability, real-time behavior, or presentation.

## v2 Requirements

Deferred; not in the current roadmap.

- Remaining BIOS SWI table: LZ77/LZ77UnComp, Div, Sqrt, affine helpers, and the
  rest of the BIOS calls.
- `HALTCNT` as a guest-writable register; nested IRQ support; SVC/System-mode
  modeling.
- Save/backup media and cartridge save types.
- A real-time target and any speed gate; RetroArch presentation qualification.
- LibFuturo Player and Playstead reuse after a real frontend session.
- License/release readiness and publication — resolved 2026-12-10 by the owner:
  Apache-2.0 root `LICENSE` and the `v0.1.0-alpha.1` core prerelease.

## Out of Scope

| Feature | Reason |
|---------|--------|
| BIOS file execution or bundling | The local BIOS file authorization does not cover BIOS support, a profile change, public CI, or redistribution. |
| Save access or backup media | No backup-region access is observed; save denial and save support are separate authority gates. |
| Compatibility, accuracy, or playability claims | Local route progress is not a compatibility claim; presentation and playability are human-gated. |
| Real-time or speed claim | No owner target; performance stays characterization-only. |
| Hardware accuracy or physical qualification | Separate human gate requiring owner hardware. |
| LibFuturo/Playstead adoption | Prototype only; no link, GBA profile, or extension-request filing. |
| License or release publication | Owner gate; resolved 2026-12-10 for the Apache-2.0 root `LICENSE` and the `v0.1.0-alpha.1` core prerelease. |
| Speculative SWI services | The milestone implements only the named batch; the next stop is recorded, not guessed. |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| HLE-11 | Phase 50 | Complete |
| HLE-12 | Phase 50 | Complete |
| HLE-13 | Phase 50 | Complete |
| HLE-14 | Phase 51 | Complete |
| HLE-15 | Phase 51 | Complete |
| HLE-16 | Phase 51 | Complete |
| HLE-17 | Phase 51 | Complete |
| HLE-18 | Phase 52 | Complete |
| HLE-19 | Phase 52 | Complete |
| HLE-20 | Phase 52 | Complete |
| HLE-21 | Phase 53 | Complete |
| HLE-22 | Phase 53 | Complete |
| HLE-23 | Phase 54 | Complete |
| HLE-24 | Phase 54 | Complete |
| HLE-25 | Phase 54 | Pending |
| HLE-26 | Phase 54 | Complete |
| HLE-27 | Phase 55 | Complete |
| HLE-28 | Phase 55 | Complete |
| HLE-29 | Phase 55 | Complete |
| HLE-30 | Phase 55 | Complete |

**Coverage:**
- v1 requirements: 20 total
- Mapped to phases: 20
- Unmapped: 0 ✓

---

*Requirements defined: 2026-12-09*
*Last updated: 2026-12-10 after the Phase 55 close-out; HLE-25 remains Pending
`blocking-human`*
