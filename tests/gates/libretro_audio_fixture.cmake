cmake_minimum_required(VERSION 3.25)

foreach(required IN ITEMS GBL_SOURCE_DIR GBL_BINARY_DIR
                          GBL_EXPECTED_BINARY_ROOT GBL_GENERATOR
                          GBL_COMPILER_ID GBL_COMPILER_VERSION
                          GBL_CMAKE_VERSION GBL_C_STANDARD
                          GBL_ARTIFACT_LEAF GBL_TOOLCHAIN_LEAF)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "libretro-audio-fixture: missing ${required}")
  endif()
endforeach()
if(NOT EXISTS "${GBL_GENERATOR}")
  message(FATAL_ERROR "libretro-audio-fixture: missing generator")
endif()

# Revalidate the exact configure-time root the generator opens before this
# always-run provenance target performs any fixture controls or scratch work.
execute_process(
  COMMAND "${CMAKE_COMMAND}"
    "-DGBL_SOURCE_DIR=${GBL_SOURCE_DIR}"
    "-DGBL_BINARY_DIR=${GBL_BINARY_DIR}"
    "-DGBL_EXPECTED_BINARY_ROOT=${GBL_EXPECTED_BINARY_ROOT}"
    "-DGBL_ARTIFACT_LEAF=${GBL_ARTIFACT_LEAF}"
    "-DGBL_TOOLCHAIN_LEAF=${GBL_TOOLCHAIN_LEAF}"
    -P "${GBL_SOURCE_DIR}/tests/gates/libretro_audio_preflight.cmake"
  RESULT_VARIABLE preflight_result
  OUTPUT_VARIABLE preflight_output
  ERROR_VARIABLE preflight_error)
if(NOT "${preflight_result}" STREQUAL "0")
  message(FATAL_ERROR
    "libretro-audio-fixture: build-root preflight failed: ${preflight_error}${preflight_output}")
endif()

set(source "${GBL_SOURCE_DIR}/tests/fixtures/libretro_audio_diagnostic.c")
set(notice "${GBL_SOURCE_DIR}/tests/fixtures/libretro-audio-NOTICE.md")
set(manifest "${GBL_SOURCE_DIR}/tests/fixtures/libretro-audio-manifest.json")
file(SHA256 "${source}" actual_source_sha)
set(expected_artifact_leaf "libretro-audio-diagnostic-${actual_source_sha}.gba")
set(expected_toolchain
  "${GBL_COMPILER_ID} ${GBL_COMPILER_VERSION}; CMake ${GBL_CMAKE_VERSION}; C${GBL_C_STANDARD} host generator\n")
string(SHA256 expected_toolchain_sha "${expected_toolchain}")
set(expected_toolchain_leaf "local-libretro-toolchain-${expected_toolchain_sha}.txt")
if(NOT "${GBL_ARTIFACT_LEAF}" STREQUAL "${expected_artifact_leaf}" OR
   NOT "${GBL_TOOLCHAIN_LEAF}" STREQUAL "${expected_toolchain_leaf}")
  message(FATAL_ERROR
    "libretro-audio-fixture: output names do not match source/toolchain identities")
endif()
set(generated_dir "${GBL_BINARY_DIR}/generated")
set(output_dir "${generated_dir}/fixtures")
set(artifact "${output_dir}/${GBL_ARTIFACT_LEAF}")
set(toolchain "${generated_dir}/${GBL_TOOLCHAIN_LEAF}")

foreach(path IN ITEMS "${source}" "${notice}" "${manifest}" "${artifact}"
                      "${toolchain}")
  if(NOT EXISTS "${path}")
    message(FATAL_ERROR "libretro-audio-fixture: missing required file")
  endif()
endforeach()

foreach(directory IN ITEMS "${GBL_BINARY_DIR}/generated"
                           "${GBL_BINARY_DIR}/generated/fixtures")
  if(IS_SYMLINK "${directory}")
    message(FATAL_ERROR
      "libretro-audio-fixture: generated output directory is a symlink")
  endif()
endforeach()
if(IS_SYMLINK "${artifact}")
  message(FATAL_ERROR "libretro-audio-fixture: generated image is a symlink")
endif()
if(IS_SYMLINK "${toolchain}")
  message(FATAL_ERROR "libretro-audio-fixture: toolchain record is a symlink")
endif()

file(REAL_PATH "${GBL_BINARY_DIR}" binary_real)
file(REAL_PATH "${artifact}" artifact_real)
cmake_path(IS_PREFIX binary_real "${artifact_real}" NORMALIZE inside_build)
file(REAL_PATH "${toolchain}" toolchain_real)
cmake_path(IS_PREFIX binary_real "${toolchain_real}" NORMALIZE toolchain_inside_build)
if(NOT inside_build OR NOT toolchain_inside_build)
  message(FATAL_ERROR "libretro-audio-fixture: image escaped the local build tree")
endif()
foreach(path IN ITEMS "${GBL_BINARY_DIR}" "${artifact}" "${toolchain}")
  execute_process(
    COMMAND git check-ignore -q -- "${path}"
    WORKING_DIRECTORY "${GBL_SOURCE_DIR}"
    RESULT_VARIABLE ignored_result
    ERROR_QUIET)
  if(NOT "${ignored_result}" STREQUAL "0")
    message(FATAL_ERROR
      "libretro-audio-fixture: build tree and generated outputs must be ignored and untracked")
  endif()
endforeach()
file(RELATIVE_PATH artifact_relative "${GBL_SOURCE_DIR}" "${artifact}")
execute_process(
  COMMAND git ls-files --error-unmatch -- "${artifact_relative}"
  WORKING_DIRECTORY "${GBL_SOURCE_DIR}"
  RESULT_VARIABLE tracked_result
  OUTPUT_QUIET ERROR_QUIET)
if("${tracked_result}" STREQUAL "0")
  message(FATAL_ERROR
    "libretro-audio-fixture: generated image path is already tracked")
elseif(NOT "${tracked_result}" STREQUAL "1")
  message(FATAL_ERROR
    "libretro-audio-fixture: could not verify image tracking state")
endif()

string(RANDOM LENGTH 16 ALPHABET 0123456789abcdef generator_probe_id)
set(generator_probe_directory
  "${GBL_BINARY_DIR}/generated/libretro-audio-generator-control-${generator_probe_id}")
if(EXISTS "${generator_probe_directory}" OR
   IS_SYMLINK "${generator_probe_directory}")
  message(FATAL_ERROR
    "libretro-audio-fixture: alternate generator path already exists")
endif()
execute_process(
  COMMAND "${GBL_GENERATOR}" "${generator_probe_directory}"
    "${GBL_ARTIFACT_LEAF}" "${GBL_TOOLCHAIN_LEAF}"
  RESULT_VARIABLE generator_probe_result
  OUTPUT_QUIET ERROR_QUIET)
if("${generator_probe_result}" STREQUAL "0")
  message(FATAL_ERROR
    "libretro-audio-fixture: generator accepted an uncompiled output directory")
endif()
if(EXISTS "${generator_probe_directory}" OR
   IS_SYMLINK "${generator_probe_directory}")
  message(FATAL_ERROR
    "libretro-audio-fixture: alternate generator path appeared during the control")
endif()

# Keep filesystem mutations inside the descriptor-relative POSIX generator.
# The generator creates, checks, and cleans its canaries through retained file
# and directory handles; this gate only invokes that control and checks status.
execute_process(
  COMMAND "${GBL_GENERATOR}" --symlink-controls
  RESULT_VARIABLE symlink_controls_result
  OUTPUT_QUIET ERROR_QUIET)
if(NOT "${symlink_controls_result}" STREQUAL "0")
  message(FATAL_ERROR
    "libretro-audio-fixture: generator symlink controls failed")
endif()

message(STATUS
  "libretro-audio-fixture: generator and preflight symlink controls passed")

file(READ "${GBL_SOURCE_DIR}/adapters/libretro/gamebloke_libretro.info"
  libretro_core_info)
foreach(core_claim IN ITEMS
    "savestate = \"true\""
    "savestate_features = \"basic\""
    "libretro_saves = \"false\""
    "deterministic software audio output"
    "Basic agb-hle checkpoints require the same core build and exact cartridge."
    "Persistent cartridge saves are unsupported.")
  string(FIND "${libretro_core_info}" "${core_claim}" core_claim_position)
  if(core_claim_position EQUAL -1)
    message(FATAL_ERROR
      "libretro-audio-fixture: core metadata omits a verified audio/save claim")
  endif()
endforeach()

file(SIZE "${artifact}" artifact_size)
if(NOT artifact_size EQUAL 1024)
  message(FATAL_ERROR "libretro-audio-fixture: image size differs from its source recipe")
endif()
file(READ "${manifest}" manifest_text)
string(JSON schema ERROR_VARIABLE schema_error GET "${manifest_text}" schema)
string(JSON fixture_count ERROR_VARIABLE fixture_error LENGTH
  "${manifest_text}" fixtures)
if(NOT "${schema_error}" STREQUAL "NOTFOUND" OR
   NOT schema STREQUAL "gamebloke.manifest/1" OR
   NOT "${fixture_error}" STREQUAL "NOTFOUND" OR
   NOT fixture_count EQUAL 1)
  message(FATAL_ERROR "libretro-audio-fixture: invalid manifest shape")
endif()
string(JSON fixture GET "${manifest_text}" fixtures 0)
string(JSON fixture_id GET "${fixture}" id)
string(JSON source_path GET "${fixture}" source path)
string(JSON source_revision GET "${fixture}" source revision)
string(JSON license_id GET "${fixture}" license spdx)
string(JSON redistributable GET "${fixture}" license redistributable)
string(JSON notice_path GET "${fixture}" license notices 0)
string(JSON recipe GET "${fixture}" build recipe)
string(JSON toolchain_identity GET "${fixture}" build toolchain identity)
string(JSON artifact_path GET "${fixture}" build artifact path)
string(JSON recorded_artifact_sha GET "${fixture}" build artifact sha256)
set(expected_artifact_path "generated/fixtures/${expected_artifact_leaf}")
string(JSON bios_requirement GET "${fixture}" bios_requirement)
string(JSON use_count LENGTH "${fixture}" permitted_use)
if(NOT fixture_id STREQUAL "libretro-audio-diagnostic" OR
   NOT source_path STREQUAL "tests/fixtures/libretro_audio_diagnostic.c" OR
   NOT license_id STREQUAL
       "LicenseRef-Gamebloke-Libretro-Diagnostic-Local-Use" OR
   NOT redistributable STREQUAL "no" OR
   NOT notice_path STREQUAL "tests/fixtures/libretro-audio-NOTICE.md" OR
   "${recipe}" STREQUAL "" OR "${toolchain_identity}" STREQUAL "" OR
   NOT artifact_path STREQUAL expected_artifact_path OR
   NOT bios_requirement STREQUAL "none" OR NOT use_count EQUAL 1)
  message(FATAL_ERROR "libretro-audio-fixture: rights or provenance fields differ")
endif()
string(JSON permitted_use GET "${fixture}" permitted_use 0)
if(NOT permitted_use STREQUAL "local-only")
  message(FATAL_ERROR "libretro-audio-fixture: fixture is not local-only")
endif()
file(READ "${notice}" notice_text)
string(FIND "${notice_text}" "public_ci=false" public_ci_position)
string(FIND "${notice_text}" "upload=false" upload_position)
string(FIND "${notice_text}" "package=false" package_position)
string(FIND "${notice_text}" "redistribution=false" redistribution_position)
if(public_ci_position EQUAL -1 OR upload_position EQUAL -1 OR
   package_position EQUAL -1 OR redistribution_position EQUAL -1)
  message(FATAL_ERROR "libretro-audio-fixture: notice omits a required usage limit")
endif()
file(SHA256 "${artifact}" actual_artifact_sha)
if(NOT "${source_revision}" STREQUAL "sha256:${actual_source_sha}" OR
   NOT "${recorded_artifact_sha}" STREQUAL "${actual_artifact_sha}")
  message(FATAL_ERROR "libretro-audio-fixture: recorded digest does not match bytes")
endif()
file(READ "${toolchain}" toolchain_text)
string(LENGTH "${expected_toolchain}" expected_toolchain_size)
file(SIZE "${toolchain}" toolchain_size)
if(NOT toolchain_size EQUAL expected_toolchain_size OR
   NOT "${toolchain_text}" STREQUAL "${expected_toolchain}")
  message(FATAL_ERROR
    "libretro-audio-fixture: toolchain record differs from configured compiler/CMake identity")
endif()

message(STATUS "libretro-audio-fixture: local-only provenance and build containment verified")
