---
schema: gamebloke.phase44-trace/1
outcome: executed
blocked_reason: none
build_commit: 9d4b74e5e457867e3870805d314fd55828a2ce53
base_image_digest: sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c
task_image_id: sha256:35edf40c1d94687da26238ac1dab71c594235ac76bc90480456e2faac4d25577
binary_sha256: 3bbd904fe7030ea8082bb0105816043a89badbb45a3488d786822e236f7974be
toolchain: cmake=4.2.3;gcc=15.2.0;arch=aarch64
container_user: 65534:65534
profile: agb direct-start bios-none rom-only
profile_version: 16
rom_sha256: omitted
loader_admission: admitted
stop_reason: no-bios-swi
termination: no-bios-swi
cycles: 34935
instructions: 265
first_stop_kind: swi
swi_isa: thumb
swi_opcode: 0x0000df0b
swi_comment: 0x0b
stop_pc: 0x08006864 (exception-trace)
frame_state: incomplete
frame_reason: incomplete
presentation: not-observed
presentation_reason: headless run, no frontend
owner_observation: owner-reported black screen, not a measurement
backup_region_access: none-observed
backup_scope: up-to-first-stop records=12118
attempts: 3
controls: pass
cleanup: image-removed
claim: this run only, one local file named in the owner authorization, profile agb direct-start BIOS none rom-only, one Linux container build; the stop and trace say where the Gamebloke core stopped and make no compatibility, accuracy, playability or presentation claim
---

## Observations

| observation | result | detail |
| --- | --- | --- |
| loader admission | admitted | rom_sha256=omitted |
| guest stop | no-bios-swi | termination=no-bios-swi cycles=34935 instructions=265 |
| valid-frame status | incomplete | frame_reason=incomplete (Gamebloke capture contract phase10.frame, not presentation) |
| presentation | not-observed | headless run, no frontend; owner-reported black screen, not a measurement |
| first stop | swi | isa=thumb opcode=0x0000df0b comment=0x0b pc=0x08006864 (exception-trace) |
| backup-region access | none-observed | up-to-first-stop records=12118 |

## Controls

| control | expect | observed | result |
| --- | --- | --- | --- |
| inspect-config | ok | ok | pass |
| mount-write-denied | denied | denied | pass |
| sibling-sav-denied | denied | denied | pass |
| sibling-srm-denied | denied | denied | pass |
| rootfs-write-denied | denied | denied | pass |
| tmp-write-denied | denied | denied | pass |
| network-denied | denied | denied | pass |
| shm-absent | denied | denied | pass |
| scratch-writable | ok | ok | pass |
| decoy-readable | ok | ok | pass |
| parity-arm-swi | ok | ok | pass |
| parity-thumb-swi | ok | ok | pass |

## Attempts

| attempt | tool | role | status | reason | cycles | instructions | trace_count | trace_complete | stdout_sha256 | trace_sha256 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | runner | baseline | GUEST_STOP | no-bios-swi | 34935 | 265 | none | none | 9c9ef8e49ce45b110cb69b796b7006981ed6ef246589c02be2ede2417b33525e | none |
| 2 | runner | exception | GUEST_STOP | no-bios-swi | 34935 | 265 | 1 | true | cee08a7a723174f0c63541a0224b995efe54e5b13f29a8c3ff39e9e3d8f80848 | 48ce604e4ff0817a18e0398168fbef83d0cd6b1d93015bc3a5f9c61b5b5dc2a0 |
| 3 | runner | bus-dma-exception | GUEST_STOP | no-bios-swi | 34935 | 265 | 12118 | true | aa10a3bcc0d698f9dc5ac0997b035c3fba28f5534f3276f9272dbbac93bc956e | 98b3daa6ac27713d8c5a7c5bae976c61b8c2ed8c7a5802a85d1150d9f77f828e |

## Limitations

- A stop under the BIOS-none profile names where the core stopped. It does not establish that the game needs a BIOS service, compatibility, accuracy or what a frontend would show.
- Save-device access is reported only as none observed up to the first stop or trace record N. It never establishes that the game lacks a save device. SRAM and Flash appear only as unmapped bus accesses and EEPROM only as a candidate address range.
- Valid-frame status is the Gamebloke capture contract (phase10.frame) and is not presentation.
- The container build is Linux and differs from earlier host builds. Parity on synthetic ARM and Thumb SWI ROMs is a control, not proof of equivalence.
- Save denial is a container configuration proven by decoy controls before the file was mounted, with a memory-only scratch filesystem accepted by the owner on 2026-12-06.
