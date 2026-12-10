---
schema: gamebloke.phase48-replay/1
phase: 48
rom_file: Golden Sun (USA, Europe).gba
profile: agb-hle
bios_provider: hle:cpuset
input_timeline: script-zero-events
build_commit: 129d7cebe1a8ca2503be3e9d1fbb19dbc8658321
host: Darwin 25.6.0 arm64
toolchain: cmake version 4.4.3; Apple clang version 21.0.0 (clang-2100.1.1.101)
loader_admission: admitted
status: GUEST_STOP
stop_reason: no-bios-irq
termination: no-bios-irq
next_stop_pc: 0x08006866
next_stop_cycles: 198573
frame_state: valid
frame_reason: none
save_access: none-observed
save_access_basis: rom-only runner; no backup device or save path configured
presentation: not-observed
presentation_reason: headless run, no frontend
rom_digest: omitted
---

# Phase 48 Golden Sun replay record

One fresh-state, zero-event timed-input local replay of `Golden Sun (USA, Europe).gba`
under the `agb-hle` profile (`hle:cpuset`) advanced past the Phase 44 Thumb SWI 0x0B
stop at PC `0x08006864` after `34,935` cycles and reached a later stop.

## Observations

| observation | result | detail |
| --- | --- | --- |
| loader admission | admitted | the loader accepted the file; this record does not restate the ROM digest |
| guest stop | `no-bios-irq` | `GUEST_STOP`, termination `no-bios-irq`, next stop PC `0x08006866` at `198,573` cycles |
| valid-frame status | valid | `phase10.frame.state=valid`, `phase10.frame.reason=none` (Gamebloke capture contract, not presentation) |
| save access | none-observed | rom-only runner; no backup device or save path configured |
| presentation | not-observed | headless run, no frontend |

## Scope

The replay advanced to a stop outside the implemented `cpuset` HLE subset
(`no-bios-irq`); the record stops there without inference. The evidence ceiling is
one build/host: the build commit, host, and toolchain are recorded above.

This record makes no playability, compatibility, accuracy, or presentation claim
and no Nintendo BIOS equivalence claim. The ROM SHA-256 and the input digest stay
only in ignored private evidence and are not reproduced here.
