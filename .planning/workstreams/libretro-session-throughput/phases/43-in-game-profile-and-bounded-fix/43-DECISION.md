---
schema: gamebloke.phase43-decision/1
verdict: promote
bar_percent: 20
captures: 3
last_epoch: 190
window: fresh machine state to the last epoch deadline; the sampled window includes the menu epochs before the in-game state (about 3 percent of the epochs) and the first tens of milliseconds of launch
image_sha256: b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48
driver_sha256: 187f05c9c0af71bd3fc688e0258981a75592e8f3ad5a74a7bcf78ff349dbaf76
macho_uuid: 9D459103-E8DC-33C0-8F7B-CB6CD279AC50
events_sha256: a14f141bd5bd4e432a05b7e3d5b37ad353f6a52cb34bdfdf11d2caf815a05a35
final_cycles: 53567627
retired_instructions: 5963298
frame_sha256: 3f94b814cf212282e272f23da2281a66706d94b7538f2d153cb969524922a398
ram_sha256: 08bea45a2f33a073f8bc572633b71edd90879db144c7dd93c81cc00512513e46
promoted_leaves: __bzero (in libsystem_platform.dylib),_platform_memmove (in libsystem_platform.dylib)
prof03: triggered
claim: this fixture only (patched fast-boot Arkanoid image, sha256 b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48), one host class (Darwin arm64) and the Release core profile (agb, direct-start, BIOS none, ROM only, no save); no real-time, frontend, audio, hardware or hosted-runner claim
---

## Captures

| capture | sample_report_sha256 | driver_record_sha256 | total_samples | unresolved_samples |
| --- | --- | --- | --- | --- |
| capture-01 | cfab2e82b1b049bdf97aa33e5648d7f7dd97af7ec4f6450668eef07f806e15e2 | 7a4ebf3d5384fc1860e2ca24801e1809d08e21f49be28bf0fe017ec41a39fc87 | 19450 | 57 |
| capture-02 | 9ab8de8451e4891b9670d3e281ae8b0b6e9002e58067e2662785d213d78f8170 | 15b5c49ac5b40112044912e884d9fc9c67ed2315107f915ba3c0aff5afdc83a1 | 19663 | 63 |
| capture-03 | 747642ad952f2e2de48457501ae02af119b137ef4cbe482f270b25d3002e5c0a | a86e242c219c0fad122cfa0f1762e53b8f5fa2c1037ee5cbe93b10cd26f8c07e | 19913 | 47 |

## Leaves

| symbol | image | capture | count | total | percent |
| --- | --- | --- | --- | --- | --- |
| _platform_memmove | libsystem_platform.dylib | capture-01 | 7742 | 19450 | 39.8 |
| _platform_memmove | libsystem_platform.dylib | capture-02 | 7883 | 19663 | 40.1 |
| _platform_memmove | libsystem_platform.dylib | capture-03 | 8082 | 19913 | 40.6 |
| __bzero | libsystem_platform.dylib | capture-01 | 6635 | 19450 | 34.1 |
| __bzero | libsystem_platform.dylib | capture-02 | 6622 | 19663 | 33.7 |
| __bzero | libsystem_platform.dylib | capture-03 | 6604 | 19913 | 33.2 |
| gbl_machine_time_copy_preview | rkanoid_measure | capture-01 | 1641 | 19450 | 8.4 |
| gbl_machine_time_copy_preview | rkanoid_measure | capture-02 | 1657 | 19663 | 8.4 |
| gbl_machine_time_copy_preview | rkanoid_measure | capture-03 | 1707 | 19913 | 8.6 |
| gbl_machine_commit_time_checked | rkanoid_measure | capture-01 | 712 | 19450 | 3.7 |
| gbl_machine_commit_time_checked | rkanoid_measure | capture-02 | 701 | 19663 | 3.6 |
| gbl_machine_commit_time_checked | rkanoid_measure | capture-03 | 726 | 19913 | 3.6 |
| gbl_ppu_bind_prepared_registers | rkanoid_measure | capture-01 | 295 | 19450 | 1.5 |
| gbl_ppu_bind_prepared_registers | rkanoid_measure | capture-02 | 262 | 19663 | 1.3 |
| gbl_ppu_bind_prepared_registers | rkanoid_measure | capture-03 | 308 | 19913 | 1.5 |
| gbl_audio_state_equal | rkanoid_measure | capture-01 | 276 | 19450 | 1.4 |
| gbl_audio_state_equal | rkanoid_measure | capture-02 | 291 | 19663 | 1.5 |
| gbl_audio_state_equal | rkanoid_measure | capture-03 | 252 | 19913 | 1.3 |
| gbl_machine_prepare_operations_audio_internal | rkanoid_measure | capture-01 | 252 | 19450 | 1.3 |
| gbl_machine_prepare_operations_audio_internal | rkanoid_measure | capture-02 | 260 | 19663 | 1.3 |
| gbl_machine_prepare_operations_audio_internal | rkanoid_measure | capture-03 | 261 | 19913 | 1.3 |
| gbl_cpu_time_preview_matches_machine | rkanoid_measure | capture-01 | 213 | 19450 | 1.1 |
| gbl_cpu_time_preview_matches_machine | rkanoid_measure | capture-02 | 222 | 19663 | 1.1 |
| gbl_cpu_time_preview_matches_machine | rkanoid_measure | capture-03 | 226 | 19913 | 1.1 |

## Nearest callers

| leaf | capture | caller | count |
| --- | --- | --- | --- |
| _platform_memmove (in libsystem_platform.dylib) | capture-01 | gbl_machine_prepare_operations_audio_internal | 6378 |
| _platform_memmove (in libsystem_platform.dylib) | capture-01 | gbl_cpu_build_time_operations | 1363 |
| _platform_memmove (in libsystem_platform.dylib) | capture-01 | gbl_ppu_project_composed_row | 1 |
| _platform_memmove (in libsystem_platform.dylib) | capture-02 | gbl_machine_prepare_operations_audio_internal | 6443 |
| _platform_memmove (in libsystem_platform.dylib) | capture-02 | gbl_cpu_build_time_operations | 1439 |
| _platform_memmove (in libsystem_platform.dylib) | capture-02 | gbl_ppu_project_composed_row | 1 |
| _platform_memmove (in libsystem_platform.dylib) | capture-03 | gbl_machine_prepare_operations_audio_internal | 6592 |
| _platform_memmove (in libsystem_platform.dylib) | capture-03 | gbl_cpu_build_time_operations | 1489 |
| _platform_memmove (in libsystem_platform.dylib) | capture-03 | gbl_ppu_project_composed_row | 1 |
| __bzero (in libsystem_platform.dylib) | capture-01 | gbl_machine_time_copy_preview | 5900 |
| __bzero (in libsystem_platform.dylib) | capture-01 | gbl_cpu_run_audio | 733 |
| __bzero (in libsystem_platform.dylib) | capture-01 | gbl_cpu_decode | 1 |
| __bzero (in libsystem_platform.dylib) | capture-01 | gbl_ppu_materialize_capture_plan | 1 |
| __bzero (in libsystem_platform.dylib) | capture-02 | gbl_machine_time_copy_preview | 5842 |
| __bzero (in libsystem_platform.dylib) | capture-02 | gbl_cpu_run_audio | 779 |
| __bzero (in libsystem_platform.dylib) | capture-02 | gbl_cpu_decode | 1 |
| __bzero (in libsystem_platform.dylib) | capture-03 | gbl_machine_time_copy_preview | 5812 |
| __bzero (in libsystem_platform.dylib) | capture-03 | gbl_cpu_run_audio | 792 |

## Limitations

- The window runs from fresh machine state to the last epoch and includes the menu epochs (about 3 percent of the epochs).
- Names come from the symbol table with no line numbers; inlined callees are attributed to their host function.
- Leaves are exclusive (self) sample counts per symbol and image, merged across driver threads.
- The figures come from one host on one day and are a dated characterization of this workload only.
