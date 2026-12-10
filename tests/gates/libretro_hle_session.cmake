cmake_minimum_required(VERSION 3.25)

# ci-lane HLE Libretro session gate. Runs the built module through the
# libretro_hle_session consumer against owned synthetic fixtures, judges the
# gamebloke.libretro-hle-session/1 report, and proves each judge rule can fail
# through explicit report mutations. No ARM toolchain, network, or scratch
# directory is involved.

get_filename_component(repo "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
include("${CMAKE_CURRENT_LIST_DIR}/libretro_hle_session_oracle.cmake")

set(stage admission)
set(checks_remaining admission hle-pass controls)

function(session_fail reason)
  list(REMOVE_ITEM checks_remaining "${stage}")
  list(JOIN checks_remaining "," not_run)
  message(STATUS "hle-libretro-session: session_passes=0 stage=${stage} checks_not_run=${not_run}")
  message(FATAL_ERROR "hle-libretro-session: ${stage}: ${reason}")
endfunction()

foreach(required IN ITEMS SRC BIN MODULE CONSUMER FIXTURES)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    session_fail("missing ${required}")
  endif()
endforeach()
foreach(artifact IN ITEMS MODULE CONSUMER)
  if(NOT EXISTS "${${artifact}}" OR IS_DIRECTORY "${${artifact}}")
    session_fail("${artifact}-missing")
  endif()
endforeach()
if(NOT IS_DIRECTORY "${FIXTURES}")
  session_fail("fixtures-missing")
endif()
message(STATUS "hle-libretro-session: admission=passed")
list(REMOVE_ITEM checks_remaining admission)

# Run the consumer once in its own process and return the report text. Extra
# consumer arguments pass through ARGN. Report text is read only via
# string(JSON ... ERROR_VARIABLE).
function(session_run out label rom runs)
  if(NOT EXISTS "${FIXTURES}/${rom}" OR IS_DIRECTORY "${FIXTURES}/${rom}")
    session_fail("fixture-missing: ${rom}")
  endif()
  file(SHA256 "${FIXTURES}/${rom}" rom_sha)
  execute_process(
    COMMAND "${CONSUMER}" --module "${MODULE}" --rom "${FIXTURES}/${rom}"
      --expect-sha "${rom_sha}" --runs "${runs}" --label "${label}" ${ARGN}
    RESULT_VARIABLE run_result OUTPUT_VARIABLE run_text ERROR_VARIABLE run_error
    TIMEOUT 30)
  if(NOT "${run_result}" STREQUAL "0")
    session_fail("consumer-refused: ${label} ${run_result} ${run_error}")
  endif()
  string(JSON run_schema ERROR_VARIABLE schema_error GET "${run_text}"
    schema_version)
  if(NOT schema_error STREQUAL "NOTFOUND" OR
     NOT run_schema STREQUAL HLE_SESSION_SCHEMA)
    session_fail("report-malformed: ${label}")
  endif()
  set(${out} "${run_text}" PARENT_SCOPE)
  set(${out}_sha "${rom_sha}" PARENT_SCOPE)
endfunction()

# Add one expectation key; value_json is already JSON text.
function(session_expect out json key value_json)
  string(JSON result SET "${json}" "${key}" "${value_json}")
  set(${out} "${result}" PARENT_SCOPE)
endfunction()

function(session_require_pass name report expectations)
  session_judge(verdict "${report}" "${expectations}")
  if(NOT verdict STREQUAL "PASS")
    session_fail("${name}: ${verdict}")
  endif()
  message(STATUS "hle-libretro-session: ${name}=PASS")
endfunction()

function(session_require_fail name report expectations reason)
  session_judge(verdict "${report}" "${expectations}")
  if(verdict STREQUAL "PASS")
    session_fail("negative-control-unexpectedly-passed: ${name}")
  endif()
  if(NOT verdict STREQUAL "FAIL ${reason}")
    session_fail("negative-control-wrong-reason: ${name} got '${verdict}'")
  endif()
  message(STATUS "hle-libretro-session: negative_control=${name} failed-as-expected=${reason}")
endfunction()

# --- hle-pass ----------------------------------------------------------------
set(stage hle-pass)
session_run(pass_report hle-pass owned-hle-cpuset.gba 4 --option agb-hle)
set(pass_expect "{}")
session_expect(pass_expect "${pass_expect}" fixture_sha "\"${pass_report_sha}\"")
session_expect(pass_expect "${pass_expect}" registration "\"v2\"")
session_expect(pass_expect "${pass_expect}" default_value "\"none\"")
session_expect(pass_expect "${pass_expect}" values "[\"none\",\"agb-hle\"]")
session_expect(pass_expect "${pass_expect}" load_accepted true)
session_expect(pass_expect "${pass_expect}" mask "\"0x0000003f\"")
session_expect(pass_expect "${pass_expect}" boot_state "\"applied\"")
session_expect(pass_expect "${pass_expect}" runs 4)
session_expect(pass_expect "${pass_expect}" all_fresh true)
session_expect(pass_expect "${pass_expect}" mailbox_present true)
session_expect(pass_expect "${pass_expect}" mailbox_state 2)
session_expect(pass_expect "${pass_expect}" mailbox_case 4801)
session_require_pass(hle-pass "${pass_report}" "${pass_expect}")
list(REMOVE_ITEM checks_remaining hle-pass)

# --- controls ----------------------------------------------------------------
set(stage controls)
string(JSON mutated SET "${pass_report}" hle mask "\"0x00000000\"")
session_require_fail(mask-mismatch "${mutated}" "${pass_expect}" "mask-mismatch")
list(REMOVE_ITEM checks_remaining controls)
list(JOIN checks_remaining "," not_run)
message(STATUS "hle-libretro-session: session_passes=1 stage=complete checks_not_run=${not_run}")
