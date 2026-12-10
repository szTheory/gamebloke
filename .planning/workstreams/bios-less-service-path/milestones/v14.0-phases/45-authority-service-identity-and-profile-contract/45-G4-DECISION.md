---
schema: gamebloke.phase45-decision/1
gate: G4
gate_class: blocking-human
decision: S1
status: authorized
decided_by: owner
decided_at: 2026-12-08
---

# Phase 45 G4 Decision: S1 Authorized

This note records the owner's already-made G4 decision. It does not widen it.

## Decision

S1 authorizes original, specification-based HLE for the named `cpuset` subset and
the `agb-hle` profile.

The authorization is limited to the named `cpuset` subset and the `agb-hle`
profile. It does not authorize HLE for any other BIOS service, BIOS file
execution, save access, or any claim of Nintendo BIOS equivalence.

## Rights

Write original code from specifications and do not copy HLE from mGBA (MPL-2.0),
VBA-M (GPL-2.0), emibios (LGPL-3.0), or retail-BIOS disassembly, and do not use
the owner BIOS as a source of disassembly or bytes.

No Nintendo BIOS bytes, no BIOS file, and no private content in public CI.

## Ordering

No implementation started before the decision was recorded.

## Evidence

- gate: G4
- gate_class: blocking-human
- decided_by: owner
- decided_at: 2026-12-08
- scope: the named `cpuset` subset and the `agb-hle` profile
- phase44_first_stop: Thumb SWI 0x0B at PC 0x08006864 after 265 instructions / 34,935 cycles
