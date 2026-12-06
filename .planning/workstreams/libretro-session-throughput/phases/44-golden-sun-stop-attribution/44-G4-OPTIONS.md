---
schema: gamebloke.phase44-options/1
outcome_class: swi-stop
trace_outcome: executed
trace_stop: no-bios-swi
decision: owner-pending
status: blocking-human
gate: G4
---

## Evidence

- first_stop_kind: swi
- swi_isa: thumb
- swi_comment: 0x0b
- stop_pc: 0x08006864 (exception-trace)
- backup_region_access: none-observed (up-to-first-stop records=12118)
- loader_admission: admitted
- build_commit: 9d4b74e5e457867e3870805d314fd55828a2ce53
- profile: agb direct-start bios-none rom-only
- rom_sha256: omitted

## Options for this outcome

| option | text | needs | does_not_establish | gate |
| --- | --- | --- | --- | --- |
| S1 | Author a BIOS-less SWI or HLE path for the named service subset, replay the same route and advance to the next first stop. | A G4 owner decision on authored BIOS-stub code, a profile change and a new gated plan. | Not that the named subset is the one service the game needs, and no service identity, compatibility, accuracy or playability claim. | G4 owner decision |
| S2 | Take an owner-supplied BIOS file as a runtime input through a BIOS-support profile. | A G4 owner decision, a rights confirmation beyond the 2026-11-30 file permission and a new profile. | Not rights beyond file identity and local use, and no service identity, compatibility, accuracy or playability claim. | G4 owner decision plus rights |
| S3 | Defer BIOS work and take the BIOS-free hardware floor of timer, DMA and IRQ test-ROM suites. | A rights review for each suite and an owner choice of suites. | Not that the game runs, and nothing about this game's first stop. | owner decision |
| S4 | Stop with the evidence recorded. | Nothing further. | Not any next step; the first stop stays unattributed beyond the recorded location. | none |

## Other outcome classes

| class | option ids |
| --- | --- |
| swi-stop-after-backup | B1 B2 B3 |
| bios-exception-stop | E1 E2 E3 E4 |
| core-stop | C1 C2 |
| no-stop-within-budget | R1 R2 R3 |
| loader-refusal | L1 L2 |
| blocked | K1 K2 K3 |

## Boundaries

- No BIOS, HLE or save code was added by this phase.
- The 2026-11-30 permission for the local BIOS file covers file identity and local runtime input only; it does not authorize BIOS support, a profile change, or clearing G4.
- G4 remains an owner-gated decision on authored BIOS-stub code; this note lists options and decides nothing.
- A SWI comment field names where the Gamebloke core stopped without a BIOS; it does not name the service and establishes no compatibility, accuracy or playability.
- Presentation, including the owner's black screen, was not observed by this phase.
- The ROM digest is omitted from the tracked record and kept only in private evidence; recording it is an owner-visible choice.
- Pending, blocking-human: the owner chooses among the options above after reading this note.
