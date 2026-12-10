# Requirements: Gamebloke v14.0 BIOS-Less Service Path

**Defined:** 2026-12-08
**Core Value:** Deterministic, observable, evidence-backed machine behavior
where every result says exactly what it proves and what it does not.

## v1 Requirements

### Authority and profile

- [x] **HLE-01**: A tracked decision record captures the owner's G4 choice to
  authorize authored HLE for the named `cpuset` subset and the `agb-hle`
  profile, with no Nintendo BIOS bytes, no BIOS file, and no public-CI use of
  private content.
- [x] **HLE-02**: A new opt-in `agb-hle` profile declares the HLE provider and a
  closed service registry; the existing `agb` v16 profile, its pins, and its
  no-BIOS evidence remain unchanged.
- [x] **HLE-03**: The runner and result contract report `bios_provider` from the
  active profile instead of a hardcoded `none`; unknown or malformed providers
  are refused with a stable result.

### HLE semantics

- [x] **HLE-04**: The CPU dispatches ARM and Thumb SWI instructions with the
  correct service number and return PC/ISA; a condition-false SWI behaves as a
  no-op; an unsupported service remains a named terminal stop.
- [x] **HLE-05**: `hle:cpuset` copies or fills 16-bit and 32-bit units with the
  documented count, width, and fixed-source flags; it applies the BIOS/unused
  region guard and produces the documented register and mode effects.
- [x] **HLE-06**: HLE execution does not fetch a BIOS vector, does not enter SVC
  mode or alter the SVC bank/SPSR, and charges a documented cycle policy; the
  no-BIOS control still stops at the same PC and cycle.

### Verification and integration

- [x] **HLE-07**: Unit tests cover the CpuSet matrix (copy/fill, 16/32-bit,
  count 0, guard, unaligned, ignored control bits, overlap) and negative
  controls (HLE off, unknown SWI, guard writes nothing); two fresh processes
  produce identical trace, cycles, and mailbox.
- [x] **HLE-08**: An owned synthetic HLE-SWI ROM exercises dispatch and CpuSet
  through the runner, and an installed-consumer/relocation gate proves the
  profile and claim survive install; public CI uses only owned synthetic
  content.
- [x] **HLE-09**: A local, fresh-state, timed-input Golden Sun replay under
  `agb-hle` records loader admission, guest stop reason, valid-frame status,
  save access, and presentation separately, and names the next stop.
- [x] **HLE-10**: Docs and the milestone record state the exact evidence ceiling,
  keep the `agb` v16 evidence, and claim no Nintendo BIOS equivalence,
  compatibility, accuracy, playability, real-time behavior, or presentation.

## v2 Requirements

Deferred; not in the current roadmap.

- `CpuFastSet`, LZ77, `VBlankIntrWait`/`IntrWait`, Halt, Div/Sqrt, and affine
  BIOS services.
- The BIOS-resident IRQ vector and interrupt HLE.
- The BIOS-free hardware floor (jsmolka, nba hw-test; mGBA suite only after a
  BIOS-free main).
- Post-fix performance re-profile and any real-time target.
- RetroArch presentation qualification.
- Save/backup media.
- License/release readiness and publication.

## Out of Scope

| Feature | Reason |
|---------|--------|
| BIOS file execution (S2) | The 2026-11-30 authorization is local runtime use only; it does not authorize BIOS support, a profile change, or public CI. |
| Save access or backup media | No backup-region access was observed before the first stop; save denial and save support are separate authority gates. |
| Real-time or speed claim | No owner real-time target and no hosted variance evidence; CI stays characterization-only. |
| RetroArch presentation or playability | Subjective and human-gated; the guest cannot reach an interactive checkpoint yet. |
| Hardware accuracy or broad compatibility | Physical qualification and a broader route are separate gates. |
| LibFuturo/Playstead | Needs a real frontend session and settled persistence. |
| License or release publication | Owner gate; the repo has no root LICENSE. |
| Speculative SWI services | The milestone implements only the named `cpuset` subset; the next stop is recorded, not guessed. |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| HLE-01 | Phase 45 | Complete |
| HLE-02 | Phase 45 | Complete |
| HLE-03 | Phase 45 | Complete |
| HLE-04 | Phase 46 | Complete |
| HLE-05 | Phase 46 | Complete |
| HLE-06 | Phase 46 | Complete |
| HLE-07 | Phase 46 | Complete |
| HLE-08 | Phase 47 | Complete |
| HLE-09 | Phase 48 | Complete |
| HLE-10 | Phase 49 | Complete |

**Coverage:**
- v1 requirements: 10 total
- Mapped to phases: 10
- Unmapped: 0

---
*Requirements defined: 2026-12-08*
