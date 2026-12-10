---
schema: gamebloke.phase55-reprofile/1
phase: 55
status: measured
fixture: private/phase35-matched-release-baseline/evidence/fixture/rkanoid-fast-smoke.bin
fixture_sha256: b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48
build_commit: a52099861a7ce6b1880282a37d47811ffde6894c
build_type: Release
driver_sha256: 28ecdd064bf4c5030faba9260290ab2b8c0b1c9f18ae6533f51d53c74113c769
driver_macho_uuid: 0D783B31-DEB4-3027-9000-E22332CFA08D
task_driver_sha256: b22d43abd55ff806a29896af21f1d3bd7203a3db58888a94831ad33dbbb13997
profile: agb/direct-start/none/rom-only
window: fresh machine state to the epoch deadline; the timed region starts after the input timeline is set and ends at the last deadline
receipt_run: run-20261210T205014Z-a464974d
guest_fps_median: 23.678760719731834
guest_fps_min: 23.583382359016575
guest_fps_max: 23.84987936726515
realtime_ratio_median: 0.3964465362506981
comparison_hz: 59.7275 exact (16,777,216 / 280,896); 59.737 nominal GBATEK
threshold: none
verdict: characterization-only
---

# Phase 55 post-fix in-game re-profile

Dated 2026-12-10, Darwin arm64, Release build (`-O3 -DNDEBUG`), one host, one
run (`run-20261210T205014Z-a464974d`, receipt
`private/phase41-measurement/evidence/run-20261210T205014Z-a464974d/measurement.json`,
accepted by `validate --kind measurement --require-files`). This is one dated,
one-host characterization of the named fixture, build, and profile; it is not a
performance claim and it sets no threshold.

The measured subject is the patched fast-boot Arkanoid image (the fixture
SHA-256 above), the Release driver built from commit `a5209986...`, and the
`agb` / direct-start / BIOS-none / ROM-only / no-save profile. The header rate
summary is the plain `core` variant of the `core-pcm` series (no capture
instrumentation); the table below reports every measured variant.

## Guest-work counters

| counter | value |
| --- | --- |
| image_sha256 | b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48 |
| events_sha256 | a14f141bd5bd4e432a05b7e3d5b37ad353f6a52cb34bdfdf11d2caf815a05a35 |
| epoch_reached | 10 |
| final_cycles | 3006347 |
| retired_instructions | 335358 |
| frame_sha256 | 3f94b814cf212282e272f23da2281a66706d94b7538f2d153cb969524922a398 |
| ram_sha256 | 08bea45a2f33a073f8bc572633b71edd90879db144c7dd93c81cc00512513e46 |

All 24 launches agreed on every counter above, and the Phase 40 witness
cross-check reported the same image, events, final cycles, frame, and RAM
digests. Retired instructions are not compared with the witness because the
witness output does not report them.

## Measured rate

| series / variant | guest_fps median | guest_fps min | guest_fps max | realtime_ratio median |
| --- | --- | --- | --- | --- |
| core-pcm / core | 23.679 | 23.583 | 23.850 | 0.3964 |
| core-pcm / core-pcm | 20.478 | 20.370 | 20.635 | 0.3429 |
| core-video-hash / core | 23.643 | 23.289 | 23.851 | 0.3958 |
| core-video-hash / core-video-hash | 23.489 | 23.329 | 23.855 | 0.3933 |

The exact derived cadence is `59.7275 Hz` (`16,777,216 / 280,896`); `59.737 Hz`
is the nominal GBATEK value. Against that exact cadence the measured guest rate
is 20.370 to 23.855 frames per wall second and the real-time ratio is 0.3411 to
0.3994. There is no speed threshold, no pass/fail, and no delta across
workloads.

## Post-fix profile capture

The same Release driver was sampled with `sample(1)` at 1 ms for three captures
at epoch 190 (run `run-20261210T205033Z-517276ed`, receipt
`private/phase43-profile/evidence/run-20261210T205033Z-517276ed/capture.json`,
accepted by `validate-receipt --require-files`). The top exclusive leaves are
recorded in `docs/verification.md`; this record keeps only the capture identity.
The leaves are a characterization of this window, not a promotion decision.

## Scope

The Phase 43 `compare` result (`improvement-verified`) is prior same-workload
evidence; this re-profile computes no new speedup and no cross-workload delta.
Raw receipts stay in ignored `private/`; this tracked record carries only
sanitized run ids, fixture identity, counters, and the measured rate. No
compatibility, accuracy, playability, real-time, or presentation claim is made.
