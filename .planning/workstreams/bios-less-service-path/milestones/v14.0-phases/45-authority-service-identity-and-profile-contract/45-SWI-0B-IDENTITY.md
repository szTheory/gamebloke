---
schema: gamebloke.phase45-swi-identity/1
service: CpuSet
swi_thumb: 0x0B
swi_arm: 0x0B0000
identity_basis: secondary-source-qualified
primary_source: unlocated
status: recorded
---

# SWI 0x0B Service Identity: CpuSet

## Identity

- Thumb `DF0B` resolves to `CpuSet`.
- ARM `SWI #0x0B0000` (`EF0B0000`) resolves to `CpuSet`.
- ARM `SWI #0x0B` (`EF00000B`) is not the same service: the GBA BIOS interprets
  only the upper 8 bits of the 24-bit ARM comment, so the service index lives in
  bits 23:16, not the low byte.

## Evidence ceiling

- Identity label: `secondary-source-qualified` (GBATEK and the GBA BIOS
  Reference).
- The primary AGB System Call Reference remains unlocated; there is no
  primary-source claim for the service name or its parameter roles.
- The numeric SWI is primary-observable from the Phase 44 trace: Thumb `0x0B` at
  PC `0x08006864` after 265 instructions / 34,935 cycles. The service name and
  parameter roles remain secondary-source-qualified.

## Sources

- GBATEK BIOS Functions: in ARM mode, only the upper 8 bits of the 24-bit comment
  field are interpreted, and ARM `SWI NN*10000h` differs from Thumb `SWI NN`.
- GBA BIOS Reference, SWI 0x0B `CpuSet`.
