cmake_minimum_required(VERSION 3.25)

# hle.runner.cpuset: proves the owned ARM EF0B0000 CpuSet ROM through the real
# control runner under profiles/agb-hle.json, plus the no-HLE and
# unsupported-SWI negative controls. All content is owned synthetic.

foreach(required IN ITEMS SRC BIN)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "hle-runner: usage: -D${required}= is required")
  endif()
endforeach()
get_filename_component(SRC "${SRC}" ABSOLUTE)
get_filename_component(BIN "${BIN}" ABSOLUTE)

set(control "${BIN}/gamebloke-run-control")
set(fixtures "${BIN}/generated/fixtures")
set(hle_rom "${fixtures}/owned-hle-cpuset.gba")
set(swi_rom "${fixtures}/owned-arm-swi.gba")
set(unrecorded_rom "${fixtures}/owned-hle-unrecorded-swi.gba")
set(profile "${SRC}/profiles/agb-hle.json")

foreach(path IN ITEMS "${control}" "${hle_rom}" "${swi_rom}"
    "${unrecorded_rom}" "${profile}")
  if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
    message(FATAL_ERROR "hle-runner: required generated input is missing: ${path}")
  endif()
endforeach()

function(expect_json_field json expected)
  string(JSON actual ERROR_VARIABLE json_error GET "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "hle-runner: expected ${ARGN}=${expected}; got ${actual}; ${json_error}")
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
      "hle-runner: ${name} exit ${result}, expected ${expected_exit}; stderr=${error}")
  endif()
  if(NOT "${error}" STREQUAL "")
    message(FATAL_ERROR "hle-runner: ${name} wrote stderr: ${error}")
  endif()
  string(JSON actual_status ERROR_VARIABLE json_error GET "${output}" status)
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual_status}" STREQUAL "${expected_status}")
    message(FATAL_ERROR
      "hle-runner: ${name} status ${actual_status}, expected ${expected_status}; ${json_error}; stdout=${output}")
  endif()
  string(JSON actual_reason ERROR_VARIABLE reason_error GET "${output}" reason)
  if(NOT "${reason_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual_reason}" STREQUAL "${expected_reason}")
    message(FATAL_ERROR
      "hle-runner: ${name} reason ${actual_reason}, expected ${expected_reason}; ${reason_error}; stdout=${output}")
  endif()
  string(REGEX MATCH "^[{][^\n]*[}]\n$" one_json_line "${output}")
  if(NOT "${one_json_line}" STREQUAL "${output}")
    message(FATAL_ERROR "hle-runner: ${name} did not write exactly one JSON line")
  endif()
  string(FIND "${output}" "${SRC}" source_path_offset)
  string(FIND "${output}" "${BIN}" build_path_offset)
  if(NOT source_path_offset EQUAL -1 OR NOT build_path_offset EQUAL -1)
    message(FATAL_ERROR "hle-runner: ${name} exposed a host path")
  endif()
  set(HLE_JSON "${output}" PARENT_SCOPE)
endfunction()

# Happy path: the owned ROM runs the CpuSet copy+fill under agb-hle. The
# control fixture row supplies metadata so the mailbox PASS is a real PASS.
run_json(hle-pass 0 PASS guest-mailbox-pass
  --rom "${hle_rom}"
  --fixture synthetic-control-hle-cpuset
  --cycles 1000
  --profile "${profile}")
expect_json_field("${HLE_JSON}"
  "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq,div,sqrt,lz77uncompvram,registerramreset,haltcnt,rluncompvram,rluncompwram,lz77uncompwram,huffuncomp" claim bios_provider)
expect_json_field("${HLE_JSON}" "pass" semantic state)
expect_json_field("${HLE_JSON}" "4801" semantic case_id)

# Parser positive: a bounded multi-token list maps each name to its mask bit.
set(parser_dir "${BIN}/hle-runner")
file(MAKE_DIRECTORY "${parser_dir}")
set(multi_profile "${parser_dir}/multi.json")
file(WRITE "${multi_profile}" "{\"bios_provider\":\"hle:cpuset,cpufastset\"}")
run_json(hle-multi 0 PASS guest-mailbox-pass
  --rom "${hle_rom}"
  --fixture synthetic-control-hle-cpuset
  --cycles 1000
  --profile "${multi_profile}")
expect_json_field("${HLE_JSON}" "hle:cpuset,cpufastset" claim bios_provider)

# Parser refusal: an unknown hle: name refuses the run before execution.
set(unknown_profile "${parser_dir}/unknown.json")
file(WRITE "${unknown_profile}" "{\"bios_provider\":\"hle:unknown\"}")
run_json(hle-unknown 1 REFUSED unknown-hle-service
  --rom "${hle_rom}"
  --fixture synthetic-control-hle-cpuset
  --cycles 1000
  --profile "${unknown_profile}")
expect_json_field("${HLE_JSON}" unknown-hle-service refusal code)
expect_json_field("${HLE_JSON}" guest-not-executed refusal postcondition)

# Parser refusal: an over-long list refuses with its own code. Every token is
# registered, so this cannot be mistaken for an unknown-name refusal.
set(too_many_profile "${parser_dir}/too-many.json")
file(WRITE "${too_many_profile}"
  "{\"bios_provider\":\"hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq,div,sqrt,lz77uncompvram,registerramreset,haltcnt,rluncompvram,rluncompwram,lz77uncompwram,huffuncomp,div,sqrt,div\"}")
run_json(hle-too-many 1 REFUSED too-many-hle-services
  --rom "${hle_rom}"
  --fixture synthetic-control-hle-cpuset
  --cycles 1000
  --profile "${too_many_profile}")
expect_json_field("${HLE_JSON}" too-many-hle-services refusal code)
expect_json_field("${HLE_JSON}" guest-not-executed refusal postcondition)

# Control 1: the same ROM with no HLE profile stops on the no-BIOS SWI path.
run_json(no-hle 1 GUEST_STOP no-bios-swi
  --rom "${hle_rom}"
  --cycles 1000)

# Control 2: an unsupported SWI (service 0) under agb-hle stops
# unsupported-hle-swi, proving the provider, not the ROM, enables HLE.
run_json(unsupported-hle 1 GUEST_STOP unsupported-hle-swi
  --rom "${swi_rom}"
  --cycles 1000
  --profile "${profile}")

# Control 3: an SWI with a documented identity but no recorded authorization
# (0x16) stays refused under agb-hle. Without a profile it takes the no-BIOS
# path.
run_json(unrecorded-hle 1 GUEST_STOP unsupported-hle-swi
  --rom "${unrecorded_rom}"
  --cycles 1000
  --profile "${profile}")
run_json(unrecorded-no-hle 1 GUEST_STOP no-bios-swi
  --rom "${unrecorded_rom}"
  --cycles 1000)

message("hle-runner: ok (PASS hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq,div,sqrt,lz77uncompvram,registerramreset,haltcnt,rluncompvram,rluncompwram,lz77uncompwram,huffuncomp and multi-token; no-bios-swi; unsupported-hle-swi; unknown-hle-service and too-many-hle-services refusals)")
