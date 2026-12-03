# Requirements: Gamebloke

**Defined:** 2026-12-02  
**Milestone:** v10.0 OSS and Homebrew Compatibility Ladder  
**Core Value:** A fresh Gamebloke instance, given a named GBA profile, content,
and timed logical input, produces deterministic, observable, evidence-backed
machine behavior, and every result says exactly what it proves and what it does
not.

## v1 Requirements

Requirements for this milestone. Each maps to exactly one roadmap phase.

### Fixture Admission

- [x] **FIX-01**: Each fixture used in recurring CI is bound to an immutable
  source revision, exact source scope, build recipe and toolchain, generated
  artifact digest, license and notices, permitted use, BIOS mode, and save or
  peripheral behavior; missing or mismatched admission evidence refuses use.
- [x] **FIX-02**: Every admitted homebrew or test-ROM route runs under an exact
  named profile with fresh state, bounded deterministic input, explicit guest
  progress or stop reason, and byte-level outputs where applicable. The result
  distinguishes repeatability from semantic correctness and states its
  evidence ceiling.

### Homebrew Gameplay

- [x] **HOME-01**: The existing pinned modern rkanoid route is source-built and
  remains a BIOS-none, direct-start, ROM-only test. Its report records input,
  guest progress or the absence of a progress witness, valid-frame status,
  deterministic replay, and the exact build identity.
- [x] **HOME-02**: A second, genre-distinct homebrew route is admitted only if
  its exact packaged assets and source terms, reproducible build, no-save and
  device behavior, and observable result are reviewed. If no candidate passes
  those gates, the route records the concrete blocker and remains deferred.

### Targeted OSS Tests and Marginal Value

- [x] **OSS-01**: At most one external test-ROM case is promoted to recurring
  CI when it covers a named behavior not already established by existing
  tests, has a source-grounded result and meaningful negative control, and fits
  the current BIOS-none profile; otherwise its incompatibility or lack of
  distinct value is recorded without broad-suite adoption.
- [x] **EVID-01**: The completed ladder reports behavior classes covered,
  remaining unknowns and authority gates, and measured setup/build/test cost.
  It stops expanding when the next candidate duplicates evidence, lacks a
  reliable result, fails fixture admission, or has no named behavior gap.
  OSS/homebrew results do not claim a small commercial-compatibility gap.

## v2 Requirements

Acknowledged but deferred until a separate scope and applicable owner gates.

### BIOS and Commercial Compatibility

- **BIOS-01**: A third-party replacement-BIOS fixture or BIOS-aware Gamebloke
  profile may be considered only after separate G4/G5 owner decisions and
  source, profile, provider, license, and result-contract review.
- **RETAIL-01**: Commercial compatibility evidence requires a separately
  authorized, rights-reviewed title and bounded route with exact profile,
  BIOS, cartridge/save/peripheral, guest, frame, and host observations.
- **HW-01**: Hardware-accuracy claims require independent evidence tied to the
  exact behavior; agreement with an emulator or test-suite expected output is
  not sufficient.

## Out of Scope

| Feature | Reason |
|---------|--------|
| Commercial ROMs, BIOS bytes, or save files in public CI | Explicit project rights boundary; local ownership or permission does not authorize upload or redistribution. |
| New BIOS provider/profile, replacement-BIOS fixture, or authored BIOS stub | G4 and G5 remain separate owner gates; current first slice stays BIOS-free. |
| Wholesale mGBA, NBA, Microjam, or GBA Eval corpus adoption | Mixed BIOS/save/output/rights conditions, overlap with existing tests, and recurring cost without a named gap. |
| Broad commercial compatibility or hardware-accuracy claims | The OSS ladder covers only its named routes and does not establish a representative commercial result. |
| RetroArch GUI testing or an update to the blocked v9 Drill Dozer route | This workstream uses the headless core evidence path and leaves v9's authority/save-denial gates untouched. |

## Traceability

Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| FIX-01 | Phase 31 | Complete |
| FIX-02 | Phase 31 | Complete |
| HOME-01 | Phase 31 | Complete |
| HOME-02 | Phase 32 | Complete (documented deferral) |
| OSS-01 | Phase 33 | Complete |
| EVID-01 | Phase 34 | Complete |

**Coverage:**
- v1 requirements: 6 total
- Mapped to phases: 6
- Unmapped: 0

---
*Requirements defined: 2026-12-02*
*Last updated: 2026-12-02 after v10.0 roadmap mapping*
