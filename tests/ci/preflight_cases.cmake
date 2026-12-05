cmake_minimum_required(VERSION 3.25)
if(NOT DEFINED SRC OR NOT DEFINED BIN)
  message(FATAL_ERROR "ci-preflight-controls: SRC and BIN required")
endif()
get_filename_component(SRC "${SRC}" ABSOLUTE)
get_filename_component(BIN "${BIN}" ABSOLUTE)
file(MAKE_DIRECTORY "${BIN}")
file(READ "${SRC}/.github/workflows/ci.yml" original)
function(control label before after reason)
  string(REPLACE "${before}" "${after}" changed "${original}")
  if(changed STREQUAL original)
    message(FATAL_ERROR "ci-preflight-controls: no-mutation:${label}")
  endif()
  file(WRITE "${BIN}/${label}.yml" "${changed}")
  execute_process(COMMAND "${CMAKE_COMMAND}" "-DSRC=${SRC}"
    "-DWORKFLOW=${BIN}/${label}.yml" -P "${SRC}/cmake/CiPreflight.cmake"
    RESULT_VARIABLE rc OUTPUT_VARIABLE output ERROR_VARIABLE error)
  if(rc STREQUAL "0" OR NOT "${output}${error}" MATCHES "${reason}")
    message(FATAL_ERROR "ci-preflight-controls: missed:${label}:${output}${error}")
  endif()
  message(STATUS "ci-preflight-controls: ${label} refused")
endfunction()
control(missing-budget "            minutes: 14\n" "" "workflow-budget-matrix-mismatch")
control(raised-linux-native "id: GNU\n            minutes: 12" "id: GNU\n            minutes: 13" "workflow-budget-matrix-mismatch")
control(old-linux-native "id: GNU\n            minutes: 12" "id: GNU\n            minutes: 8" "workflow-budget-matrix-mismatch")
control(raised-linux-diagnostic "id: GNU\n            minutes: 15" "id: GNU\n            minutes: 16" "workflow-budget-matrix-mismatch")
control(old-linux-diagnostic "id: GNU\n            minutes: 15" "id: GNU\n            minutes: 9" "workflow-budget-matrix-mismatch")
control(raised-macos-native "id: AppleClang\n            minutes: 14" "id: AppleClang\n            minutes: 15" "workflow-budget-matrix-mismatch")
control(old-macos-native "id: AppleClang\n            minutes: 14" "id: AppleClang\n            minutes: 8" "workflow-budget-matrix-mismatch")
control(raised-macos-arm [=[host: darwin-arm64
            group: arm
            cc: cc
            id: AppleClang
            minutes: 15]=] [=[host: darwin-arm64
            group: arm
            cc: cc
            id: AppleClang
            minutes: 16]=] "workflow-budget-matrix-mismatch")
control(old-macos-arm [=[host: darwin-arm64
            group: arm
            cc: cc
            id: AppleClang
            minutes: 15]=] [=[host: darwin-arm64
            group: arm
            cc: cc
            id: AppleClang
            minutes: 10]=] "workflow-budget-matrix-mismatch")
control(raised-macos-thumb [=[host: darwin-arm64
            group: thumb
            cc: cc
            id: AppleClang
            minutes: 9]=] [=[host: darwin-arm64
            group: thumb
            cc: cc
            id: AppleClang
            minutes: 10]=] "workflow-budget-matrix-mismatch")
control(old-macos-thumb [=[host: darwin-arm64
            group: thumb
            cc: cc
            id: AppleClang
            minutes: 9]=] [=[host: darwin-arm64
            group: thumb
            cc: cc
            id: AppleClang
            minutes: 6]=] "workflow-budget-matrix-mismatch")
control(swapped-group "group: arm" "group: thumb" "workflow-budget-matrix-mismatch")
control(wrong-platform "host: darwin-arm64" "host: linux-x64" "workflow-budget-matrix-mismatch")
control(renamed-build "name: build (" "name: renamed (" "workflow-job-name-mismatch")
control(unknown-job "  asan:\n" "  unknown:\n" "workflow-job-set-mismatch")
control(duplicate-job "  asan:\n" "  asan:\n  asan:\n" "workflow-job-set-mismatch")
control(missing-hygiene-gate "needs: [changes, hygiene]" "needs: changes" "workflow-hygiene-gate-missing")
control(wrong-timeout [=[timeout-minutes: ${{ matrix.minutes }}]=] "timeout-minutes: 5" "workflow-job-timeout-mismatch")
control(wrong-pin "GBL_PRODUCER_HEAD: 85c361edfd6b56640e68e64c5e32527f85408836"
  "GBL_PRODUCER_HEAD: c3d0000000000000000000000000000000000000" "workflow-producer-pin-mismatch")
control(shallow-checkouts "fetch-depth: 0" "fetch-depth: 1" "workflow-full-history-required")
control(missing-history "          fetch-depth: 0\n" "" "workflow-full-history-required")
execute_process(COMMAND "${CMAKE_COMMAND}" "-DSRC=${SRC}"
  "-DBIN=${BIN}/admission" -P "${SRC}/tests/ci/admission_cases.cmake"
  RESULT_VARIABLE admission_rc OUTPUT_VARIABLE admission_out ERROR_VARIABLE admission_err)
if(NOT admission_rc STREQUAL "0")
  message(FATAL_ERROR "ci-preflight-controls: admission-controls-failed:${admission_out}${admission_err}")
endif()
execute_process(COMMAND "${CMAKE_COMMAND}" -E env GBL_PRODUCER_HEAD=wrong
  "${CMAKE_COMMAND}" "-DSRC=${SRC}" -P "${SRC}/cmake/CiPreflight.cmake"
  RESULT_VARIABLE rc OUTPUT_VARIABLE output ERROR_VARIABLE error)
if(rc STREQUAL "0" OR NOT "${output}${error}" MATCHES "producer-pin-mismatch")
  message(FATAL_ERROR "ci-preflight-controls: missing-env-pin-refusal")
endif()
message(STATUS "ci-preflight-controls: exact workflow and source-binding refusals passed")
foreach(lane IN ITEMS ci asan diagnostics)
  set(ci false)
  if(NOT lane STREQUAL "diagnostics")
    set(ci true)
  endif()
  execute_process(COMMAND "${CMAKE_COMMAND}" -E env "CI=${ci}" "${CMAKE_COMMAND}"
    "-DSRC=${SRC}" "-DGBL_LANE=${lane}" -DGBL_DIAGNOSTIC_STAGE=proof
    -P "${SRC}/cmake/CiPreflight.cmake"
    RESULT_VARIABLE rc OUTPUT_VARIABLE output ERROR_VARIABLE error)
  if(rc STREQUAL "0" OR NOT "${output}${error}" MATCHES "required-proof-stage-forbidden")
    message(FATAL_ERROR "ci-preflight-controls: required-proof-escape:${lane}:${output}${error}")
  endif()
endforeach()
