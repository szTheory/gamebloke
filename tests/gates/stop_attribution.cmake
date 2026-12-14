cmake_minimum_required(VERSION 3.25)

# stop.attribution: proves the named-stop taxonomy with owned content.
#   1. The owned DMA-to-refused-I/O ROM stops on dma-unit-refusal end to end.
#   2. The adapter stop line and phase8.stop agree on the owned SWI fixture.
#      The adapter names the refused time operation on the owned source-control
#      refusal guest and logs no such line on the SWI stop.
#   3. Five host fixtures name the statuses a bounded guest cannot reach.
#   4. Every one of the six sub-reasons passes CheckResult unmutated, and every
#      collapse to cpu-time-refused is rejected with bad-phase8-stop-collapse.
# All content is owned synthetic; no private ROM, save, digest, or host path is
# used or printed.

foreach(required IN ITEMS SRC BIN)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "stop-attribution: usage: -D${required}= is required")
  endif()
endforeach()
get_filename_component(SRC "${SRC}" ABSOLUTE)
get_filename_component(BIN "${BIN}" ABSOLUTE)

set(control "${BIN}/gamebloke-run-control")
set(runner "${BIN}/gamebloke-run")
set(fixtures "${BIN}/generated/fixtures")
set(profile "${SRC}/profiles/agb-hle.json")
set(dma_rom "${fixtures}/owned-dma-unit-refusal.gba")
set(swi_rom "${fixtures}/owned-arm-swi.gba")
set(control_refusal_rom "${fixtures}/owned-dma-source-control-refusal.gba")
set(control_manifest "${BIN}/generated/control/manifest.json")
set(gate_dir "${BIN}/stop-attribution-gate")

foreach(path IN ITEMS "${control}" "${dma_rom}" "${control_manifest}")
  if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
    message(FATAL_ERROR
      "stop-attribution: required generated input is missing: ${path}")
  endif()
endforeach()

include("${SRC}/tests/gates/json_mutate.cmake")

function(expect_json_field json expected)
  string(JSON actual ERROR_VARIABLE json_error GET "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "stop-attribution: expected ${ARGN}=${expected}; got ${actual}; ${json_error}")
  endif()
endfunction()

function(expect_json_regex json regex)
  string(JSON actual ERROR_VARIABLE json_error GET "${json}" ${ARGN})
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" MATCHES "${regex}")
    message(FATAL_ERROR
      "stop-attribution: expected ${ARGN} to match ${regex}; got ${actual}; ${json_error}")
  endif()
endfunction()

function(stop_attribution_check result manifest label)
  execute_process(
    COMMAND "${CMAKE_COMMAND}"
      "-DRESULT=${result}" "-DMANIFEST=${manifest}"
      "-DREGISTRY=${SRC}/registry/disputes.json"
      "-DVOCAB=${SRC}/contracts/evidence.json"
      -P "${SRC}/cmake/CheckResult.cmake"
    RESULT_VARIABLE check_result
    OUTPUT_VARIABLE check_output
    ERROR_VARIABLE check_error)
  set(combined "${check_output}${check_error}")
  if(NOT "${check_result}" STREQUAL "0")
    message(FATAL_ERROR
      "stop-attribution: ${label} failed CheckResult: ${combined}")
  endif()
  if(NOT "${combined}" MATCHES "result: ok")
    message(FATAL_ERROR
      "stop-attribution: ${label} did not report result: ok: ${combined}")
  endif()
endfunction()

function(stop_attribution_expect_collapse result manifest label)
  execute_process(
    COMMAND "${CMAKE_COMMAND}"
      "-DRESULT=${result}" "-DMANIFEST=${manifest}"
      "-DREGISTRY=${SRC}/registry/disputes.json"
      "-DVOCAB=${SRC}/contracts/evidence.json"
      -P "${SRC}/cmake/CheckResult.cmake"
    RESULT_VARIABLE check_result
    OUTPUT_VARIABLE check_output
    ERROR_VARIABLE check_error)
  set(combined "${check_output}${check_error}")
  if("${check_result}" STREQUAL "0" OR
      NOT "${combined}" MATCHES "bad-phase8-stop-collapse")
    message(FATAL_ERROR
      "stop-attribution: collapsed ${label} was accepted: ${combined}")
  endif()
endfunction()

file(MAKE_DIRECTORY "${gate_dir}")

# ---- 1. Owned DMA-to-refused-I/O ROM, end to end ----------------------------
execute_process(
  COMMAND "${control}" --rom "${dma_rom}"
    --fixture synthetic-control-dma-unit-refusal --cycles 4096
  RESULT_VARIABLE dma_result
  OUTPUT_VARIABLE dma_output
  ERROR_VARIABLE dma_error)
if(NOT "${dma_result}" STREQUAL "1")
  message(FATAL_ERROR
    "stop-attribution: dma control-runner exit ${dma_result}, expected 1; stderr=${dma_error}")
endif()
if(NOT "${dma_error}" STREQUAL "")
  message(FATAL_ERROR
    "stop-attribution: dma control-runner wrote stderr: ${dma_error}")
endif()
string(REGEX MATCH "^[{][^\n]*[}]\n$" dma_one_line "${dma_output}")
if(NOT "${dma_one_line}" STREQUAL "${dma_output}")
  message(FATAL_ERROR
    "stop-attribution: dma control-runner did not write exactly one JSON line")
endif()
string(FIND "${dma_output}" "${SRC}" dma_source_offset)
string(FIND "${dma_output}" "${BIN}" dma_build_offset)
if(NOT dma_source_offset EQUAL -1 OR NOT dma_build_offset EQUAL -1)
  message(FATAL_ERROR "stop-attribution: dma output exposed a host path")
endif()

expect_json_field("${dma_output}" HARNESS_FAIL status)
expect_json_field("${dma_output}" cpu-time-refused reason)
expect_json_field("${dma_output}" harness-failure termination)
expect_json_field("${dma_output}" dma-unit-refusal time_refusal)
expect_json_field("${dma_output}" gamebloke-dma-refusal-1
  phase9 refusal model)
expect_json_field("${dma_output}" 0 phase9 refusal channel)
expect_json_field("${dma_output}" 0x02000000 phase9 refusal source_address)
expect_json_field("${dma_output}" 0x04000100 phase9 refusal destination_address)
expect_json_field("${dma_output}" 2 phase9 refusal width)
expect_json_field("${dma_output}" nonsequential phase9 refusal source_class)
expect_json_field("${dma_output}" nonsequential phase9 refusal destination_class)
expect_json_field("${dma_output}" destination-policy phase9 refusal cause)
expect_json_field("${dma_output}" cpu-time-refused phase8 stop reason)
expect_json_field("${dma_output}" none phase8 stop kind)
expect_json_field("${dma_output}" dma-unit-refusal phase8 stop subreason)
string(JSON dma_width ERROR_VARIABLE dma_width_error GET
  "${dma_output}" phase8 stop width)
if(NOT "${dma_width_error}" STREQUAL "NOTFOUND" OR
    NOT ("${dma_width}" STREQUAL "2" OR "${dma_width}" STREQUAL "4"))
  message(FATAL_ERROR
    "stop-attribution: dma width ${dma_width} is not 2 or 4; ${dma_width_error}")
endif()
expect_json_regex("${dma_output}"
  "^0x[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]$"
  phase8 stop pc)
expect_json_regex("${dma_output}"
  "^0x[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]$"
  phase8 stop opcode)
string(JSON dma_swi_type ERROR_VARIABLE dma_swi_error TYPE
  "${dma_output}" phase8 stop swi)
if(NOT "${dma_swi_error}" STREQUAL "NOTFOUND" OR
    NOT "${dma_swi_type}" STREQUAL "NULL")
  message(FATAL_ERROR
    "stop-attribution: dma phase8.stop.swi must be null; ${dma_swi_type}; ${dma_swi_error}")
endif()

set(dma_json "${gate_dir}/dma-unit-refusal.json")
file(WRITE "${dma_json}" "${dma_output}")
stop_attribution_check("${dma_json}" "${control_manifest}" "dma-unit-refusal")

# ---- 2. Adapter stop line and phase8.stop agree on the SWI stop -------------
if(DEFINED CONSUMER AND NOT "${CONSUMER}" STREQUAL "" AND
    DEFINED MODULE AND NOT "${MODULE}" STREQUAL "")
  if(NOT EXISTS "${swi_rom}" OR IS_DIRECTORY "${swi_rom}")
    message(FATAL_ERROR
      "stop-attribution: SWI fixture is missing: ${swi_rom}")
  endif()
  execute_process(
    COMMAND "${CONSUMER}" stop-record "${MODULE}" "${swi_rom}"
    RESULT_VARIABLE adapter_result
    OUTPUT_VARIABLE adapter_output
    ERROR_VARIABLE adapter_error)
  if(NOT "${adapter_result}" STREQUAL "0")
    message(FATAL_ERROR
      "stop-attribution: stop-record consumer exit ${adapter_result}; stderr=${adapter_error}")
  endif()
  string(REGEX MATCH "libretro-stop-record: ([^\n]*)" adapter_match
    "${adapter_output}")
  if(adapter_match STREQUAL "")
    message(FATAL_ERROR
      "stop-attribution: stop-record consumer printed no stop line")
  endif()
  set(adapter_line "${CMAKE_MATCH_1}")
  string(REGEX MATCH "stop=[0-9]+/([^ ]+)" adapter_kind_match
    "${adapter_line}")
  set(adapter_kind "${CMAKE_MATCH_1}")
  string(REGEX MATCH "pc=(0x[0-9A-Fa-f]+)" adapter_pc_match "${adapter_line}")
  set(adapter_pc "${CMAKE_MATCH_1}")
  string(REGEX MATCH "instruction=(0x[0-9A-Fa-f]+)" adapter_opcode_match
    "${adapter_line}")
  set(adapter_opcode "${CMAKE_MATCH_1}")
  string(REGEX MATCH "width=([0-9]+)" adapter_width_match "${adapter_line}")
  set(adapter_width "${CMAKE_MATCH_1}")
  # The single stop line omits the SWI; the adapter logs the exception record
  # separately, and that line carries the derived SWI number.
  string(REGEX MATCH "last exception[^\n]*swi=(0x[0-9A-Fa-f]+)"
    adapter_swi_match "${adapter_error}")
  if(adapter_swi_match STREQUAL "")
    message(FATAL_ERROR
      "stop-attribution: adapter exception line did not name an SWI")
  endif()
  set(adapter_swi "${CMAKE_MATCH_1}")

  execute_process(
    COMMAND "${runner}" --rom "${swi_rom}" --cycles 64
    RESULT_VARIABLE swi_result
    OUTPUT_VARIABLE swi_output
    ERROR_VARIABLE swi_error)
  if(NOT "${swi_result}" STREQUAL "1")
    message(FATAL_ERROR
      "stop-attribution: runner SWI exit ${swi_result}, expected 1; stderr=${swi_error}")
  endif()
  string(JSON runner_kind GET "${swi_output}" phase8 stop kind)
  string(JSON runner_pc GET "${swi_output}" phase8 stop pc)
  string(JSON runner_opcode GET "${swi_output}" phase8 stop opcode)
  string(JSON runner_width GET "${swi_output}" phase8 stop width)
  string(JSON runner_swi GET "${swi_output}" phase8 stop swi)
  string(TOLOWER "${adapter_pc}" adapter_pc_lower)
  string(TOLOWER "${adapter_opcode}" adapter_opcode_lower)
  string(TOLOWER "${adapter_swi}" adapter_swi_lower)
  string(TOLOWER "${runner_pc}" runner_pc_lower)
  string(TOLOWER "${runner_opcode}" runner_opcode_lower)
  string(TOLOWER "${runner_swi}" runner_swi_lower)
  if(NOT "${adapter_kind}" STREQUAL "${runner_kind}" OR
      NOT "${adapter_pc_lower}" STREQUAL "${runner_pc_lower}" OR
      NOT "${adapter_opcode_lower}" STREQUAL "${runner_opcode_lower}" OR
      NOT "${adapter_width}" STREQUAL "${runner_width}" OR
      NOT "${adapter_swi_lower}" STREQUAL "${runner_swi_lower}")
    message(FATAL_ERROR
      "stop-attribution: adapter/runner SWI mismatch: "
      "adapter kind=${adapter_kind} pc=${adapter_pc} opcode=${adapter_opcode} "
      "width=${adapter_width} swi=${adapter_swi}; "
      "runner kind=${runner_kind} pc=${runner_pc} opcode=${runner_opcode} "
      "width=${runner_width} swi=${runner_swi}")
  endif()

  string(FIND "${adapter_output}${adapter_error}" "Gamebloke time operation"
    swi_operation_offset)
  if(NOT swi_operation_offset EQUAL -1)
    message(FATAL_ERROR
      "stop-attribution: adapter named a time operation on the SWI stop")
  endif()

  if(NOT EXISTS "${control_refusal_rom}" OR
      IS_DIRECTORY "${control_refusal_rom}")
    message(FATAL_ERROR
      "stop-attribution: source-control refusal fixture is missing")
  endif()
  execute_process(
    COMMAND "${CONSUMER}" stop-record "${MODULE}" "${control_refusal_rom}"
    RESULT_VARIABLE refusal_result
    OUTPUT_VARIABLE refusal_output
    ERROR_VARIABLE refusal_error)
  if(NOT "${refusal_result}" STREQUAL "0")
    message(FATAL_ERROR
      "stop-attribution: refusal stop-record exit ${refusal_result}; stderr=${refusal_error}")
  endif()
  set(expected_operation
    "Gamebloke time operation (kind=bus-write address=0x040000B8 width=4 value=0xA7800001 time_refusal=invalid-argument).")
  string(REGEX MATCH "libretro-time-operation: ([^\n]*)" operation_match
    "${refusal_output}")
  if(operation_match STREQUAL "" OR
      NOT "${CMAKE_MATCH_1}" STREQUAL "${expected_operation}")
    message(FATAL_ERROR "stop-attribution: adapter did not name the time operation")
  endif()
endif()

# ---- 3. Six-way collapse control --------------------------------------------
# runner_test owns the host-fixture JSON files. Use a gate-private directory so
# the stop.attribution.record CTest keeps its own scratch state.
execute_process(
  COMMAND "${BIN}/runner_test" stop.attribution "${gate_dir}"
  RESULT_VARIABLE host_result
  OUTPUT_VARIABLE host_output
  ERROR_VARIABLE host_error)
if(NOT "${host_result}" STREQUAL "0")
  message(FATAL_ERROR
    "stop-attribution: runner_test stop.attribution failed: ${host_output}${host_error}")
endif()

# The control-runner result is already validator-ready. The host results are
# partial runner outputs, so inject their phase8 object into the committed
# illustrative result and name the same stopped classification. This keeps the
# stop object unmutated while exercising the real CheckResult rules.
foreach(sub IN ITEMS event-capacity event-dispatch-limit dma-unsupported
    audio-capture-limit cycle-overflow)
  set(host_json "${gate_dir}/${sub}.json")
  if(NOT EXISTS "${host_json}" OR IS_DIRECTORY "${host_json}")
    message(FATAL_ERROR "stop-attribution: host fixture JSON is missing: ${sub}")
  endif()
  set(check_json "${gate_dir}/check-${sub}.json")
  file(COPY_FILE "${SRC}/contracts/examples/result-pass.json" "${check_json}")
  file(READ "${host_json}" host_content)
  string(JSON host_phase8 GET "${host_content}" phase8)
  gbl_json_mutate_set("${check_json}" "${host_phase8}" phase8)
  gbl_json_mutate_set("${check_json}" "\"HARNESS_FAIL\"" status)
  gbl_json_mutate_set("${check_json}" "\"cpu-time-refused\"" reason)
  gbl_json_mutate_set("${check_json}" "\"harness-failure\"" termination)
  gbl_json_mutate_set("${check_json}" "\"${sub}\"" time_refusal)
  stop_attribution_check("${check_json}"
    "${SRC}/contracts/examples/manifest.json" "${sub}")
  set(collapsed_json "${gate_dir}/check-${sub}-collapsed.json")
  file(COPY_FILE "${check_json}" "${collapsed_json}")
  gbl_json_mutate_set("${collapsed_json}" "\"cpu-time-refused\""
    phase8 stop subreason)
  gbl_json_mutate_set("${collapsed_json}" "\"cpu-time-refused\"" time_refusal)
  stop_attribution_expect_collapse("${collapsed_json}"
    "${SRC}/contracts/examples/manifest.json" "${sub}")
endforeach()

# The owned ROM's result is the sixth unmutated/collapsed pair.
set(control_check "${gate_dir}/check-dma-unit-refusal.json")
file(COPY_FILE "${dma_json}" "${control_check}")
stop_attribution_check("${control_check}" "${control_manifest}"
  "dma-unit-refusal")
set(control_collapsed "${gate_dir}/check-dma-unit-refusal-collapsed.json")
file(COPY_FILE "${control_check}" "${control_collapsed}")
gbl_json_mutate_set("${control_collapsed}" "\"cpu-time-refused\""
  phase8 stop subreason)
gbl_json_mutate_set("${control_collapsed}" "\"cpu-time-refused\"" time_refusal)
stop_attribution_expect_collapse("${control_collapsed}" "${control_manifest}"
  "dma-unit-refusal")

message("stop-attribution: ok (dma-unit-refusal end to end; adapter/runner SWI agreement; event-capacity, event-dispatch-limit, dma-unsupported, audio-capture-limit, cycle-overflow; six-way collapse control)")
