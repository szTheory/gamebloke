# Phase 25: Installable Libretro Core and Relocated Module Proof - Pattern Map

- **Mapped:** 2026-11-30
- **Files analyzed:** 6 expected touchpoints (some paths are inferred because no plan exists yet)
- **Analogs found:** 6 / 6, with no exact precedent for installing a Libretro MODULE target

No RESEARCH.md is present in the phase directory. File names for the new package gate are recommendations inferred from CONTEXT.md, not locked decisions.

## File Classification

| New/Modified File or Concern | Role | Data Flow | Closest Analog | Match Quality |
|------------------------------|------|-----------|----------------|---------------|
| CMakeLists.txt: opt-in component rules for the module and metadata | config | file-I/O | CMakeLists.txt:200-214 | role-match: component and default-install exclusion mechanics; artifact kind differs |
| New package-layout gate, e.g. tests/gates/libretro_package.cmake | utility / test | file-I/O | tests/gates/runner_relocation.cmake | role-match: install, move, enumerate relative layout, and negative control |
| CI-only registration for the package gate | test / config | batch | tests/core.cmake:64-87 and cmake/GblTests.cmake | exact for registration/inventory API; add an explicit CI-only guard |
| tests/inventory/ci.txt: package-gate row | config | batch | tests/inventory/ci.txt:1232-1234 | exact syntax and sorted inventory convention |
| CMakeLists.txt: local-libretro relocated consumer invocation | test / config | request-response, file-I/O | CMakeLists.txt:801-810 and tests/libretro_frontend_test.c | exact consumer seam; pass installed module path |
| tests/inventory/local-libretro.txt: relocated-consumer row | config | batch | tests/inventory/ci.txt plus cmake/GblTests.cmake | role-match: inventory entry shape and configure-time equality check |

## Pattern Assignments

### CMakeLists.txt — opt-in module and metadata component

**Analog:** CMakeLists.txt:200-214; existing module definition at 221-236.

The public C API package demonstrates assigning all installed pieces to one named component and excluding them from the default install:

    install(TARGETS gamebloke_core EXPORT GameblokeCoreApiTargets
      ARCHIVE DESTINATION lib COMPONENT GameblokeCoreApi EXCLUDE_FROM_ALL)
    install(FILES include/gamebloke/gamebloke_v1.h
      DESTINATION include/gamebloke COMPONENT GameblokeCoreApi
      EXCLUDE_FROM_ALL)

The Libretro target is already a MODULE with the platform suffix set here:

    add_library(gamebloke_libretro MODULE adapters/libretro/gamebloke_libretro.c)
    ...
    set_target_properties(gamebloke_libretro PROPERTIES PREFIX "")
    if(APPLE)
      set_target_properties(gamebloke_libretro PROPERTIES SUFFIX ".dylib")
    else()
      set_target_properties(gamebloke_libretro PROPERTIES SUFFIX ".so")
    endif()

**Apply:** Put the module and adapters/libretro/gamebloke_libretro.info in the same GameblokeLibretro component. Keep the module destination and metadata destination relative to the install prefix, and keep EXCLUDE_FROM_ALL on both rules. The existing module suffix is the filename source of truth for the package check.

**Boundary:** There is no existing installable MODULE component. Copy the component / exclusion mechanics only; do not copy the static archive export, headers, or CMake package export from GameblokeCoreApi. The ordinary gamebloke-run install at CMakeLists.txt:567 is unconditional and is not the opt-in component pattern.

### New content-free package gate — install, move, inspect, control

**Analog:** tests/gates/runner_relocation.cmake:34-56 and 405-429.

The existing relocation gate creates a unique build-tree sandbox, installs to a prefix, moves that prefix, and checks the relative installed file list:

    set(sandbox "${BIN}/runner-relocation-${MODE}")
    file(REMOVE_RECURSE "${sandbox}")
    set(original_prefix "${sandbox}/original")
    set(moved_prefix "${sandbox}/moved")
    file(MAKE_DIRECTORY "${original_prefix}" "${cwd}")
    execute_process(
      COMMAND "${CMAKE_COMMAND}" --install "${BIN}" --prefix "${original_prefix}"
      RESULT_VARIABLE install_result ...)
    file(RENAME "${original_prefix}" "${moved_prefix}")
    file(GLOB_RECURSE installed_files LIST_DIRECTORIES FALSE
      RELATIVE "${moved_prefix}" "${moved_prefix}/*")

Its missing-executable control demonstrates the expected negative-control shape: mutate a copied install, assert the checker rejects it for the intended reason, then recheck a clean copy.

**Apply:** Use the component-specific install command, move the component prefix, and compare the complete relative file set against the module and matching .info paths. Give the package gate its own unique build-tree task directory and remove it after success or failure. Exercise missing and misnamed metadata in isolated copies, and assert each failure identifies the corresponding metadata problem.

**Boundary:** The runner gate checks executable behavior, diagnostics, traces, and owned guest fixtures. None of those belong in the public package gate. Reuse only its install/move/layout/control structure. Unlike runner_relocation.cmake, the new gate must clean up its scratch directory at the end as required by this phase.

### CI test registration and inventories

**Analogs:** tests/core.cmake:64-87; cmake/GblTests.cmake:13-19, 31-60, 63-79; tests/inventory/ci.txt:1232-1234.

Existing tests register through gbl_add_test, which records normalized labels for the configure-time inventory compare. The runner relocation registration shape is:

    gbl_add_test(
      NAME runner.relocation
      LABELS gate integration runner
      COMMAND "${CMAKE_COMMAND}"
        "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
        -DMODE=clean
        -P "${CMAKE_SOURCE_DIR}/tests/gates/runner_relocation.cmake")

**Apply:** Register the package gate with gbl_add_test and add its sorted row to tests/inventory/ci.txt. Keep registration explicitly CI-only: tests/gates.cmake is included for both ci and hygiene, while tests/core.cmake is included for ci and asan. The chosen location must not add this gate to hygiene or asan by accident.

The existing .github/workflows/ci.yml build matrix already runs the ci preset on ubuntu-26.04 and macos-26. Its workflow step needs no new platform wiring if the gate is part of that preset.

**Inventory pattern:** cmake/GblTests.cmake sorts labels, records each test, and defers comparison to the sorted inventory; cmake/InventoryCompare.cmake rejects both unsorted rows and mismatched registered/listed test sets. Keep labels comma-joined and byte-sorted in the inventory.

### Local relocated consumer — reuse the dynamic audio-mode seam

**Analogs:** CMakeLists.txt:801-810; tests/libretro_frontend_test.c:694-730 and 1432-1505.

The local-libretro lane already wires the generated, provenance-checked audio diagnostic into the dynamic consumer:

    gbl_add_test(
      NAME libretro.frontend.audio
      LABELS audio core integration libretro local
      COMMAND "$<TARGET_FILE:libretro_frontend_test>" audio
        "$<TARGET_FILE:gamebloke_libretro>" "${GBL_LIBRETRO_AUDIO_IMAGE}")

The consumer loads the module by caller-supplied path, resolves required Libretro ABI symbols, and fails before using the core if loading or binding fails:

    void *library = dlopen(module_path, RTLD_NOW | RTLD_LOCAL);
    ...
    if (library == NULL) {
        fprintf(stderr, "libretro-test: dlopen failed: %s\n", dlerror());
        return 1;
    }
    if (!load_api(library, &api)) {
        (void)dlclose(library);
        return 1;
    }

Audio mode also binds the expected source-addressed fixture digest and retains its existing malformed-content, guest, audio, unsupported-feature, and retry assertions (tests/libretro_frontend_test.c:1479-1505, 1535-1589, 1632-1700, 1789-1815).

**Apply:** Keep tests/libretro_frontend_test.c unchanged if possible. In the local-libretro registration, provide the module at the moved install path instead of $<TARGET_FILE:gamebloke_libretro>. Check the expected installed module and .info paths before launching the consumer, so package omissions fail as package errors before dlopen. Keep this registration and the generated diagnostic confined to the local-libretro lane and its inventory.

**Boundary:** The existing audio consumer validates module behavior and its local fixture; it does not validate installation metadata. Keep the explicit module/.info path precheck as a separate assertion. Do not pass this generated diagnostic into CI or copy its fixture/provenance checks into the content-free package gate.

## Shared Patterns

### Component opt-in and default-install exclusion
- **Sources:** CMakeLists.txt:200-214.
- **Apply to:** Both paired Libretro install rules.
Use the same component name on every artifact and EXCLUDE_FROM_ALL on each rule.

### Relocation and exact layout
- **Source:** tests/gates/runner_relocation.cmake:34-56.
- **Apply to:** The package-layout gate and local relocated consumer setup.
Install under a unique scratch prefix, move the prefix, and assert relative paths so the check proves it does not depend on the original absolute path.

### Gate and inventory coupling
- **Sources:** cmake/GblTests.cmake:13-19, 31-60, 63-79; cmake/InventoryCompare.cmake:21-58.
- **Apply to:** CI package check and local-only consumer check.
Every CTest registration must use gbl_add_test and have exactly one sorted inventory row.

### Local output containment
The requested current local fixture preflight and local-libretro inventory are present in the working tree but are not git-tracked in this checkout, so they are not listed as analog sources. For tracked provenance/containment precedent, cmake/CheckFixtureDir.cmake:24-64 checks Git ignore state and separately confirms no files are tracked under a local fixture directory.

**Apply carefully:** The package gate does not create ROM or BIOS bytes and needs no rights-bearing fixture policy. For its scratch output, use a unique build-tree directory, reject an unsafe pre-existing task path before destructive cleanup, and remove only that task directory. Preserve the local fixture preflight's scope for the separate local-only diagnostic lane.

## No Exact Analog Found

| Concern | Closest available pattern | Limitation |
|---------|---------------------------|------------|
| Installing the existing Libretro MODULE and paired .info file as an opt-in component | CMakeLists.txt:200-214 | Existing rule packages the static core API; no MODULE + metadata component exists yet |

## Metadata

- **Analog search scope:** CMake target/install rules, test registration and inventory helpers, relocation gates, local Libretro diagnostic wiring, and the CI build matrix.
- **Tracked-source gate:** Every analog source cited above was checked with git ls-files. The local fixture preflight and local-libretro inventory currently in the workspace were excluded because git ls-files returned no tracked path.
**Pattern extraction date:** 2026-11-30
