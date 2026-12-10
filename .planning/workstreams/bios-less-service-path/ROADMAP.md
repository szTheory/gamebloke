# Roadmap: Gamebloke

## v14.0 — BIOS-Less Service Path

**Milestone goal:** A new opt-in `agb-hle` profile with a closed, specification-based HLE service registry (first service `cpuset`), semantic and refusal tests in public CI, and one owner-authorized local Golden Sun replay that advances past SWI 0x0B to the next named stop.

**Evidence ceiling:** The named HLE subset executes deterministically for owned synthetic ROMs, and one owner-authorized Golden Sun replay under `agb-hle` advanced past SWI 0x0B to the next named stop on one build/host. This does not establish Nintendo BIOS equivalence, service identity beyond the recorded secondary-source basis, compatibility, accuracy, playability, real-time behavior, or presentation.

**Owner gates:** G4 (Phase 45, `blocking-human`); local Golden Sun run under existing authorization (Phase 48); presentation/playability/real-time (out of scope, remain `blocking-human`). License/publication is not required for this milestone.

**Continues from:** v13.0 Phase 44 (Golden Sun Stop Attribution) — the first confirmed commercial-route blocker is Thumb SWI 0x0B at PC 0x08006864 after 265 instructions / 34,935 cycles.

## Phases

- [x] **Phase 45: Authority, Service Identity, and Profile Contract** - Record the G4 decision, confirm SWI 0x0B semantics, define `agb-hle` and the closed registry, make `bios_provider` profile-driven (completed 2026-12-09)
- [x] **Phase 46: HLE Dispatch and CpuSet** - ARM/Thumb SWI dispatch and the `hle:cpuset` handler with guard/register/mode behavior, unit matrix, and determinism (completed 2026-12-09)
- [x] **Phase 47: Profile/Runner/Consumer Integration** - Owned synthetic HLE-SWI ROM, installed-consumer/relocation gate, and public-CI inventory over the result contract (completed 2026-12-09)
- [x] **Phase 48: Golden Sun Route Replay (local/private)** - Fresh-state timed-input replay under `agb-hle` that advances past SWI 0x0B to the next named stop (completed 2026-12-09)
- [x] **Phase 49: Evidence, CI, and Close-out** - Docs, ceiling, hygiene, diagnostics, audit, and the separate timeout-recalibration PR (completed 2026-12-09)

## Phase Details

### Phase 45: Authority, Service Identity, and Profile Contract
**Goal**: The owner's G4 authorization is recorded as a blocking-human decision record; SWI 0x0B identity is confirmed to its secondary-source basis; and a new opt-in `agb-hle` profile declares a closed, specification-based HLE provider registry while the existing `agb` v16 profile and its evidence remain unchanged, with `bios_provider` driven by the active profile.
**Depends on**: Nothing
**Gate**: G4 owner decision — `blocking-human`; no implementation starts before it is recorded.
**Requirements**: HLE-01, HLE-02, HLE-03
**Success Criteria** (what must be TRUE):
  1. The owner's G4 choice is captured in a tracked decision record naming the `cpuset` subset and the `agb-hle` profile, marked `blocking-human`, and no implementation has started before the decision is recorded.
  2. SWI 0x0B identity is confirmed: Thumb `DF0B` and ARM `SWI #0x0B0000` both resolve to `CpuSet`, and the record labels the service identity as secondary-source-qualified (GBATEK and the GBA BIOS Reference), not primary-source-confirmed.
  3. A new `profiles/agb-hle.json` declares the HLE provider and a closed service registry, and the existing `agb` v16 profile, its pins, and its no-BIOS evidence remain unchanged.
  4. A profile that names a service outside the closed registry (unknown, misspelled, duplicate, or empty) is refused at the profile/contract check instead of silently accepted.
  5. The runner and result contract report `bios_provider` from the active profile, and an unknown or malformed provider produces a stable refusal result.
**Plans**: 4/4 plans complete

Plans:
**Wave 1**
- [x] 45-01-PLAN.md — Record the G4 S1 authorization and the SWI 0x0B identity, with a hermetic text gate (HLE-01)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 45-02-PLAN.md — Closed HLE registry + `agb-hle` profile + `contract_version` fallback (tracer; HLE-02)

**Wave 3** *(blocked on Wave 2 completion)*
- [x] 45-03-PLAN.md — Registry validator + `bad-hle-service` closure + docs prose (HLE-02)

**Wave 4** *(blocked on Wave 3 completion)*
- [x] 45-04-PLAN.md — `--profile` runner, profile-driven claim, and refusal matrix (HLE-03)

### Phase 46: HLE Dispatch and CpuSet
**Goal**: The CPU dispatches ARM and Thumb SWI instructions to HLE services by service number with the correct return PC/ISA, and `hle:cpuset` performs specification-based copy/fill with the guard and register/mode behavior — deterministically, without fetching a BIOS vector — while the no-BIOS control still stops at the same PC and cycle.
**Depends on**: Phase 45
**Requirements**: HLE-04, HLE-05, HLE-06, HLE-07
**Success Criteria** (what must be TRUE):
  1. ARM and Thumb SWI instructions reach the correct service by number and return to the correct PC/ISA; a condition-false SWI behaves as a no-op; and an unsupported service remains a named terminal stop.
  2. `hle:cpuset` copies and fills 16-bit and 32-bit units using the documented count, width, and fixed-source control bits; the BIOS/unused-region guard refuses out-of-range sources; and the documented register and mode effects hold.
  3. HLE execution does not fetch a BIOS vector, does not enter SVC mode or alter the SVC bank/SPSR, and charges the documented cycle policy; the no-BIOS control still stops at the same PC and cycle.
  4. The CpuSet unit matrix (copy/fill, 16/32-bit, count 0, guard, unaligned, ignored control bits, overlap) and negative controls (HLE off, unknown SWI, guard writes nothing) pass, and two fresh processes produce identical trace, cycles, and mailbox.
**Plans**: 4/4 plans complete

Plans:
**Wave 1**
- [x] 46-01-PLAN.md — HLE core seam, Thumb/ARM SWI dispatch (ARM bits 23:16), and one 16-bit `cpuset` copy end-to-end (HLE-04)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 46-02-PLAN.md — Full `cpuset` copy/fill + source guard + register/mode effects + fixed cycle policy + unchanged no-BIOS control (HLE-05, HLE-06)
- [x] 46-03-PLAN.md — Runner profile->mask mapping and the two named stop classifications (HLE-04, HLE-07)

**Wave 3** *(blocked on Waves 1 and 2 completion)*
- [x] 46-04-PLAN.md — Registry parity and fresh-process determinism gates, lane inventories, and doc corrections (HLE-07)

### Phase 47: Profile/Runner/Consumer Integration
**Goal**: An owned synthetic HLE-SWI ROM exercises dispatch and CpuSet through the real runner under `agb-hle`, and an installed-consumer/relocation gate proves the profile and its claim survive install — all in public CI using only owned synthetic content, with the `agb` v16 pins unchanged.
**Depends on**: Phase 46
**Requirements**: HLE-08
**Success Criteria** (what must be TRUE):
  1. An owned synthetic HLE-SWI ROM runs through the runner under `agb-hle` and the result reports the HLE provider with the semantic CpuSet memory effects observed.
  2. The installed-consumer/relocation gate proves the `agb-hle` profile and its result claim survive install and relocation of the module.
  3. Public CI runs the dispatch and CpuSet checks using only owned synthetic content — no Nintendo BIOS bytes, no BIOS file, and no private content.
  4. The evidence manifest and CI inventory agree on which HLE checks ran, and the existing `agb` v16 profile pins remain unchanged.
**Plans**: 3/3 plans complete

Plans:
**Wave 1**
- [x] 47-01-PLAN.md — Owned synthetic HLE-SWI ROM, control index, and in-process + CLI runner gate (HLE-08)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 47-02-PLAN.md — Install profile + relocation gate extension (HLE-08)
- [x] 47-03-PLAN.md — HLE evidence manifest + inventory gate + v16 pin (HLE-08)

### Phase 48: Golden Sun Route Replay (local/private)
**Goal**: A local, fresh-state, timed-input Golden Sun replay under `agb-hle` advances past the SWI 0x0B stop and records loader admission, guest stop reason, valid-frame status, save access, and presentation separately, naming the next stop.
**Depends on**: Phase 47
**Requirements**: HLE-09
**Success Criteria** (what must be TRUE):
  1. The owner-authorized Golden Sun file is admitted under `agb-hle` from fresh state with timed input, and the replay advances past the prior SWI 0x0B stop at PC 0x08006864.
  2. The result records loader admission, guest stop reason (the next named stop), valid-frame status, save access (none observed), and presentation (headless, not observed) as separate fields.
  3. The next stop is named and recorded; when it falls outside the implemented HLE subset, the record stops there without inference or a playability claim.
  4. The replay stays local and private — no Golden Sun content, BIOS bytes, or private artifacts enter the repository's tracked content or public CI.
**Plans:** 1/1 plans complete

Plans:
- [x] 48-01-PLAN.md — Local/private `agb-hle` Golden Sun replay past SWI 0x0B + tracked `48-REPLAY.md` + hermetic gate (HLE-09)

### Phase 49: Evidence, CI, and Close-out
**Goal**: Docs and the milestone record state the exact evidence ceiling, preserve the `agb` v16 evidence, and claim no BIOS equivalence, compatibility, accuracy, playability, real-time behavior, or presentation; hygiene, diagnostics, and audit pass; the CI timeout recalibration lands in a separate PR; and no tag or release is created.
**Depends on**: Phase 48
**Requirements**: HLE-10
**Success Criteria** (what must be TRUE):
  1. Docs and the milestone record state the exact evidence ceiling: the named HLE subset executes deterministically for owned synthetic ROMs, and one local Golden Sun replay advanced past SWI 0x0B to the next named stop on one build/host.
  2. The `agb` v16 evidence is preserved, and the record claims no Nintendo BIOS equivalence, compatibility, accuracy, playability, real-time behavior, or presentation.
  3. Gate, hygiene, and diagnostic checks pass, and the `gates.phase44.trace.unit` timeout recalibration lands in a separate PR rather than mixed with HLE behavior.
  4. The milestone close-out produces no tag and no release, and the audit records the ceiling and the open owner gates (presentation/playability/real-time remain `blocking-human`).
**Plans**: 3/3 plans complete

Plans:
**Wave 1**
- [x] 49-01-PLAN.md — Evidence ceiling record, hermetic gate, and targeted docs corrections (HLE-10)

**Wave 2** *(blocked on Wave 1 completion)*
- [x] 49-02-PLAN.md — Close-out workflows, no tag/release, and the tracked close-out record (HLE-10)
- [x] 49-03-PLAN.md — Separate phase44 trace timeout PR off origin/main (HLE-10)

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 45. Authority, Service Identity, and Profile Contract | 4/4 | Complete    | 2026-12-09 |
| 46. HLE Dispatch and CpuSet | 4/4 | Complete    | 2026-12-09 |
| 47. Profile/Runner/Consumer Integration | 3/3 | Complete    | 2026-12-09 |
| 48. Golden Sun Route Replay (local/private) | 1/1 | Complete    | 2026-12-09 |
| 49. Evidence, CI, and Close-out | 3/3 | Complete    | 2026-12-09 |

## Rolling Horizon

Refreshed 2026-12-08 at the v13.0 close boundary. Items are recommendations until the owner confirms. Labels: [O] owner decision, [R] recommendation, [U] unknown.

| Horizon | Option | Evidence to promote or defer |
|---|---|---|
| Immediate | **v14.0 BIOS-Less Service Path** [R] | Phase 44 named the first stop (Thumb SWI 0x0B, PC 0x08006864); the scope note supplies the semantics, profile, test, rights, and CI plan. G4 is the first phase gate. |
| Immediate (owner gate) | **G4 choice** [O: pending] | S1 authored `hle:cpuset` (recommended); S2 owner BIOS + profile (local-only oracle); S3 BIOS-free hardware floor (fallback); S4 stop. Nothing else promotes BIOS/HLE work. |
| Near term | BIOS-free hardware floor (S3) [R: fallback/complement] | Promote if G4 is declined, or after CpuSet as an independent conformance track. jsmolka + nba hw-test cases; local-only because of logo bytes; mGBA suite cannot run BIOS-free as shipped. |
| Near term | Post-fix performance re-profile [R] | Small parallel PR: re-profile the in-game workload after the two v13 fixes and refresh the stale 0.10–0.13x numbers; no threshold. Promote to a milestone only if the owner states a real-time target. |
| Near term | CI/validation housekeeping [R] | Separate PRs: lower `gates.phase44.trace.unit` to ~45 s; `/gsd-validate-phase 42`; review info items; docs ordering. Do not mix with HLE behavior. |
| Near term | Frontend attribution small PR [R] | Fix the stale audio note and add one machine-readable stop/presentation-attribution log line with a hermetic gate; no presentation claim. Promote when a frontend report needs attribution. |
| Mid term | RetroArch presentation qualification [R] | After guest progress and a real-time target. Machine-checkable headless boundary in a pinned Linux container; owner `blocking-human` session for visible/audible/playability. |
| Mid term | License/release readiness [O] | Owner gate. The repo has no root LICENSE; publication and redistribution remain separate. |
| Long term | Bounded retail route (Golden Sun / Drill Dozer) [U] | Owner-approved host-enforced save denial and a G4 decision. |
| Long term | Save/backup media [U] | Promote only when evidence shows backup-region access. |
| Long term | Real-time performance milestone [R] | Promote when the owner states a target and the post-fix profile clears the 20% bar. |
| Long term | LibFuturo Player then Playstead [R] | After a real frontend session and settled persistence. |
