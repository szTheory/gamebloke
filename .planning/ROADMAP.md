# Roadmap: Gamebloke

## Milestones

- ✅ **v14.0 BIOS-Less Service Path** — Phases 45-49 (shipped 2026-12-09)
- 🚧 **v15.0 First Visible Session** — Phases 50-55 (in progress)

## Phases

- [ ] **Phase 50: Contract, Registry, Profile, and HLE Boot State** - Extend the closed HLE registry with an explicit `kind`, the new services, a bounded provider-list parser, `agb-hle` v2, and the project-selected BIOS boot state
- [ ] **Phase 51: IRQ Trampoline** - Enter IRQ mode, push `{r0-r3,r12,lr}`, dispatch to the guest handler at `0x03007FFC`, and return through a sentinel, with mask 0 byte-identical
- [ ] **Phase 52: Halt and IntrWait/VBlankIntrWait** - Map `Halt` to the existing HALTED state, implement the flag-word wait that lets the guest handler run, and give each SWI its own planner
- [ ] **Phase 53: CpuFastSet and Runner/Result/Evidence Integration** - Dedicated `CpuFastSet` decode plus owned synthetic service ROMs, evidence rows, and the installed-consumer check
- [ ] **Phase 54: Visible RetroArch Session and Golden Sun Replay** - `gamebloke_hle` core option, fresh-frame and input-response proof, an owner RetroArch session, and the local Golden Sun replay
- [ ] **Phase 55: Re-profile, jsmolka, libfuturo, and Close-out** - Characterization re-profile, jsmolka pass counts, the libfuturo adapter prototype, and the v15.0 evidence ceiling

<details>
<summary>✅ v14.0 BIOS-Less Service Path (Phases 45-49) — SHIPPED 2026-12-09</summary>

- [x] Phase 45: Authority, Service Identity, and Profile Contract (4/4 plans) — completed 2026-12-09
- [x] Phase 46: HLE Dispatch and CpuSet (4/4 plans) — completed 2026-12-09
- [x] Phase 47: Profile/Runner/Consumer Integration (3/3 plans) — completed 2026-12-09
- [x] Phase 48: Golden Sun Route Replay (local/private) (1/1 plan) — completed 2026-12-09
- [x] Phase 49: Evidence, CI, and Close-out (3/3 plans) — completed 2026-12-09

Full detail: `milestones/v14.0-ROADMAP.md`

</details>

## Phase Details

### Phase 50: Contract, Registry, Profile, and HLE Boot State
**Goal**: The shared seam for the whole milestone exists and changes no runtime behavior: the closed HLE registry names each service's `kind`, the runner accepts a bounded provider list, the `agb-hle` profile declares v2 and the full service list, and the project-selected BIOS boot state is applied once after reset and ROM load — while the `agb` v16 profile, its pins, and the mask-0 no-BIOS path remain unchanged.
**Depends on**: Nothing
**Requirements**: HLE-11, HLE-12, HLE-13
**Success Criteria** (what must be TRUE):
  1. The registry declares `kind` (`swi` | `irq`) for the named services `cpufastset`, `halt`, `intrwait`, `vblankintrwait`, and `irq`; an unknown, empty, duplicate, or misspelled service name is refused at profile time with a stable reason.
  2. The runner accepts a bounded comma-separated provider list and maps it to the HLE mask; an unknown or malformed token refuses the run with a stable result, and the mask-0 no-BIOS path stays byte-identical.
  3. The `agb-hle` v2 profile declares the full provider/service list and the project-selected BIOS boot state (`SP_irq=0x03007FA0`, `SP_svc=0x03007FE0`, `SP_usr=0x03007F00`, `0x03007FF8=0`, `0x03007FFC=0`), applied once after reset and ROM load and re-applied after every reset, and labeled project-selected rather than BIOS equivalence.
  4. The `agb` v16 profile and its pins remain unchanged, and the profile/registry parity gate plus its negative controls pass.
**Plans**: 6/6 plans executed
Plans:
**Wave 1**
- [x] 50-01-PLAN.md — Registry v2 tracer: cpufastset registration and named unimplemented-service stop

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 50-02-PLAN.md — Six-service registry expansion and parity gate

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 50-03-PLAN.md — Bounded runner provider-list parser, runner token case, and mask-0 differential control

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 50-04-PLAN.md — agb-hle v2 profile, BIOS boot state declaration, and evidence pin wave

**Wave 5** *(blocked on Wave 4 completion)*
- [x] 50-05-PLAN.md — Boot-state validator, doc sync, and profile negatives

**Wave 6** *(blocked on Wave 5 completion)*
- [x] 50-06-PLAN.md — Explicit boot-state apply API, runner call, and reset/re-apply proof

### Phase 51: IRQ Trampoline
**Goal**: When the IRQ HLE capability is enabled, an accepted boundary IRQ enters IRQ mode, saves the BIOS-specified register frame, dispatches to the guest handler at `0x03007FFC`, and returns through a readable sentinel to the interrupted instruction — without acknowledging `IF`, writing the flag word, or installing a default handler.
**Depends on**: Phase 50
**Requirements**: HLE-14, HLE-15, HLE-16, HLE-17
**Success Criteria** (what must be TRUE):
  1. With the IRQ HLE bit set and a boundary IRQ accepted, the machine enters IRQ mode, pushes `{r0-r3,r12,lr}` to the IRQ stack, loads the ARM handler at `0x03007FFC`, and returns through the sentinel with CPSR/SPSR restored to the interrupted instruction.
  2. The trampoline does not acknowledge `IF`, does not write `0x03007FF8`, does not set `IME` or `IE`, and does not install a default handler.
  3. Handler pointers that are zero, in BIOS/unused or I/O space, unaligned, or unmapped produce a distinct named terminal HLE stop; all four documented return forms are intercepted; a nested entry is refused or bounded with a named stop.
  4. The trampoline matrix (four return forms, pointer classes, Thumb bit, nested policy) and a mask-0 negative control pass, with trace and instruction counts stable; with the IRQ bit clear the `no-bios-irq` stop remains byte-identical.
**Plans**: 4 plans
Plans:
**Wave 1**
- [ ] 51-01-PLAN.md — Tracer: IRQ entry, 24-byte frame, handler dispatch, BX LR sentinel return, and mask controls

**Wave 2** *(blocked on Wave 1 completion)*
- [ ] 51-02-PLAN.md — Handler-pointer classes, stack guard, nested refusal, and named stops

**Wave 3** *(blocked on Wave 2 completion)*
- [ ] 51-03-PLAN.md — Four return forms, must-not effect controls, trace/count stability, and IRQ-bit-clear trace parity
- [ ] 51-04-PLAN.md — Registry irq planner tag, parity negative control, contract text, and profile narrative

### Phase 52: Halt and IntrWait/VBlankIntrWait
**Goal**: The wait services behave per the recorded specification: `Halt` reuses the existing HALTED power state, and `IntrWait`/`VBlankIntrWait` wait on the guest-owned flag word while the IRQ trampoline runs the guest handler — with per-service planner dispatch replacing the hardcoded CpuSet planner.
**Depends on**: Phase 51
**Requirements**: HLE-18, HLE-19, HLE-20
**Success Criteria** (what must be TRUE):
  1. `Halt` maps to the existing HALTED state, wakes on `(IE & IF) != 0` independent of `IME` and `CPSR.I`, returns immediately when an interrupt is already pending, and does not clear `IF`.
  2. `IntrWait` preserves the caller's `CPSR.I`, does not set `IE`, forces `IME=1`, waits on the 16-bit flag word at `0x03007FF8` while the guest handler runs, clears matched bits on return, and completes the `r0=0` immediate case; `VBlankIntrWait` is `IntrWait(1, 1)`.
  3. Each service gets its own SWI plan and executor, the wait-completion check runs after handler return and before decode, and `cpuset` stays byte-identical.
**Plans**: 4 plans
Plans:
**Wave 1**
- [ ] 52-01-PLAN.md — Tracer: per-service dispatch, Halt end-to-end, hle.wait selector

**Wave 2** *(blocked on Wave 1 completion)*
- [ ] 52-02-PLAN.md — IntrWait/VBlankIntrWait wait state, completion check, and bounded timeout

**Wave 3** *(blocked on Wave 2 completion)*
- [ ] 52-03-PLAN.md — Wait-state canonical coverage and planner-tag parity controls
- [ ] 52-04-PLAN.md — Contract return text and profile narrative

### Phase 53: CpuFastSet and Runner/Result/Evidence Integration
**Goal**: `CpuFastSet` lands with its own decode and register policy, and the batch's evidence is integrated end to end through owned synthetic service ROMs, evidence rows, public CI, and an installed-consumer/relocation check — all with owned synthetic content only.
**Depends on**: Phase 50
**Requirements**: HLE-21, HLE-22
**Success Criteria** (what must be TRUE):
  1. `CpuFastSet` uses its own decode: 32-bit units, `count = r2 & 0x1FFFFF`, fill bit 24, no bit-26, count rounded up to 8-word blocks with documented overshoot, source guard on the rounded 32-bit-wrapped span, count 0 aborts, and register effects follow the recorded policy.
  2. Owned synthetic service ROMs and evidence rows cover the batch in public CI, with a mask-0 control.
  3. An installed-consumer/relocation check proves the profile and claim survive install.
  4. Public CI uses only owned synthetic content — no BIOS bytes, save files, or private content.
**Plans**: 4 plans
Plans:
**Wave 1**
- [ ] 53-01-PLAN.md — CpuFastSet core tracer: own decode, planner/executor, guard stop, runner token, and atomic gate updates

**Wave 2** *(blocked on Wave 1 completion)*
- [ ] 53-02-PLAN.md — Rounded copy/fill matrix, bit-26 and CpuSet-isolation tests, and implemented contract/docs
- [ ] 53-03-PLAN.md — Owned CpuFastSet ROM, runner gate, selector registration, inventory, and evidence manifest

**Wave 3** *(blocked on Wave 2 completion)*
- [ ] 53-04-PLAN.md — Installed-consumer relocation run for CpuFastSet with a mask-0 control

### Phase 54: Visible RetroArch Session and Golden Sun Replay
**Goal**: The Libretro adapter can install the HLE mask at runtime, a fresh valid frame and a guest-visible input response are proven rather than assumed, and an owner-run RetroArch session records the human-visible result — with presentation and playability left as `blocking-human` and the Golden Sun replay kept local/private.
**Depends on**: Phase 51, Phase 52, Phase 53
**Requirements**: HLE-23, HLE-24, HLE-25, HLE-26
**Gates**: Presentation/playability/real-time remain `blocking-human`; the Golden Sun replay stays local/private under the existing authorization.
**Success Criteria** (what must be TRUE):
  1. The Libretro adapter exposes the `gamebloke_hle` core option (`none` default, `agb-hle`), installs the mask after load, and re-applies the mask and boot state after every reset; the default `none` path stays unchanged.
  2. A per-run frame epoch and capture-completeness observation distinguishes a fresh valid 160-row frame from stale pixels, and a no-input control plus a held-input session prove a guest-visible input response.
  3. An owner-run RetroArch session on a permitted host records a fresh valid frame and input response; presentation and playability are not claimed from the automated proof.
  4. A local/private Golden Sun replay under `agb-hle` records loader admission, the next stop, frame validity, save access, and presentation separately, making no compatibility, accuracy, or playability claim.
**Plans**: TBD

### Phase 55: Re-profile, jsmolka, libfuturo, and Close-out
**Goal**: The three local-only lanes report honest, source-bound results without blocking the critical path, and the milestone closes with an exact evidence ceiling: a characterization-only re-profile, a jsmolka pass-count lane, a thin libfuturo adapter prototype, and documentation that keeps the `agb` v16 evidence and claims nothing beyond it.
**Depends on**: Phase 54
**Requirements**: HLE-27, HLE-28, HLE-29, HLE-30
**Gates**: Filing libfuturo extension requests is an owner gate; no tag, release, or publication is made.
**Success Criteria** (what must be TRUE):
  1. A post-fix re-profile reuses the existing harnesses and reports the measured rate against 59.737 Hz, bound to the exact fixture, build, profile, and guest-work counters, with no speed threshold.
  2. A jsmolka local lane reports pass counts derived from a source-bound table ("passed before a named profile stop"), not a full-suite pass, and is not a CI gate.
  3. A thin libfuturo adapter prototype converts BGR555LE to RGB24 (stride 720, extent 115,200) and validates against the archived Phase 21 literals after restoring the archive, with no link, vendored header, GBA profile, or extension-request filing.
  4. Docs and the milestone record state the exact evidence ceiling, keep the `agb` v16 evidence, and claim no Nintendo BIOS equivalence, compatibility, accuracy, playability, real-time behavior, or presentation.
**Plans**: TBD

## Rolling Horizon

Refreshed 2026-12-09 at the v15.0 roadmap, incorporating verified
owner-supplied cross-project advice (see `RETROSPECTIVE.md`, "Owner-Supplied
Cross-Project Advice — 2026-12-09"). Items are recommendations until the owner
confirms; labels: [O] owner decision, [R] recommendation, [U] unknown.

| Horizon | Option | Evidence to promote or defer |
|---|---|---|
| Immediate (owner decision) | **Real-time target** [O: pending] | The owner states a target and cadence (for example 1.0x = 59.737 Hz) and a regression bar. Without it, performance stays characterization-only; v15.0 Phase 55 measures but does not gate. |
| Near term | **RetroArch presentation qualification** [R] | After v15.0 Phase 54 produces a valid frame and the owner sets a real-time target; owner `blocking-human` session for visible/audible/playability. |
| Near term | **Process brakes** [R] | Cap planning-document gates; require a behavior test with each new gate; keep STATE short; one squash PR per phase; prune branches, worktree and build. |
| Mid term | **Bounded retail route (Golden Sun / Drill Dozer)** [U] | Owner-approved host-enforced save denial and a G4 decision; the v15.0 replay records the next stop without guessing. |
| Mid term | **Save/backup media** [U] | Promote only when evidence shows backup-region access. |
| Long term | **LibFuturo Player / Playstead reuse** [R] | Only after a real session and when the core and consumer support the same named GBA profile and persistence behavior. The v15.0 adapter is a prototype, not adoption. |
| Long term | **License/release readiness** [O] | Owner gate. The repo has no root LICENSE; publication and redistribution remain separate. |

Open owner gates: real-time target; libfuturo extension-request filing;
presentation/playability/real-time; license/publication. See `MILESTONES.md`,
`milestones/v14.0-MILESTONE-AUDIT.md`, and `docs/v14.0-evidence-ceiling.md`.

## Progress

**Execution Order:**
Phases execute in numeric order: 50 → 51 → 52 → 53 → 54 → 55
(Phase 53 depends only on Phase 50 and may run in parallel with Phase 52.)

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 50. Contract, Registry, Profile, and HLE Boot State | 6/6 | In Progress | - |
| 51. IRQ Trampoline | 0/TBD | Not started | - |
| 52. Halt and IntrWait/VBlankIntrWait | 0/TBD | Not started | - |
| 53. CpuFastSet and Runner/Result/Evidence Integration | 0/4 | Not started | - |
| 54. Visible RetroArch Session and Golden Sun Replay | 0/TBD | Not started | - |
| 55. Re-profile, jsmolka, libfuturo, and Close-out | 0/TBD | Not started | - |
