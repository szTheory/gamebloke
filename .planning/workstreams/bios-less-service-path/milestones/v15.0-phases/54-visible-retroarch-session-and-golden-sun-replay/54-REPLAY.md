---
schema: gamebloke.phase54-replay/1
phase: 54
rom_file: Golden Sun (USA, Europe).gba
profile: agb-hle
profile_version: 2
contract_version: 16
bios_provider: hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq
input_timeline: script-zero-events
build_commit: 47079c7b60b469d770d7343a9d06fdba565e5336
host: Darwin 25.6.0 arm64
toolchain: cmake version 4.4.3; Apple clang version 21.0.0 (clang-2100.1.1.101)
loader_admission: admitted
status: HARNESS_FAIL
stop_reason: cpu-time-refused
termination: harness-failure
next_stop_pc: not-recorded
next_stop_cycles: 759909
frame_state: valid
frame_reason: none
frame_epoch: 2
save_access: none-observed
save_access_basis: rom-only runner; no backup device or save path configured
presentation: not-observed
presentation_reason: headless run, no frontend
rom_digest: omitted
---

# Phase 54 Golden Sun replay record

One fresh-state, zero-event timed-input local/private replay of
`Golden Sun (USA, Europe).gba` under the `agb-hle` v2 profile
(`hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq`). The loader admitted the
file; the run then terminated at `759,909` cycles with a harness-level refusal
(`cpu-time-refused`), not a guest next stop. This record does not infer progress
or compatibility from the termination.

## Observations

| observation | result | detail |
| --- | --- | --- |
| loader admission | admitted | the loader accepted the file; this record does not restate the ROM digest |
| run termination | `HARNESS_FAIL` (`cpu-time-refused`) | harness-level refusal at `759,909` cycles; the runner reported `cpu-time-refused` and `harness-failure` |
| next stop | not-recorded | no exception record was emitted before the refusal, so no next stop PC is recorded |
| frame validity | valid | `phase10.frame.state=valid`, `phase10.frame.reason=none`, epoch `2` (Gamebloke capture contract, not presentation) |
| save access | none-observed | rom-only runner; no backup device or save path configured |
| presentation | not-observed | headless run, no frontend |

## Scope

The replay separates loader admission, the next stop, frame validity, save access,
and presentation as distinct observations. No guest next stop was observed: the
run stopped in the harness at `759,909` cycles with `cpu-time-refused`. The record
stops there without inference.

The evidence ceiling is one build/host: the build commit, host, and toolchain are
recorded above. A second fresh-state replay from the same build/host reproduced
the same termination and cycle count.

This record makes no compatibility, accuracy, or playability claim and no
presentation claim, and no Nintendo BIOS equivalence claim. The ROM SHA-256 and
the input digest stay only in ignored local evidence and are not reproduced here.
