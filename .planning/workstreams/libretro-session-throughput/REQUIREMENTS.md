# Requirements: Gamebloke v13.0 Session Measurement and In-Game Throughput

**Defined:** 2026-12-05
**Core Value:** Deterministic, observable, evidence-backed machine behavior where every result says exactly what it proves and what it does not.

## v1 Requirements

### Libretro session

- [x] **SESS-01**: A headless Libretro consumer runs the Arkanoid fixture through the built core and reports the real-time ratio, frames delivered, and duplicate-frame count as JSON.
- [x] **SESS-02**: The same run reports audio frames produced against consumed, plus queue underrun and overrun counters.
- [x] **SESS-03**: A validator checks the session JSON against the Phase 40 oracle (the run reaches IN_GAME), and a throttled or stalled control run fails it.
- [x] **SESS-04**: The docs state the core's behavior when it runs slower than real time and claim no playability, audible output, or frontend qualification.

### In-game profile

- [x] **PROF-01**: A new, non-owner-pinned harness samples the in-game window (at least 3 s of guest time), with two or more captures bound to the receipt and driver digest.
- [x] **PROF-02**: A decision record promotes or stops against the 20% leaf bar.
- [x] **PROF-03**: If promoted, one bounded change per leaf keeps guest cycles and digests identical; at least 6 matched Release pairs report the spread; the claim is scoped to this fixture, host and profile.
- [x] **PROF-04**: CI stays characterization-only, with no speed threshold.

### Golden Sun stop attribution

- [x] **TRACE-01**: A local run of the owner's Golden Sun file under the existing authorization (BIOS-none, no saves, host-prevented save access) reports loader admission, guest stop reason, valid-frame status and presentation separately.
- [x] **TRACE-02**: The record names the first SWI number (or other stop) and any save-device access, with the exact build and profile.
- [x] **TRACE-03**: A decision note lists the options the evidence opens for the owner's G4 decision and adds no BIOS or HLE code.

## v2 Requirements

Deferred, not in the current roadmap: BIOS-less SWI/HLE, backup media, test-ROM hardware floor (mGBA timer/DMA/IRQ suites, prefetch), license and release readiness, LibFuturo.

## Out of Scope

| Feature | Reason |
|---------|--------|
| BIOS or HLE code | G4 is deferred until the TRACE evidence (owner decision 2026-12-05) |
| Save access | Host-enforced save denial is not established |
| CI speed threshold | Needs hosted variance evidence first |
| Playability or audio-quality claim | Subjective; a human gate |
| Hardware claims | Physical qualification is a separate gate |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| SESS-01 | Phase 42 | Complete |
| SESS-02 | Phase 42 | Complete |
| SESS-03 | Phase 42 | Complete |
| SESS-04 | Phase 42 | Complete |
| PROF-01 | Phase 43 | Complete |
| PROF-02 | Phase 43 | Complete |
| PROF-03 | Phase 43 | Complete (both promoted leaves fixed and measured: 43-07, 43-08) |
| PROF-04 | Phase 43 | Complete |
| TRACE-01 | Phase 44 | Complete |
| TRACE-02 | Phase 44 | Complete |
| TRACE-03 | Phase 44 | Complete |

**Coverage:**
- v1 requirements: 11 total
- Mapped to phases: 11
- Unmapped: 0 ✓

---
*Requirements defined: 2026-12-05*
