cmake_minimum_required(VERSION 3.25)
# Reject cheap policy/input inconsistencies before compiler discovery or builds.
include(cmake/CiPreflight.cmake)
set(gbl_require_source_authority FALSE)
if(GBL_LANE STREQUAL "diagnostics" OR GBL_REQUIRE_DIAGNOSTICS)
  set(gbl_require_source_authority TRUE)
endif()
gbl_ci_preflight("${CMAKE_CURRENT_SOURCE_DIR}" "${gbl_require_source_authority}")
# Single version source: version.txt holds the release version (for example
# 0.3.0-alpha.8). CMake's project() takes the numeric base; the release tag and
# the changelog carry the prerelease suffix. release-please updates this file.
file(STRINGS "${CMAKE_CURRENT_SOURCE_DIR}/version.txt" GBL_RELEASE_VERSION LIMIT_COUNT 1)
if(NOT GBL_RELEASE_VERSION MATCHES "^[0-9]+\\.[0-9]+\\.[0-9]+(-[0-9A-Za-z.-]+)?$")
  message(FATAL_ERROR "version.txt is not a semver version: '${GBL_RELEASE_VERSION}'")
endif()
string(REGEX REPLACE "-.*$" "" GBL_PROJECT_VERSION "${GBL_RELEASE_VERSION}")
project(gamebloke VERSION ${GBL_PROJECT_VERSION} LANGUAGES C)

# Keep the public API version stable while making each Libretro build
# distinguishable in frontend core information. The source fingerprint covers
# the canonical core, adapter, Libretro declarations, selected profile, and
# their build rules; the revision correlates the binary with a checkout.
file(GLOB GBL_LIBRETRO_ID_FILES CONFIGURE_DEPENDS
  "${CMAKE_SOURCE_DIR}/src/*.c"
  "${CMAKE_SOURCE_DIR}/src/*.h"
  "${CMAKE_SOURCE_DIR}/include/gamebloke/*.h"
  "${CMAKE_SOURCE_DIR}/adapters/libretro/*"
  "${CMAKE_SOURCE_DIR}/third_party/libretro/*.h"
  "${CMAKE_SOURCE_DIR}/profiles/agb.json"
  "${CMAKE_SOURCE_DIR}/profiles/agb-hle.json"
  "${CMAKE_SOURCE_DIR}/runner/sha256.c"
  "${CMAKE_SOURCE_DIR}/runner/sha256.h"
  "${CMAKE_SOURCE_DIR}/tests/signatures/logo.sha256"
  "${CMAKE_SOURCE_DIR}/CMakeLists.txt")
list(SORT GBL_LIBRETRO_ID_FILES)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
  "${GBL_LIBRETRO_ID_FILES}")
# Two identities are derived from the same file set:
#   * the binary identity (``library_version``) also covers the toolchain, CMake
#     version, build type, and flags, so it is compiler/host-specific;
#   * the source-only identity covers only the version and the tracked source
#     files, so a Linux container build at the same revision reproduces it.
# The tracked ``contracts/workload-manifest.txt`` records the source-only value,
# and the generated file below lets ``scripts/write-build-recipe.py`` read it
# without loading the module.
set(GBL_LIBRETRO_ID_INPUT
  "${PROJECT_VERSION}|CMake-${CMAKE_VERSION}|${CMAKE_C_COMPILER_ID}-${CMAKE_C_COMPILER_VERSION}|${CMAKE_BUILD_TYPE}|${CMAKE_C_FLAGS}")
set(GBL_LIBRETRO_SOURCE_ID_INPUT "${PROJECT_VERSION}")
string(TOUPPER "${CMAKE_BUILD_TYPE}" gbl_identity_build_type_upper)
set(gbl_identity_config_flags "CMAKE_C_FLAGS_${gbl_identity_build_type_upper}")
string(APPEND GBL_LIBRETRO_ID_INPUT "|${${gbl_identity_config_flags}}")
foreach(gbl_identity_file IN LISTS GBL_LIBRETRO_ID_FILES)
  file(SHA256 "${gbl_identity_file}" gbl_identity_file_sha256)
  file(RELATIVE_PATH gbl_identity_relative "${CMAKE_SOURCE_DIR}" "${gbl_identity_file}")
  string(APPEND GBL_LIBRETRO_ID_INPUT
    "|${gbl_identity_relative}:${gbl_identity_file_sha256}")
  string(APPEND GBL_LIBRETRO_SOURCE_ID_INPUT
    "|${gbl_identity_relative}:${gbl_identity_file_sha256}")
endforeach()
string(SHA256 GBL_LIBRETRO_SOURCE_FINGERPRINT "${GBL_LIBRETRO_ID_INPUT}")
string(SUBSTRING "${GBL_LIBRETRO_SOURCE_FINGERPRINT}" 0 12
  GBL_LIBRETRO_SOURCE_FINGERPRINT_SHORT)
string(SHA256 GBL_LIBRETRO_SOURCE_ONLY_FINGERPRINT
  "${GBL_LIBRETRO_SOURCE_ID_INPUT}")
string(SUBSTRING "${GBL_LIBRETRO_SOURCE_ONLY_FINGERPRINT}" 0 12
  GBL_LIBRETRO_SOURCE_ONLY_FINGERPRINT_SHORT)
execute_process(
  COMMAND git -C "${CMAKE_SOURCE_DIR}" rev-parse --short=12 HEAD
  RESULT_VARIABLE gbl_revision_result
  OUTPUT_VARIABLE GBL_LIBRETRO_SOURCE_REVISION
  OUTPUT_STRIP_TRAILING_WHITESPACE
  ERROR_QUIET)
if(NOT "${gbl_revision_result}" STREQUAL "0" OR
   "${GBL_LIBRETRO_SOURCE_REVISION}" STREQUAL "")
  set(GBL_LIBRETRO_SOURCE_REVISION "nogit")
endif()
set(GBL_LIBRETRO_BUILD_VERSION
  "${PROJECT_VERSION}+g${GBL_LIBRETRO_SOURCE_REVISION}.s${GBL_LIBRETRO_SOURCE_FINGERPRINT_SHORT}")
set(GBL_LIBRETRO_SOURCE_BUILD_VERSION
  "${PROJECT_VERSION}+g${GBL_LIBRETRO_SOURCE_REVISION}.s${GBL_LIBRETRO_SOURCE_ONLY_FINGERPRINT_SHORT}")
# The recipe writer reads this source-only identity from the build tree. It is
# host-independent, so the tracked manifest can bind a Mac headless run and a
# Linux Deck run at the same revision.
file(MAKE_DIRECTORY "${CMAKE_BINARY_DIR}/generated")
file(WRITE "${CMAKE_BINARY_DIR}/generated/libretro-source-build-id.txt"
  "${GBL_LIBRETRO_SOURCE_BUILD_VERSION}\n")

# Compiler identity guard. CI sets GBL_EXPECT_C_ID (GNU, Clang, AppleClang) so
# "Linux GCC" and "macOS arm64" are proven by configure, not assumed from a
# runner label. Unset or empty means no expectation (local builds).
if(NOT "$ENV{GBL_EXPECT_C_ID}" STREQUAL ""
    AND NOT "$ENV{GBL_EXPECT_C_ID}" STREQUAL "${CMAKE_C_COMPILER_ID}")
  message(FATAL_ERROR
    "gamebloke: compiler-id-mismatch: expected $ENV{GBL_EXPECT_C_ID} got ${CMAKE_C_COMPILER_ID}")
endif()

set(CMAKE_C_STANDARD 17)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

# Lane selection. Each lane has its own sorted test inventory under
# tests/inventory/<lane>.txt. Later plans add each lane's content.
set(GBL_LANE "ci" CACHE STRING
  "Verification lane: ci | asan | hygiene | diagnostics | local-timer0 | local-playable0 | local-audio | local-libretro")
set_property(CACHE GBL_LANE PROPERTY STRINGS
  ci asan hygiene diagnostics local-timer0 local-playable0 local-audio local-libretro)
if(NOT GBL_LANE MATCHES "^(ci|asan|hygiene|diagnostics|local-timer0|local-playable0|local-audio|local-libretro)$")
  message(FATAL_ERROR
    "gamebloke: unknown-lane: '${GBL_LANE}' (expected ci, asan, hygiene, diagnostics, local-timer0, local-playable0, local-audio, or local-libretro)")
endif()
if(GBL_LANE MATCHES "^local-(timer0|playable0|audio|libretro)$" AND "$ENV{CI}")
  message(FATAL_ERROR
    "gamebloke: ${GBL_LANE} lane is prohibited when CI=true")
endif()

# Host-only determinism is the reversible local default. A nonempty environment
# value seeds a fresh cache; once cached, the explicit CMake cache value wins.
if(NOT DEFINED CACHE{GBL_DETERMINISM_MODE})
  if(NOT "$ENV{GBL_DETERMINISM_MODE}" STREQUAL "")
    set(GBL_DETERMINISM_MODE "$ENV{GBL_DETERMINISM_MODE}" CACHE STRING
      "Determinism compiler coverage: host | two-compilers")
  else()
    set(GBL_DETERMINISM_MODE "host" CACHE STRING
      "Determinism compiler coverage: host | two-compilers")
  endif()
endif()
set_property(CACHE GBL_DETERMINISM_MODE PROPERTY STRINGS host two-compilers)
if(NOT GBL_DETERMINISM_MODE MATCHES "^(host|two-compilers)$")
  message(FATAL_ERROR
    "gamebloke: invalid-determinism-mode: '${GBL_DETERMINISM_MODE}' (expected host or two-compilers)")
endif()

set(GBL_DIAGNOSTIC_STAGE "admitted" CACHE STRING
  "Diagnostic fixture authority stage: proof | admitted")
set_property(CACHE GBL_DIAGNOSTIC_STAGE PROPERTY STRINGS proof admitted)
if(NOT GBL_DIAGNOSTIC_STAGE MATCHES "^(proof|admitted)$")
  message(FATAL_ERROR
    "gamebloke: unknown-diagnostic-stage: '${GBL_DIAGNOSTIC_STAGE}'")
endif()
set(GBL_TOOLCHAIN_ROOT "${CMAKE_SOURCE_DIR}/build/toolchains" CACHE PATH
  "Ignored cache root for the pinned ARM diagnostics toolchain")
set(GBL_DIAGNOSTIC_GROUP "all" CACHE STRING "Diagnostic output ownership: all | arm | thumb")
if(NOT GBL_DIAGNOSTIC_GROUP MATCHES "^(all|arm|thumb)$")
  message(FATAL_ERROR "gamebloke: invalid-diagnostic-group")
endif()
option(GBL_REQUIRE_DIAGNOSTICS
  "Require a verified host ARM diagnostics toolchain during configure" OFF)

if(GBL_LANE MATCHES "^(ci|asan|diagnostics)$" OR GBL_REQUIRE_DIAGNOSTICS)
  execute_process(COMMAND uname -s RESULT_VARIABLE gbl_uname_system_rc
    OUTPUT_VARIABLE gbl_uname_system OUTPUT_STRIP_TRAILING_WHITESPACE)
  execute_process(COMMAND uname -m RESULT_VARIABLE gbl_uname_machine_rc
    OUTPUT_VARIABLE gbl_uname_machine OUTPUT_STRIP_TRAILING_WHITESPACE)
  if(NOT "${gbl_uname_system_rc}" STREQUAL "0" OR
     NOT "${gbl_uname_machine_rc}" STREQUAL "0")
    message(FATAL_ERROR "gamebloke: diagnostics-host-detection-failed")
  endif()
  if(gbl_uname_system STREQUAL "Darwin" AND
     gbl_uname_machine MATCHES "^(arm64|aarch64)$")
    set(GBL_DIAGNOSTIC_HOST darwin-arm64)
    set(GBL_DIAGNOSTIC_OUTPUT_LEAF native)
  elseif(gbl_uname_system STREQUAL "Linux" AND
     gbl_uname_machine MATCHES "^(x86_64|amd64)$")
    set(GBL_DIAGNOSTIC_HOST linux-x64)
    set(GBL_DIAGNOSTIC_OUTPUT_LEAF hosted-linux-x64)
  elseif(gbl_uname_system STREQUAL "Linux" AND
     gbl_uname_machine MATCHES "^(aarch64|arm64)$")
    set(GBL_DIAGNOSTIC_HOST linux-arm64)
    set(GBL_DIAGNOSTIC_OUTPUT_LEAF linux-arm64)
  else()
    message(FATAL_ERROR
      "gamebloke: unsupported-diagnostics-host: ${gbl_uname_system}/${gbl_uname_machine}")
  endif()
  cmake_path(ABSOLUTE_PATH GBL_TOOLCHAIN_ROOT BASE_DIRECTORY "${CMAKE_SOURCE_DIR}"
    NORMALIZE OUTPUT_VARIABLE GBL_TOOLCHAIN_ROOT_ABSOLUTE)
  if(GBL_REQUIRE_DIAGNOSTICS)
    execute_process(
      COMMAND sh "${CMAKE_SOURCE_DIR}/scripts/fetch-toolchain.sh" --check
        --host "${GBL_DIAGNOSTIC_HOST}" --root "${GBL_TOOLCHAIN_ROOT_ABSOLUTE}"
      WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
      RESULT_VARIABLE gbl_toolchain_check_rc
      OUTPUT_VARIABLE gbl_toolchain_check_out
      ERROR_VARIABLE gbl_toolchain_check_error)
    if(NOT "${gbl_toolchain_check_rc}" STREQUAL "0")
      message(FATAL_ERROR
        "gamebloke: required-diagnostics-toolchain-invalid: ${gbl_toolchain_check_error}${gbl_toolchain_check_out}")
    endif()
  endif()
endif()

# Warning set (Pitfall 11). Warnings become errors through the preset cache
# variable CMAKE_COMPILE_WARNING_AS_ERROR, not a hardcoded -Werror.
add_library(gbl_warnings INTERFACE)
target_compile_options(gbl_warnings INTERFACE
  "$<$<C_COMPILER_ID:GNU,Clang,AppleClang>:-Wall;-Wextra;-Wpedantic;-Wconversion;-Wshadow;-Wstrict-prototypes;-Wmissing-prototypes;-Wundef;-Wcast-qual>")

# Not include(CTest): that adds Dart/dashboard targets we do not want.
enable_testing()

# NOTE: running ctest alone is NOT the verify command. The verify command is
#   cmake --workflow --preset ci
# which reconfigures (deleting any stale junit.xml), builds, runs the tests, and
# then runs the post step that checks the junit inventory.
# A stale junit.xml must never satisfy the post step (Pitfall 5).
# The local diagnostic lane defers this deletion until its build-root preflight
# has confirmed the configured path is contained in ignored build storage.
if(NOT GBL_LANE STREQUAL "local-libretro")
  file(REMOVE "${CMAKE_BINARY_DIR}/junit.xml")
endif()

include(cmake/GblTests.cmake)

if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "asan" OR
   GBL_LANE STREQUAL "diagnostics" OR
   GBL_LANE STREQUAL "local-timer0" OR
   GBL_LANE STREQUAL "local-playable0" OR
   GBL_LANE STREQUAL "local-audio" OR
   GBL_LANE STREQUAL "local-libretro")
  include(cmake/ReadLogoDigest.cmake)
  set(GBL_LOGO_AUTHORITY "${CMAKE_SOURCE_DIR}/tests/signatures/logo.sha256")
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${GBL_LOGO_AUTHORITY}")
  gbl_read_logo_digest("${GBL_LOGO_AUTHORITY}" GBL_LOGO_EXPECTED_SHA256)

  if(NOT GBL_LANE STREQUAL "local-libretro")
    set(GBL_LOGO_PATTERN_FILE "${CMAKE_BINARY_DIR}/logo-digest/pattern1through156.bin")
    file(MAKE_DIRECTORY "${CMAKE_BINARY_DIR}/logo-digest")
    set(GBL_LOGO_PATTERN_BYTES "")
    foreach(value RANGE 1 156)
      string(ASCII ${value} character)
      string(APPEND GBL_LOGO_PATTERN_BYTES "${character}")
    endforeach()
    file(WRITE "${GBL_LOGO_PATTERN_FILE}" "${GBL_LOGO_PATTERN_BYTES}")
    file(SHA256 "${GBL_LOGO_PATTERN_FILE}" GBL_LOGO_SYNTHETIC_SHA256)
    if(NOT GBL_LOGO_SYNTHETIC_SHA256 STREQUAL
        "8ec8d30af0acb1e6ff15d8ea332a0e6b60ab60ab41cef968e07c7706b349d9d1")
      message(FATAL_ERROR "gamebloke: logo-digest: synthetic-vector-mismatch")
    endif()
  endif()

  # Both targets compile the same host-independent core sources and options;
  # only their private configure-time expectation differs.
  set(GBL_CORE_SOURCES src/version.c src/machine.c src/machine_state.c src/audio.c src/bus.c
    src/loader.c src/cpu.c src/inspect.c)
  function(gbl__add_core_target target expected_digest)
    add_library(${target} STATIC ${GBL_CORE_SOURCES})
    target_include_directories(${target} PUBLIC
      "$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>"
      "$<INSTALL_INTERFACE:include>")
    target_compile_definitions(${target} PRIVATE
      "GBL_VERSION_STRING=\"${PROJECT_VERSION}\"")
    target_compile_definitions(${target} PRIVATE
      "GBL_LOGO_EXPECTED_SHA256=\"${expected_digest}\"")
    target_compile_options(${target} PRIVATE
      "$<$<C_COMPILER_ID:GNU,Clang,AppleClang>:-fno-stack-protector;-U_FORTIFY_SOURCE>")
    target_link_libraries(${target} PRIVATE "$<BUILD_INTERFACE:gbl_warnings>")
  endfunction()

  gbl__add_core_target(gamebloke_core "${GBL_LOGO_EXPECTED_SHA256}")
  target_sources(gamebloke_core PRIVATE src/api_v1.c)
  add_library(gamebloke::api ALIAS gamebloke_core)
  set_target_properties(gamebloke_core PROPERTIES EXPORT_NAME api)
  set(GBL_AGB_PROFILE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/profiles/agb.json")
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${GBL_AGB_PROFILE_PATH}")
  file(READ "${GBL_AGB_PROFILE_PATH}" GBL_AGB_PROFILE_JSON)
  string(JSON GBL_AGB_PROFILE_VERSION ERROR_VARIABLE GBL_AGB_PROFILE_VERSION_ERROR
    GET "${GBL_AGB_PROFILE_JSON}" profile_version)
  if(NOT "${GBL_AGB_PROFILE_VERSION_ERROR}" STREQUAL "NOTFOUND" OR
     NOT GBL_AGB_PROFILE_VERSION MATCHES "^[0-9]+$")
    message(FATAL_ERROR "gamebloke: invalid-agb-profile-version")
  endif()
  target_compile_definitions(gamebloke_core PRIVATE
    "GBL_AGB_PROFILE_VERSION=${GBL_AGB_PROFILE_VERSION}")
  if(NOT GBL_LANE STREQUAL "asan" AND
     NOT GBL_LANE STREQUAL "local-libretro")
    install(TARGETS gamebloke_core EXPORT GameblokeCoreApiTargets
      ARCHIVE DESTINATION lib COMPONENT GameblokeCoreApi EXCLUDE_FROM_ALL)
    install(FILES include/gamebloke/gamebloke_v1.h
      DESTINATION include/gamebloke COMPONENT GameblokeCoreApi
      EXCLUDE_FROM_ALL)
    install(EXPORT GameblokeCoreApiTargets
      FILE gameblokeTargets.cmake
      NAMESPACE gamebloke::
      DESTINATION lib/cmake/gamebloke
      COMPONENT GameblokeCoreApi EXCLUDE_FROM_ALL)
    file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/gameblokeConfig.cmake"
      "include(\"\${CMAKE_CURRENT_LIST_DIR}/gameblokeTargets.cmake\")\n")
    install(FILES "${CMAKE_CURRENT_BINARY_DIR}/gameblokeConfig.cmake"
      DESTINATION lib/cmake/gamebloke COMPONENT GameblokeCoreApi
      EXCLUDE_FROM_ALL)
  endif()
  if(NOT GBL_LANE STREQUAL "local-libretro")
    gbl__add_core_target(gamebloke_core_logo_synthetic
      "${GBL_LOGO_SYNTHETIC_SHA256}")
  endif()

  # The Libretro target is a thin dynamic adapter over the one canonical
  # machine. Local guest execution remains opt-in and is never registered in
  # the public CI/ASAN inventories.
  set_target_properties(gamebloke_core PROPERTIES POSITION_INDEPENDENT_CODE ON)
  set(gbl_checkpoint_gen "${CMAKE_CURRENT_BINARY_DIR}/checkpoint/$<CONFIG>")
  set(gbl_checkpoint_build_inputs "${gbl_checkpoint_gen}/inputs.txt")
  set(gbl_checkpoint_build_header "${gbl_checkpoint_gen}/checkpoint_build_identity.h")
  set(gbl_checkpoint_identity_script
    "${CMAKE_CURRENT_SOURCE_DIR}/cmake/GenerateCheckpointIdentity.cmake")
  set(gbl_checkpoint_build_context
    "source=${GBL_LIBRETRO_SOURCE_FINGERPRINT}
revision=${GBL_LIBRETRO_SOURCE_REVISION}
config=$<CONFIG>
platform=${CMAKE_SYSTEM_NAME}|${CMAKE_SYSTEM_VERSION}|${CMAKE_SYSTEM_PROCESSOR}|${CMAKE_OSX_ARCHITECTURES}|${CMAKE_OSX_DEPLOYMENT_TARGET}
toolchain=${CMAKE_C_COMPILER_ID}|${CMAKE_C_COMPILER_VERSION}|${CMAKE_C_COMPILER_TARGET}|${CMAKE_LINKER}
cflags=${CMAKE_C_FLAGS}
module_linker_flags=${CMAKE_MODULE_LINKER_FLAGS}
logo_authority=${GBL_LOGO_EXPECTED_SHA256}
")
  set(gbl_checkpoint_build_configs ${CMAKE_CONFIGURATION_TYPES} ${CMAKE_BUILD_TYPE})
  list(REMOVE_DUPLICATES gbl_checkpoint_build_configs)
  foreach(config IN LISTS gbl_checkpoint_build_configs)
    string(TOUPPER "${config}" config_upper)
    string(APPEND gbl_checkpoint_build_context
      "$<$<CONFIG:${config}>:config_cflags=${CMAKE_C_FLAGS_${config_upper}}
config_module_linker_flags=${CMAKE_MODULE_LINKER_FLAGS_${config_upper}}
>")
  endforeach()
  file(GENERATE OUTPUT "${gbl_checkpoint_build_inputs}"
    CONTENT "${gbl_checkpoint_build_context}")
  add_custom_command(
    OUTPUT "${gbl_checkpoint_build_header}"
    COMMAND "${CMAKE_COMMAND}"
      "-DINPUT=${gbl_checkpoint_build_inputs}"
      "-DOUTPUT=${gbl_checkpoint_build_header}"
      -P "${gbl_checkpoint_identity_script}"
    DEPENDS "${gbl_checkpoint_build_inputs}" "${gbl_checkpoint_identity_script}"
      ${GBL_LIBRETRO_ID_FILES}
    COMMENT "Generating the Libretro checkpoint build identity"
    VERBATIM)
  add_library(gamebloke_libretro MODULE adapters/libretro/gamebloke_libretro.c
    runner/sha256.c "${gbl_checkpoint_build_header}")
  target_include_directories(gamebloke_libretro PRIVATE
    include src runner third_party/libretro "${gbl_checkpoint_gen}")
  target_compile_definitions(gamebloke_libretro PRIVATE
    "GBL_LIBRETRO_BUILD_VERSION=\"${GBL_LIBRETRO_BUILD_VERSION}\"")
  target_compile_options(gamebloke_libretro PRIVATE
    "$<$<C_COMPILER_ID:GNU,Clang,AppleClang>:-fvisibility=hidden>")
  target_link_libraries(gamebloke_libretro PRIVATE gamebloke_core gbl_warnings)
  set_target_properties(gamebloke_libretro PROPERTIES PREFIX "")
  if(APPLE)
    set_target_properties(gamebloke_libretro PROPERTIES SUFFIX ".dylib")
  else()
    set_target_properties(gamebloke_libretro PROPERTIES SUFFIX ".so")
  endif()
  install(TARGETS gamebloke_libretro
    LIBRARY DESTINATION lib/libretro COMPONENT GameblokeLibretro EXCLUDE_FROM_ALL)
  install(FILES "${CMAKE_CURRENT_SOURCE_DIR}/adapters/libretro/gamebloke_libretro.info"
    DESTINATION share/libretro/info COMPONENT GameblokeLibretro EXCLUDE_FROM_ALL)

  add_executable(libretro_frontend_test tests/libretro_frontend_test.c
    runner/sha256.c)
  target_include_directories(libretro_frontend_test PRIVATE runner third_party/libretro)
  target_link_libraries(libretro_frontend_test PRIVATE gbl_warnings ${CMAKE_DL_LIBS})
  if(GBL_LANE STREQUAL "ci")
    gbl_add_test(
      NAME libretro.core.identity
      LABELS core integration libretro
      COMMAND "$<TARGET_FILE:libretro_frontend_test>" identity
        "$<TARGET_FILE:gamebloke_libretro>" "${GBL_LIBRETRO_BUILD_VERSION}")
    gbl_add_test(
      NAME libretro.core.identity.nc.stale
      LABELS control libretro
      COMMAND "${CMAKE_COMMAND}"
        "-DCMD=$<TARGET_FILE:libretro_frontend_test>"
        "-DARGS=identity|$<TARGET_FILE:gamebloke_libretro>|stale-build"
        "-DREGEX=libretro-test: core identity mismatch"
        -P "${CMAKE_SOURCE_DIR}/cmake/ExpectFail.cmake")
  endif()

  add_executable(gamebloke-terminal frontends/terminal/main.c)
  target_include_directories(gamebloke-terminal PRIVATE third_party/libretro)
  target_link_libraries(gamebloke-terminal PRIVATE gbl_warnings ${CMAKE_DL_LIBS})

  if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "asan")
    add_executable(api_v1_test tests/api_v1_test.c)
    target_link_libraries(api_v1_test PRIVATE gamebloke::api gbl_warnings)
  endif()

  if(GBL_LOGO_EXPECTED_SHA256 STREQUAL "")
    set(GBL_PRODUCTION_LOGO_TEST_MODE 0)
  else()
    set(GBL_PRODUCTION_LOGO_TEST_MODE 1)
  endif()

  # Both runners compile the same producer and canonical core. Their only
  # distinction is the private immutable fixture-index include directory.
  if(NOT GBL_LANE STREQUAL "local-libretro")
    set(GBL_RUNNER_SOURCES runner/main.c runner/run.c runner/result.c
      runner/sha256.c)
    set(GBL_GENERATED_ROOT "${CMAKE_BINARY_DIR}/generated")
    file(MAKE_DIRECTORY "${GBL_GENERATED_ROOT}")
    set(GBL_FIXTURE_DIR "${GBL_GENERATED_ROOT}/fixtures")
    file(MAKE_DIRECTORY "${GBL_FIXTURE_DIR}")
    set(GBL_PRODUCTION_INDEX_DIR "${GBL_GENERATED_ROOT}/production")
    set(GBL_CONTROL_INDEX_DIR "${GBL_GENERATED_ROOT}/control")
    set(GBL_PRODUCTION_INDEX "${GBL_PRODUCTION_INDEX_DIR}/fixture_index.h")
    set(GBL_CONTROL_INDEX "${GBL_CONTROL_INDEX_DIR}/fixture_index.h")
    set(GBL_CONTROL_MANIFEST "${GBL_CONTROL_INDEX_DIR}/manifest.json")
    set(GBL_MANIFEST_INPUT "${CMAKE_SOURCE_DIR}/tests/fixtures/manifest.json")
    set(GBL_FIXTURE_INDEX_EXTRA_DEPENDS "")
    list(APPEND GBL_FIXTURE_INDEX_EXTRA_DEPENDS
      "${CMAKE_SOURCE_DIR}/tests/fixtures/rkanoid-homebrew-NOTICE.md"
      "${CMAKE_SOURCE_DIR}/tests/fixtures/rkanoid-MIT-LICENSE.txt")
    if(GBL_LANE STREQUAL "local-audio")
      set(GBL_AUDIO_MANIFEST
        "${CMAKE_SOURCE_DIR}/tests/fixtures/audio-manifest.json")
      set(GBL_AUDIO_NOTICE "${CMAKE_SOURCE_DIR}/tests/fixtures/audio-NOTICE.md")
      set(GBL_AUDIO_MERGED_MANIFEST
        "${GBL_PRODUCTION_INDEX_DIR}/audio-manifest.json")
      set(GBL_LOCAL_AUDIO_IMAGE
        "${GBL_FIXTURE_DIR}/owned-audio-mix.gba")
      file(READ "${CMAKE_SOURCE_DIR}/tests/fixtures/manifest.json"
        GBL_STANDARD_MANIFEST_TEXT)
      file(READ "${GBL_AUDIO_MANIFEST}" GBL_AUDIO_MANIFEST_TEXT)
      string(JSON GBL_AUDIO_SCHEMA ERROR_VARIABLE GBL_AUDIO_SCHEMA_ERROR
        GET "${GBL_AUDIO_MANIFEST_TEXT}" schema)
      string(JSON GBL_AUDIO_ROW_COUNT ERROR_VARIABLE GBL_AUDIO_ROWS_ERROR
        LENGTH "${GBL_AUDIO_MANIFEST_TEXT}" fixtures)
      if(NOT "${GBL_AUDIO_SCHEMA_ERROR}" STREQUAL "NOTFOUND" OR
          NOT GBL_AUDIO_SCHEMA STREQUAL "gamebloke.manifest/1" OR
          NOT "${GBL_AUDIO_ROWS_ERROR}" STREQUAL "NOTFOUND" OR
          NOT GBL_AUDIO_ROW_COUNT EQUAL 1)
        message(FATAL_ERROR "gamebloke: audio-manifest: invalid local row shape")
      endif()
      string(JSON GBL_AUDIO_ROW GET "${GBL_AUDIO_MANIFEST_TEXT}" fixtures 0)
      string(JSON GBL_AUDIO_ID GET "${GBL_AUDIO_ROW}" id)
      string(JSON GBL_STANDARD_ROW_COUNT LENGTH
        "${GBL_STANDARD_MANIFEST_TEXT}" fixtures)
      if(GBL_STANDARD_ROW_COUNT GREATER 0)
        math(EXPR GBL_STANDARD_ROW_LAST "${GBL_STANDARD_ROW_COUNT}-1")
        foreach(index RANGE 0 ${GBL_STANDARD_ROW_LAST})
          string(JSON GBL_STANDARD_ID GET
            "${GBL_STANDARD_MANIFEST_TEXT}" fixtures ${index} id)
          if(GBL_STANDARD_ID STREQUAL GBL_AUDIO_ID)
            message(FATAL_ERROR
              "gamebloke: audio-manifest: duplicate id ${GBL_AUDIO_ID}")
          endif()
        endforeach()
      endif()
      string(JSON GBL_AUDIO_MERGED_TEXT SET "${GBL_STANDARD_MANIFEST_TEXT}"
        fixtures ${GBL_STANDARD_ROW_COUNT} "${GBL_AUDIO_ROW}")
      file(WRITE "${GBL_AUDIO_MERGED_MANIFEST}" "${GBL_AUDIO_MERGED_TEXT}\n")
      set(GBL_MANIFEST_INPUT "${GBL_AUDIO_MERGED_MANIFEST}")
      set(GBL_AUDIO_TOOLCHAIN_IDENTITY
        "${CMAKE_C_COMPILER_ID} ${CMAKE_C_COMPILER_VERSION}; CMake ${CMAKE_VERSION}; C${CMAKE_C_STANDARD} host generator")
      file(WRITE "${GBL_GENERATED_ROOT}/local-audio-toolchain.txt"
        "${GBL_AUDIO_TOOLCHAIN_IDENTITY}\n")
      list(APPEND GBL_FIXTURE_INDEX_EXTRA_DEPENDS
        "${GBL_AUDIO_MANIFEST}" "${GBL_AUDIO_NOTICE}"
        "${CMAKE_SOURCE_DIR}/tests/fixtures/audio_image.c"
        "${GBL_LOCAL_AUDIO_IMAGE}")
      set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
        "${GBL_AUDIO_MANIFEST}" "${GBL_AUDIO_NOTICE}"
        "${CMAKE_SOURCE_DIR}/tests/fixtures/audio_image.c")
    endif()

    add_executable(gbl_instruction_image tests/fixtures/instruction_image.c)
    target_link_libraries(gbl_instruction_image PRIVATE gbl_warnings)

    if(GBL_LANE STREQUAL "local-audio")
      add_executable(gbl_audio_guest_image tests/fixtures/audio_image.c)
      target_link_libraries(gbl_audio_guest_image PRIVATE gbl_warnings)
      target_compile_definitions(gbl_audio_guest_image PRIVATE
        "GBL_AUDIO_GUEST_OUTPUT_DIR=\"${GBL_FIXTURE_DIR}\"")
      add_custom_command(
        OUTPUT "${GBL_LOCAL_AUDIO_IMAGE}"
        COMMAND "${CMAKE_COMMAND}" -E make_directory "${GBL_FIXTURE_DIR}"
        COMMAND "$<TARGET_FILE:gbl_audio_guest_image>" "${GBL_FIXTURE_DIR}"
        DEPENDS gbl_audio_guest_image
          "${CMAKE_SOURCE_DIR}/tests/fixtures/audio_image.c"
        COMMENT "Generating the original local audio guest under the build tree"
        VERBATIM)
      add_custom_target(gbl_local_audio_image DEPENDS "${GBL_LOCAL_AUDIO_IMAGE}")
    endif()

    set(GBL_OWNED_FIXTURE_NAMES
      owned-arm-pass.gba
      owned-arm-pass-zero-case.gba
      owned-arm-fail.gba
      owned-arm-partial.gba
      owned-arm-loop.gba
      owned-halt-loop.gba
      owned-arm-swi.gba
      owned-hle-unrecorded-swi.gba
      owned-hle-cpuset.gba
      owned-hle-cpufastset.gba
      owned-dma-unit-refusal.gba
      owned-dma-bg-scroll.gba
      owned-dma-sound-fifo.gba
      owned-dma-unmapped-refusal.gba
      owned-dma-keypad-refusal.gba
      owned-dma-control-refusal.gba
      owned-dma-sound-gap-refusal.gba
      owned-dma-source-control-refusal.gba
      owned-dma-hblank-reload.gba
      owned-dma-hblank-increment.gba
      owned-hle-input.gba
      owned-hle-input-disabled.gba
      owned-hle-checkpoint.gba
      owned-hle-frame-stop.gba
      owned-progress-slow.gba
      owned-progress-stall.gba
      owned-progress-unpublished.gba
      owned-arm-undefined.gba
      owned-arm-coprocessor.gba
      owned-register-arm-zero.gba
      owned-register-arm-fail.gba
      owned-register-arm-stop.gba
      owned-register-thumb-zero.gba
      owned-register-thumb-fail.gba
      owned-arm-thumb-bx-pass.gba
      owned-arm-pass-mutated.gba)
    if(GBL_LANE STREQUAL "local-timer0")
      list(APPEND GBL_OWNED_FIXTURE_NAMES
        owned-timer0-pass.gba
        owned-timer0-disabled.gba)
      set(GBL_LOCAL_GUEST_GENERATOR_ARGS --include-local-timer0)
    elseif(GBL_LANE STREQUAL "local-playable0")
      list(APPEND GBL_OWNED_FIXTURE_NAMES
        owned-playable0.gba
        owned-playable0-input-disabled.gba
        owned-playable0-wrong-color.gba
        owned-playable0-wrong-address.gba)
      set(GBL_LOCAL_GUEST_GENERATOR_ARGS --include-local-playable0)
    endif()
    set(GBL_OWNED_FIXTURE_FILES "")
    foreach(fixture IN LISTS GBL_OWNED_FIXTURE_NAMES)
      list(APPEND GBL_OWNED_FIXTURE_FILES "${GBL_FIXTURE_DIR}/${fixture}")
    endforeach()
    add_custom_command(
      OUTPUT ${GBL_OWNED_FIXTURE_FILES}
      COMMAND "${CMAKE_COMMAND}" -E make_directory "${GBL_FIXTURE_DIR}"
      COMMAND "$<TARGET_FILE:gbl_instruction_image>" "${GBL_FIXTURE_DIR}"
        ${GBL_LOCAL_GUEST_GENERATOR_ARGS}
      DEPENDS gbl_instruction_image
      COMMENT "Generating original owned instruction images under the build tree"
      VERBATIM)
    add_custom_target(gbl_owned_instruction_images
      DEPENDS ${GBL_OWNED_FIXTURE_FILES})

    if(GBL_LANE MATCHES "^(ci|asan)$")
      add_dependencies(libretro_frontend_test
        gamebloke_libretro gbl_owned_instruction_images)
      gbl_add_test(
        NAME checkpoint.libretro.contract
        LABELS core integration libretro
        COMMAND "$<TARGET_FILE:libretro_frontend_test>" checkpoint-contract
          "$<TARGET_FILE:gamebloke_libretro>" "${GBL_FIXTURE_DIR}/owned-hle-input.gba")
      gbl_add_test(
        NAME checkpoint.libretro.refusals
        LABELS control core libretro
        COMMAND "$<TARGET_FILE:libretro_frontend_test>" checkpoint-refusals
          "$<TARGET_FILE:gamebloke_libretro>" "${GBL_FIXTURE_DIR}/owned-hle-input.gba")
    endif()

    # Telemetry and audio-status tests are ci-only: the asan lane has its own
    # inventory file and does not need these. This block sits after the fixture
    # target and the module dependency added above.
    if(GBL_LANE STREQUAL "ci")
      gbl_add_test(
        NAME libretro.telemetry.cadence
        LABELS core integration libretro
        COMMAND "$<TARGET_FILE:libretro_frontend_test>" telemetry
          "$<TARGET_FILE:gamebloke_libretro>" "${GBL_FIXTURE_DIR}/owned-hle-input.gba")
      set_tests_properties(libretro.telemetry.cadence PROPERTIES TIMEOUT 60)
      gbl_add_test(
        NAME libretro.audio-status.available
        LABELS core integration libretro
        COMMAND "$<TARGET_FILE:libretro_frontend_test>" audio-status-available
          "$<TARGET_FILE:gamebloke_libretro>" "${GBL_FIXTURE_DIR}/owned-hle-input.gba")
      set_tests_properties(libretro.audio-status.available PROPERTIES TIMEOUT 60)
      gbl_add_test(
        NAME libretro.audio-status.inactive
        LABELS core integration libretro
        COMMAND "$<TARGET_FILE:libretro_frontend_test>" audio-status-inactive
          "$<TARGET_FILE:gamebloke_libretro>" "${GBL_FIXTURE_DIR}/owned-hle-input.gba")
      set_tests_properties(libretro.audio-status.inactive PROPERTIES TIMEOUT 60)
      gbl_add_test(
        NAME libretro.audio-status.unavailable
        LABELS core integration libretro
        COMMAND "$<TARGET_FILE:libretro_frontend_test>" audio-status-unavailable
          "$<TARGET_FILE:gamebloke_libretro>" "${GBL_FIXTURE_DIR}/owned-hle-input.gba")
      set_tests_properties(libretro.audio-status.unavailable PROPERTIES TIMEOUT 60)
      gbl_add_test(
        NAME libretro.audio-status.registration
        LABELS core integration libretro
        COMMAND "$<TARGET_FILE:libretro_frontend_test>" audio-status-registration
          "$<TARGET_FILE:gamebloke_libretro>" "${GBL_FIXTURE_DIR}/owned-hle-input.gba")
      set_tests_properties(libretro.audio-status.registration PROPERTIES TIMEOUT 60)
      gbl_add_test(
        NAME libretro.telemetry.cost
        LABELS core libretro unit
        COMMAND "${CMAKE_COMMAND}" "-DSRC=${CMAKE_SOURCE_DIR}"
          -P "${CMAKE_SOURCE_DIR}/tests/gates/telemetry_cost.cmake")
    endif()

    # HLE session consumer: exercises the built module through a real frontend
    # environment (v2/v0 core options), parses the adapter markers, reads
    # SYSTEM_RAM, and hashes delivered XRGB8888 frames. Defined after the
    # fixture target so the dependency edge is valid.
    add_executable(libretro_hle_session
      tests/libretro_hle_session.c
      runner/sha256.c)
    target_include_directories(libretro_hle_session PRIVATE
      runner third_party/libretro)
    target_link_libraries(libretro_hle_session PRIVATE
      gbl_warnings ${CMAKE_DL_LIBS})
    add_dependencies(libretro_hle_session
      gbl_owned_instruction_images gamebloke_libretro)

    if(GBL_LANE STREQUAL "ci")
      gbl_add_test(
        NAME checkpoint.replay.process
        LABELS core integration libretro
        COMMAND "${CMAKE_COMMAND}"
          "-DSRC=${CMAKE_CURRENT_SOURCE_DIR}"
          "-DBIN=${CMAKE_CURRENT_BINARY_DIR}"
          "-DMODULE=$<TARGET_FILE:gamebloke_libretro>"
          "-DCONSUMER=$<TARGET_FILE:libretro_hle_session>"
          "-DFIXTURES=${GBL_FIXTURE_DIR}"
          -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/gates/libretro_checkpoint_session.cmake")
      set_tests_properties(checkpoint.replay.process PROPERTIES TIMEOUT 90)
    endif()

    # Phase 60 audio characterization consumer: counts offered and accepted
    # audio frames around a bounded retro_run schedule and prints one JSON
    # line. Built in the ci lane only; it makes no claim and sets no threshold.
    if(GBL_LANE STREQUAL "ci")
      add_executable(phase60_session
        tests/benchmarks/phase60_session.c
        runner/sha256.c)
      target_include_directories(phase60_session PRIVATE
        runner third_party/libretro)
      target_link_libraries(phase60_session PRIVATE
        gbl_warnings ${CMAKE_DL_LIBS})
      add_dependencies(phase60_session
        gbl_owned_instruction_images gamebloke_libretro)
    endif()

    set(GBL_DIAGNOSTIC_INDEX_DEPENDS "")
    set(GBL_DIAGNOSTIC_INDEX_EXTRA_OUTPUTS "")
    if(GBL_LANE STREQUAL "diagnostics")
      set(GBL_DIAGNOSTIC_OUTPUT_ROOT
        "${CMAKE_SOURCE_DIR}/build/phase05-spike/${GBL_DIAGNOSTIC_OUTPUT_LEAF}")
      if(GBL_DIAGNOSTIC_STAGE STREQUAL "proof")
        set(GBL_DIAGNOSTIC_OUTPUT_ROOT
          "${CMAKE_SOURCE_DIR}/build/phase05-spike/final-smoke")
      else()
        set(GBL_DIAGNOSTIC_OUTPUT_ROOT
          "${CMAKE_SOURCE_DIR}/build/phase05-spike/admission-smoke")
      endif()
      set(GBL_DIAGNOSTIC_RAW_ROMS
        "${GBL_DIAGNOSTIC_OUTPUT_ROOT}/roms/smoke.gba"
        "${GBL_DIAGNOSTIC_OUTPUT_ROOT}/roms/smoke-broken.gba")
      set(GBL_DIAGNOSTIC_SOURCE_DEPENDS
        "${CMAKE_SOURCE_DIR}/diagnostics/armv4t/startup.S"
        "${CMAKE_SOURCE_DIR}/diagnostics/armv4t/smoke.S"
        "${CMAKE_SOURCE_DIR}/diagnostics/armv4t/linker.ld"
        "${CMAKE_SOURCE_DIR}/diagnostics/armv4t/inputs.txt"
        "${CMAKE_SOURCE_DIR}/diagnostics/armv4t/NOTICE"
        "${CMAKE_SOURCE_DIR}/cmake/BuildArmDiagnostics.cmake"
        "${CMAKE_SOURCE_DIR}/cmake/FixGbaHeader.cmake"
        "${CMAKE_SOURCE_DIR}/scripts/fetch-toolchain.sh"
        "${CMAKE_SOURCE_DIR}/scripts/signature-scan.sh"
        "${CMAKE_SOURCE_DIR}/scripts/lib/signature-common.sh"
        "${CMAKE_SOURCE_DIR}/tests/signatures/allowlist.txt"
        "${CMAKE_SOURCE_DIR}/tests/signatures/bios.sha256"
        "${CMAKE_SOURCE_DIR}/tests/signatures/logo.sha256"
        "${CMAKE_SOURCE_DIR}/toolchain/arm-none-eabi.lock")
      if(EXISTS "${CMAKE_SOURCE_DIR}/diagnostics/armv4t/cases.json")
        list(APPEND GBL_DIAGNOSTIC_SOURCE_DEPENDS
          "${CMAKE_SOURCE_DIR}/diagnostics/armv4t/cases.json")
      endif()
      if(GBL_DIAGNOSTIC_STAGE STREQUAL "proof")
        file(STRINGS "${CMAKE_SOURCE_DIR}/diagnostics/armv4t/inputs.txt"
          GBL_FINAL_PRODUCER_INPUTS REGEX "^[A-Za-z0-9]")
        list(TRANSFORM GBL_FINAL_PRODUCER_INPUTS PREPEND "${CMAKE_SOURCE_DIR}/")
        set(GBL_FINAL_PROOF_ROOT "${CMAKE_SOURCE_DIR}/build/final-proof")
        if(NOT GBL_DIAGNOSTIC_GROUP STREQUAL "all")
          set(GBL_FINAL_PROOF_ROOT "${CMAKE_SOURCE_DIR}/build/final-proof-${GBL_DIAGNOSTIC_GROUP}")
        endif()
        set(GBL_FINAL_PROOF_RECEIPT "${GBL_FINAL_PROOF_ROOT}/complete-host.json")
        add_custom_command(
          OUTPUT "${GBL_FINAL_PROOF_RECEIPT}"
          COMMAND "${CMAKE_COMMAND}" -DCASE=final-host-build
            "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${GBL_FINAL_PROOF_ROOT}"
            "-DPROOF_GROUP=${GBL_DIAGNOSTIC_GROUP}"
            "-DTOOLCHAIN_ROOT=${GBL_TOOLCHAIN_ROOT_ABSOLUTE}"
            -P "${CMAKE_SOURCE_DIR}/tests/gates/toolchain_spike.cmake"
          DEPENDS ${GBL_FINAL_PRODUCER_INPUTS}
            "${CMAKE_SOURCE_DIR}/tests/gates/toolchain_spike.cmake"
            "${CMAKE_SOURCE_DIR}/tests/gates/final_diagnostic_proof.cmake"
          WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
          COMMENT "Proving every final original diagnostic output before admission"
          VERBATIM)
        add_custom_target(gbl_diagnostics ALL DEPENDS "${GBL_FINAL_PROOF_RECEIPT}")
      else()
        file(STRINGS "${CMAKE_SOURCE_DIR}/diagnostics/armv4t/inputs.txt"
          GBL_ADMITTED_PRODUCER_INPUTS REGEX "^[A-Za-z0-9]")
        list(TRANSFORM GBL_ADMITTED_PRODUCER_INPUTS PREPEND "${CMAKE_SOURCE_DIR}/")
        gbl_ci_policy("${CMAKE_SOURCE_DIR}")
        set(GBL_ADMITTED_SMOKE_DEPENDS "")
        if(NOT GBL_DIAGNOSTIC_GROUP STREQUAL "thumb")
          set(GBL_ADMITTED_SMOKE_DEPENDS
            "${GBL_DIAGNOSTIC_OUTPUT_ROOT}/proof/build-receipt.json")
          add_custom_command(
            OUTPUT "${GBL_ADMITTED_SMOKE_DEPENDS}"
            COMMAND "${CMAKE_COMMAND}" "-DSRC=${CMAKE_SOURCE_DIR}"
              "-DOUT=${GBL_DIAGNOSTIC_OUTPUT_ROOT}"
              "-DTOOLCHAIN_ROOT=${GBL_TOOLCHAIN_ROOT_ABSOLUTE}"
              "-DSOURCE_COMMIT=${GBL_CI_PRODUCER_HEAD}" -DMODE=smoke
              -P "${CMAKE_SOURCE_DIR}/cmake/BuildArmDiagnostics.cmake"
            DEPENDS ${GBL_ADMITTED_PRODUCER_INPUTS}
            COMMENT "Building the required admitted smoke prerequisite"
            VERBATIM)
          add_custom_target(gbl_diagnostic_smoke
            DEPENDS "${GBL_ADMITTED_SMOKE_DEPENDS}")
          set(GBL_SMOKE_PREREQUISITE_CHECK
            "${CMAKE_BINARY_DIR}/generated/diagnostics/smoke-prerequisite.stamp")
          add_custom_command(
            OUTPUT "${GBL_SMOKE_PREREQUISITE_CHECK}"
            COMMAND "${CMAKE_COMMAND}" -DCASE=preset-contract
              "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
              -DSTAGE=admitted -DWRITE_PREREQUISITE_STAMP=ON
              -P "${CMAKE_SOURCE_DIR}/tests/toolchain.cmake"
            DEPENDS "${CMAKE_SOURCE_DIR}/tests/toolchain.cmake"
              "${CMAKE_SOURCE_DIR}/CMakeLists.txt"
              "${CMAKE_BINARY_DIR}/CTestTestfile.cmake"
            COMMENT "Checking the exact smoke dependency before the full corpus"
            VERBATIM)
          add_custom_target(gbl_diagnostic_prerequisite_check
            DEPENDS "${GBL_SMOKE_PREREQUISITE_CHECK}")
          # Recheck current registration first without making a fresh execution
          # token force an otherwise unchanged immutable index to be regenerated.
          list(APPEND GBL_DIAGNOSTIC_INDEX_DEPENDS gbl_diagnostic_prerequisite_check)
        endif()
        set(GBL_DIAGNOSTIC_PREPARED
          "${CMAKE_BINARY_DIR}/generated/diagnostics/prepared-${GBL_DIAGNOSTIC_GROUP}.stamp")
        set(GBL_DIAGNOSTIC_INDEX_EXTRA_OUTPUTS "${GBL_DIAGNOSTIC_PREPARED}")
        list(APPEND GBL_DIAGNOSTIC_INDEX_DEPENDS
          ${GBL_ADMITTED_PRODUCER_INPUTS} ${GBL_ADMITTED_SMOKE_DEPENDS}
          "${CMAKE_SOURCE_DIR}/tests/gates/prepare_diagnostic_artifacts.cmake"
          "${CMAKE_SOURCE_DIR}/tests/gates/admitted_index_generation.cmake"
          "${CMAKE_SOURCE_DIR}/tests/gates/diagnostic_admission.cmake"
          "${CMAKE_SOURCE_DIR}/tests/gates/diagnostics_case.cmake")
        add_custom_target(gbl_diagnostics ALL DEPENDS "${GBL_DIAGNOSTIC_PREPARED}")
      endif()
    endif()

    set(GBL_LOCAL_TIMER0_INDEX_ARGS "")
    if(GBL_LANE STREQUAL "local-timer0")
      set(GBL_LOCAL_TIMER0_INDEX_ARGS
        "-DGBL_CONTROL_TIMER0_IMAGE=${GBL_FIXTURE_DIR}/owned-timer0-pass.gba"
        "-DGBL_CONTROL_TIMER0_DISABLED_IMAGE=${GBL_FIXTURE_DIR}/owned-timer0-disabled.gba"
        "-DGBL_CONTROL_TIMER0_GENERATOR_COMPILER=${CMAKE_C_COMPILER_ID} ${CMAKE_C_COMPILER_VERSION}")
    endif()
    set(GBL_FIXTURE_INDEX_COMMAND "${CMAKE_COMMAND}"
        "-DGBL_SOURCE_DIR=${CMAKE_SOURCE_DIR}"
        "-DGBL_PROOF_METADATA=$<IF:$<STREQUAL:${GBL_DIAGNOSTIC_STAGE},proof>,ON,OFF>"
        "-DGBL_OUTPUT_ROOT=${CMAKE_BINARY_DIR}"
        "-DGBL_ARTIFACT_ROOT=${CMAKE_BINARY_DIR}"
        "-DGBL_CONTROL_IMAGE=${GBL_FIXTURE_DIR}/owned-arm-pass.gba"
        "-DGBL_CONTROL_HLE_CPUSET_IMAGE=${GBL_FIXTURE_DIR}/owned-hle-cpuset.gba"
        "-DGBL_CONTROL_HLE_CPUFASTSET_IMAGE=${GBL_FIXTURE_DIR}/owned-hle-cpufastset.gba"
        "-DGBL_CONTROL_DMA_UNIT_REFUSAL_IMAGE=${GBL_FIXTURE_DIR}/owned-dma-unit-refusal.gba"
        "-DGBL_CONTROL_DMA_BG_SCROLL_IMAGE=${GBL_FIXTURE_DIR}/owned-dma-bg-scroll.gba"
        "-DGBL_CONTROL_DMA_SOUND_FIFO_IMAGE=${GBL_FIXTURE_DIR}/owned-dma-sound-fifo.gba"
        "-DGBL_CONTROL_DMA_UNMAPPED_REFUSAL_IMAGE=${GBL_FIXTURE_DIR}/owned-dma-unmapped-refusal.gba"
        "-DGBL_CONTROL_DMA_KEYPAD_REFUSAL_IMAGE=${GBL_FIXTURE_DIR}/owned-dma-keypad-refusal.gba"
        "-DGBL_CONTROL_DMA_CONTROL_REFUSAL_IMAGE=${GBL_FIXTURE_DIR}/owned-dma-control-refusal.gba"
        "-DGBL_CONTROL_DMA_SOUND_GAP_REFUSAL_IMAGE=${GBL_FIXTURE_DIR}/owned-dma-sound-gap-refusal.gba"
        "-DGBL_CONTROL_DMA_SOURCE_CONTROL_REFUSAL_IMAGE=${GBL_FIXTURE_DIR}/owned-dma-source-control-refusal.gba"
        "-DGBL_CONTROL_DMA_HBLANK_RELOAD_IMAGE=${GBL_FIXTURE_DIR}/owned-dma-hblank-reload.gba"
        "-DGBL_CONTROL_DMA_HBLANK_INCREMENT_IMAGE=${GBL_FIXTURE_DIR}/owned-dma-hblank-increment.gba"
        "-DGBL_CONTROL_FAIL_IMAGE=${GBL_FIXTURE_DIR}/owned-arm-fail.gba"
        "-DGBL_CONTROL_SKIP_IMAGE=${GBL_FIXTURE_DIR}/owned-arm-pass.gba"
        "-DGBL_CONTROL_ZERO_CASE_IMAGE=${GBL_FIXTURE_DIR}/owned-arm-pass-zero-case.gba"
        "-DGBL_CONTROL_REGISTER_ARM_ZERO_IMAGE=${GBL_FIXTURE_DIR}/owned-register-arm-zero.gba"
        "-DGBL_CONTROL_REGISTER_ARM_FAIL_IMAGE=${GBL_FIXTURE_DIR}/owned-register-arm-fail.gba"
        "-DGBL_CONTROL_REGISTER_ARM_STOP_IMAGE=${GBL_FIXTURE_DIR}/owned-register-arm-stop.gba"
        "-DGBL_CONTROL_REGISTER_THUMB_ZERO_IMAGE=${GBL_FIXTURE_DIR}/owned-register-thumb-zero.gba"
        "-DGBL_CONTROL_REGISTER_THUMB_FAIL_IMAGE=${GBL_FIXTURE_DIR}/owned-register-thumb-fail.gba"
        "-DGBL_CONTROL_MANIFEST_OUTPUT=${GBL_CONTROL_MANIFEST}"
        "-DGBL_MANIFEST=${GBL_MANIFEST_INPUT}"
        "-DGBL_REGISTRY=${CMAKE_SOURCE_DIR}/registry/disputes.json"
        "-DGBL_VOCAB=${CMAKE_SOURCE_DIR}/contracts/evidence.json"
        "-DGBL_OUT_PRODUCTION=${GBL_PRODUCTION_INDEX}"
        "-DGBL_OUT_CONTROL=${GBL_CONTROL_INDEX}"
        ${GBL_LOCAL_TIMER0_INDEX_ARGS}
        -P "${CMAKE_SOURCE_DIR}/cmake/GenerateFixtureIndex.cmake")
    if(GBL_LANE STREQUAL "diagnostics" AND GBL_DIAGNOSTIC_STAGE STREQUAL "admitted")
      set(GBL_FIXTURE_INDEX_COMMAND "${CMAKE_COMMAND}"
        -DCASE=prepare-admitted-indexes "-DSRC=${CMAKE_SOURCE_DIR}"
        "-DBIN=${CMAKE_BINARY_DIR}" "-DGROUP=${GBL_DIAGNOSTIC_GROUP}"
        "-DTOOLCHAIN_ROOT=${GBL_TOOLCHAIN_ROOT_ABSOLUTE}"
        -P "${CMAKE_SOURCE_DIR}/tests/gates/diagnostics_case.cmake")
    endif()
    add_custom_command(
      OUTPUT "${GBL_PRODUCTION_INDEX}" "${GBL_CONTROL_INDEX}"
        "${GBL_CONTROL_MANIFEST}" ${GBL_DIAGNOSTIC_INDEX_EXTRA_OUTPUTS}
      COMMAND ${GBL_FIXTURE_INDEX_COMMAND}
      DEPENDS ${GBL_OWNED_FIXTURE_FILES} ${GBL_DIAGNOSTIC_INDEX_DEPENDS}
        ${GBL_FIXTURE_INDEX_EXTRA_DEPENDS}
        "${CMAKE_SOURCE_DIR}/tests/fixtures/manifest.json"
        "${CMAKE_SOURCE_DIR}/tests/fixtures/timer0-NOTICE.md"
        "${CMAKE_SOURCE_DIR}/tests/fixtures/playable0-NOTICE.md"
        "${CMAKE_SOURCE_DIR}/cmake/CheckDiagnosticAuthority.cmake"
        "${CMAKE_SOURCE_DIR}/cmake/PathContainment.cmake"
        "${CMAKE_SOURCE_DIR}/registry/disputes.json"
        "${CMAKE_SOURCE_DIR}/contracts/evidence.json"
        "${CMAKE_SOURCE_DIR}/cmake/GenerateFixtureIndex.cmake"
        "${CMAKE_SOURCE_DIR}/cmake/FixtureIndexRender.cmake"
        "${CMAKE_SOURCE_DIR}/cmake/CheckManifest.cmake"
        "${CMAKE_SOURCE_DIR}/cmake/CheckRegistry.cmake"
        "${CMAKE_SOURCE_DIR}/cmake/CheckContract.cmake"
        "${CMAKE_SOURCE_DIR}/cmake/GblJson.cmake"
      WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
      COMMENT "Validating fixture manifests and generating immutable build indexes"
      VERBATIM)
    add_custom_target(gbl_fixture_indexes
      DEPENDS "${GBL_PRODUCTION_INDEX}" "${GBL_CONTROL_INDEX}"
        "${GBL_CONTROL_MANIFEST}")

    add_executable(gamebloke-run ${GBL_RUNNER_SOURCES})
    target_include_directories(gamebloke-run PRIVATE src "${GBL_PRODUCTION_INDEX_DIR}")
    target_link_libraries(gamebloke-run PRIVATE gamebloke_core gbl_warnings)
    add_dependencies(gamebloke-run gbl_fixture_indexes)
    if(GBL_LANE STREQUAL "local-audio")
      add_dependencies(gamebloke-run gbl_local_audio_image)
    endif()
    install(TARGETS gamebloke-run RUNTIME DESTINATION bin)
    install(FILES "${CMAKE_SOURCE_DIR}/profiles/agb-hle.json"
      DESTINATION share/gamebloke/profiles)

    add_executable(gamebloke-run-control ${GBL_RUNNER_SOURCES})
    target_include_directories(gamebloke-run-control PRIVATE src "${GBL_CONTROL_INDEX_DIR}")
    target_link_libraries(gamebloke-run-control PRIVATE gamebloke_core gbl_warnings)
    add_dependencies(gamebloke-run-control gbl_fixture_indexes)

    # Exercise the actual host runner modules against the build-only synthetic
    # index, except for the separately selected local Playable 0 CLI mode.
    add_executable(runner_test tests/runner_test.c runner/run.c runner/result.c
      runner/sha256.c)
    target_include_directories(runner_test PRIVATE runner src
      "${GBL_CONTROL_INDEX_DIR}")
    if(GBL_LANE STREQUAL "local-playable0")
      # Keep ordinary runner_test on its synthetic index. The explicit local
      # guest mode exercises the production runner, which owns the local row.
      target_compile_definitions(runner_test PRIVATE
        GBL_RUNNER_TEST_LOCAL_PLAYABLE0=1
        "GBL_RUNNER_TEST_PLAYABLE_CLI=\"$<TARGET_FILE:gamebloke-run>\"")
      add_dependencies(runner_test gamebloke-run)
    endif()
    target_compile_definitions(runner_test PRIVATE
      GBL_RUNNER_TESTING=1
      "GBL_RUNNER_TEST_FIXTURE_DIR=\"${GBL_FIXTURE_DIR}\""
      "GBL_RUNNER_TEST_SCRATCH_DIR=\"${CMAKE_BINARY_DIR}/runner-test\""
      "GBL_RUNNER_TEST_CLI=\"$<TARGET_FILE:gamebloke-run-control>\""
      "GBL_RUNNER_TEST_AGB_HLE_PROFILE=\"${CMAKE_SOURCE_DIR}/profiles/agb-hle.json\"")
    target_link_libraries(runner_test PRIVATE gamebloke_core gbl_warnings)
    add_dependencies(runner_test gbl_fixture_indexes)

    # Store actual target properties for the hermetic metadata gate. Target
    # properties also make accidental detached producer wiring visible in tests.
    function(gbl__runner_property out target property)
      get_target_property(value "${target}" "${property}")
      if(NOT value OR "${value}" MATCHES "-NOTFOUND$")
        set(value "")
      endif()
      list(JOIN value ";" joined)
      set(${out} "${joined}" PARENT_SCOPE)
    endfunction()
    file(WRITE "${GBL_GENERATED_ROOT}/runner-target-wiring.txt" "")
    foreach(target IN ITEMS gamebloke-run gamebloke-run-control)
      if(target STREQUAL "gamebloke-run")
        set(prefix production)
      else()
        set(prefix control)
      endif()
      foreach(property IN ITEMS SOURCES COMPILE_OPTIONS COMPILE_DEFINITIONS
          LINK_OPTIONS LINK_LIBRARIES INCLUDE_DIRECTORIES)
        gbl__runner_property(value "${target}" "${property}")
        file(APPEND "${GBL_GENERATED_ROOT}/runner-target-wiring.txt"
          "${prefix}.${property}=${value}\n")
      endforeach()
    endforeach()
    file(APPEND "${GBL_GENERATED_ROOT}/runner-target-wiring.txt"
      "common.c_standard=${CMAKE_C_STANDARD}\n"
      "common.c_flags=${CMAKE_C_FLAGS}\n"
      "common.exe_linker_flags=${CMAKE_EXE_LINKER_FLAGS}\n")
  endif()
endif()

# ---- Test registration (lane includes) ------------------------------------
# Every test registers from THIS directory scope via include(), never
# add_subdirectory(): the TESTS directory property is directory-scoped at the
# CMake 3.25 floor (Pitfall 4).
# Extension points:
#   tests/core.cmake    core and runner tests
#   tests/harness.cmake inventory controls (ci lane only)
#   tests/sanitizer.cmake UBSan and ASan controls (asan lane only)
#   tests/ci_gates.cmake CI routing gates; ci and hygiene lanes, each test guarded by lane
#   tests/gates.cmake   gate tests (hygiene and signature, plus `manifest.lint`, which
#                      completes VERIF-01's manifest clause, EVID-02, and the Phase 2
#                      validator gates and controls in its evidence section); ci and
#                      hygiene lanes
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "asan")
  include(tests/core.cmake)
  include(tests/determinism.cmake)
  add_executable(machine_checkpoint_test tests/machine_checkpoint_test.c)
  target_include_directories(machine_checkpoint_test PRIVATE src)
  target_link_libraries(machine_checkpoint_test PRIVATE
    gamebloke_core gbl_warnings)
  gbl_add_test(
    NAME checkpoint.machine.roundtrip
    LABELS core machine unit
    COMMAND $<TARGET_FILE:machine_checkpoint_test>)
  gbl_add_test(
    NAME checkpoint.machine.refusals
    LABELS control core machine
    COMMAND $<TARGET_FILE:machine_checkpoint_test> refusals)
elseif(GBL_LANE STREQUAL "diagnostics")
  include(tests/determinism.cmake)
  if(GBL_DIAGNOSTIC_GROUP STREQUAL "arm")
    gbl_add_test(
      NAME homebrew.rkanoid.admission-controls
      LABELS control homebrew
      COMMAND "${CMAKE_COMMAND}"
        "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
        -P "${CMAKE_SOURCE_DIR}/tests/gates/rkanoid_admission_case.cmake")
    gbl_add_test(
      NAME homebrew.rkanoid.gameplay
      LABELS core game guest homebrew integration
      COMMAND "${CMAKE_COMMAND}"
        "-DBIN=${CMAKE_BINARY_DIR}"
        "-DMANIFEST=${CMAKE_SOURCE_DIR}/tests/fixtures/manifest.json"
        "-DTOOLCHAIN_ROOT=${GBL_TOOLCHAIN_ROOT_ABSOLUTE}/arm-none-eabi/${GBL_DIAGNOSTIC_HOST}-15.2.1-1.1"
        -P "${CMAKE_SOURCE_DIR}/tests/gates/homebrew_rkanoid.cmake")
    set_tests_properties(homebrew.rkanoid.gameplay PROPERTIES TIMEOUT 180)
    gbl_add_test(
      NAME homebrew.rkanoid.phase70-proof
      LABELS core game guest homebrew integration
      COMMAND "${CMAKE_COMMAND}"
        "-DBIN=${CMAKE_BINARY_DIR}"
        "-DMANIFEST=${CMAKE_SOURCE_DIR}/tests/fixtures/manifest.json"
        "-DTOOLCHAIN_ROOT=${GBL_TOOLCHAIN_ROOT_ABSOLUTE}/arm-none-eabi/${GBL_DIAGNOSTIC_HOST}-15.2.1-1.1"
        "-DSTAGE=phase70-proof"
        -P "${CMAKE_SOURCE_DIR}/tests/gates/homebrew_rkanoid.cmake")
    set_tests_properties(homebrew.rkanoid.phase70-proof PROPERTIES TIMEOUT 180)
    gbl_add_test(
      NAME homebrew.rkanoid.phase71-instructions
      LABELS core game guest homebrew integration
      COMMAND "${CMAKE_COMMAND}"
        "-DBIN=${CMAKE_BINARY_DIR}"
        "-DMANIFEST=${CMAKE_SOURCE_DIR}/tests/fixtures/manifest.json"
        "-DTOOLCHAIN_ROOT=${GBL_TOOLCHAIN_ROOT_ABSOLUTE}/arm-none-eabi/${GBL_DIAGNOSTIC_HOST}-15.2.1-1.1"
        "-DSTAGE=phase71-instructions"
        -P "${CMAKE_SOURCE_DIR}/tests/gates/homebrew_rkanoid.cmake")
    set_tests_properties(homebrew.rkanoid.phase71-instructions PROPERTIES TIMEOUT 180)
  endif()
elseif(GBL_LANE STREQUAL "local-timer0")
  include(tests/determinism.cmake)
  gbl_add_test(
    NAME timer0.guest.cli
    LABELS core integration timer
    COMMAND "${CMAKE_COMMAND}"
      "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/timer0_guest.cmake")
elseif(GBL_LANE STREQUAL "local-playable0")
  foreach(case IN ITEMS admission verify control)
    gbl_add_test(
      NAME "playable0_${case}"
      LABELS core integration playable0 local
      COMMAND "${CMAKE_COMMAND}"
        "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
        "-DCASE=${case}"
        "-DGENERATOR=$<TARGET_FILE:gbl_instruction_image>"
        -P "${CMAKE_SOURCE_DIR}/tests/gates/playable0_guest.cmake")
  endforeach()
elseif(GBL_LANE STREQUAL "local-audio")
  gbl_add_test(
    NAME audio.guest.local
    LABELS audio core integration local
    COMMAND "${CMAKE_COMMAND}"
      "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/audio_guest.cmake")
elseif(GBL_LANE STREQUAL "local-libretro")
  if(NOT UNIX)
    message(FATAL_ERROR
      "gamebloke: local-libretro requires POSIX openat/O_NOFOLLOW directory-relative output support")
  endif()
  file(REAL_PATH "${CMAKE_BINARY_DIR}" GBL_LIBRETRO_AUDIO_BINARY_ROOT)
  set(GBL_LIBRETRO_AUDIO_SOURCE
    "${CMAKE_SOURCE_DIR}/tests/fixtures/libretro_audio_diagnostic.c")
  set(GBL_LIBRETRO_AUDIO_MANIFEST
    "${CMAKE_SOURCE_DIR}/tests/fixtures/libretro-audio-manifest.json")
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${GBL_LIBRETRO_AUDIO_SOURCE}" "${GBL_LIBRETRO_AUDIO_MANIFEST}")
  file(SHA256 "${GBL_LIBRETRO_AUDIO_SOURCE}" GBL_LIBRETRO_AUDIO_SOURCE_SHA256)
  set(GBL_LIBRETRO_AUDIO_TOOLCHAIN_IDENTITY
    "${CMAKE_C_COMPILER_ID} ${CMAKE_C_COMPILER_VERSION}; CMake ${CMAKE_VERSION}; C${CMAKE_C_STANDARD} host generator\n")
  string(SHA256 GBL_LIBRETRO_AUDIO_TOOLCHAIN_SHA256
    "${GBL_LIBRETRO_AUDIO_TOOLCHAIN_IDENTITY}")
  set(GBL_LIBRETRO_AUDIO_IMAGE_LEAF
    "libretro-audio-diagnostic-${GBL_LIBRETRO_AUDIO_SOURCE_SHA256}.gba")
  set(GBL_LIBRETRO_AUDIO_TOOLCHAIN_LEAF
    "local-libretro-toolchain-${GBL_LIBRETRO_AUDIO_TOOLCHAIN_SHA256}.txt")
  execute_process(
    COMMAND "${CMAKE_COMMAND}"
      "-DGBL_SOURCE_DIR=${CMAKE_SOURCE_DIR}"
      "-DGBL_BINARY_DIR=${CMAKE_BINARY_DIR}"
      "-DGBL_EXPECTED_BINARY_ROOT=${GBL_LIBRETRO_AUDIO_BINARY_ROOT}"
      "-DGBL_ARTIFACT_LEAF=${GBL_LIBRETRO_AUDIO_IMAGE_LEAF}"
      "-DGBL_TOOLCHAIN_LEAF=${GBL_LIBRETRO_AUDIO_TOOLCHAIN_LEAF}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/libretro_audio_preflight.cmake"
    RESULT_VARIABLE GBL_LIBRETRO_AUDIO_CONFIGURE_PREFLIGHT_RESULT
    OUTPUT_VARIABLE GBL_LIBRETRO_AUDIO_CONFIGURE_PREFLIGHT_OUTPUT
    ERROR_VARIABLE GBL_LIBRETRO_AUDIO_CONFIGURE_PREFLIGHT_ERROR)
  if(NOT "${GBL_LIBRETRO_AUDIO_CONFIGURE_PREFLIGHT_RESULT}" STREQUAL "0")
    message(FATAL_ERROR
      "gamebloke: local-libretro configure preflight failed: ${GBL_LIBRETRO_AUDIO_CONFIGURE_PREFLIGHT_ERROR}${GBL_LIBRETRO_AUDIO_CONFIGURE_PREFLIGHT_OUTPUT}")
  endif()
  file(REMOVE "${CMAKE_BINARY_DIR}/junit.xml")
  file(READ "${GBL_LIBRETRO_AUDIO_MANIFEST}" GBL_LIBRETRO_AUDIO_MANIFEST_TEXT)
  string(JSON GBL_LIBRETRO_AUDIO_MANIFEST_ARTIFACT ERROR_VARIABLE
    GBL_LIBRETRO_AUDIO_MANIFEST_ARTIFACT_ERROR GET
    "${GBL_LIBRETRO_AUDIO_MANIFEST_TEXT}" fixtures 0 build artifact path)
  string(JSON GBL_LIBRETRO_AUDIO_MANIFEST_ARTIFACT_SHA256 ERROR_VARIABLE
    GBL_LIBRETRO_AUDIO_MANIFEST_ARTIFACT_SHA256_ERROR GET
    "${GBL_LIBRETRO_AUDIO_MANIFEST_TEXT}" fixtures 0 build artifact sha256)
  string(LENGTH "${GBL_LIBRETRO_AUDIO_MANIFEST_ARTIFACT_SHA256}"
    GBL_LIBRETRO_AUDIO_MANIFEST_ARTIFACT_SHA256_LENGTH)
  set(GBL_LIBRETRO_AUDIO_EXPECTED_MANIFEST_ARTIFACT
    "generated/fixtures/${GBL_LIBRETRO_AUDIO_IMAGE_LEAF}")
  if(NOT "${GBL_LIBRETRO_AUDIO_MANIFEST_ARTIFACT_ERROR}" STREQUAL "NOTFOUND" OR
     NOT "${GBL_LIBRETRO_AUDIO_MANIFEST_ARTIFACT}" STREQUAL
       "${GBL_LIBRETRO_AUDIO_EXPECTED_MANIFEST_ARTIFACT}" OR
     NOT "${GBL_LIBRETRO_AUDIO_MANIFEST_ARTIFACT_SHA256_ERROR}" STREQUAL
       "NOTFOUND" OR
     NOT GBL_LIBRETRO_AUDIO_MANIFEST_ARTIFACT_SHA256 MATCHES "^[0-9a-f]+$" OR
     NOT GBL_LIBRETRO_AUDIO_MANIFEST_ARTIFACT_SHA256_LENGTH EQUAL 64)
    message(FATAL_ERROR
      "gamebloke: local-libretro manifest must bind the source-addressed image path and SHA-256")
  endif()
  set(GBL_LIBRETRO_AUDIO_IMAGE
    "${CMAKE_BINARY_DIR}/generated/fixtures/${GBL_LIBRETRO_AUDIO_IMAGE_LEAF}")
  set(GBL_LIBRETRO_AUDIO_TOOLCHAIN
    "${CMAKE_BINARY_DIR}/generated/${GBL_LIBRETRO_AUDIO_TOOLCHAIN_LEAF}")
  target_compile_definitions(libretro_frontend_test PRIVATE
    "GBL_LIBRETRO_AUDIO_EXPECTED_SHA256=\"${GBL_LIBRETRO_AUDIO_MANIFEST_ARTIFACT_SHA256}\"")
  add_executable(gbl_libretro_audio_generator
    "${GBL_LIBRETRO_AUDIO_SOURCE}")
  target_link_libraries(gbl_libretro_audio_generator PRIVATE gbl_warnings)
  target_compile_definitions(gbl_libretro_audio_generator PRIVATE
    "GBL_LIBRETRO_AUDIO_OUTPUT_DIR=\"${CMAKE_BINARY_DIR}/generated/fixtures\"")
  target_compile_definitions(gbl_libretro_audio_generator PRIVATE
    "GBL_LIBRETRO_AUDIO_BINARY_ROOT=\"${GBL_LIBRETRO_AUDIO_BINARY_ROOT}\""
    "GBL_LIBRETRO_AUDIO_CMAKE_COMMAND=\"${CMAKE_COMMAND}\""
    "GBL_LIBRETRO_AUDIO_SOURCE_ROOT=\"${CMAKE_SOURCE_DIR}\""
    "GBL_LIBRETRO_AUDIO_PREFLIGHT_SCRIPT=\"${CMAKE_SOURCE_DIR}/tests/gates/libretro_audio_preflight.cmake\""
    "GBL_LIBRETRO_AUDIO_COMPILER_ID=\"${CMAKE_C_COMPILER_ID}\""
    "GBL_LIBRETRO_AUDIO_COMPILER_VERSION=\"${CMAKE_C_COMPILER_VERSION}\""
    "GBL_LIBRETRO_AUDIO_CMAKE_VERSION=\"${CMAKE_VERSION}\""
    "GBL_LIBRETRO_AUDIO_C_STANDARD=${CMAKE_C_STANDARD}"
    "GBL_LIBRETRO_AUDIO_IMAGE_LEAF=\"${GBL_LIBRETRO_AUDIO_IMAGE_LEAF}\""
    "GBL_LIBRETRO_AUDIO_TOOLCHAIN_LEAF=\"${GBL_LIBRETRO_AUDIO_TOOLCHAIN_LEAF}\"")
  set(GBL_LIBRETRO_AUDIO_PREFLIGHT
    "${CMAKE_SOURCE_DIR}/tests/gates/libretro_audio_preflight.cmake")
  add_custom_command(
    OUTPUT "${GBL_LIBRETRO_AUDIO_IMAGE}" "${GBL_LIBRETRO_AUDIO_TOOLCHAIN}"
    COMMAND "${CMAKE_COMMAND}"
      "-DGBL_SOURCE_DIR=${CMAKE_SOURCE_DIR}"
      "-DGBL_BINARY_DIR=${CMAKE_BINARY_DIR}"
      "-DGBL_EXPECTED_BINARY_ROOT=${GBL_LIBRETRO_AUDIO_BINARY_ROOT}"
      "-DGBL_ARTIFACT_LEAF=${GBL_LIBRETRO_AUDIO_IMAGE_LEAF}"
      "-DGBL_TOOLCHAIN_LEAF=${GBL_LIBRETRO_AUDIO_TOOLCHAIN_LEAF}"
      -P "${GBL_LIBRETRO_AUDIO_PREFLIGHT}"
    COMMAND "$<TARGET_FILE:gbl_libretro_audio_generator>"
      "${CMAKE_BINARY_DIR}/generated/fixtures"
      "${GBL_LIBRETRO_AUDIO_IMAGE_LEAF}"
      "${GBL_LIBRETRO_AUDIO_TOOLCHAIN_LEAF}"
    DEPENDS gbl_libretro_audio_generator
      "${GBL_LIBRETRO_AUDIO_SOURCE}"
      tests/fixtures/libretro-audio-manifest.json
      "${GBL_LIBRETRO_AUDIO_PREFLIGHT}"
    COMMENT "Generating the local BIOS-free Libretro diagnostic under the build tree"
    VERBATIM)
  add_custom_target(gbl_libretro_audio_image
    DEPENDS "${GBL_LIBRETRO_AUDIO_IMAGE}" "${GBL_LIBRETRO_AUDIO_TOOLCHAIN}")
  # Run provenance on every build instead of touching a persistent stamp path.
  add_custom_target(gbl_libretro_audio_provenance
    COMMAND "${CMAKE_COMMAND}"
      "-DGBL_SOURCE_DIR=${CMAKE_SOURCE_DIR}"
      "-DGBL_BINARY_DIR=${CMAKE_BINARY_DIR}"
      "-DGBL_EXPECTED_BINARY_ROOT=${GBL_LIBRETRO_AUDIO_BINARY_ROOT}"
      "-DGBL_GENERATOR=$<TARGET_FILE:gbl_libretro_audio_generator>"
      "-DGBL_COMPILER_ID=${CMAKE_C_COMPILER_ID}"
      "-DGBL_COMPILER_VERSION=${CMAKE_C_COMPILER_VERSION}"
      "-DGBL_CMAKE_VERSION=${CMAKE_VERSION}"
      "-DGBL_C_STANDARD=${CMAKE_C_STANDARD}"
      "-DGBL_ARTIFACT_LEAF=${GBL_LIBRETRO_AUDIO_IMAGE_LEAF}"
      "-DGBL_TOOLCHAIN_LEAF=${GBL_LIBRETRO_AUDIO_TOOLCHAIN_LEAF}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/libretro_audio_fixture.cmake"
    DEPENDS "${GBL_LIBRETRO_AUDIO_IMAGE}" "${GBL_LIBRETRO_AUDIO_TOOLCHAIN}"
      gbl_libretro_audio_generator
      tests/fixtures/libretro_audio_diagnostic.c
      tests/fixtures/libretro-audio-NOTICE.md
      tests/fixtures/libretro-audio-manifest.json
      tests/gates/libretro_audio_preflight.cmake
      tests/gates/libretro_audio_fixture.cmake
    COMMENT "Verifying local Libretro fixture rights and provenance"
    VERBATIM)
  add_dependencies(gbl_libretro_audio_provenance gbl_libretro_audio_image)
  add_dependencies(libretro_frontend_test gbl_libretro_audio_provenance)
  gbl_add_test(
    NAME libretro.frontend.audio
    LABELS audio core integration libretro local
    COMMAND "${CMAKE_COMMAND}"
      "-DMODE=audio"
      "-DBIN=${CMAKE_BINARY_DIR}"
      "-DCONFIG=$<CONFIG>"
      "-DBUILD_MODULE=$<TARGET_FILE:gamebloke_libretro>"
      "-DMETADATA_SOURCE=${CMAKE_SOURCE_DIR}/adapters/libretro/gamebloke_libretro.info"
      "-DCONSUMER=$<TARGET_FILE:libretro_frontend_test>"
      "-DIMAGE=${GBL_LIBRETRO_AUDIO_IMAGE}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/libretro_relocated_consumer.cmake")
  set_tests_properties(libretro.frontend.audio PROPERTIES
    TIMEOUT 90
    RESOURCE_LOCK gamebloke_libretro_install)
  gbl_add_test(
    NAME libretro.frontend.relocated_artifacts
    LABELS control core integration libretro local
    COMMAND "${CMAKE_COMMAND}"
      "-DMODE=artifact-controls"
      "-DBIN=${CMAKE_BINARY_DIR}"
      "-DCONFIG=$<CONFIG>"
      "-DBUILD_MODULE=$<TARGET_FILE:gamebloke_libretro>"
      "-DMETADATA_SOURCE=${CMAKE_SOURCE_DIR}/adapters/libretro/gamebloke_libretro.info"
      "-DCONSUMER=$<TARGET_FILE:libretro_frontend_test>"
      "-DIMAGE=${GBL_LIBRETRO_AUDIO_IMAGE}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/libretro_relocated_consumer.cmake")
  set_tests_properties(libretro.frontend.relocated_artifacts PROPERTIES
    RESOURCE_LOCK gamebloke_libretro_install)
  gbl_add_test(
    NAME libretro.frontend.duplicate
    LABELS core integration libretro local
    COMMAND "$<TARGET_FILE:libretro_frontend_test>" duplicate
      "$<TARGET_FILE:gamebloke_libretro>" "${GBL_LIBRETRO_AUDIO_IMAGE}")
endif()

if(GBL_LANE STREQUAL "ci")
  include(tests/harness.cmake)
endif()
if(GBL_LANE STREQUAL "asan")
  include(tests/sanitizer.cmake)
endif()
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "hygiene")
  include(tests/gates.cmake)
  include(tests/ci_gates.cmake)
endif()
if(GBL_LANE STREQUAL "diagnostics")
  if(GBL_DIAGNOSTIC_STAGE STREQUAL "admitted")
    add_dependencies(gbl_fixture_indexes gbl_diagnostics)
  endif()
  include(tests/toolchain.cmake)
endif()
if(GBL_LANE MATCHES "^(ci|asan|diagnostics)$")
  include(tests/diagnostics.cmake)
endif()

# A CTest fixture makes the exact cheap time boundary set a prerequisite of
# every longer timer/guest and CPU/runner/determinism test. CTest still runs
# those tests in parallel after all five setup checks succeed.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "asan")
  set(gbl_phase7_fast_setup_tests
    time.events.order
    time.events.boundary
    time.events.refusal
    timer0.model.boundary
    phase7.selection.control)
  foreach(test_name IN LISTS gbl_phase7_fast_setup_tests)
    set_tests_properties("${test_name}" PROPERTIES
      FIXTURES_SETUP phase7_fast)
  endforeach()

  get_property(gbl_registered_tests DIRECTORY PROPERTY TESTS)
  foreach(test_name IN LISTS gbl_registered_tests)
    if(test_name IN_LIST gbl_phase7_fast_setup_tests)
      continue()
    endif()
    if(test_name MATCHES "^(cpu|runner|determinism|timer|timer0)[.]"
        OR test_name MATCHES "^time[.]events[.]"
        OR test_name STREQUAL "bus.timing"
        OR test_name MATCHES "^bus[.]time_authority[.]"
        OR test_name STREQUAL "phase7.order")
      set_property(TEST "${test_name}" APPEND PROPERTY
        FIXTURES_REQUIRED phase7_fast)
    endif()
  endforeach()
endif()

# The Phase 8 exact boundary set is a second staged prerequisite for longer
# IRQ/input/HALT, runner, determinism, and profile-policy checks. Its setup
# tests retain their Phase 7 prerequisite, while Phase 7 setup tests remain
# independent of Phase 8.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "asan")
  set(gbl_phase8_fast_setup_tests
    cpu.irq.boundary
    keypad.timeline
    keypad.refusal
    time.halt.boundary
    phase8.selection.control)
  foreach(test_name IN LISTS gbl_phase8_fast_setup_tests)
    set_tests_properties("${test_name}" PROPERTIES
      FIXTURES_SETUP phase8_fast)
  endforeach()

  get_property(gbl_registered_tests DIRECTORY PROPERTY TESTS)
  foreach(test_name IN LISTS gbl_registered_tests)
    if(test_name IN_LIST gbl_phase8_fast_setup_tests)
      continue()
    endif()
    if(test_name MATCHES "^(cpu[.](irq[.]refusal|power[.]boundary)|bus[.](irq|keypad)[.]registers|keypad[.]condition|time[.]halt[.]refusal|runner[.](input[.]cli|unit|result_contract)|determinism[.]phase8([.]controls)?|phase8[.](order|policy))$")
      set_property(TEST "${test_name}" APPEND PROPERTY
        FIXTURES_REQUIRED phase8_fast)
    endif()
  endforeach()
endif()

# The Phase 9 exact WAITCNT/DMA policy checks gate all longer Phase 9 CPU,
# DMA, result, and determinism cases. Keep the earlier Phase 7/8 fixture graph
# intact; this adds a third causal prerequisite without repeating its setup.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "asan")
  set(gbl_phase9_fast_setup_tests
    phase9.policy
    phase9.dispute
    bus.waitcnt.matrix
    bus.waitcnt.boundary
    dma.registers
    dma.events
    phase9.selection.control)
  foreach(test_name IN LISTS gbl_phase9_fast_setup_tests)
    set_tests_properties("${test_name}" PROPERTIES
      FIXTURES_SETUP phase9_fast)
  endforeach()

  get_property(gbl_registered_tests DIRECTORY PROPERTY TESTS)
  foreach(test_name IN LISTS gbl_registered_tests)
    if(test_name IN_LIST gbl_phase9_fast_setup_tests)
      continue()
    endif()
    if(test_name MATCHES "^(bus[.]waitcnt[.].*|cpu[.]dma[.].*|cpu[.]waitcnt|dma[.].*|phase9[.].*|determinism[.]phase9([.]controls)?|result[.](nc|pos)[.]phase9)$")
      set_property(TEST "${test_name}" APPEND PROPERTY
        FIXTURES_REQUIRED phase9_fast)
    endif()
  endforeach()
endif()

# The exact Phase 10 PPU baseline gates longer PPU, CPU/DMA trigger, runner,
# result, and synthetic replay checks. Keep setup tests independent of their
# own fixture and preserve the earlier Phase 7/8/9 prerequisite chain.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "asan")
  set(gbl_phase10_fast_setup_tests
    phase10.policy
    phase10.policy.control
    ppu.boundary
    ppu.registers
    ppu.refusal
    phase10.selection.control)
  foreach(test_name IN LISTS gbl_phase10_fast_setup_tests)
    set_tests_properties("${test_name}" PROPERTIES
      FIXTURES_SETUP phase10_fast)
  endforeach()

  get_property(gbl_registered_tests DIRECTORY PROPERTY TESTS)
  foreach(test_name IN LISTS gbl_registered_tests)
    if(test_name IN_LIST gbl_phase10_fast_setup_tests)
      continue()
    endif()
    if(test_name MATCHES "^(ppu[.](tracer|latch|frame|controls)|cpu[.]ppu[.].*|dma[.]ppu[.].*|runner[.]ppu[.].*|phase10[.](cli([.]control)?|selection[.](verify|order))|determinism[.]phase10([.]controls)?|result[.](nc|pos)[.]phase10)$")
      set_property(TEST "${test_name}" APPEND PROPERTY
        FIXTURES_REQUIRED phase10_fast)
    endif()
  endforeach()
endif()

# Phase 11 cheap sampled-row and profile checks gate the affected CPU/DMA,
# runner, result, and deterministic replay integration tests. Reused Phase 10
# setup tests keep their existing ownership while also setting phase11_fast.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "asan")
  set(gbl_phase11_fast_setup_tests
    ppu.latch
    ppu.registers
    ppu.refusal
    phase11.selection.control)
  if(GBL_LANE STREQUAL "ci")
    list(APPEND gbl_phase11_fast_setup_tests
      profile.lint
      profile.nc.ppu_policy)
  endif()
  foreach(test_name IN LISTS gbl_phase11_fast_setup_tests)
    set_property(TEST "${test_name}" APPEND PROPERTY
      FIXTURES_SETUP phase11_fast)
  endforeach()

  get_property(gbl_registered_tests DIRECTORY PROPERTY TESTS)
  foreach(test_name IN LISTS gbl_registered_tests)
    if(test_name IN_LIST gbl_phase11_fast_setup_tests)
      continue()
    endif()
    if(test_name MATCHES "^(cpu[.]ppu[.].*|dma[.]ppu[.].*|runner[.]ppu[.].*|ppu[.](tracer|frame|controls)|result[.](nc|pos)[.]phase10|determinism[.]phase10([.]controls)?|phase11[.]selection[.](verify|order))$")
      set_property(TEST "${test_name}" APPEND PROPERTY
        FIXTURES_REQUIRED phase11_fast)
    endif()
  endforeach()
endif()

# Phase 12 background sampling checks gate the next integration slice while
# keeping the established Phase 7–11 fixture chain intact. Reuse the bounded
# tracer/refusal prefix and select profile checks only in CI.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "asan")
  set(gbl_phase12_fast_setup_tests
    ppu.tracer
    ppu.bg.tracer
    ppu.bg.text
    ppu.bg.affine
    ppu.bg.bitmap
    ppu.bg.controls
    ppu.refusal
    phase12.selection.control)
  if(GBL_LANE STREQUAL "ci")
    list(APPEND gbl_phase12_fast_setup_tests
      profile.lint
      profile.nc.ppu_policy)
  endif()
  foreach(test_name IN LISTS gbl_phase12_fast_setup_tests)
    set_property(TEST "${test_name}" APPEND PROPERTY
      FIXTURES_SETUP phase12_fast)
  endforeach()

  get_property(gbl_registered_tests DIRECTORY PROPERTY TESTS)
  foreach(test_name IN LISTS gbl_registered_tests)
    if(test_name IN_LIST gbl_phase12_fast_setup_tests)
      continue()
    endif()
    if(test_name MATCHES "^(ppu[.]bg[.].*|ppu[.](frame|controls)|cpu[.]ppu[.].*|dma[.]ppu[.].*|runner[.]ppu[.].*|phase12[.]selection[.](verify|order)|determinism[.]phase10([.]controls)?|result[.](nc|pos)[.]phase10)$")
      set_property(TEST "${test_name}" APPEND PROPERTY
        FIXTURES_REQUIRED phase12_fast)
    endif()
  endforeach()
endif()

# Phase 13 OBJ and composition checks gate only their own verification graph.
# Keep Phase 7–12 selectors outside this prerequisite so predecessor helpers
# do not inherit or duplicate the new setup closure.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "asan")
  set(gbl_phase13_fast_setup_tests
    ppu.obj.tracer
    ppu.obj.regular
    ppu.obj.affine
    ppu.obj.budget
    ppu.obj.boundary
    ppu.obj.controls
    ppu.composition
    ppu.refusal
    determinism.phase13
    determinism.phase13.controls
    phase13.selection.control)
  if(GBL_LANE STREQUAL "ci")
    list(APPEND gbl_phase13_fast_setup_tests
      profile.lint
      profile.nc.ppu_policy)
  endif()
  foreach(test_name IN LISTS gbl_phase13_fast_setup_tests)
    set_property(TEST "${test_name}" APPEND PROPERTY
      FIXTURES_SETUP phase13_fast)
  endforeach()
  foreach(test_name IN ITEMS phase13.selection.verify phase13.selection.order)
    set_property(TEST "${test_name}" APPEND PROPERTY
      FIXTURES_REQUIRED phase13_fast)
  endforeach()
endif()

# Phase 14's exact display-effects manifest is the cheap prerequisite for
# longer CPU/DMA/runner/result PPU consumers. The Phase 14 helper runs this
# setup explicitly before its single inherited closure.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "asan")
  set(gbl_phase14_fast_setup_tests
    ppu.effects.tracer
    ppu.blank
    ppu.window.rect
    ppu.window.obj
    ppu.effects.alpha
    ppu.effects.brightness
    ppu.mosaic.bg
    ppu.mosaic.obj
    ppu.effects.boundary
    ppu.effects.controls
    determinism.phase14
    determinism.phase14.controls
    phase14.selection.control)
  foreach(test_name IN LISTS gbl_phase14_fast_setup_tests)
    set_property(TEST "${test_name}" APPEND PROPERTY
      FIXTURES_SETUP phase14_fast)
  endforeach()
  foreach(test_name IN ITEMS phase14.selection.verify phase14.selection.order)
    set_property(TEST "${test_name}" APPEND PROPERTY
      FIXTURES_REQUIRED phase14_fast)
  endforeach()

  get_property(gbl_registered_tests DIRECTORY PROPERTY TESTS)
  foreach(test_name IN LISTS gbl_registered_tests)
    if(test_name IN_LIST gbl_phase14_fast_setup_tests)
      continue()
    endif()
    if(test_name MATCHES
        "^(cpu[.]ppu[.].*|dma[.]ppu[.].*|runner[.]ppu[.].*|result[.](nc|pos)[.]phase10|phase10[.]cli([.]control)?)$")
      set_property(TEST "${test_name}" APPEND PROPERTY
        FIXTURES_REQUIRED phase14_fast)
    endif()
  endforeach()
endif()

# Phase 15's access/production selectors receive a cheap, acyclic gate before
# longer CPU/DMA/runner PPU checks. Keep only the three selector gates in the
# setup fixture; every earlier-phase prerequisite remains appended as before.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "asan")
  set(gbl_phase15_fast_setup_tests
    phase15.selection.verify
    phase15.selection.control
    phase15.selection.order)
  foreach(test_name IN LISTS gbl_phase15_fast_setup_tests)
    set_property(TEST "${test_name}" APPEND PROPERTY
      FIXTURES_SETUP phase15_fast)
  endforeach()

  get_property(gbl_registered_tests DIRECTORY PROPERTY TESTS)
  foreach(test_name IN LISTS gbl_registered_tests)
    if(test_name IN_LIST gbl_phase15_fast_setup_tests)
      continue()
    endif()
    if(test_name MATCHES "^(cpu[.]ppu[.].*|dma[.]ppu[.].*|runner[.]ppu[.].*)$")
      set_property(TEST "${test_name}" APPEND PROPERTY
        FIXTURES_REQUIRED phase15_fast)
    endif()
  endforeach()
endif()
