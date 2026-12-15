cmake_minimum_required(VERSION 3.25)

# hle.runner.cpufastset: proves the owned ARM EF0C0000 CpuFastSet ROM through
# the real control runner under profiles/agb-hle.json, plus the no-HLE mask-0
# control. All content is owned synthetic.

foreach(required IN ITEMS SRC BIN)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "hle-runner-cpufastset: usage: -D${required}= is required")
  endif()
endforeach()
get_filename_component(SRC "${SRC}" ABSOLUTE)
get_filename_component(BIN "${BIN}" ABSOLUTE)

set(control "${BIN}/gamebloke-run-control")
set(fixtures "${BIN}/generated/fixtures")
set(cpufastset_rom "${fixtures}/owned-hle-cpufastset.gba")
set(profile "${SRC}/profiles/agb-hle.json")

foreach(path IN ITEMS "${control}" "${cpufastset_rom}" "${profile}")
  if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
    message(FATAL_ERROR
      "hle-runner-cpufastset: required generated input is missing: ${path}")
  endif()
endforeach()

function(expect_json_field json expected)
  string(JSON actual ERROR_VARIABLE json_error GET "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "hle-runner-cpufastset: expected ${ARGN}=${expected}; got ${actual}; ${json_error}")
  endif()
endfunction()

function(run_json name expected_exit expected_status expected_reason)
  execute_process(
    COMMAND "${control}" ${ARGN}
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
  if(NOT "${result}" STREQUAL "${expected_exit}")
    message(FATAL_ERROR
      "hle-runner-cpufastset: ${name} exit ${result}, expected ${expected_exit}; stderr=${error}")
  endif()
  if(NOT "${error}" STREQUAL "")
    message(FATAL_ERROR "hle-runner-cpufastset: ${name} wrote stderr: ${error}")
  endif()
  string(JSON actual_status ERROR_VARIABLE json_error GET "${output}" status)
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual_status}" STREQUAL "${expected_status}")
    message(FATAL_ERROR
      "hle-runner-cpufastset: ${name} status ${actual_status}, expected ${expected_status}; ${json_error}; stdout=${output}")
  endif()
  string(JSON actual_reason ERROR_VARIABLE reason_error GET "${output}" reason)
  if(NOT "${reason_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual_reason}" STREQUAL "${expected_reason}")
    message(FATAL_ERROR
      "hle-runner-cpufastset: ${name} reason ${actual_reason}, expected ${expected_reason}; ${reason_error}; stdout=${output}")
  endif()
  string(REGEX MATCH "^[{][^\n]*[}]\n$" one_json_line "${output}")
  if(NOT "${one_json_line}" STREQUAL "${output}")
    message(FATAL_ERROR
      "hle-runner-cpufastset: ${name} did not write exactly one JSON line")
  endif()
  string(FIND "${output}" "${SRC}" source_path_offset)
  string(FIND "${output}" "${BIN}" build_path_offset)
  if(NOT source_path_offset EQUAL -1 OR NOT build_path_offset EQUAL -1)
    message(FATAL_ERROR "hle-runner-cpufastset: ${name} exposed a host path")
  endif()
  set(HLE_JSON "${output}" PARENT_SCOPE)
endfunction()

# Happy path: the owned ROM runs the CpuFastSet copy+fill under agb-hle. The
# control fixture row supplies metadata so the mailbox PASS is a real PASS.
run_json(cpufastset-pass 0 PASS guest-mailbox-pass
  --rom "${cpufastset_rom}"
  --fixture synthetic-control-hle-cpufastset
  --cycles 1000
  --profile "${profile}")
expect_json_field("${HLE_JSON}"
  "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq,div,sqrt,lz77uncompvram,registerramreset,haltcnt,rluncompvram,rluncompwram,lz77uncompwram,huffuncomp" claim bios_provider)
expect_json_field("${HLE_JSON}" "pass" semantic state)
expect_json_field("${HLE_JSON}" "4802" semantic case_id)

# Mask-0 control: the same ROM with no HLE profile stops on the no-BIOS SWI
# path, proving the profile, not the ROM, enables HLE.
run_json(cpufastset-no-hle 1 GUEST_STOP no-bios-swi
  --rom "${cpufastset_rom}"
  --cycles 1000)

message("hle-runner-cpufastset: ok (PASS hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq case 4802; no-bios-swi mask-0 control)")
