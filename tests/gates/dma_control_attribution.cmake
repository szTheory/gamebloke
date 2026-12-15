cmake_minimum_required(VERSION 3.25)

# dma.control-attribution: proves the runner names the operation and address
# behind an invalid-argument time refusal.
#   1. The owned source-mode-3 STMIA guest stops with the named 32-bit DMA0
#      control write under mask 0 and under agb-hle.
#   2. A passing run and a dma-unit-refusal stop carry no time_operation.
#   3. Three negative controls (member removed, address changed, member added
#      to a passing result) run as child processes; each must fail and name
#      its control.
# All content is owned synthetic; no private ROM, save, digest, or host path is
# used or printed.

set(gate_name "dma-control-attribution")

foreach(required IN ITEMS SRC BIN)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "${gate_name}: usage: -D${required}= is required")
  endif()
endforeach()
get_filename_component(SRC "${SRC}" ABSOLUTE)
get_filename_component(BIN "${BIN}" ABSOLUTE)

function(expect_field label json expected)
  string(JSON actual ERROR_VARIABLE json_error GET "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "${gate_name}: ${label}: expected ${ARGN}=${expected}; got ${actual}; ${json_error}")
  endif()
endfunction()

# judge_named(<label> <json>): the source-mode-3 refusal and its operation.
function(judge_named label json)
  expect_field("${label}" "${json}" HARNESS_FAIL status)
  expect_field("${label}" "${json}" cpu-time-refused reason)
  expect_field("${label}" "${json}" invalid-argument time_refusal)
  expect_field("${label}" "${json}" gamebloke-time-refusal-1
    time_operation model)
  expect_field("${label}" "${json}" bus-write time_operation kind)
  expect_field("${label}" "${json}" 0x040000b8 time_operation address)
  expect_field("${label}" "${json}" 4 time_operation width)
  expect_field("${label}" "${json}" 0xa7800001 time_operation value)
endfunction()

# judge_unnamed(<label> <json>): no time_operation member at all.
function(judge_unnamed label json)
  string(JSON member_type ERROR_VARIABLE member_error TYPE
    "${json}" time_operation)
  if("${member_error}" STREQUAL "NOTFOUND")
    message(FATAL_ERROR
      "${gate_name}: ${label}: unexpected time_operation member")
  endif()
endfunction()

if(DEFINED CASE AND "${CASE}" STREQUAL "judge")
  file(READ "${RESULT_FILE}" judged)
  if("${EXPECT}" STREQUAL "named")
    judge_named("${CONTROL}" "${judged}")
  else()
    judge_unnamed("${CONTROL}" "${judged}")
  endif()
  return()
endif()

set(control "${BIN}/gamebloke-run-control")
set(fixtures "${BIN}/generated/fixtures")
set(refused_rom "${fixtures}/owned-dma-source-control-refusal.gba")
set(pass_rom "${fixtures}/owned-dma-bg-scroll.gba")
set(unit_rom "${fixtures}/owned-dma-unit-refusal.gba")
set(profile "${SRC}/profiles/agb-hle.json")
set(work "${BIN}/dma-control-attribution")

foreach(path IN ITEMS "${control}" "${refused_rom}" "${pass_rom}"
    "${unit_rom}" "${profile}")
  if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
    message(FATAL_ERROR
      "${gate_name}: required generated input is missing: ${path}")
  endif()
endforeach()
file(MAKE_DIRECTORY "${work}")

function(run_control label expected_exit out)
  execute_process(
    COMMAND "${control}" ${ARGN} --cycles 20000
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
  if(NOT "${error}" STREQUAL "")
    message(FATAL_ERROR "${gate_name}: ${label} wrote stderr: ${error}")
  endif()
  string(REGEX MATCH "^[{][^\n]*[}]\n$" one_json_line "${output}")
  if(NOT "${one_json_line}" STREQUAL "${output}")
    message(FATAL_ERROR
      "${gate_name}: ${label} did not write exactly one JSON line")
  endif()
  string(FIND "${output}" "${SRC}" source_offset)
  string(FIND "${output}" "${BIN}" build_offset)
  if(NOT source_offset EQUAL -1 OR NOT build_offset EQUAL -1)
    message(FATAL_ERROR "${gate_name}: ${label} exposed a host path")
  endif()
  if(NOT "${result}" STREQUAL "${expected_exit}")
    message(FATAL_ERROR
      "${gate_name}: ${label} exit ${result}, expected ${expected_exit}: ${output}")
  endif()
  set(${out} "${output}" PARENT_SCOPE)
endfunction()

run_control(mask-0 1 refused_json
  --rom "${refused_rom}"
  --fixture synthetic-control-dma-source-control-refusal)
judge_named(mask-0 "${refused_json}")
run_control(agb-hle 1 hle_json
  --rom "${refused_rom}"
  --fixture synthetic-control-dma-source-control-refusal
  --profile "${profile}")
judge_named(agb-hle "${hle_json}")

run_control(passing 0 pass_json
  --rom "${pass_rom}" --fixture synthetic-control-dma-bg-scroll)
expect_field(passing "${pass_json}" PASS status)
judge_unnamed(passing "${pass_json}")
run_control(unit-refusal 1 unit_json
  --rom "${unit_rom}" --fixture synthetic-control-dma-unit-refusal)
expect_field(unit-refusal "${unit_json}" dma-unit-refusal time_refusal)
judge_unnamed(unit-refusal "${unit_json}")

# expect_rejected(<control> <expect> <json> <needle>)
function(expect_rejected control_name expectation json needle)
  set(result_file "${work}/${control_name}.json")
  file(WRITE "${result_file}" "${json}")
  execute_process(
    COMMAND "${CMAKE_COMMAND}"
      "-DSRC=${SRC}" "-DBIN=${BIN}" -DCASE=judge
      "-DCONTROL=${control_name}" "-DEXPECT=${expectation}"
      "-DRESULT_FILE=${result_file}"
      -P "${SRC}/tests/gates/dma_control_attribution.cmake"
    RESULT_VARIABLE control_result
    OUTPUT_VARIABLE control_output
    ERROR_VARIABLE control_error)
  if("${control_result}" STREQUAL "0")
    message(FATAL_ERROR
      "${gate_name}: ${control_name} unexpectedly passed")
  endif()
  # CMake wraps long error messages, so compare with whitespace collapsed.
  string(REGEX REPLACE "[ \n]+" " " combined
    "${control_output}${control_error}")
  foreach(required IN ITEMS "${control_name}:" "${needle}")
    string(FIND "${combined}" "${required}" offset)
    if(offset EQUAL -1)
      message(FATAL_ERROR
        "${gate_name}: ${control_name} did not report ${required}: ${combined}")
    endif()
  endforeach()
endfunction()

string(JSON removed_json REMOVE "${refused_json}" time_operation)
expect_rejected(control-removed named "${removed_json}" "time_operation")
string(JSON altered_json SET "${refused_json}"
  time_operation address "\"0x040000ba\"")
expect_rejected(control-altered named "${altered_json}" "0x040000ba")
string(JSON member GET "${refused_json}" time_operation)
string(JSON injected_json SET "${pass_json}" time_operation "${member}")
expect_rejected(control-injected unnamed "${injected_json}"
  "unexpected time_operation member")

message("${gate_name}: ok (named under mask 0 and agb-hle; absent on PASS and dma-unit-refusal; three negative controls rejected)")
