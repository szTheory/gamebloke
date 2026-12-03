# Requirements: Gamebloke

**Defined:** 2026-12-01
**Milestone:** v9.0 Drill Dozer Startup Route
**Core Value:** A fresh Gamebloke instance, given a named GBA profile, content, and timed logical input, produces deterministic, observable, evidence-backed machine behavior, and every result says exactly what it proves and what it does not.

## v1 Requirements

Requirements for the v9.0 milestone. Each maps to one roadmap phase.

### Route Binding

- [ ] **DRILL-01**: Each Drill Dozer attempt is bound to fresh machine state, exact local content identity in private evidence, core build, profile/version, BIOS mode, timed logical input, execution bounds, and the effective RetroArch core/configuration.

### Startup Diagnostics

- [ ] **DRILL-02**: A route result distinguishes loader admission or refusal from guest progress, machine bounds, and the guest stop reason.
- [ ] **DRILL-03**: A route result reports complete-frame validity, Libretro callback delivery, and visible RetroArch presentation/input response as separate outcomes, with missing or skipped evidence explicit.

### Bounded Route Progress

- [ ] **DRILL-04**: The Drill Dozer route begins under the existing BIOS-free profile; if its trace records a BIOS-dependent stop, the result names the route-specific evidence and the source, profile, and authority decisions required before any BIOS implementation.
- [ ] **DRILL-05**: No existing or new save file is read or written; if crossing a save boundary is required to reach the selected checkpoint, the route stops before file access and records a `blocking-human` gate for owner authorization.
- [ ] **DRILL-06**: The same route reaches one named, repeatable, input-responsive interactive checkpoint in RetroArch with valid-frame and presentation evidence; a title screen alone is insufficient.
- [ ] **DRILL-07**: After each authorized material fix, the same route is replayed from fresh state and reports the next confirmed blocker or checkpoint result before further changes; a blocking-human gate leaves DRILL-06 incomplete.

## Future Requirements

Acknowledged but outside the v9.0 roadmap.

- **TITLE-01**: Probe or implement Castlevania: Aria of Sorrow after the Drill Dozer route or a later scope decision promotes it.
- **TITLE-02**: Probe or implement Pokémon FireRed after the Drill Dozer route or a later scope decision promotes it.
- **SAVE-02**: Add backup-device and persistent-save behavior only after a named consumer need, exact device evidence, and separate owner authority.
- **BIOSX-01**: Broader BIOS-provider/profile support only after route-specific evidence and source, profile, and authority review. Authored BIOS-stub code remains behind G4 review.

## Out of Scope

| Feature | Reason |
|---------|--------|
| Save-file reads or writes | Explicitly not authorized; stop at a `blocking-human` gate if required. |
| Castlevania or Pokémon FireRed probe/implementation | Drill Dozer is the sole primary v9.0 route; these remain follow-up candidates. |
| Generic BIOS/HLE or authored BIOS stubs by default | BIOS work is conditional on Drill Dozer evidence; source/profile/authority gates remain, including G4 for authored stub code. |
| Rumble, RTC, other cartridge peripherals, or speculative timing/renderer work | Add only when the route identifies a concrete blocker. |
| Broad retail compatibility or hardware-accuracy claims | One bounded route and checkpoint support claims only for the named content/profile and evidence. |
| Commercial content or BIOS in public CI, commits, uploads, or redistributed packages | Existing rights boundary; local-use permission does not imply redistribution. |
| Public release or physical hardware qualification | Separate owner decision and evidence gates. |

## Traceability

Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| DRILL-01 | Phase 28 | Pending |
| DRILL-02 | Phase 28 | Pending |
| DRILL-03 | Phase 28 | Pending |
| DRILL-04 | Phase 28 | Pending |
| DRILL-05 | Phase 28 | Pending |
| DRILL-06 | Phase 30 | Pending |
| DRILL-07 | Phase 29 | Pending |

**Coverage:**
- v1 requirements: 7 total
- Mapped to phases: 7
- Unmapped: 0

---
*Requirements defined: 2026-12-01*
*Last updated: 2026-12-01 after v9.0 roadmap mapping*
