# Phase 47: Profile/Runner/Consumer Integration - Pattern Map

**Mapped:** 2026-12-09
**Files analyzed:** 13 (3 new, 10 modified)
**Analogs found:** 13 / 13

All analog paths below are git-tracked source, verified with `git ls-files`.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `tests/fixtures/instruction_image.c` | fixture generator (utility) | transform / byte generation | itself: `make_exception_image` + `generate_all` (lines 560-565, 616-752) | exact |
| `CMakeLists.txt` | build config | batch (build-time generation, install) | itself: fixture list/command/install (409-451, 563-591, 632, 653-657) | exact |
| `cmake/GenerateFixtureIndex.cmake` | build utility | transform (control manifest + index rows) | itself: timer0 control branch (205-208, 276-291, 465-469) | exact |
| `tests/runner_test.c` | test (C TAP harness) | request-response (in-process `gbl_runner_execute`) | itself: `gbl_test_runner_hle_dispatch` (5636-5688) | exact |
| `tests/gates/hle_runner.cmake` | gate (CMake script) | request-response (CLI JSON assertions) | `tests/gates/runner_case.cmake` profile case (541-604) | exact |
| `tests/core.cmake` | test registration config | batch | itself: runner registrations (85-108) | exact |
| `tests/gates/runner_relocation.cmake` | gate (CMake script) | file-I/O + request-response | itself: `gbl_check_relocation` (58-280), branch switch (396-404) | exact |
| `tests/gates/libretro_package.cmake` | gate (CMake script) | file-I/O | itself: default-layout assertion (96-120) | exact |
| `contracts/hle-evidence.json` | contract (JSON authority) | transform | `contracts/hle-services.json` (1-26) | role-match |
| `tests/gates/test_hle_evidence.py` | gate (Python unittest) | transform (parse/reconcile) | `tests/gates/test_hle_parity.py` (1-257) | exact |
| `tests/ci_gates.cmake` | test registration config | batch | itself: parity gate registration (47-60) | exact |
| `tests/inventory/ci.txt` | inventory config | batch | existing sorted rows (125, 972, 1259-1275) | exact |
| `tests/inventory/hygiene.txt` | inventory config | batch | existing sorted rows (44, 128-129) | exact |

`profiles/agb-hle.json` is installed unchanged (no content edit); `profiles/agb.json` is asserted byte-identical, not edited.

## Pattern Assignments

### `tests/fixtures/instruction_image.c` (fixture generator, transform)

**Analog:** itself — existing owned-image producer.

**Constraints that shape the new ROM** (lines 7-17, 87-205):
- `IMAGE_SIZE = 0x240`, `ARM_CODE_OFFSET = 0xC0`, `THUMB_CODE_OFFSET = 0x1A0`.
- `arm_finish` (148-205) places the literal pool immediately after the last ARM instruction and fails unless every literal is within 4095 bytes at a forward PC offset. Keep the HLE ROM ARM-only (`EF0B0000`) to avoid Thumb/literal overlap (research Pitfall 8).

**Simple fixture builder to copy** (lines 560-565):
```c
static void make_exception_image(uint8_t image[IMAGE_SIZE], uint32_t opcode)
{
    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    put_u32(image, ARM_CODE_OFFSET, opcode);
}
```

**Deterministic writer + mailbox helpers** (lines 440-510):
```c
static void put_direct_start_branch(uint8_t *image)
{
    /* ARM B from ROM offset 0 to 0xC0 skips the zero-filled header area. */
    put_u32(image, ARM_ENTRY_OFFSET, UINT32_C(0xEA00002E));
}
```
`put_arm_mailbox` (446-475) writes magic, version, state, case id, and the completion marker last; reuse this five-word IWRAM convention (`MAILBOX_ADDRESS = 0x03007FC0`, lines 19-22) rather than inventing a result format.

**`generate_all` emission pattern** (lines 616-752):
```c
    make_exception_image(image, UINT32_C(0xEF000042)); /* SWI #0x42 */
    okay = write_image(directory, "owned-arm-swi.gba", image) && okay;
```
Add `make_hle_cpuset_image(image)` and `okay = write_image(directory, "owned-hle-cpuset.gba", image) && okay;` in the same unconditional block. Lane-gated local fixtures (670-677) show the conditional style; the HLE ROM is public-CI owned content and belongs in the unconditional block.

**Required SWI encoding:** ARM CpuSet is `EF0B0000`; `EF00000B` is unsupported service 0 (`contracts/hle-services.json:5-10`). `CpuSet` control bits are defined at `src/cpu.c:42-51`; 32-bit transfers advance r0/r1.

---

### `CMakeLists.txt` (build config, batch)

**Analog:** itself.

**Owned fixture list** (lines 409-424): add `owned-hle-cpuset.gba` to `GBL_OWNED_FIXTURE_NAMES`. The custom command (442-451) already names every file from that list, so no new command is needed.

**Control-index argument pattern** (lines 563-591): add an optional define beside the timer0 pattern:
```cmake
    set(GBL_LOCAL_TIMER0_INDEX_ARGS "")
    if(GBL_LANE STREQUAL "local-timer0")
      set(GBL_LOCAL_TIMER0_INDEX_ARGS
        "-DGBL_CONTROL_TIMER0_IMAGE=${GBL_FIXTURE_DIR}/owned-timer0-pass.gba"
        ...)
    endif()
```
For HLE, add unconditionally (public CI needs it in all non-local lanes):
```cmake
        "-DGBL_CONTROL_HLE_CPUSET_IMAGE=${GBL_FIXTURE_DIR}/owned-hle-cpuset.gba"
```

**Install rule pattern** (line 632 and 242-244):
```cmake
    install(TARGETS gamebloke-run RUNTIME DESTINATION bin)
```
Add the profile beside it, default component (matching the context and the research recommendation):
```cmake
    install(FILES "${CMAKE_SOURCE_DIR}/profiles/agb-hle.json"
      DESTINATION share/gamebloke/profiles)
```
Do not use `COMPONENT ... EXCLUDE_FROM_ALL` (the Libretro pattern at 279-282) because `runner.relocation` and `libretro.package.layout` install the default component.

**runner_test defines** (lines 653-657): add the profile path so the in-process case does not hardcode a build path:
```cmake
    target_compile_definitions(runner_test PRIVATE
      GBL_RUNNER_TESTING=1
      "GBL_RUNNER_TEST_FIXTURE_DIR=\"${GBL_FIXTURE_DIR}\""
      "GBL_RUNNER_TEST_SCRATCH_DIR=\"${CMAKE_BINARY_DIR}/runner-test\""
      "GBL_RUNNER_TEST_CLI=\"$<TARGET_FILE:gamebloke-run-control>\""
      "GBL_RUNNER_TEST_AGB_HLE_PROFILE=\"${CMAKE_SOURCE_DIR}/profiles/agb-hle.json\"")
```

---

### `cmake/GenerateFixtureIndex.cmake` (build utility, transform)

**Analog:** timer0 control-row pattern.

**Conditional control id** (lines 205-208):
```cmake
  if(timer0_control_pass_supplied)
    list(APPEND control_ids
      synthetic-control-timer0-pass synthetic-control-timer0-disabled)
  endif()
```
Add, guarded exactly like the timer0 row, so direct callers such as `tests/gates/result_channel_metadata.cmake` do not fail with `fixture-index: usage` when the new argument is absent (research Pitfall 4):
```cmake
  if(DEFINED GBL_CONTROL_HLE_CPUSET_IMAGE AND
      NOT "${GBL_CONTROL_HLE_CPUSET_IMAGE}" STREQUAL "")
    list(APPEND control_ids synthetic-control-hle-cpuset)
  endif()
```

**Row branch** (lines 276-291 timer0 branch; 386-403 generic `in-tree` branch):
Use the generic in-tree shape (`source.kind = in-tree`, `source.path = generated/fixtures/owned-hle-cpuset.gba`, `source.sha256 = digest`) and keep `permitted_use: ["local-only"]` plus the existing synthetic-control license string (211-213). The gate `runner_metadata` requires `local-only`, a "no redistribution grant" notice, and no `public-ci` (research Pitfall 5).

**`control_checks` entry** (lines 465-469):
```cmake
if(timer0_control_pass_supplied)
  list(APPEND control_checks
    "synthetic-control-timer0-pass|${GBL_CONTROL_TIMER0_IMAGE}"
    "synthetic-control-timer0-disabled|${GBL_CONTROL_TIMER0_DISABLED_IMAGE}")
endif()
```
Add `synthetic-control-hle-cpuset|${GBL_CONTROL_HLE_CPUSET_IMAGE}` under the same `DEFINED` guard. The digest check loop (481-498) then records the generated ROM digest automatically.

---

### `tests/runner_test.c` (C TAP harness, request-response)

**Analog:** `gbl_test_runner_hle_dispatch` (5636-5688) and `gbl_test_profile_execute` (5590-5603).

**In-process execution helper** (5590-5603):
```c
static gbl_runner_status gbl_test_profile_execute(const char *rom_path,
                                                  const char *fixture_id,
                                                  const char *profile_path,
                                                  gbl_runner_result *result)
{
    gbl_runner_options options;

    memset(&options, 0, sizeof options);
    options.rom_path = rom_path;
    options.fixture_id = fixture_id;
    options.cycle_budget = UINT64_C(1000);
    options.profile_path = profile_path;
    return gbl_runner_execute(&options, result);
}
```
Reuse this helper; it already lets the case pass `synthetic-control-hle-cpuset` and `profiles/agb-hle.json`.

**Existing HLE case structure** (5636-5688):
```c
static bool gbl_test_runner_hle_dispatch(const char *fixture_directory,
                                         const char *scratch_directory)
{
    ...
        !gbl_test_path(rom_path, sizeof rom_path, fixture_directory,
                       "owned-arm-swi.gba") ||
        !gbl_test_write_profile_text(
            directory, "hle-cpuset.json",
            "{\"bios_provider\":\"hle:cpuset\"}") ||
    ...
    okay = gbl_test_profile_execute(rom_path, NULL, cpuset_path, &result) ==
               GBL_RUNNER_GUEST_STOP && ...
```
Add a sibling `gbl_test_runner_hle_cpuset(fixture_directory, scratch_directory)` that:
- uses the real `GBL_RUNNER_TEST_AGB_HLE_PROFILE` (not a scratch profile) or writes an equivalent one;
- passes fixture id `synthetic-control-hle-cpuset` to get `GBL_RUNNER_PASS`;
- asserts `result.status == GBL_RUNNER_PASS`, `reason == "guest-mailbox-pass"`, `result.semantic.status == GBL_MAILBOX_PASS`, `bios_provider == "hle:cpuset"`, mailbox case id, and the copied/filled destination words;
- runs the same ROM with no `--profile` (or `agb`-equivalent) expecting `no-bios-swi`;
- runs `owned-arm-swi.gba` under `agb-hle` expecting `unsupported-hle-swi` (already the existing case, 5673-5686).

**Case registration block** (6238-6243):
```c
    gbl_test_case(
        gbl_test_hle_mask_mapping(),
        "exact hle:cpuset provider enables only the cpuset mask bit");
    gbl_test_case(
        gbl_test_runner_hle_dispatch(fixture_directory, scratch_directory),
        "hle:cpuset reaches unsupported-hle-swi while hle:unknown stays no-bios-swi");
```
Add the new `gbl_test_case(...)` here.

**Suite count** (lines 22-26, runtime assertion 6278 and 6463):
```c
enum {
    GBL_RUNNER_TEST_COUNT = 44u,
```
Bump to `45u`. The default suite fails with `runner_test: test setup failed` if the TAP count and `gbl_test_number` disagree.

**`main` path validation** (6265-6278, 6458-6466): no change beyond the count; `GBL_RUNNER_TEST_FIXTURE_DIR` already points at `generated/fixtures`.

---

### `tests/gates/hle_runner.cmake` (new CLI gate, request-response)

**Analog:** `tests/gates/runner_case.cmake` profile case (541-604).

**Header/usage contract** (runner_case.cmake lines 1-12):
```cmake
cmake_minimum_required(VERSION 3.25)

foreach(required IN ITEMS SRC BIN VALIDATE_PRODUCER)
  ...
endforeach()
```
For the new gate require `SRC` and `BIN` only; resolve both with `get_filename_component(... ABSOLUTE)`.

**CLI invocation + JSON assertions** (runner_case.cmake 569-599):
```cmake
  run_json(profile_default_json profile-default "${profile_runner}" 0 PASS
    guest-mailbox-pass --rom "${profile_rom}" --fixture "${profile_fixture_id}"
    --cycles 1000)
  expect_json_field("${profile_default_json}" none claim bios_provider)
```
Reuse the `expect_json_field` helper (19-26) and the `run_json` shape (487-526): exit code, `status`, `reason`, exactly one JSON line, no host path leak. For the HLE case use:
```cmake
  run_json(hle_json hle-pass "${BIN}/gamebloke-run-control" 0 PASS
    guest-mailbox-pass --rom "${BIN}/generated/fixtures/owned-hle-cpuset.gba"
    --fixture synthetic-control-hle-cpuset --cycles 1000
    --profile "${SRC}/profiles/agb-hle.json")
  expect_json_field("${hle_json}" hle:cpuset claim bios_provider)
  expect_json_field("${hle_json}" pass semantic state)
```
Controls:
- same ROM, no `--profile` → `GUEST_STOP` / `no-bios-swi`, exit 1;
- `owned-arm-swi.gba` with the profile → `GUEST_STOP` / `unsupported-hle-swi`, exit 1 (`runner/run.c:1916-1930` classification; `run.c:473-485` exact token map).

**Control vs production runner:** use `gamebloke-run-control` because the CI gate passes `--fixture synthetic-control-hle-cpuset`. Without fixture metadata, `gbl_runner_classify_terminal` returns `GUEST_STOP`/`unregistered-content` even for a mailbox PASS (`runner/run.c:1916-1930`).

---

### `tests/core.cmake` (registration config, batch)

**Analog:** the three relocation registrations (85-108):
```cmake
gbl_add_test(
  NAME runner.relocation
  LABELS gate integration runner
  COMMAND "${CMAKE_COMMAND}"
    "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
    -DMODE=clean
    -P "${CMAKE_SOURCE_DIR}/tests/gates/runner_relocation.cmake")
```
Register the new gate in this same style (ci/asan include `tests/core.cmake`):
```cmake
gbl_add_test(
  NAME hle.runner.cpuset
  LABELS gate hle integration runner
  COMMAND "${CMAKE_COMMAND}"
    "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
    -P "${CMAKE_SOURCE_DIR}/tests/gates/hle_runner.cmake")
```
Name and sorted label line must match the inventory row exactly (`hle.runner.cpuset gate,hle,integration,runner`; `cmake/GblTests.cmake:55-60`).

---

### `tests/gates/runner_relocation.cmake` (gate, file-I/O + request-response)

**Analog:** itself.

**Install/rename/relocate setup** (lines 34-56) and the exact-layout assertion:
```cmake
set(sandbox "${BIN}/runner-relocation-${MODE}")
...
execute_process(
  COMMAND "${CMAKE_COMMAND}" --install "${BIN}" --prefix "${original_prefix}" ...)
file(RENAME "${original_prefix}" "${moved_prefix}")
...
if(NOT installed_files STREQUAL "bin/gamebloke-run")
  message(FATAL_ERROR
    "runner-relocation: unexpected-install-assets: ${installed_files}")
endif()
```
Update the expected list to `bin/gamebloke-run;share/gamebloke/profiles/agb-hle.json` (CMake `GLOB_RECURSE` sorts; verify the exact string). The same change must land in `tests/gates/libretro_package.cmake:114-118` (see below) because both assert the default install layout.

**Comparison helper** (58-280): `gbl_check_relocation` already runs the build-tree and moved runners from an unrelated cwd, compares exit status, JSON bytes, trace bytes, and scans for absolute-path leaks. Add a separate `gbl_check_relocation_hle(prefix, out_ok, out_reason, out_detail)` invoked from the `clean`/`admitted` branch at the bottom (396-404), not from the `missing-executable` branch (which returns first at 60-64, 417-419).

**HLE assertions inside the new helper:** use the same `string(JSON ...)` style as 205-236:
```cmake
  string(JSON claim_provider GET "${hle_json}" claim bios_provider)
  string(JSON semantic_state GET "${hle_json}" semantic state)
  string(JSON case_id GET "${hle_json}" semantic case_id)
```
The installed production runner has no production manifest row, so expect `status == "GUEST_STOP"` / `reason == "unregistered-content"` but `semantic.state == "pass"`, `claim.bios_provider == "hle:cpuset"`, and the exact mailbox case id. Assert installed profile bytes equal `${SRC}/profiles/agb-hle.json` (`file(SHA256)` both). Keep the missing-profile negative control: `--profile "${sandbox}/does-not-exist.json"` → `reason == "profile-missing"` (`runner/run.c:2039-2057`).

---

### `tests/gates/libretro_package.cmake` (gate, file-I/O)

**Analog:** itself, default-install layout check (96-120):
```cmake
      _gbl_package_files("${default_prefix}" default_files)
      if(NOT "${default_files}" STREQUAL "bin/gamebloke-run")
        set(failure "unexpected-default-install-layout")
        set(detail "expected=bin/gamebloke-run; actual=${default_files}")
      endif()
```
Update the expected/default list (and the detail message) to include `share/gamebloke/profiles/agb-hle.json`. This gate runs in ci only (`tests/core.cmake:110-127`) but is a hard failure if the install layout change is missed (research Pitfall 3).

---

### `contracts/hle-evidence.json` (new JSON authority, transform)

**Analog:** `contracts/hle-services.json` (1-26) for the schema/version and authority style.

**Assignment:** new file, schema `gamebloke.hle-evidence/1`. Required content per the locked decision: a non-empty unique `checks` list of HLE check ids. Research skeleton (47-RESEARCH.md:339-364) also suggests `profile`, `fixture`, and `agb_profile` pin fields; those are discretion except the check list.

**Pin values to record:**
- `profiles/agb.json` SHA-256 `13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d`, `profile_version: 16` (verified head of `profiles/agb.json:2-3`).
- `profiles/agb-hle.json`: `contract_version: 16`, `bios_provider: "hle:cpuset"`, id `agb` (verified 1-11).

Do not move service semantics here; those stay in `contracts/hle-services.json` per the locked decision.

---

### `tests/gates/test_hle_evidence.py` (new Python unittest gate, transform)

**Analog:** `tests/gates/test_hle_parity.py` (1-257).

**Module docstring + hermetic contract** (1-9):
```python
"""Hermetic parity gate for the Phase 46 HLE service registry.
...
No build tree, Docker, host runner, network or private evidence is needed;
negative cases mutate in-memory copies, never the tracked files.
"""
```

**Path roots and real-file helpers** (19-58):
```python
REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT = REPO_ROOT / "contracts" / "hle-services.json"
...
def real(path: Path) -> str:
    return path.read_text(encoding="utf-8")

def edit(text: str, old: str, new: str) -> str: ...
```
Mirror this structure for `tests/inventory/ci.txt`, `contracts/hle-evidence.json`, `profiles/agb.json`, `profiles/agb-hle.json`.

**Pure check function + unittest class** (91-174, 177-257): expose a `check_evidence(...) -> List[str]` and have `HleEvidenceTests` assert the real tree passes and each mutated in-memory copy fails with a specific finding. Required negative controls (locked research Pattern 4):
1. remove a listed check → fails;
2. add an unknown check → fails;
3. change the pinned `agb` digest → fails;
4. duplicate id / non-`[A-Za-z0-9_.-]` id / unknown top-level key → fails.

**Hygiene constraint:** read only tracked text/JSON; no build tree or compiled artifact (hygiene builds nothing, `tests/ci_gates.cmake:9-11`). Use `object_pairs_hook` to reject duplicate JSON keys if the module parses with `json.loads`.

---

### `tests/ci_gates.cmake` (registration config, batch)

**Analog:** the parity gate registration (47-60):
```cmake
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "hygiene")
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)
  gbl_add_test(
    NAME gates.hle.parity.unit
    LABELS gate parity records
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_hle_parity
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.hle.parity.unit PROPERTIES TIMEOUT 60)
endif()
```
Add `gates.hle.evidence.unit` in the identical block with `LABELS gate records unit` (the `records` label is required for the hygiene preset filter `^(hygiene|signature|manifest|pins|records)$`, `CMakePresets.json:125`). If registered separately, keep the same `find_package(Python3 3.8 ...)` and `TIMEOUT 60`.

---

### `tests/inventory/ci.txt` and `tests/inventory/hygiene.txt` (inventory config, batch)

**Analog:** existing sorted rows.

Exact row format (`cmake/GblTests.cmake:13-18, 55-60`): `<name> <sorted,comma-joined labels>[ skip-ok]`, one per line, sorted.

Required new rows (research Validation Architecture; labels are discretion but must match the registration):
```
gates.hle.evidence.unit gate,records,unit
hle.runner.cpuset gate,hle,integration,runner
```
- `tests/inventory/ci.txt`: both rows (`gates.hle.parity.unit` sits at line 972; `hle.*` at 989-1002; `runner.*` at 1259-1275).
- `tests/inventory/hygiene.txt`: `gates.hle.evidence.unit gate,records,unit` only (parity row at 44).
- `asan.txt` is not required for the new gate; if the new CLI gate is registered in the asan lane through `tests/core.cmake`, add `hle.runner.cpuset gate,hle,integration,runner` there too (ci/asan share `tests/core.cmake`).

`runner.relocation` keeps its existing row; it is extended, not renamed.

---

## Shared Patterns

### Owned synthetic fixtures (no checked-in binaries)
**Source:** `tests/fixtures/instruction_image.c` + `CMakeLists.txt:409-451`.
**Apply to:** the new HLE ROM.
Generate bytes at build time, write into `${GBL_FIXTURE_DIR}`, record the digest in the control index (`GenerateFixtureIndex.cmake:300-301, 481-498`). Never commit a `.gba`. Keep the control license/notice string (`GenerateFixtureIndex.cmake:211-213`) and `permitted_use: ["local-only"]`; `runner_metadata` rejects `public-ci` or overstated rights.

### Exact provider → HLE mask mapping
**Source:** `runner/run.c:473-485`.
**Apply to:** all runner assertions.
```c
uint32_t gbl_runner_hle_mask_from_provider(const char *provider)
{
    if (provider != NULL && strcmp(provider, "hle:cpuset") == 0) {
        return GBL_HLE_SERVICE_CPUSET;
    }
    return 0u;
}
```
Only `hle:cpuset` enables HLE. Tests must assert the claim string, not infer HLE from a status.

### Terminal classification and result shape
**Source:** `runner/run.c:1916-1930`; `runner/result.c:1853-1858, 1945-1951`.
**Apply to:** CLI gate and relocation gate.
- No fixture metadata → `GUEST_STOP`/`unregistered-content` even when the mailbox is PASS.
- With control fixture metadata → `PASS`/`guest-mailbox-pass`.
- `claim.bios_provider` is emitted from the profile; fallback is `"none"`.
- `semantic.state` is `"pass"`/`"fail"` from the mailbox; `semantic.case_id` is a string.

### Generic profile reader refusal codes
**Source:** `runner/run.c:2039-2057`.
**Apply to:** relocation negative control.
`profile-missing`, `profile-unreadable`, `bad-bios-provider`, each with `refusal_postcondition: guest-not-executed` and `termination: refused-before-run`.

### Exact test registration / inventory
**Source:** `cmake/GblTests.cmake:19-61`; `tests/core.cmake:85-108`; `tests/ci_gates.cmake:47-60`.
**Apply to:** every new test id.
Names must match `^[a-z0-9][a-z0-9._-]*$`; labels are sorted and comma-joined; every registered test must appear in the lane inventory or configure fails.

### Default install layout is asserted twice
**Source:** `tests/gates/runner_relocation.cmake:51-56`; `tests/gates/libretro_package.cmake:114-118`.
**Apply to:** the new `share/gamebloke/profiles/agb-hle.json` asset.
Update both assertions in the same change; otherwise `unexpected-install-assets` / `unexpected-default-install-layout` fails.

### Hermetic Python gates with in-memory negative controls
**Source:** `tests/gates/test_hle_parity.py:19-58, 177-257`.
**Apply to:** `test_hle_evidence.py`.
Read real tracked files, mutate copies in memory/temp, assert a named finding. No Docker, network, build tree, or private evidence.

## No Analog Found

None. Every file in scope has a direct in-repo analog. The only genuinely new artifact is `contracts/hle-evidence.json`, whose schema/authority style is taken from `contracts/hle-services.json` and whose skeleton is specified in 47-RESEARCH.md:339-364.

## Metadata

**Analog search scope:** `tests/fixtures`, `tests/gates`, `tests/`, `cmake/`, `runner/`, `contracts/`, `profiles/`, `CMakeLists.txt`, inventory files.
**Files scanned:** 20+ (all cited paths read directly).
**Pattern extraction date:** 2026-12-09.
**Source corrections carried:** the fixture producer is `tests/fixtures/instruction_image.c` at build time, not `tests/determinism_test.c` / `tests/runner_test.c` consumer lines (47-RESEARCH.md:69, Pitfall 1). Existing `profiles/agb-hle.json` has `profile_version: 1` and `contract_version: 16`; the v16 pin applies to `profiles/agb.json`.
