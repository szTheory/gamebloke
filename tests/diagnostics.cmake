# All registrations live in top-directory scope, like tests/core.cmake.
include("${CMAKE_SOURCE_DIR}/cmake/DiagnosticMatrix.cmake")
include("${CMAKE_SOURCE_DIR}/cmake/DiagnosticSkip.cmake")
set(diag_group all)
if(GBL_LANE STREQUAL "diagnostics")
  set(diag_group "${GBL_DIAGNOSTIC_GROUP}")
endif()
gbl_diagnostic_matrix("${CMAKE_SOURCE_DIR}" "${diag_group}")
if(GBL_LANE STREQUAL "diagnostics")
  add_executable(cpu_test tests/cpu_test.c)
  target_link_libraries(cpu_test PRIVATE gamebloke_core gbl_warnings)
  # These literal selectors are the same complete registry exercised by the
  # native core lane and cpu.pos.clean. Do not claim an unregistered selector.
  file(READ "${CMAKE_SOURCE_DIR}/tests/cpu_test.c" native_registry)
  string(REGEX MATCHALL "CPU_TEST_GROUP\\(\"[a-z0-9_]+\"" native_groups "${native_registry}")
  foreach(entry IN LISTS native_groups)
    string(REGEX REPLACE "CPU_TEST_GROUP\\(\"([a-z0-9_]+)\"" "\\1" selector "${entry}")
    gbl_add_test(NAME "diagnostics.native.${selector}" LABELS diagnostics cpu unit
      COMMAND "$<TARGET_FILE:cpu_test>" "${selector}")
  endforeach()
endif()
string(RANDOM LENGTH 24 ALPHABET 0123456789abcdef diag_token)
set(required OFF)
set(skippable SKIPPABLE)
if(GBL_LANE STREQUAL "diagnostics" OR GBL_REQUIRE_DIAGNOSTICS)
  set(required ON)
endif()
# Inventories stay literal when an optional native lane is made mandatory.
# REQUIRED is enforced by setup/case/set commands and disables CTest skip
# matching. Dedicated diagnostic inventories permit no skips at all.
if(GBL_LANE STREQUAL "diagnostics")
  set(skippable "")
endif()
set(diag_args "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
  "-DTOKEN=${diag_token}" "-DGROUP=${diag_group}"
  "-DSTAGE=${GBL_DIAGNOSTIC_STAGE}" "-DREQUIRED=${required}")
gbl_add_test(NAME diagnostics.execute LABELS diagnostics integration ${skippable}
  COMMAND "${CMAKE_COMMAND}" ${diag_args}
    "-DTOOLCHAIN_ROOT=${GBL_TOOLCHAIN_ROOT_ABSOLUTE}" "-DHOST=${GBL_DIAGNOSTIC_HOST}"
    -P "${CMAKE_SOURCE_DIR}/tests/gates/diagnostic_setup.cmake")
set_tests_properties(diagnostics.execute PROPERTIES FIXTURES_SETUP diagnostic_execution RUN_SERIAL TRUE)
gbl_diagnostic_skip(diagnostics.execute "${required}")
set(case_tests "")
foreach(fid IN LISTS GBL_DIAG_OUTPUTS)
  set(row "${GBL_DIAG_ROW_${fid}}")
  string(JSON kind GET "${row}" source_test kind)
  set(case_reason "")
  if(kind STREQUAL "guest-stop")
    string(JSON case_reason GET "${row}" source_test expected_reason)
  endif()
  set(name "diagnostics.case.${fid}")
  gbl_add_test(NAME "${name}" LABELS diagnostics integration ${skippable}
    COMMAND "${CMAKE_COMMAND}" ${diag_args} -DCASE=case "-DFIXTURE=${fid}"
      "-DEXPECTED_STOP_REASON=${case_reason}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/diagnostic_receipt.cmake")
  set_tests_properties("${name}" PROPERTIES FIXTURES_REQUIRED diagnostic_execution)
  gbl_diagnostic_skip("${name}" "${required}")
  list(APPEND case_tests "${name}")
endforeach()
foreach(api IN LISTS GBL_DIAG_APIS)
  string(SHA256 api_row_sha "${GBL_DIAG_API_${api}}")
  set(name "diagnostics.api.${api}")
  gbl_add_test(NAME "${name}" LABELS diagnostics cpu integration
    COMMAND "${CMAKE_COMMAND}" ${diag_args} -DCASE=api "-DAPI=${api}" "-DAPI_ROW_SHA256=${api_row_sha}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/diagnostic_receipt.cmake")
  set_tests_properties("${name}" PROPERTIES FIXTURES_REQUIRED diagnostic_execution)
  list(APPEND case_tests "${name}")
endforeach()
gbl_add_test(NAME diagnostics.execution_set LABELS diagnostics gate integration ${skippable}
  COMMAND "${CMAKE_COMMAND}" ${diag_args} -DCASE=guard
    -P "${CMAKE_SOURCE_DIR}/tests/gates/diagnostic_receipt.cmake")
set_tests_properties(diagnostics.execution_set PROPERTIES
  FIXTURES_REQUIRED diagnostic_execution DEPENDS "${case_tests}" RUN_SERIAL TRUE)
gbl_diagnostic_skip(diagnostics.execution_set "${required}")
if(GBL_LANE STREQUAL "diagnostics" AND NOT diag_group STREQUAL "thumb")
  # The ARM/all groups already own these actual ARM semantic and stop inputs.
  # This required gate has no skip property and consumes real setup evidence.
  gbl_add_test(NAME runner.relocation_admitted LABELS diagnostics gate integration runner
    COMMAND "${CMAKE_COMMAND}" "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
      -DMODE=admitted -DGBL_REQUIRE_DIAGNOSTICS=ON
      -P "${CMAKE_SOURCE_DIR}/tests/gates/runner_relocation.cmake")
  set_tests_properties(runner.relocation_admitted PROPERTIES
    FIXTURES_REQUIRED diagnostic_execution RUN_SERIAL TRUE)
  # This control includes the full clean final gate before its negative input.
  # A separate clean invocation duplicated measured whole-ledger work without
  # adding another failure class.
  gbl_add_test(NAME diagnostics.coverage.final LABELS control diagnostics gate
    COMMAND "${CMAKE_COMMAND}" -DCASE=final-ledger-controls
      "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}/coverage-boundaries"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/coverage_case.cmake")
  gbl_add_test(NAME diagnostics.dependency.pipeline LABELS control diagnostics
    COMMAND "${CMAKE_COMMAND}" "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
      "-DTOOLCHAIN_ROOT=${GBL_TOOLCHAIN_ROOT_ABSOLUTE}" "-DHOST=${GBL_DIAGNOSTIC_HOST}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/diagnostic_pipeline.cmake")
  set_tests_properties(diagnostics.dependency.pipeline PROPERTIES
    DEPENDS diagnostics.execution_set RUN_SERIAL TRUE)
  gbl_add_test(NAME diagnostics.receipt.controls LABELS control diagnostics
    COMMAND "${CMAKE_COMMAND}" "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/diagnostic_receipt_controls.cmake")
  set_tests_properties(diagnostics.receipt.controls PROPERTIES
    FIXTURES_REQUIRED diagnostic_execution DEPENDS diagnostics.execution_set RUN_SERIAL TRUE)
endif()
gbl_add_test(NAME diagnostics.dependency.controls LABELS control diagnostics
  COMMAND "${CMAKE_COMMAND}" -DCASE=all "-DSRC=${CMAKE_SOURCE_DIR}"
    "-DBIN=${CMAKE_BINARY_DIR}" -P "${CMAKE_SOURCE_DIR}/tests/gates/diagnostic_dependency.cmake")

# One definition for both users: the admitted Release lane runs these drivers,
# and the ci lane only builds them so a compile break shows before hosted ARM.
function(gbl_add_diagnostic_drivers)
  add_executable(phase35_rkanoid
    tests/benchmarks/phase35_rkanoid.c
    tests/benchmarks/phase35_libretro.c
    runner/sha256.c
    "${gbl_checkpoint_build_header}")
  target_include_directories(phase35_rkanoid PRIVATE
    include src runner third_party/libretro "${gbl_checkpoint_gen}")
  # The benchmark compiles the adapter source, so it shares the module's
  # generated header; the dependency keeps one generator for both.
  add_dependencies(phase35_rkanoid gamebloke_libretro)
  target_compile_definitions(phase35_rkanoid PRIVATE
    "GBL_LIBRETRO_BUILD_VERSION=\"${GBL_LIBRETRO_BUILD_VERSION}\"")
  target_link_libraries(phase35_rkanoid PRIVATE gamebloke_core gbl_warnings)
  add_executable(rkanoid_witness
    tests/witness/rkanoid_witness.c
    runner/sha256.c)
  target_include_directories(rkanoid_witness PRIVATE include src runner)
  target_link_libraries(rkanoid_witness PRIVATE gamebloke_core gbl_warnings)
  add_executable(rkanoid_measure
    tests/witness/rkanoid_measure.c
    runner/sha256.c)
  target_include_directories(rkanoid_measure PRIVATE include src runner)
  target_link_libraries(rkanoid_measure PRIVATE gamebloke_core gbl_warnings)
  # Headless Libretro session consumer: exercises only the built module, so
  # it links no core library and needs no gamebloke include directory.
  add_executable(libretro_session
    tests/libretro_session.c
    runner/sha256.c)
  target_include_directories(libretro_session PRIVATE runner third_party/libretro)
  target_link_libraries(libretro_session PRIVATE gbl_warnings ${CMAKE_DL_LIBS})
endfunction()
if(GBL_LANE STREQUAL "ci")
  gbl_add_diagnostic_drivers()
endif()

if(GBL_LANE STREQUAL "diagnostics" AND GBL_DIAGNOSTIC_GROUP STREQUAL "arm")
  gbl_add_test(
    NAME homebrew.rkanoid.witness
    LABELS core game guest homebrew integration
    COMMAND "${CMAKE_COMMAND}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      "-DMANIFEST=${CMAKE_SOURCE_DIR}/tests/fixtures/manifest.json"
      "-DTOOLCHAIN_ROOT=${GBL_TOOLCHAIN_ROOT_ABSOLUTE}/arm-none-eabi/${GBL_DIAGNOSTIC_HOST}-15.2.1-1.1"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/rkanoid_witness.cmake")
  set_tests_properties(homebrew.rkanoid.witness PROPERTIES TIMEOUT 120)
  gbl_add_test(
    NAME homebrew.rkanoid.witness-controls
    LABELS control homebrew
    COMMAND "${CMAKE_COMMAND}"
      "-DSRC=${CMAKE_SOURCE_DIR}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      "-DMANIFEST=${CMAKE_SOURCE_DIR}/tests/fixtures/manifest.json"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/rkanoid_witness_controls.cmake")
  set_tests_properties(homebrew.rkanoid.witness-controls PROPERTIES TIMEOUT 60)
  gbl_add_test(
    NAME homebrew.rkanoid.libretro-session
    LABELS core game guest homebrew integration
    COMMAND "${CMAKE_COMMAND}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      "-DMANIFEST=${CMAKE_SOURCE_DIR}/tests/fixtures/manifest.json"
      "-DTOOLCHAIN_ROOT=${GBL_TOOLCHAIN_ROOT_ABSOLUTE}/arm-none-eabi/${GBL_DIAGNOSTIC_HOST}-15.2.1-1.1"
      "-DMODULE=$<TARGET_FILE:gamebloke_libretro>"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/libretro_session.cmake")
  # Supervisor timeout is 160 s inside the gate; CTest must outlast it.
  set_tests_properties(homebrew.rkanoid.libretro-session PROPERTIES TIMEOUT 180)
  gbl_add_test(
    NAME homebrew.rkanoid.libretro-session-controls
    LABELS control homebrew
    COMMAND "${CMAKE_COMMAND}"
      "-DSRC=${CMAKE_SOURCE_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/libretro_session_controls.cmake")
  set_tests_properties(homebrew.rkanoid.libretro-session-controls PROPERTIES TIMEOUT 60)
  if(GBL_DIAGNOSTIC_STAGE STREQUAL "admitted" AND
     CMAKE_BUILD_TYPE STREQUAL "Release")
    gbl_add_diagnostic_drivers()
    set_tests_properties(homebrew.rkanoid.gameplay PROPERTIES
      ENVIRONMENT
        "GBL_PHASE35_OUTPUT=${CMAKE_BINARY_DIR}/phase35-armed/collection.json;GBL_PHASE35_SAMPLES=1")
  else()
    # The registered routes require diagnostic-only Release targets.
    # Mark them disabled in non-admitted or non-Release ARM configurations.
    set_tests_properties(homebrew.rkanoid.gameplay PROPERTIES DISABLED TRUE)
    set_tests_properties(homebrew.rkanoid.witness PROPERTIES DISABLED TRUE)
    set_tests_properties(homebrew.rkanoid.witness-controls PROPERTIES DISABLED TRUE)
    set_tests_properties(homebrew.rkanoid.libretro-session PROPERTIES DISABLED TRUE)
    set_tests_properties(homebrew.rkanoid.libretro-session-controls PROPERTIES DISABLED TRUE)
  endif()
endif()
# Snapshot actual registration for evidence/review. The checked-in inventories
# remain literal and are still compared by the canonical deferred gate.
get_property(registered GLOBAL PROPERTY GBL_REGISTERED_TESTS)
list(SORT registered)
list(JOIN registered "\n" registration)
file(WRITE "${CMAKE_BINARY_DIR}/diagnostic-registration.txt" "${registration}\n")
