# Phase 21: Installed Consumer Proof and LibFuturo Fit - Pattern Map

**Mapped:** 2026-11-23
**Files analyzed:** 7 expected code and evidence files
**Analogs found:** 6 / 7 (one documentation artifact has no close match)

The paths below follow the proposed layout in `21-RESEARCH.md`; the exact diagnostic source and notice names remain planner choices. The generated `.gba` is deliberately not part of this map. Keep it under an ignored local build directory and keep the manifest/notice free of ROM bytes.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `examples/installed-consumer/CMakeLists.txt` | config | build graph / package discovery | `CMakeLists.txt`, `docs/core-api-v1.md` | partial: exported package exists; no standalone external consumer project exists |
| `examples/installed-consumer/consumer.c` | component | request-response, transform | `tests/api_v1_test.c` | strong API call/lifecycle pattern; no installed-prefix proof in the test |
| `scripts/check-installed-consumer.sh` | utility | batch, file-I/O, request-response | `tests/gates/runner_relocation.cmake`, `scripts/verify-libretro-local.sh` | strong for relocation and local-only orchestration |
| `tests/fixtures/phase21_diagnostic.c` (proposed) | utility | transform, file-I/O | `tests/fixtures/audio_image.c` | strong source-to-local-image generator pattern |
| `.planning/phases/21-installed-consumer-proof-and-libfuturo-fit/fixture-manifest.json` | config | batch (provenance metadata) | `tests/fixtures/audio-manifest.json` | strong schema/field-shape match; rights values must be newly scoped |
| `.planning/phases/21-installed-consumer-proof-and-libfuturo-fit/21-DIAGNOSTIC-NOTICE.md` (proposed) | config | batch (rights record) | `tests/fixtures/audio-NOTICE.md` | strong structure match; do not reuse prior grant or license claims |
| `.planning/phases/21-installed-consumer-proof-and-libfuturo-fit/LIBFUTURO-FIT.md` | utility (evidence report) | transform | none | no close report analog found |

The report is classified as a planning utility because the role list has no documentation/report category. The standalone CMake consumer is a new boundary: existing code documents and exports the package, but no checked-in consumer configures from only a relocated installed prefix.

## Pattern Assignments

### `examples/installed-consumer/CMakeLists.txt` (config, build graph / package discovery)

**Analogs:** `docs/core-api-v1.md`, `CMakeLists.txt`

The public guide shows the intended consumer-side contract (lines 25-38):

```cmake
find_package(gamebloke CONFIG REQUIRED)
target_link_libraries(my_host PRIVATE gamebloke::api)
```

The project already exports that target and only the stable header (root `CMakeLists.txt:192-206`):

```cmake
install(TARGETS gamebloke_core EXPORT GameblokeCoreApiTargets
  ARCHIVE DESTINATION lib COMPONENT GameblokeCoreApi EXCLUDE_FROM_ALL)
install(FILES include/gamebloke/gamebloke_v1.h
  DESTINATION include/gamebloke COMPONENT GameblokeCoreApi EXCLUDE_FROM_ALL)
install(EXPORT GameblokeCoreApiTargets FILE gameblokeTargets.cmake
  NAMESPACE gamebloke:: DESTINATION lib/cmake/gamebloke
  COMPONENT GameblokeCoreApi EXCLUDE_FROM_ALL)
```

Use the installed config/imported target in the separate example project. Do not add an in-repository include path, source-tree target, or private header to make this target compile. No standalone external consumer CMake file is an exact analog.

### `examples/installed-consumer/consumer.c` (component, request-response / transform)

**Analog:** `tests/api_v1_test.c`

The existing public API test includes only the public Gamebloke header (plus its test helper) and establishes the selected AGB direct-start ROM-only profile with allocator callbacks (`tests/api_v1_test.c:1-10,106-118`):

```c
#include "gamebloke/gamebloke_v1.h"

static gbl_v1_config make_config(api_allocator *allocator)
{
    gbl_v1_config config = { 0 };

    config.struct_size = sizeof(config);
    config.profile = GBL_V1_PROFILE_AGB;
    config.start_mode = GBL_V1_START_DIRECT;
    config.cartridge_mode = GBL_V1_CARTRIDGE_ROM_ONLY;
    config.allocator_context = allocator;
    config.allocate = api_allocate;
    config.release = api_release;
    return config;
}
```

Use the public setup and bounded advance sequence from the same file (`tests/api_v1_test.c:239-294`):

```c
gbl_v1_input_timeline timeline = { sizeof(timeline), events, count };
CHECK(gbl_v1_set_input(instance->machine, &timeline) == GBL_V1_OK);

options.struct_size = sizeof(options);
options.units = units;
options.cycle_budget = cycle_budget;
result.struct_size = sizeof(result);
CHECK(gbl_v1_advance(instance->machine, &options, &result) == GBL_V1_OK);
```

For the new consumer, replace the test allocator/assertion harness with clear standalone error handling and the original phase-local diagnostic. Keep all interaction through the opaque v1 handle; the consumer must not include `gamebloke.h` or inspect `gbl_machine`. The media tests (`tests/api_v1_test.c:422-480`) provide existing conventions for raw output requests, unavailable-output status, and caller-buffer sentinels.

### `scripts/check-installed-consumer.sh` (utility, batch / file-I/O / request-response)

**Analogs:** `tests/gates/runner_relocation.cmake`, `scripts/verify-libretro-local.sh`

The relocation gate installs into an owned temporary prefix, renames it, and verifies the installed asset set (`tests/gates/runner_relocation.cmake:34-53`):

```cmake
set(sandbox "${BIN}/runner-relocation-${MODE}")
set(original_prefix "${sandbox}/original")
set(moved_prefix "${sandbox}/moved")
file(MAKE_DIRECTORY "${original_prefix}" "${cwd}")
execute_process(
  COMMAND "${CMAKE_COMMAND}" --install "${BIN}" --prefix "${original_prefix}"
  RESULT_VARIABLE install_result)
file(RENAME "${original_prefix}" "${moved_prefix}")
```

Its path-leak check scans outputs for source/build/original-prefix locations (`tests/gates/runner_relocation.cmake:262-278`). Apply that check to the consumer's configure/build inputs and package resolution. The analogy is the relocation proof mechanics; the existing gate relocates a runner binary rather than a CMake package.

The local fixture script rejects CI execution before doing work (`scripts/verify-libretro-local.sh:3-7`):

```bash
if [[ -n "${CI:-}" ]]; then
  printf '%s\n' 'verify-libretro-local: refused because CI is set' >&2
  exit 2
fi
```

Its generated-fixture path also checks that outputs are ignored (`scripts/verify-libretro-local.sh:195-200`). Keep the Phase 21 ROM-backed run on a local-only path, use a task-owned temporary/build directory, and verify the source, build, and install roots are all outside the repository for the consumer step. Do not register this fixture in public CI inventories.

### `tests/fixtures/phase21_diagnostic.c` (utility, transform / file-I/O)

**Analog:** `tests/fixtures/audio_image.c`

The existing generator requires a build-selected local output directory at compile time (`tests/fixtures/audio_image.c:1-10`):

```c
#ifndef GBL_AUDIO_GUEST_OUTPUT_DIR
#error "audio guest generator must be bound to its local build output"
#endif
```

Its entry point accepts a destination and writes the generated image there (`tests/fixtures/audio_image.c:289-356`; `main` begins at line 337). Reuse the bounded deterministic source-to-image shape and explicit local output binding. Build the new image only under the ignored Phase 21 local build directory. The audio guest's instructions, bytes, expected values, and rights grant are not reusable for this phase.

### `fixture-manifest.json` (config, provenance metadata)

**Analog:** `tests/fixtures/audio-manifest.json`

The tracked manifest is a compact example of binding a fixture to its source revision, build recipe, toolchain, output identity, BIOS requirement, expected provenance, and permitted-use field (`tests/fixtures/audio-manifest.json:1-35`). Keep those fields explicit for the new diagnostic and bind the source revision and digest to the newly authored fixture. Record the owner's Phase 21 local-only authorization; do not copy the audio fixture's SPDX/license label, revision, digest, use grant, or any other fixture-specific value. A digest identifies bytes; it does not grant rights or prove the guest's expected result.

### `21-DIAGNOSTIC-NOTICE.md` (config, rights record)

**Analog:** `tests/fixtures/audio-NOTICE.md`

The existing notice keeps source/revision, BIOS-free provenance, authorization scope, permitted use, redistribution limits, and local run location together (`tests/fixtures/audio-NOTICE.md:1-32`). Use that structure to state the Phase 21-specific owner authorization and no-redistribution/no-public-CI boundary. Do not copy the earlier milestone authorization or imply that the source has a general license.

### `LIBFUTURO-FIT.md` (utility, evidence report)

**No close analog found.** The repository has API contract and evidence-contract documentation, but no report comparing a real Gamebloke installed consumer with LibFuturo. Write the required four-dimension assessment from the actual consumer/API evidence and the inspected LibFuturo revision/state. Keep observations, contract citations, inferences, and recommendations distinct. Do not claim a GBA LibFuturo profile, adoption, contract changes, hardware accuracy, or broad compatibility.

## Shared Patterns

### Keep the installed public boundary clean

**Sources:** `docs/core-api-v1.md:25-38`; `tests/api_v1_test.c:1-10`; `CMakeLists.txt:192-206`

The consumer discovers `gamebloke::api` through the installed package and includes the stable `gamebloke/gamebloke_v1.h` header only. Compile/link inputs and package resolution must not fall back to the repository source or build tree.

### Refusals leave public state and buffers unchanged

**Source:** `tests/api_v1_test.c:933-947,1150-1164`

```c
observe_instance(instance, &before_observation);
memset(&result, 0xA5, sizeof(result));
result.struct_size = sizeof(result);
before_result = result;
CHECK(gbl_v1_advance(instance->machine, options, &result) == expected);
CHECK(memcmp(&result, &before_result, sizeof(result)) == 0);
check_unchanged_observation(instance, &before_observation);
```

Use this public-observation/result-sentinel pattern for invalid size, insufficient capacity, and a positive but exhausted work budget. Also compare caller-owned media bytes before and after a capacity refusal, then show that a valid retry agrees with a fresh equivalent run. Do not copy the earlier API test's private synthetic guest; use Phase 21's authorized original diagnostic.

### Rights metadata stays fixture-specific and local

**Sources:** `tests/fixtures/audio-manifest.json:1-35`; `tests/fixtures/audio-NOTICE.md:1-32`; `scripts/verify-libretro-local.sh:3-7,195-200`

Keep generated bytes in an ignored build directory, record source/build/BIOS/use metadata, and keep the notice and manifest aligned. The old fixture illustrates document shape and ignore checks only; its rights grant and license status do not transfer. Do not place ROM bytes in the manifest, notice, fit report, or public-CI inputs.

### Treat hashes as identity evidence

**Sources:** `docs/evidence-contract.md:1-22`; Phase 21 requirement EVID-02

Record a digest for fixture identity and fresh-run repeatability, then assert guest mailbox semantics and literal raw video/audio expectations independently. Do not use matching hashes or agreement with LibFuturo as the correctness oracle.

## No Analog Found

| File / Surface | Reason |
|----------------|--------|
| Standalone external `examples/installed-consumer` package project | The installed target and usage are documented, but no existing independent CMake consumer configures only from a relocated prefix. |
| `LIBFUTURO-FIT.md` | No existing Gamebloke report compares the public API and an installed consumer with LibFuturo across these four dimensions. |

## Metadata

**Analog search scope:** `CMakeLists.txt`, `docs`, `scripts`, `tests`, `tests/fixtures`, and Phase 20 planning artifacts
**Tracked-source gate:** Every named code/document analog was confirmed by `git ls-files`; no ignored mirror or runtime copy was used.
**Pattern extraction date:** 2026-11-23
