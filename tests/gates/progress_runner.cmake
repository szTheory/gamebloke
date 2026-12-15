cmake_minimum_required(VERSION 3.25)

# progress.runner: proves the opt-in bounded progress member of gamebloke-run
# on owned guests.
#   slow-progress: the slow guest fades, blanks for 12 frames after Start and
#     draws a new pattern; a shorter bound reads guest-stall. A window shorter
#     than the blank span has no class unless it shows new content.
#   guest-stall: the stall guest is the fade-to-black control; with no Start it
#     is a static screen; the unpublished guest selects mode 6.
#   named-stop: a guest stop and a named time refusal.
# Bounds are short because every emulated frame costs time under sanitizers.
# The sustained blank, the three stall facts, byte-identical repeats and the
# flag-off result are checked, and negative controls run as child processes.
# The full set runs in the ci lane. A gamebloke frame costs seconds under
# AddressSanitizer, so SANITIZE=ON runs a few-frame subset of the same paths
# (observe, digest, render, named stop, refusals) and says so.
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
set(stall_rom "${fixtures}/owned-progress-stall.gba")
set(unpublished_rom "${fixtures}/owned-progress-unpublished.gba")
set(stop_rom "${fixtures}/owned-hle-frame-stop.gba")
set(refusal_rom "${fixtures}/owned-dma-source-control-refusal.gba")
set(work "${BIN}/progress-runner-gate")

# judge_delivering(<label> <json>): a publication for every completed frame.
function(judge_delivering label json)
  string(JSON published ERROR_VARIABLE published_error GET "${json}"
    progress delivery published)
  string(JSON frames ERROR_VARIABLE frames_error GET "${json}"
    progress guest frames_completed)
  if(NOT "${published_error}" STREQUAL "NOTFOUND" OR
      NOT "${frames_error}" STREQUAL "NOTFOUND" OR
      published LESS frames)
    message(FATAL_ERROR
      "${gate_name}: ${label}: published did not rise with frames: ${published} of ${frames}")
  endif()
endfunction()

# judge_class(<label> <json> <class>)
function(judge_class label json expected)
  string(JSON actual ERROR_VARIABLE json_error GET "${json}" progress class)
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR
      NOT "${actual}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "${gate_name}: ${label}: class is ${actual}, not ${expected}")
  endif()
endfunction()

if(DEFINED CASE AND "${CASE}" STREQUAL "judge")
  file(READ "${RESULT_FILE}" judged)
  if("${EXPECT}" STREQUAL "delivering")
    judge_delivering("${CONTROL}" "${judged}")
  else()
    judge_class("${CONTROL}" "${judged}" "${EXPECT}")
  endif()
  return()
endif()

foreach(path IN ITEMS "${runner}" "${slow_rom}" "${stall_rom}"
    "${unpublished_rom}" "${stop_rom}" "${refusal_rom}")
  if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
    message(FATAL_ERROR
      "${gate_name}: required generated input is missing: ${path}")
  endif()
endforeach()
file(MAKE_DIRECTORY "${work}")

# Start (mask 8) is pressed at the first cycle of guest frame 2. The slow
# guest's new pattern arrives about 15 frames later.
set(frame_cycles 280896)
math(EXPR anchor "2 * ${frame_cycles}")
set(long 24)
set(short 10)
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

# run_usage(<label> <args>...): a usage error with no result.
function(run_usage label)
  execute_process(
    COMMAND "${runner}" --rom "${slow_rom}" --cycles 1000 ${ARGN}
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
  if(NOT "${result}" STREQUAL "2" OR NOT "${output}" STREQUAL "")
    message(FATAL_ERROR
      "${gate_name}: ${label} exit ${result}, expected usage error: ${output}")
  endif()
endfunction()

# run_bound(<label> <rom> <frames after anchor> <out variable> <args>...)
function(run_bound label rom frames out)
  math(EXPR budget "${anchor} + ${frames} * ${frame_cycles}")
  run_runner("${label}" 1 output --rom "${rom}" --input-script "${script}"
    --cycles "${budget}" --progress-after-cycle "${anchor}" ${ARGN})
  set(${out} "${output}" PARENT_SCOPE)
endfunction()

if(SANITIZE)
  # Four frames reach the first blank publication after the two fade frames.
  run_bound(sanitize-slow "${slow_rom}" 4 sanitize_json
    --progress-blank-frames 4)
  judge_class(sanitize-slow "${sanitize_json}" guest-stall)
  expect_positive(sanitize-slow "${sanitize_json}" progress delivery published)
  expect_positive(sanitize-slow "${sanitize_json}"
    progress delivery content_changes)
  run_runner(sanitize-refusal 1 sanitize_refusal --rom "${refusal_rom}"
    --cycles 20000 --progress-after-cycle 0)
  judge_class(sanitize-refusal "${sanitize_refusal}" named-stop)
  run_usage(span-without-anchor --progress-blank-frames 10)
  run_usage(anchor-malformed --progress-after-cycle 1x)
  message("${gate_name}: ok (sanitizer subset only; the full class and control set runs in the ci lane)")
  return()
endif()

# The span of 10 does not change the class; it also carries the reached case.
run_bound(slow-long "${slow_rom}" ${long} slow_long
  --progress-blank-frames 10)
expect_field(slow-long "${slow_long}" gamebloke-progress-1 progress model)
expect_field(slow-long "${slow_long}" slow-progress progress class)
expect_type(slow-long "${slow_long}" NULL progress unclassified_reason)
expect_field(slow-long "${slow_long}" within-bound progress scope)
expect_field(slow-long "${slow_long}" "${anchor}" progress anchor_cycle)
expect_positive(slow-long "${slow_long}" progress guest frames_completed)
expect_positive(slow-long "${slow_long}" progress delivery published)
expect_positive(slow-long "${slow_long}" progress delivery black_onset_frame)
expect_positive(slow-long "${slow_long}" progress delivery new_content)
expect_field(slow-long "${slow_long}" unmeasured progress audio_tearing)

# Negative control for the bound: the same guest and script, stopped while the
# screen is still blank.
run_bound(slow-short "${slow_rom}" ${short} slow_short
  --progress-blank-frames ${short})
expect_field(slow-short "${slow_short}" guest-stall progress class)
expect_positive(slow-short "${slow_short}" progress delivery content_changes)
expect_field(slow-short "${slow_short}" 0 progress delivery new_content)
expect_field(slow-short "${slow_short}" ON
  progress stall_facts long_load_not_excluded)

# The sustained blank: the span decides, with the same guest and bound.
expect_field(slow-long "${slow_long}" ON progress sustained_blank reached)
expect_field(slow-long "${slow_long}" 10
  progress sustained_blank min_frames)
expect_positive(slow-long "${slow_long}"
  progress sustained_blank onset_frame)
expect_positive(slow-long "${slow_long}"
  progress sustained_blank new_content_after)
run_bound(slow-span-60 "${slow_rom}" ${long} slow_span_60
  --progress-blank-frames 60)
expect_field(slow-span-60 "${slow_span_60}" OFF
  progress sustained_blank reached)
expect_type(slow-span-60 "${slow_span_60}" NULL
  progress sustained_blank onset_frame)

# Fade to black with nothing after it: changes before the blank stay reported
# and are not progress.
run_bound(stall "${stall_rom}" ${long} stall_json --progress-blank-frames 10)
judge_class(stall "${stall_json}" guest-stall)
expect_positive(stall "${stall_json}" progress guest frames_completed)
expect_positive(stall "${stall_json}" progress delivery content_changes)
expect_field(stall "${stall_json}" 0 progress delivery new_content)
expect_field(stall "${stall_json}" ON progress delivery final_uniform)
expect_field(stall "${stall_json}" ON progress sustained_blank reached)
expect_field(stall "${stall_json}" 0
  progress sustained_blank new_content_after)
expect_field(stall "${stall_json}" ON
  progress stall_facts long_load_not_excluded)
expect_field(stall "${stall_json}" OFF
  progress stall_facts static_screen_awaiting_input_possible)

# No Start: the first pattern stays on screen.
math(EXPR budget "${anchor} + ${long} * ${frame_cycles}")
run_runner(static 1 static_json --rom "${stall_rom}" --cycles "${budget}"
  --progress-after-cycle "${anchor}" --progress-blank-frames ${short})
judge_class(static "${static_json}" guest-stall)
expect_field(static "${static_json}" ON
  progress stall_facts static_screen_awaiting_input_possible)
expect_field(static "${static_json}" OFF
  progress stall_facts long_load_not_excluded)

# Mode 6: guest time advances while delivery is flat.
run_bound(unpublished "${unpublished_rom}" ${long} unpublished_json
  --progress-blank-frames ${short})
judge_class(unpublished "${unpublished_json}" guest-stall)
expect_field(unpublished "${unpublished_json}" ON
  progress stall_facts unpublishable_video_mode)
expect_positive(unpublished "${unpublished_json}"
  progress delivery invalid_reason_mask)
string(JSON frames GET "${unpublished_json}" progress guest frames_completed)
string(JSON published GET "${unpublished_json}" progress delivery published)
if(NOT frames GREATER published)
  message(FATAL_ERROR
    "${gate_name}: unpublished: frames ${frames} did not pass published ${published}")
endif()

# A guest stop and a named time refusal are both named-stop.
# The stop guest fills its whole background first, so it stops after some
# frames; an anchor at this budget is therefore after the stop.
math(EXPR stop_budget "20 * ${frame_cycles}")
run_runner(frame-stop 1 stop_json --rom "${stop_rom}" --cycles "${stop_budget}"
  --progress-after-cycle 0)
judge_class(frame-stop "${stop_json}" named-stop)
expect_field(frame-stop "${stop_json}" GUEST_STOP status)
expect_field(frame-stop "${stop_json}" OFF progress stopped_before_anchor)
run_runner(early-stop 1 early_json --rom "${stop_rom}" --cycles "${stop_budget}"
  --progress-after-cycle "${stop_budget}")
judge_class(early-stop "${early_json}" named-stop)
expect_field(early-stop "${early_json}" ON progress stopped_before_anchor)
run_runner(time-refusal 1 refusal_json --rom "${refusal_rom}"
  --cycles "${stop_budget}" --progress-after-cycle 0)
judge_class(time-refusal "${refusal_json}" named-stop)
expect_field(time-refusal "${refusal_json}" HARNESS_FAIL status)
expect_field(time-refusal "${refusal_json}" cpu-time-refused reason)

# Control: the same stop guest, bounded before it stops, is not named-stop.
# Its window is far shorter than the default span, so it is no stall either.
run_runner(before-stop 1 before_json --rom "${stop_rom}" --cycles 1000
  --progress-after-cycle 0)
expect_type(before-stop "${before_json}" NULL progress class)
expect_field(before-stop "${before_json}" window-too-short
  progress unclassified_reason)
expect_field(before-stop "${before_json}" 300
  progress sustained_blank min_frames)

# A bound that does not exceed the anchor is not classified.
run_runner(short-bound 1 unbounded_json --rom "${slow_rom}" --cycles 1000
  --progress-after-cycle "${anchor}")
expect_type(short-bound "${unbounded_json}" NULL progress class)
expect_field(short-bound "${unbounded_json}" bound-not-beyond-anchor
  progress unclassified_reason)

# Identical runs are byte-identical, and the flag only adds the progress member.
run_bound(slow-repeat "${slow_rom}" ${long} slow_again
  --progress-blank-frames 10)
if(NOT "${slow_again}" STREQUAL "${slow_long}")
  message(FATAL_ERROR "${gate_name}: two identical flag-on runs differ")
endif()
math(EXPR budget "${anchor} + ${long} * ${frame_cycles}")
run_runner(flag-off 1 off_json --rom "${slow_rom}" --input-script "${script}"
  --cycles "${budget}")
string(JSON off_type ERROR_VARIABLE off_error TYPE "${off_json}" progress)
if("${off_error}" STREQUAL "NOTFOUND")
  message(FATAL_ERROR "${gate_name}: flag-off result has a progress member")
endif()
string(JSON stripped REMOVE "${slow_long}" progress)
string(JSON same EQUAL "${stripped}" "${off_json}")
if(NOT same)
  message(FATAL_ERROR
    "${gate_name}: flag-on result differs from flag-off beyond progress")
endif()

# The span option is refused without the anchor, and zero is refused.
run_usage(span-without-anchor --progress-blank-frames 10)
run_usage(span-zero --progress-after-cycle 0 --progress-blank-frames 0)
run_usage(anchor-malformed --progress-after-cycle 1x)

# expect_rejected(<control> <expect> <json> <needle>)
function(expect_rejected control_name expectation json needle)
  set(result_file "${work}/${control_name}.json")
  file(WRITE "${result_file}" "${json}")
  execute_process(
    COMMAND "${CMAKE_COMMAND}"
      "-DSRC=${SRC}" "-DBIN=${BIN}" -DCASE=judge
      "-DCONTROL=${control_name}" "-DEXPECT=${expectation}"
      "-DRESULT_FILE=${result_file}"
      -P "${SRC}/tests/gates/progress_runner.cmake"
    RESULT_VARIABLE control_result
    OUTPUT_VARIABLE control_output
    ERROR_VARIABLE control_error)
  if("${control_result}" STREQUAL "0")
    message(FATAL_ERROR "${gate_name}: ${control_name} unexpectedly passed")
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

# The delivery judge accepts the slow guest, so its rejection below is real.
judge_delivering(slow-delivering "${slow_long}")
expect_rejected(control-unpublished-delivering delivering "${unpublished_json}"
  "published did not rise")
expect_rejected(control-slow-as-stall guest-stall "${slow_long}"
  "class is slow-progress")

message("${gate_name}: ok (three classes on owned guests; sustained blank, stall facts, repeat and flag-off identity; two negative controls rejected)")
