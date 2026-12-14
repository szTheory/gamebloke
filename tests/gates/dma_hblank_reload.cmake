cmake_minimum_required(VERSION 3.25)

# dma.hblank-reload: the owned HBlank window-style DMA0 guest (control
# 0xa6600001, destination increment/reload) and its increment-mode twin.
#   1. The reload guest is refused with the named 32-bit DMA0 control write
#      under mask 0, and reaches mailbox PASS under agb-hle.
#   2. The twin (control 0xa6000001) is accepted and reports mailbox FAIL, so
#      the guest's reload check can fail.
# All content is owned synthetic; no private ROM, save, digest, or host path is
# used or printed.

set(gate_name "dma-hblank-reload")

foreach(required IN ITEMS SRC BIN)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "${gate_name}: usage: -D${required}= is required")
  endif()
endforeach()
get_filename_component(SRC "${SRC}" ABSOLUTE)
get_filename_component(BIN "${BIN}" ABSOLUTE)

set(control "${BIN}/gamebloke-run-control")
set(fixtures "${BIN}/generated/fixtures")
set(reload_rom "${fixtures}/owned-dma-hblank-reload.gba")
set(increment_rom "${fixtures}/owned-dma-hblank-increment.gba")
set(profile "${SRC}/profiles/agb-hle.json")

foreach(path IN ITEMS "${control}" "${reload_rom}" "${increment_rom}"
    "${profile}")
  if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
    message(FATAL_ERROR
      "${gate_name}: required generated input is missing: ${path}")
  endif()
endforeach()

# run_guest(<label> <exit> <status> <reason> <out> <runner args>...): every
# failure states the expected status and reason and prints the whole JSON line.
function(run_guest label expected_exit expected_status expected_reason out)
  execute_process(
    COMMAND "${control}" ${ARGN} --cycles 20000
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
  set(expected
    "${gate_name}: ${label}: expected status=${expected_status} reason=${expected_reason}")
  if(NOT "${error}" STREQUAL "")
    message(FATAL_ERROR "${expected}; wrote stderr: ${error} ${output}")
  endif()
  string(REGEX MATCH "^[{][^\n]*[}]\n$" one_json_line "${output}")
  if(NOT "${one_json_line}" STREQUAL "${output}")
    message(FATAL_ERROR "${expected}; not exactly one JSON line: ${output}")
  endif()
  string(FIND "${output}" "${SRC}" source_offset)
  string(FIND "${output}" "${BIN}" build_offset)
  if(NOT source_offset EQUAL -1 OR NOT build_offset EQUAL -1)
    message(FATAL_ERROR "${gate_name}: ${label} exposed a host path")
  endif()
  string(JSON status ERROR_VARIABLE status_error GET "${output}" status)
  string(JSON reason ERROR_VARIABLE reason_error GET "${output}" reason)
  if(NOT "${status}" STREQUAL "${expected_status}" OR
      NOT "${reason}" STREQUAL "${expected_reason}" OR
      NOT "${result}" STREQUAL "${expected_exit}")
    message(FATAL_ERROR
      "${expected} exit=${expected_exit}; got exit=${result}: ${output}")
  endif()
  set(${out} "${output}" PARENT_SCOPE)
endfunction()

# expect_field(<label> <json> <value> <member>...)
function(expect_field label json expected)
  string(JSON actual ERROR_VARIABLE json_error GET "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "${gate_name}: ${label}: expected status=HARNESS_FAIL reason=cpu-time-refused with ${ARGN}=${expected}; got: ${json}")
  endif()
endfunction()

# expect_refused_write(<label> <json>): the refused DMA0 control write.
function(expect_refused_write label json)
  expect_field("${label}" "${json}" invalid-argument time_refusal)
  expect_field("${label}" "${json}" bus-write time_operation kind)
  expect_field("${label}" "${json}" 0x040000b8 time_operation address)
  expect_field("${label}" "${json}" 4 time_operation width)
  expect_field("${label}" "${json}" 0xa6600001 time_operation value)
endfunction()

set(reload_args
  --rom "${reload_rom}" --fixture synthetic-control-dma-hblank-reload)

run_guest(reload-mask-0 1 HARNESS_FAIL cpu-time-refused mask_json
  ${reload_args})
expect_refused_write(reload-mask-0 "${mask_json}")

run_guest(reload-agb-hle 0 PASS guest-mailbox-pass hle_json
  ${reload_args} --profile "${profile}")
string(JSON refused_operation ERROR_VARIABLE no_operation
  GET "${hle_json}" time_operation)
if("${no_operation}" STREQUAL "NOTFOUND")
  message(FATAL_ERROR
    "${gate_name}: reload-agb-hle: expected no time_operation member: ${hle_json}")
endif()

run_guest(increment-agb-hle 1 GUEST_FAIL guest-mailbox-fail increment_json
  --rom "${increment_rom}" --fixture synthetic-control-dma-hblank-increment
  --profile "${profile}")

message("${gate_name}: ok (reload refused under mask 0 and passes under agb-hle; increment twin reports mailbox FAIL)")
