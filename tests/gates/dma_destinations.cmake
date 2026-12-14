cmake_minimum_required(VERSION 3.25)

# dma.destinations: proves the DMA destination allowlist end to end with owned
# guests.
#   1. BG scroll (0x04000010) and sound FIFO A (0x040000A0) transfers complete
#      and the guest continues to a five-word PASS mailbox.
#   2. The unmapped I/O gap (0x04000058) stops as dma-unit-refusal, and the
#      result passes the same CheckResult validator as production.
#   3. Each fixture class has a negative control that inverts its expected
#      outcome and must fail, naming the fixture id, so a false accept or a
#      silently inverted assertion is visible.
# All content is owned synthetic; no private ROM, save, digest, or host path is
# used or printed.

foreach(required IN ITEMS SRC BIN)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR
      "dma-destinations: usage: -D${required}= is required")
  endif()
endforeach()
get_filename_component(SRC "${SRC}" ABSOLUTE)
get_filename_component(BIN "${BIN}" ABSOLUTE)

set(control "${BIN}/gamebloke-run-control")
set(fixtures "${BIN}/generated/fixtures")
set(control_manifest "${BIN}/generated/control/manifest.json")
set(gate_dir "${BIN}/dma-destinations-gate")
set(gate "${SRC}/tests/gates/dma_destinations.cmake")

foreach(path IN ITEMS "${control}" "${control_manifest}")
  if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
    message(FATAL_ERROR
      "dma-destinations: required generated input is missing: ${path}")
  endif()
endforeach()

function(expect_json_field json expected)
  string(JSON actual ERROR_VARIABLE json_error GET "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "dma-destinations: expected ${ARGN}=${expected}; got ${actual}; ${json_error}")
  endif()
endfunction()

function(expect_json_type json expected)
  string(JSON actual ERROR_VARIABLE json_error TYPE "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "dma-destinations: expected ${ARGN} type ${expected}; got ${actual}; ${json_error}")
  endif()
endfunction()

function(expect_json_regex json regex)
  string(JSON actual ERROR_VARIABLE json_error GET "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" MATCHES "${regex}")
    message(FATAL_ERROR
      "dma-destinations: expected ${ARGN} to match ${regex}; got ${actual}; ${json_error}")
  endif()
endfunction()

function(dma_destinations_check result label)
  execute_process(
    COMMAND "${CMAKE_COMMAND}"
      "-DRESULT=${result}" "-DMANIFEST=${control_manifest}"
      "-DREGISTRY=${SRC}/registry/disputes.json"
      "-DVOCAB=${SRC}/contracts/evidence.json"
      -P "${SRC}/cmake/CheckResult.cmake"
    RESULT_VARIABLE check_result
    OUTPUT_VARIABLE check_output
    ERROR_VARIABLE check_error)
  set(combined "${check_output}${check_error}")
  if(NOT "${check_result}" STREQUAL "0" OR
      NOT "${combined}" MATCHES "result: ok")
    message(FATAL_ERROR
      "dma-destinations: ${label} failed CheckResult: ${combined}")
  endif()
endfunction()

# dma_destinations_run(<fixture-id> <rom> <pass|refusal>)
# Every failure names the fixture id so the negative controls can prove that
# the helper rejected the inverted expectation for the right fixture.
function(dma_destinations_run fixture_id rom expected)
  execute_process(
    COMMAND "${control}" --rom "${rom}" --fixture "${fixture_id}"
      --cycles 4096
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
  if(NOT "${error}" STREQUAL "")
    message(FATAL_ERROR
      "dma-destinations: ${fixture_id} wrote stderr: ${error}")
  endif()
  string(REGEX MATCH "^[{][^\n]*[}]\n$" one_json_line "${output}")
  if(NOT "${one_json_line}" STREQUAL "${output}")
    message(FATAL_ERROR
      "dma-destinations: ${fixture_id} did not write exactly one JSON line")
  endif()
  string(FIND "${output}" "${SRC}" source_offset)
  string(FIND "${output}" "${BIN}" build_offset)
  if(NOT source_offset EQUAL -1 OR NOT build_offset EQUAL -1)
    message(FATAL_ERROR
      "dma-destinations: ${fixture_id} exposed a host path")
  endif()

  if("${expected}" STREQUAL "pass")
    if(NOT "${result}" STREQUAL "0")
      message(FATAL_ERROR
        "dma-destinations: ${fixture_id} exit ${result}, expected 0")
    endif()
    expect_json_field("${output}" PASS status)
    expect_json_field("${output}" guest-mailbox-pass reason)
    expect_json_field("${output}" mailbox-complete termination)
    expect_json_type("${output}" NULL phase8 stop)
    # A PASS result must not carry the refusal-only time_refusal key.
    string(JSON time_refusal_value ERROR_VARIABLE time_refusal_error TYPE
      "${output}" time_refusal)
    if("${time_refusal_error}" STREQUAL "NOTFOUND")
      message(FATAL_ERROR
        "dma-destinations: ${fixture_id} unexpectedly carries time_refusal")
    endif()
    # A completed DMA unit must not carry the refusal-only observation.
    string(JSON refusal_type ERROR_VARIABLE refusal_error TYPE
      "${output}" phase9 refusal)
    if("${refusal_error}" STREQUAL "NOTFOUND")
      message(FATAL_ERROR
        "dma-destinations: ${fixture_id} unexpectedly carries phase9.refusal")
    endif()
  elseif("${expected}" STREQUAL "refusal")
    if(NOT "${result}" STREQUAL "1")
      message(FATAL_ERROR
        "dma-destinations: ${fixture_id} exit ${result}, expected 1")
    endif()
    expect_json_field("${output}" HARNESS_FAIL status)
    expect_json_field("${output}" cpu-time-refused reason)
    expect_json_field("${output}" harness-failure termination)
    expect_json_field("${output}" dma-unit-refusal time_refusal)
    expect_json_field("${output}" gamebloke-dma-refusal-1
      phase9 refusal model)
    expect_json_field("${output}" 0 phase9 refusal channel)
    expect_json_field("${output}" 0x02000000 phase9 refusal source_address)
    expect_json_field("${output}" 0x04000058 phase9 refusal destination_address)
    expect_json_field("${output}" 2 phase9 refusal width)
    expect_json_field("${output}" nonsequential phase9 refusal source_class)
    expect_json_field("${output}" nonsequential phase9 refusal destination_class)
    expect_json_field("${output}" destination-policy phase9 refusal cause)
    expect_json_field("${output}" none phase8 stop kind)
    expect_json_field("${output}" dma-unit-refusal phase8 stop subreason)
    # The stop width is the faulting instruction width (4 for this ARM guest),
    # not the DMA transfer width.
    expect_json_field("${output}" 4 phase8 stop width)
    expect_json_regex("${output}"
      "^0x[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]$"
      phase8 stop pc)
    expect_json_regex("${output}"
      "^0x[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]$"
      phase8 stop opcode)
    set(result_json "${gate_dir}/${fixture_id}.json")
    file(WRITE "${result_json}" "${output}")
    dma_destinations_check("${result_json}" "${fixture_id}")
  else()
    message(FATAL_ERROR
      "dma-destinations: ${fixture_id} has unknown expectation ${expected}")
  endif()
endfunction()

if(NOT DEFINED CASE OR "${CASE}" STREQUAL "")
  set(CASE fixtures)
endif()

file(MAKE_DIRECTORY "${gate_dir}")

set(bg_rom "${fixtures}/owned-dma-bg-scroll.gba")
set(fifo_rom "${fixtures}/owned-dma-sound-fifo.gba")
set(unmapped_rom "${fixtures}/owned-dma-unmapped-refusal.gba")
foreach(rom IN ITEMS "${bg_rom}" "${fifo_rom}" "${unmapped_rom}")
  if(NOT EXISTS "${rom}" OR IS_DIRECTORY "${rom}")
    message(FATAL_ERROR
      "dma-destinations: owned fixture is missing: ${rom}")
  endif()
endforeach()

if("${CASE}" STREQUAL "fixtures")
  dma_destinations_run(synthetic-control-dma-bg-scroll "${bg_rom}" pass)
  dma_destinations_run(synthetic-control-dma-sound-fifo "${fifo_rom}" pass)
  dma_destinations_run(synthetic-control-dma-unmapped-refusal "${unmapped_rom}"
    refusal)

  foreach(control_case IN ITEMS control-bg-scroll control-sound-fifo
      control-unmapped)
    if("${control_case}" STREQUAL "control-bg-scroll")
      set(control_fixture synthetic-control-dma-bg-scroll)
    elseif("${control_case}" STREQUAL "control-sound-fifo")
      set(control_fixture synthetic-control-dma-sound-fifo)
    else()
      set(control_fixture synthetic-control-dma-unmapped-refusal)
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
        "dma-destinations: ${control_case} unexpectedly passed")
    endif()
    set(control_combined "${control_output}${control_error}")
    string(FIND "${control_combined}" "${control_fixture}" fixture_offset)
    if(fixture_offset EQUAL -1)
      message(FATAL_ERROR
        "dma-destinations: ${control_case} did not name ${control_fixture}: ${control_combined}")
    endif()
  endforeach()

  message("dma-destinations: ok (BG-scroll and sound-FIFO PASS; unmapped dma-unit-refusal passes CheckResult; three inverted controls rejected)")
elseif("${CASE}" STREQUAL "control-bg-scroll")
  dma_destinations_run(synthetic-control-dma-bg-scroll "${bg_rom}" refusal)
elseif("${CASE}" STREQUAL "control-sound-fifo")
  dma_destinations_run(synthetic-control-dma-sound-fifo "${fifo_rom}" refusal)
elseif("${CASE}" STREQUAL "control-unmapped")
  dma_destinations_run(synthetic-control-dma-unmapped-refusal "${unmapped_rom}"
    pass)
else()
  message(FATAL_ERROR "dma-destinations: unknown CASE ${CASE}")
endif()
