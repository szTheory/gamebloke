# Requirements: Gamebloke

**Defined:** 2026-12-05
**Milestone:** v12.0 Arkanoid Gameplay Witness
**Core Value:** A fresh Gamebloke instance, given a named GBA profile, content,
and timed logical input, produces deterministic, observable, evidence-backed
machine behavior, and every result says exactly what it proves and what it
does not.

Scope source: [v12 scope note](../../research/V12.0-MILESTONE-SCOPE.md)
(owner confirmed 2026-12-05). Fixture: the pinned, patched MIT `rkanoid`
fast-boot image; `agb` direct-start, BIOS-none, ROM-only, no saves.

## v1 Requirements

### Gate Hardening

- [x] **GATE-01**: The Python gate unit tests (`test_phase37_arm.py`,
  `test_phase37_compare.py`) run under CTest and are listed in the CI
  inventory, so a regression in gate logic fails `CI required`.
- [x] **GATE-02**: Each gate receipt kind that later phases consume (fast,
  lane, measure-cost) has a `validate` subcommand that rejects a malformed,
  stale-digest, or wrong-schema receipt, with a negative control.
- [x] **GATE-03**: On a fresh clone without ignored `private/` evidence, every
  Phase 37 arm/compare gate and the `verify-phase37-fast.sh` route that later
  phases consume (the Phase 35/36 receipt validators are out of scope) exits with a documented, tested "local-only evidence
  missing" result rather than a crash or a false pass.

### Semantic Witness

- [x] **WIT-01**: A source-grounded semantic oracle, derived from the pinned
  `rkanoid` source (guest state variables or an equally direct observable),
  reports whether the guest is in the menu or in an in-game state. If no direct
  observable can be located, the fallback frame-sequence oracle is labeled
  weaker in every receipt.
- [x] **WIT-02**: From fresh state, a fixed timed-input schedule drives the
  patched fixture from menu to in-game, and the oracle observes the transition
  within an explicit cycle bound, ending in a valid frame.
- [x] **WIT-03**: A no-transition control (same bounds, no transition input)
  stays in the menu under the same oracle, and a fresh replay of the transition
  run reproduces the same oracle result and frame digest.
- [x] **WIT-04**: Any stop reason, refusal, or unsupported-behavior stop met on
  the transition path is recorded with its cause. A BIOS-none SWI/IRQ stop is
  escalated to the owner as a decision and is not worked around in this
  milestone.

### In-Game Measurement

- [x] **MEAS-01**: The exact in-game workload (the WIT-02 schedule to the
  in-game state) is measured with the v11 matched-pair Release method on the
  same host, with spread, guest-work equality, and capture-versus-guest
  separation reported.
- [x] **MEAS-02**: Results state their ceiling: the patched fast-boot build,
  one host, no frontend, audio, adapter, or hardware claim, and no real-time
  claim unless measured. Any follow-on performance work is recorded as a
  roadmap item with its promote-or-defer evidence, not started here.

## Future Requirements

- Real-time throughput toward ~59.7 FPS (promote only on a profiled hotspot
  above ~20% of sampled time and same-runner repeatability).
- BIOS-less SWI/IRQ handling, prefetch/WAITCNT timing, backup media (promote on
  a SWI/IRQ stop found here, or a fixture/retail target that needs it).
- RetroArch homebrew session qualification (owner at the frontend boundary).
- Hosted-runner cost and variance measurement for a speed threshold.

## Out of Scope

| Feature | Reason |
|---|---|
| Commercial ROMs, retail routes (Golden Sun, Drill Dozer) | Gated on BIOS/SWI authority and host-enforced save denial, both owner decisions |
| BIOS input or implementation | Owner authority gate |
| RetroArch UI or host-audio qualification | Needs the owner at the frontend; later horizon |
| License, release artifacts, tags | Owner gates |
| Speed optimization work | Measure first; promote only on profile evidence |

## Traceability

| Requirement | Phase | Status |
|---|---|---|
| GATE-01 | Phase 39 | Complete |
| GATE-02 | Phase 39 | Complete |
| GATE-03 | Phase 39 | Complete |
| WIT-01 | Phase 40 | Complete |
| WIT-02 | Phase 40 | Complete |
| WIT-03 | Phase 40 | Complete |
| WIT-04 | Phase 41 | Complete |
| MEAS-01 | Phase 41 | Complete |
| MEAS-02 | Phase 41 | Complete |

**Coverage:** 9 requirements, 9 mapped, 0 unmapped.

---
*Requirements defined: 2026-12-05*
