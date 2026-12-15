cmake_minimum_required(VERSION 3.25)

# progress.libretro-session: proves the default-off gamebloke_progress core
# option through the built module on owned guests. Each session is 32 runs with
# Start held at runs 8 and 9 (the slow guest draws again about 15 runs later;
# the runs are kept few because emulation is the cost), far short of the
# 600-frame scheduled report (the schedule itself is covered by progress.observer). Checked: the
# slow-progress and named-stop classes, no class (window-too-short) for a short
# window without new content, the sustained-blank members, a bounded report count, a fresh
# window after retro_reset, silence and identical frames with the option off,
# and one negative control. ci lane only; all content is owned synthetic.

set(gate_name "progress-libretro")
set(runs 32)

foreach(required IN ITEMS MODULE CONSUMER FIXTURES)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "${gate_name}: usage: -D${required}= is required")
  endif()
endforeach()

# session(<label> <rom> <out variable> <args>...); Start is held from run
# ${start_at}.
set(start_at 8)
function(session label rom out)
  file(SHA256 "${FIXTURES}/${rom}" rom_sha)
  execute_process(
    COMMAND "${CONSUMER}" --module "${MODULE}" --rom "${FIXTURES}/${rom}"
      --expect-sha "${rom_sha}" --runs "${runs}" --label "${label}"
      --option none --start-at "${start_at}" ${ARGN}
    RESULT_VARIABLE result OUTPUT_VARIABLE output ERROR_VARIABLE error
    TIMEOUT 20)
  if(NOT "${result}" STREQUAL "0")
    message(FATAL_ERROR
      "${gate_name}: ${label}: consumer exit ${result}: ${error}")
  endif()
  string(JSON accepted ERROR_VARIABLE json_error GET "${output}" load accepted)
  if(NOT "${json_error}" STREQUAL "NOTFOUND" OR NOT accepted)
    message(FATAL_ERROR "${gate_name}: ${label}: load was not accepted")
  endif()
  set(${out} "${output}" PARENT_SCOPE)
endfunction()

# judge(<out verdict> <report> <class>): the report count is bounded and every
# report in these short sessions has the class and an unreached sustained blank.
function(judge out report expected)
  set(${out} "PASS" PARENT_SCOPE)
  string(JSON count ERROR_VARIABLE count_error
    GET "${report}" progress line_count)
  if(NOT "${count_error}" STREQUAL "NOTFOUND" OR count LESS 3 OR
      count GREATER 9)
    set(${out} "FAIL report-count ${count}" PARENT_SCOPE)
    return()
  endif()
  math(EXPR remainder "${count} % 3")
  if(NOT remainder EQUAL 0)
    set(${out} "FAIL incomplete-report ${count}" PARENT_SCOPE)
    return()
  endif()
  math(EXPR last "${count} - 1")
  foreach(index RANGE 0 ${last} 3)
    math(EXPR delivery_index "${index} + 1")
    math(EXPR blank_index "${index} + 2")
    string(JSON head GET "${report}" progress lines ${index})
    string(JSON delivery GET "${report}" progress lines ${delivery_index})
    string(JSON blank GET "${report}" progress lines ${blank_index})
    if(NOT head MATCHES
       "^Gamebloke progress: class=${expected} scope=within-bound window_frames=[0-9]+ guest_frames=[0-9]+ guest_cycles=[0-9]+$")
      set(${out} "FAIL class-not-${expected}: ${head}" PARENT_SCOPE)
      return()
    endif()
    foreach(field IN ITEMS published unsampled new_content black_onset
        final_uniform final_uniform_since static_possible
        long_load_not_excluded bad_video_mode invalid_mask)
      if(NOT delivery MATCHES " ${field}=(true|false|null|[0-9]+) ")
        set(${out} "FAIL missing-${field}: ${delivery}" PARENT_SCOPE)
        return()
      endif()
    endforeach()
    if(NOT delivery MATCHES " audio_tearing=unmeasured$")
      set(${out} "FAIL audio-claim: ${delivery}" PARENT_SCOPE)
      return()
    endif()
    foreach(member IN ITEMS "min_frames=300" "reached=false"
        "onset_frame=null" "onset_frame_absolute=null" "new_content_after=0")
      string(FIND "${blank} " " sustained_blank.${member} " offset)
      if(offset EQUAL -1)
        set(${out} "FAIL sustained_blank.${member}: ${blank}" PARENT_SCOPE)
        return()
      endif()
    endforeach()
  endforeach()
endfunction()

function(require_class label report expected)
  judge(verdict "${report}" "${expected}")
  if(NOT verdict STREQUAL "PASS")
    message(FATAL_ERROR "${gate_name}: ${label}: ${verdict}")
  endif()
endfunction()

session(slow owned-progress-slow.gba slow --progress)
require_class(slow "${slow}" slow-progress)
session(stall owned-progress-stall.gba stall --progress)
require_class(stall "${stall}" "null reason=window-too-short")
session(named-stop owned-hle-frame-stop.gba stopped --progress)
require_class(named-stop "${stopped}" named-stop)

# Start after the stop opens no window: the stop report stays the only one.
set(start_at 25)
session(late-start owned-hle-frame-stop.gba late --progress)
set(start_at 8)
require_class(late-start "${late}" named-stop)
string(JSON count GET "${late}" progress line_count)
if(NOT count EQUAL 3)
  message(FATAL_ERROR "${gate_name}: late-start: ${count} lines, not 3")
endif()

# Reset before Start: the only report comes from a window in the new timeline.
session(after-reset owned-progress-slow.gba reset --progress --reset-after 4)
require_class(after-reset "${reset}" slow-progress)
string(JSON count GET "${reset}" progress line_count)
if(NOT count EQUAL 3)
  message(FATAL_ERROR "${gate_name}: after-reset: ${count} lines, not 3")
endif()

# Option off: no progress line, and the same frame on every run.
session(off owned-progress-slow.gba off)
string(JSON count GET "${off}" progress line_count)
if(NOT count EQUAL 0)
  message(FATAL_ERROR "${gate_name}: off: ${count} progress lines")
endif()
math(EXPR last "${runs} - 1")
foreach(index RANGE 0 ${last})
  string(JSON off_hash GET "${off}" runs ${index} frame_sha256)
  string(JSON on_hash GET "${slow}" runs ${index} frame_sha256)
  if("${off_hash}" STREQUAL "" OR NOT "${off_hash}" STREQUAL "${on_hash}")
    message(FATAL_ERROR
      "${gate_name}: off: frame differs at run index ${index}")
  endif()
endforeach()

# Negative control: the judge must refuse the short stall report as slow
# progress.
judge(verdict "${stall}" slow-progress)
if(NOT verdict MATCHES "^FAIL class-not-slow-progress")
  message(FATAL_ERROR
    "${gate_name}: control-stall-as-slow was not rejected: ${verdict}")
endif()
message(STATUS
  "${gate_name}: negative_control=control-stall-as-slow failed-as-expected")
message(STATUS "${gate_name}: ok (two classes, short window, reset, option-off identity)")
