# Phase 31: Modern rkanoid Route - Pattern Map

- **Mapped** 2026-12-02
- **Files analyzed** 7 direct or conditional targets and the planned selector
- **Tracked analogs found** 7 direct role matches. The selector has only related examples.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `tests/fixtures/manifest.json` | config / fixture record | batch | `tests/fixtures/manifest.json` and `cmake/CheckManifest.cmake` | exact schema, partial route completeness |
| `tests/gates/homebrew_rkanoid.cmake` | test / integration gate | batch + file-I/O | `tests/gates/playable0_guest.cmake` | role-match |
| `tests/gates/rkanoid_admission_row.py` | test utility / strict fixture row selection | manifest file to one object | `cmake/CheckManifest.cmake`, `cmake/GblJson.cmake`, and pre-use refusal in `tests/gates/playable0_guest.cmake` | no exact analog |
| `tests/fixtures/rkanoid-homebrew-NOTICE.md` | utility / evidence documentation | batch | `tests/fixtures/timer0-NOTICE.md` | role-match |
| `CMakeLists.txt` | config / CTest registration | batch | existing diagnostics registration in `CMakeLists.txt` | exact |
| `tests/inventory/diagnostics-arm.txt` | config / literal test inventory | batch | existing diagnostics ARM inventory row | exact |
| `cmake/CheckManifest.cmake` (conditional if the shared schema changes) | utility / validator | transform | its existing field-contract and row-reader conventions | role-match |
| `tests/gates.cmake` and `tests/gates/manifest_case.cmake` (conditional if adding shared-schema controls) | test / negative-control harness | batch + file-I/O | manifest control registrations and sandbox mutations | exact |

The route gate and rkanoid notice are currently untracked worktree files. They are phase targets, not analogs. Every analog named below was verified with `git ls-files`.

## Pattern Assignments

### `tests/fixtures/manifest.json` (config, batch)

**Analog:** the existing `rkanoid-fast-smoke` row in `tests/fixtures/manifest.json`; schema contract in `cmake/CheckManifest.cmake`.

The row already carries the source URL and commit, license/notices, build recipe, locked toolchain identity, artifact path and SHA-256, BIOS requirement, provenance, and permitted-use list (`tests/fixtures/manifest.json:726`). Keep those values in the canonical manifest row and make the route compare them to its active pins. The existing row is not itself a complete route admission: save/peripheral behavior and the exact source subdirectory are not typed fields, and the route must verify its recipe details instead of trusting free text.

**Schema contract** (`cmake/CheckManifest.cmake:20-41`):

```text
#   source.kind                git | url | in-tree
#   source.url                 git and url rows; https:// only
#   source.commit              git rows; exactly 40 lowercase hex (`tag` is an extra field)
#   license.spdx               non-empty string
#   license.notices            non-empty array of non-empty strings
#   license.redistributable    yes | no | unknown
#   build.recipe               non-empty string
#   build.toolchain.identity   non-empty string
#   build.toolchain.sha256     key required; null allowed; otherwise 64 lowercase hex
#   build.artifact             optional git-only object with exactly `path` and `sha256` keys
#   bios_requirement           none | project-stub | hle | replacement | user-official
#   permitted_use              non-empty unique array of public-ci | local-only | differential-only
```

For any new shared typed field, update the validator contract and its positive/negative controls together. Prefer route-local equality checks if the missing fields are only meaningful for this fixture; that avoids expanding the global manifest schema for one route.

### `tests/gates/homebrew_rkanoid.cmake` (test, batch + file-I/O)

**Analog:** `tests/gates/playable0_guest.cmake`.

**Timed input and bounded runner call** (`tests/gates/playable0_guest.cmake:102-129`):

```cmake
set(output_dir "${BIN}/playable0-${CASE}")
set(runner "${BIN}/gamebloke-run")
set(guest "${BIN}/generated/fixtures/owned-playable0.gba")
set(input_script "${output_dir}/neutral-right-hold-release.txt")
set(video_path "${output_dir}/neutral.raw")
file(MAKE_DIRECTORY "${output_dir}")
file(WRITE "${input_script}"
  "0 0\n1450000 16\n1730000 17\n2010000 1\n2290000 0\n")
file(REMOVE "${video_path}")
execute_process(
  COMMAND "${runner}" --rom "${guest}" --fixture owned-playable0
    --cycles 2808960 --input-script "${input_script}"
    --video-output "${video_path}"
  RESULT_VARIABLE run_result
  OUTPUT_VARIABLE run_output
  ERROR_VARIABLE run_error
  TIMEOUT 30)
```

**Separate semantic and frame assertions, then verify raw bytes** (`tests/gates/playable0_guest.cmake:146-175`):

```cmake
string(JSON semantic_state GET "${run_output}" semantic state)
string(JSON semantic_case GET "${run_output}" semantic case_id)
string(JSON frame_state GET "${run_output}" phase10 frame state)
string(JSON frame_length GET "${run_output}" phase10 frame byte_length)
string(JSON reported_video_sha GET "${run_output}" raw_video sha256)
if(NOT semantic_state STREQUAL "pass" OR
    NOT semantic_case STREQUAL "2884108288" OR
    NOT frame_state STREQUAL "valid" OR
    NOT frame_length STREQUAL "76800" OR NOT EXISTS "${video_path}")
  message(FATAL_ERROR "playable0-guest: semantic/frame expectation failed")
endif()
file(SIZE "${video_path}" actual_video_length)
file(SHA256 "${video_path}" actual_video_sha)
if(NOT actual_video_length EQUAL 76800 OR
    NOT actual_video_sha STREQUAL reported_video_sha)
  message(FATAL_ERROR "playable0-guest: raw output metadata mismatch")
endif()
```

Apply the runner/result separation and byte verification. Preserve Phase 31's stricter evidence ceiling: an absent semantic witness remains absent; matching replay bytes establish repeatability, not gameplay correctness. The analog uses a project-authored local fixture and a passing semantic mailbox, so do not copy its rights policy or semantic expectation.

**Pre-use refusal ordering:** `tests/gates/playable0_guest.cmake:82-97` shows the project pattern of deliberately attempting a prohibited CI configure and checking that no generated fixture was left behind. For this public-CI route, use the same assertion style for a changed/missing admission row, but assert refusal before source initialization/fetch, patch, build, or runner invocation.

### `tests/fixtures/rkanoid-homebrew-NOTICE.md` (utility, batch)

**Analog:** `tests/fixtures/timer0-NOTICE.md`.

The tracked notice separates authorship/source binding, build and execution scope, and license/permitted use (`tests/fixtures/timer0-NOTICE.md:3-25,39-45`). Keep the rkanoid record specific to its MIT source and actual notices. State the patched fast-start scope, generated-image location, BIOS-none/ROM-only execution, absent title-menu-to-gameplay witness, and evidence ceiling. Do not copy Timer 0's local-only restrictions onto the rkanoid fixture.

**Rights and identity language** (`tests/fixtures/timer0-NOTICE.md:5-11`):

```markdown
These instruction images are original Gamebloke test inputs generated from
`tests/fixtures/instruction_image.c`. They do not copy or derive from an
external ROM, BIOS, firmware image, or third-party test suite. The control
manifest records the generated image path and the SHA-256 digest of the exact
output bytes. Its build recipe also records the SHA-256 digest of the generator
source, and its toolchain identity records the C compiler selected by the active
CMake configuration. Those digests bind identities; they do not grant rights.
```

### `CMakeLists.txt` and `tests/inventory/diagnostics-arm.txt` (config, batch)

**Analog:** existing route registration in `CMakeLists.txt:709-719` and literal inventory row in `tests/inventory/diagnostics-arm.txt:551`.

```cmake
if(GBL_DIAGNOSTIC_GROUP STREQUAL "arm")
  gbl_add_test(
    NAME homebrew.rkanoid.gameplay
    LABELS core game guest homebrew integration
    COMMAND "${CMAKE_COMMAND}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      "-DTOOLCHAIN_ROOT=${GBL_TOOLCHAIN_ROOT_ABSOLUTE}/arm-none-eabi/${GBL_DIAGNOSTIC_HOST}-15.2.1-1.1"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/homebrew_rkanoid.cmake")
  set_tests_properties(homebrew.rkanoid.gameplay PROPERTIES TIMEOUT 180)
endif()
```

Keep the existing test name, ARM diagnostics placement, labels, and timeout unless measured evidence changes the CI disposition. If a distinct admission-control CTest is registered, add its literal `name labels` snapshot to `tests/inventory/diagnostics-arm.txt` and preserve lane/inventory alignment.

### `cmake/CheckManifest.cmake` (utility, transform; conditional)

Use the manifest reader's existing JSON type, required-field, and row-validation conventions (`cmake/CheckManifest.cmake:20-41`). Avoid embedding route pins into generic manifest validation. If the phase adds reusable typed source-scope or save/peripheral keys, validate key shape and allowed values here and add one stable refusal control for each relevant invalid state. Otherwise, the route-local preflight should read the existing row and compare its source, recipe, toolchain, artifact, license, BIOS, and use fields before any external operation.

### `tests/gates.cmake` and `tests/gates/manifest_case.cmake` (test, batch + file-I/O; conditional)

**Analog:** the manifest-control registration block (`tests/gates.cmake:305-327`) and sandboxed mutation harness (`tests/gates/manifest_case.cmake:27-70,96-101`).

```cmake
function(manifest_copy out variant)
  set(path "${dir}/manifest_${variant}.json")
  file(COPY_FILE "${dir}/manifest.json" "${path}")
  set(${out} "${path}" PARENT_SCOPE)
endfunction()

function(expect_code code manifest)
  manifest_command(cmd manifest "${manifest}")
  gbl_expect_fail(COMMAND ${cmd} REGEX "manifest: ${code}")
endfunction()

function(set_artifact file relative_path digest)
  string(JSON artifact SET "{}" path "\"${relative_path}\"")
  string(JSON artifact SET "${artifact}" sha256 "\"${digest}\"")
  gbl_json_mutate_set("${file}" "${artifact}" fixtures 0 build artifact)
endfunction()
```

Mutate only disposable copies and assert a stable reason plus the no-fetch/no-build/no-run postcondition. Use these shared-schema controls only if the phase changes generic schema behavior; a route-specific admission negative control belongs with the route harness if no reusable schema rule is added.

## Shared Patterns

### Admission before source or guest use

**Sources:** `tests/gates/manifest_case.cmake:27-70`; `tests/gates/playable0_guest.cmake:82-97`; `cmake/CheckManifest.cmake:20-41`.

Read and compare the complete selected row against the route's fixed source URL/commit/scope, patch digest, recipe/toolchain lock, built-image digest, license/notices, permitted use, BIOS mode, and save/peripheral policy before `git init` or `git fetch`. The negative control should alter or remove a required row fact in a temporary copy, require a named refusal, and prove no source/build/guest work began. The generic manifest linter currently validates schema but does not bind every row fact to the gate's active pins.

### Bounded observations and evidence ceiling

**Source:** `tests/gates/playable0_guest.cmake:114-175`.

Keep logical input, bounded stop reason, semantic witness, valid-frame status, raw frame size/digest, identical-input replay, and changed-input control as separate checks. Assert semantic transition only when a source-grounded observer and distinguishing negative control qualify. A valid non-black frame or changed digest alone is not a gameplay witness.

### Fixture identity and rights

**Sources:** `tests/fixtures/manifest.json:726`; `tests/fixtures/timer0-NOTICE.md:3-11,39-45`; `toolchain/arm-none-eabi.lock:1-4`.

Keep the artifact digest separate from license/use authority. Continue to use the existing host-specific xPack lock as toolchain authority; the manifest's `sha256: null` does not represent one universal host archive digest.

### CTest inventory

**Sources:** `CMakeLists.txt:712-719`; `tests/inventory/diagnostics-arm.txt:551`.

Keep registration and literal inventory synchronized. Preserve existing diagnostics ARM placement while evaluating its measured cost; do not add another lane without a distinct regression class.

## No Exact Analog Found

No tracked route currently combines row-to-active-pin equality, a refusal before external source operations, and a negative-control proof that fetch/build/guest work did not begin. `tests/gates/manifest_case.cmake` covers generic manifest validity with temporary mutations; `tests/gates/playable0_guest.cmake` covers pre-use CI refusal and bounded guest output. Combine those patterns in the Phase 31 route-specific preflight rather than treating either analog as the whole solution.

For `tests/gates/rkanoid_admission_row.py`, follow the manifest schema and strict input/refusal conventions in `cmake/CheckManifest.cmake` and `cmake/GblJson.cmake`. The research pattern **Fail Closed Before Use** sets its position in the route. Parse the full manifest once using the existing Python 3 prerequisite and return only the unique selected object for typed comparison to the active CMake route pins. The existing CMake validators retain shared-schema authority.

## Metadata

- **Analog search scope** Fixture manifest and validation, CMake/CTest gates, headless guest tests, notices, ARM diagnostics inventory, and toolchain lock.
- **Tracked analog files scanned** 9
- **Pattern extraction date** 2026-12-02
