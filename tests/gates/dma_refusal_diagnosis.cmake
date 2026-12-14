cmake_minimum_required(VERSION 3.25)

# dma.refusal-diagnosis: reproduces the shared DMA unit refusal across every
# owned refused destination class and machine-checks each one against the
# existing destination policy.
#   1. Five refused fixtures stop on dma-unit-refusal with the exact channel,
#      source, destination, width, classes, and destination-policy cause.
#   2. Two allowed fixtures complete to a PASS mailbox and carry no refusal, so
#      the comparison is not vacuous.
#   3. Every refused destination is out-of-policy; every allowed destination is
#      inside the policy. A policy-allowed refusal fails with the fixture id and
#      policy-allowed-refusal.
#   4. Three negative controls invert the policy classification, the cause, and
#      the allowed/refused expectation; each must fail and name its fixture.
# All content is owned synthetic; no private ROM, save, digest, or host path is
# used or printed.

foreach(required IN ITEMS SRC BIN)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: usage: -D${required}= is required")
  endif()
endforeach()
get_filename_component(SRC "${SRC}" ABSOLUTE)
get_filename_component(BIN "${BIN}" ABSOLUTE)

set(control "${BIN}/gamebloke-run-control")
set(fixtures "${BIN}/generated/fixtures")
set(control_manifest "${BIN}/generated/control/manifest.json")
set(gate "${SRC}/tests/gates/dma_refusal_diagnosis.cmake")

foreach(path IN ITEMS "${control}" "${control_manifest}")
  if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: required generated input is missing: ${path}")
  endif()
endforeach()

function(expect_json_field fixture_id json expected)
  string(JSON actual ERROR_VARIABLE json_error GET "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id}: expected ${ARGN}=${expected}; got ${actual}; ${json_error}")
  endif()
endfunction()

function(expect_json_type fixture_id json expected)
  string(JSON actual ERROR_VARIABLE json_error TYPE "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id}: expected ${ARGN} type ${expected}; got ${actual}; ${json_error}")
  endif()
endfunction()

# destination_policy_allowed(<address> <out-var>)
# Recomputes the existing EWRAM/IWRAM/PRAM/VRAM/OAM and PPU/sound I/O windows
# from explicit ranges. It is deliberately independent of the runner and of the
# production source so the classification cannot be vacuously true.
function(destination_policy_allowed address out)
  math(EXPR value "${address}")
  set(allowed FALSE)
  if((value GREATER_EQUAL 0x02000000 AND value LESS_EQUAL 0x02FFFFFF) OR
     (value GREATER_EQUAL 0x03000000 AND value LESS_EQUAL 0x03FFFFFF) OR
     (value GREATER_EQUAL 0x05000000 AND value LESS_EQUAL 0x05FFFFFF) OR
     (value GREATER_EQUAL 0x06000000 AND value LESS_EQUAL 0x06FFFFFF) OR
     (value GREATER_EQUAL 0x07000000 AND value LESS_EQUAL 0x07FFFFFF) OR
     (value GREATER_EQUAL 0x04000000 AND value LESS_EQUAL 0x04000056) OR
     (value GREATER_EQUAL 0x04000060 AND value LESS_EQUAL 0x040000A8))
    set(allowed TRUE)
  endif()
  set(${out} "${allowed}" PARENT_SCOPE)
endfunction()

# classify_destination(<fixture-id> <fixture-file> <address> <expected-allowed>)
# A mismatch names the fixture id and file so the negative controls prove that
# the classification rejected the inverted expectation for the right fixture.
function(classify_destination fixture_id fixture_file address expected_allowed)
  destination_policy_allowed("${address}" allowed)
  if("${allowed}" STREQUAL "${expected_allowed}")
    return()
  endif()
  if("${allowed}" STREQUAL "TRUE")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id} (${fixture_file}) destination ${address} is policy-allowed; policy-allowed-refusal")
  endif()
  message(FATAL_ERROR
    "dma-refusal-diagnosis: ${fixture_id} (${fixture_file}) destination ${address} is out-of-policy; expected policy-allowed")
endfunction()

# run_refused(<fixture-id> <rom> <channel> <source> <destination> <width> <cause>)
function(run_refused fixture_id rom expected_channel expected_source
    expected_destination expected_width expected_cause)
  if(NOT EXISTS "${rom}" OR IS_DIRECTORY "${rom}")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id} fixture is missing: ${rom}")
  endif()
  execute_process(
    COMMAND "${control}" --rom "${rom}" --fixture "${fixture_id}"
      --cycles 4096
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
  if(NOT "${error}" STREQUAL "")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id} wrote stderr: ${error}")
  endif()
  string(REGEX MATCH "^[{][^\n]*[}]\n$" one_json_line "${output}")
  if(NOT "${one_json_line}" STREQUAL "${output}")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id} did not write exactly one JSON line")
  endif()
  string(FIND "${output}" "${SRC}" source_offset)
  string(FIND "${output}" "${BIN}" build_offset)
  if(NOT source_offset EQUAL -1 OR NOT build_offset EQUAL -1)
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id} exposed a host path")
  endif()
  if(NOT "${result}" STREQUAL "1")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id} exit ${result}, expected 1")
  endif()
  expect_json_field("${fixture_id}" "${output}" HARNESS_FAIL status)
  expect_json_field("${fixture_id}" "${output}" cpu-time-refused reason)
  expect_json_field("${fixture_id}" "${output}" dma-unit-refusal time_refusal)
  expect_json_field("${fixture_id}" "${output}" gamebloke-dma-refusal-1
    phase9 refusal model)
  expect_json_field("${fixture_id}" "${output}" "${expected_channel}"
    phase9 refusal channel)
  expect_json_field("${fixture_id}" "${output}" "${expected_source}"
    phase9 refusal source_address)
  expect_json_field("${fixture_id}" "${output}" "${expected_destination}"
    phase9 refusal destination_address)
  expect_json_field("${fixture_id}" "${output}" "${expected_width}"
    phase9 refusal width)
  expect_json_field("${fixture_id}" "${output}" nonsequential
    phase9 refusal source_class)
  expect_json_field("${fixture_id}" "${output}" nonsequential
    phase9 refusal destination_class)
  expect_json_field("${fixture_id}" "${output}" "${expected_cause}"
    phase9 refusal cause)
endfunction()

# run_allowed(<fixture-id> <rom>)
function(run_allowed fixture_id rom)
  if(NOT EXISTS "${rom}" OR IS_DIRECTORY "${rom}")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id} fixture is missing: ${rom}")
  endif()
  execute_process(
    COMMAND "${control}" --rom "${rom}" --fixture "${fixture_id}"
      --cycles 4096
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
  if(NOT "${error}" STREQUAL "")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id} wrote stderr: ${error}")
  endif()
  string(REGEX MATCH "^[{][^\n]*[}]\n$" one_json_line "${output}")
  if(NOT "${one_json_line}" STREQUAL "${output}")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id} did not write exactly one JSON line")
  endif()
  string(FIND "${output}" "${SRC}" source_offset)
  string(FIND "${output}" "${BIN}" build_offset)
  if(NOT source_offset EQUAL -1 OR NOT build_offset EQUAL -1)
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id} exposed a host path")
  endif()
  if(NOT "${result}" STREQUAL "0")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id} exit ${result}, expected 0")
  endif()
  expect_json_field("${fixture_id}" "${output}" PASS status)
  expect_json_field("${fixture_id}" "${output}" guest-mailbox-pass reason)
  expect_json_field("${fixture_id}" "${output}" mailbox-complete termination)
  string(JSON refusal_type ERROR_VARIABLE refusal_error TYPE
    "${output}" phase9 refusal)
  if("${refusal_error}" STREQUAL "NOTFOUND")
    message(FATAL_ERROR
      "dma-refusal-diagnosis: ${fixture_id} unexpectedly carries phase9.refusal")
  endif()
endfunction()

set(unit_rom "${fixtures}/owned-dma-unit-refusal.gba")
set(unmapped_rom "${fixtures}/owned-dma-unmapped-refusal.gba")
set(keypad_rom "${fixtures}/owned-dma-keypad-refusal.gba")
set(control_rom "${fixtures}/owned-dma-control-refusal.gba")
set(sound_gap_rom "${fixtures}/owned-dma-sound-gap-refusal.gba")
set(bg_rom "${fixtures}/owned-dma-bg-scroll.gba")
set(fifo_rom "${fixtures}/owned-dma-sound-fifo.gba")

if(NOT DEFINED CASE OR "${CASE}" STREQUAL "")
  set(CASE fixtures)
endif()

if("${CASE}" STREQUAL "fixtures")
  # The timer window and PPU gap predate this plan; the keypad, DMA-control,
  # and sound gap are the newly owned classes.
  run_refused(synthetic-control-dma-unit-refusal "${unit_rom}"
    0 0x02000000 0x04000100 2 destination-policy)
  run_refused(synthetic-control-dma-unmapped-refusal "${unmapped_rom}"
    0 0x02000000 0x04000058 2 destination-policy)
  run_refused(synthetic-control-dma-keypad-refusal "${keypad_rom}"
    0 0x02000000 0x04000130 2 destination-policy)
  run_refused(synthetic-control-dma-control-refusal "${control_rom}"
    0 0x02000000 0x040000b0 2 destination-policy)
  run_refused(synthetic-control-dma-sound-gap-refusal "${sound_gap_rom}"
    0 0x02000000 0x040000aa 2 destination-policy)

  # The two allowed classes keep the classifier from being vacuously negative.
  run_allowed(synthetic-control-dma-bg-scroll "${bg_rom}")
  run_allowed(synthetic-control-dma-sound-fifo "${fifo_rom}")

  classify_destination(synthetic-control-dma-unit-refusal
    owned-dma-unit-refusal.gba 0x04000100 FALSE)
  classify_destination(synthetic-control-dma-unmapped-refusal
    owned-dma-unmapped-refusal.gba 0x04000058 FALSE)
  classify_destination(synthetic-control-dma-keypad-refusal
    owned-dma-keypad-refusal.gba 0x04000130 FALSE)
  classify_destination(synthetic-control-dma-control-refusal
    owned-dma-control-refusal.gba 0x040000B0 FALSE)
  classify_destination(synthetic-control-dma-sound-gap-refusal
    owned-dma-sound-gap-refusal.gba 0x040000AA FALSE)
  classify_destination(synthetic-control-dma-bg-scroll
    owned-dma-bg-scroll.gba 0x04000010 TRUE)
  classify_destination(synthetic-control-dma-sound-fifo
    owned-dma-sound-fifo.gba 0x040000A0 TRUE)

  foreach(control_case IN ITEMS control-policy control-cause control-allowed)
    if("${control_case}" STREQUAL "control-policy")
      set(control_needle "owned-dma-unmapped-refusal.gba")
    elseif("${control_case}" STREQUAL "control-cause")
      set(control_needle "synthetic-control-dma-keypad-refusal")
    else()
      set(control_needle "synthetic-control-dma-bg-scroll")
    endif()
    execute_process(
      COMMAND "${CMAKE_COMMAND}"
        "-DSRC=${SRC}" "-DBIN=${BIN}" "-DCASE=${control_case}"
        -P "${gate}"
      RESULT_VARIABLE control_result
      OUTPUT_VARIABLE control_output
      ERROR_VARIABLE control_error)
    if("${control_result}" STREQUAL "0")
      message(FATAL_ERROR
        "dma-refusal-diagnosis: ${control_case} unexpectedly passed")
    endif()
    set(control_combined "${control_output}${control_error}")
    string(FIND "${control_combined}" "${control_needle}" needle_offset)
    if(needle_offset EQUAL -1)
      message(FATAL_ERROR
        "dma-refusal-diagnosis: ${control_case} did not name ${control_needle}: ${control_combined}")
    endif()
  endforeach()

  message("dma-refusal-diagnosis: ok (five refused classes out-of-policy; BG-scroll and sound-FIFO PASS; three inverted controls rejected)")
elseif("${CASE}" STREQUAL "control-policy")
  # Inverted classification: 0x04000058 is out-of-policy, so expecting it to be
  # allowed must fail and name the unmapped fixture.
  classify_destination(synthetic-control-dma-unmapped-refusal
    owned-dma-unmapped-refusal.gba 0x04000058 TRUE)
elseif("${CASE}" STREQUAL "control-cause")
  # Inverted cause: the keypad fixture refuses for destination-policy.
  run_refused(synthetic-control-dma-keypad-refusal "${keypad_rom}"
    0 0x02000000 0x04000130 2 source-invalid)
elseif("${CASE}" STREQUAL "control-allowed")
  # Inverted expectation: the BG-scroll fixture is allowed and completes.
  run_refused(synthetic-control-dma-bg-scroll "${bg_rom}"
    0 0x02000000 0x04000010 2 destination-policy)
else()
  message(FATAL_ERROR "dma-refusal-diagnosis: unknown CASE ${CASE}")
endif()
