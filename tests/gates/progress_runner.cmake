cmake_minimum_required(VERSION 3.25)

# progress.runner: proves the opt-in bounded progress member of gamebloke-run
# on owned guests. The slow guest fades, blanks for 30 frames after Start and
# then draws a new pattern, so the same guest and script read slow-progress or
# guest-stall according to the bound alone.
# All content is owned synthetic; no private ROM, save, digest, or host path is
# used or printed.

set(gate_name "progress-runner")

foreach(required IN ITEMS SRC BIN)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "${gate_name}: usage: -D${required}= is required")
  endif()
endforeach()
get_filename_component(SRC "${SRC}" ABSOLUTE)
get_filename_component(BIN "${BIN}" ABSOLUTE)

set(runner "${BIN}/gamebloke-run")
set(fixtures "${BIN}/generated/fixtures")
set(slow_rom "${fixtures}/owned-progress-slow.gba")
set(work "${BIN}/progress-runner-gate")

foreach(path IN ITEMS "${runner}" "${slow_rom}")
  if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
    message(FATAL_ERROR
      "${gate_name}: required generated input is missing: ${path}")
  endif()
endforeach()
file(MAKE_DIRECTORY "${work}")

# Start (mask 8) is pressed at the first cycle of guest frame 5.
set(frame_cycles 280896)
math(EXPR anchor "5 * ${frame_cycles}")
set(script "${work}/start.input")
file(WRITE "${script}" "${anchor} 8\n")

function(expect_field label json expected)
  string(JSON actual ERROR_VARIABLE json_error GET "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "${gate_name}: ${label}: expected ${ARGN}=${expected}; got ${actual}; ${json_error}")
  endif()
endfunction()

# Booleans come back from string(JSON GET) as ON or OFF.
function(expect_type label json expected)
  string(JSON actual ERROR_VARIABLE json_error TYPE "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "${gate_name}: ${label}: expected ${ARGN} of type ${expected}; got ${actual}; ${json_error}")
  endif()
endfunction()

function(expect_positive label json)
  string(JSON actual ERROR_VARIABLE json_error GET "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" MATCHES "^[1-9][0-9]*$")
    message(FATAL_ERROR
      "${gate_name}: ${label}: expected positive ${ARGN}; got ${actual}; ${json_error}")
  endif()
endfunction()

# run_runner(<label> <expected exit> <out variable> <args>...)
function(run_runner label expected_exit out)
  execute_process(
    COMMAND "${runner}" ${ARGN}
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
  if(NOT "${result}" STREQUAL "${expected_exit}")
    message(FATAL_ERROR
      "${gate_name}: ${label} exit ${result}, expected ${expected_exit}: ${output}${error}")
  endif()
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
  set(${out} "${output}" PARENT_SCOPE)
endfunction()

# run_bound(<label> <rom> <frames after anchor> <out variable> <args>...)
function(run_bound label rom frames out)
  math(EXPR budget "${anchor} + ${frames} * ${frame_cycles}")
  run_runner("${label}" 1 output --rom "${rom}" --input-script "${script}"
    --cycles "${budget}" --progress-after-cycle "${anchor}" ${ARGN})
  set(${out} "${output}" PARENT_SCOPE)
endfunction()

run_bound(slow-60 "${slow_rom}" 60 slow_long)
expect_field(slow-60 "${slow_long}" gamebloke-progress-1 progress model)
expect_field(slow-60 "${slow_long}" slow-progress progress class)
expect_type(slow-60 "${slow_long}" NULL progress unclassified_reason)
expect_field(slow-60 "${slow_long}" within-bound progress scope)
expect_field(slow-60 "${slow_long}" "${anchor}" progress anchor_cycle)
expect_positive(slow-60 "${slow_long}" progress guest frames_completed)
expect_positive(slow-60 "${slow_long}" progress delivery published)
expect_positive(slow-60 "${slow_long}" progress delivery black_onset_frame)
expect_positive(slow-60 "${slow_long}" progress delivery new_content)
expect_field(slow-60 "${slow_long}" unmeasured progress audio_tearing)

# Negative control for the bound: the same guest and script, stopped while the
# screen is still blank.
run_bound(slow-20 "${slow_rom}" 20 slow_short)
expect_field(slow-20 "${slow_short}" guest-stall progress class)
expect_positive(slow-20 "${slow_short}" progress delivery content_changes)
expect_field(slow-20 "${slow_short}" 0 progress delivery new_content)
expect_field(slow-20 "${slow_short}" ON
  progress stall_facts long_load_not_excluded)

# Without the flag the result has no progress member.
math(EXPR budget "${anchor} + 20 * ${frame_cycles}")
run_runner(flag-off 1 off_json --rom "${slow_rom}" --input-script "${script}"
  --cycles "${budget}")
string(JSON off_type ERROR_VARIABLE off_error TYPE "${off_json}" progress)
if("${off_error}" STREQUAL "NOTFOUND")
  message(FATAL_ERROR "${gate_name}: flag-off result has a progress member")
endif()

message("${gate_name}: ok (slow-progress at the long bound, guest-stall at the short bound, no member without the flag)")
