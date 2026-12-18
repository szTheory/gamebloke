cmake_minimum_required(VERSION 3.25)

# Include-only judge for the Libretro session report (schema
# gamebloke.libretro-session/1). Constants and functions only: the including
# gate or validator decides when anything runs. Report text is read only
# through string(JSON ... ERROR_VARIABLE), every field is type-checked before
# use, and the text is never evaluated.
#
# The Phase 40 oracle supplies the START mask, the epoch window constants and
# the sample classifier. The Libretro boundary never exposes master cycles, so
# this file adds a run-index judge instead of reusing the cycle-based
# transition judge: run k corresponds to oracle epoch k-1.

include("${CMAKE_CURRENT_LIST_DIR}/rkanoid_witness_oracle.cmake")

set(SESSION_SCHEMA "gamebloke.libretro-session/1")
math(EXPR SESSION_FIRST_RUN "${WITNESS_FIRST_EPOCH} + 1")
set(SESSION_JUDGED_RUNS "${WITNESS_EPOCHS}")
math(EXPR SESSION_BOUND_RUN "${WITNESS_BOUND_EPOCH} + 1")
math(EXPR SESSION_MIN_RUNS "${SESSION_FIRST_RUN} + ${SESSION_JUDGED_RUNS} - 1")

# Seconds the gate worker may spend before it must report a stage-named
# failure itself (the supervisor limit and the CTest limit sit above it).
set(SESSION_WORKER_BUDGET 150)

# Duty rule: core time over wall time of the SAME report, in permille. It is
# self-relative, so it does not depend on host speed. It detects "the consumer
# starved the core", not "the core is too slow". ratio_ppm is deliberately not
# read by any rule (PROF-04: the speed ratio is never thresholded).
set(SESSION_MIN_DUTY_PERMILLE 500)
# Audio identity: produced is recomputed from the frame count, so it does not
# rest on any counter the consumer maintains. The tolerance covers fractional
# frame rounding between the adapter accumulator and the closed form.
set(SESSION_AUDIO_TOLERANCE_FRAMES 2)
set(SESSION_FIRST_RUN_CYCLES 197120)
set(SESSION_CYCLES_PER_FRAME 280896)
# 16777216 guest cycles per second over 32768 audio frames per second.
set(SESSION_AUDIO_CYCLES_PER_FRAME 512)

# Check TYPE:dotted.path specs against a report. NUMBER specs must also be
# unsigned decimal text so later math() calls cannot misread them.
# NULLABLE_NUMBER accepts a JSON NUMBER of unsigned decimal text or NULL. The
# out variable receives PASS or "FAIL report-malformed:PATH".
function(session_check_fields out json)
  foreach(spec IN LISTS ARGN)
    if(NOT spec MATCHES "^([A-Z_]+):(.+)$")
      message(FATAL_ERROR "session_check_fields: bad spec '${spec}'")
    endif()
    set(wanted_type "${CMAKE_MATCH_1}")
    set(dotted "${CMAKE_MATCH_2}")
    string(REPLACE "." ";" path "${dotted}")
    string(JSON actual_type ERROR_VARIABLE type_error TYPE "${json}" ${path})
    if(NOT type_error STREQUAL "NOTFOUND")
      set(${out} "FAIL report-malformed:${dotted}" PARENT_SCOPE)
      return()
    endif()
    if(wanted_type STREQUAL "NULLABLE_NUMBER")
      if(actual_type STREQUAL "NULL")
        continue()
      endif()
      if(NOT actual_type STREQUAL "NUMBER")
        set(${out} "FAIL report-malformed:${dotted}" PARENT_SCOPE)
        return()
      endif()
    elseif(NOT actual_type STREQUAL wanted_type)
      set(${out} "FAIL report-malformed:${dotted}" PARENT_SCOPE)
      return()
    endif()
    if(wanted_type STREQUAL "NUMBER" OR wanted_type STREQUAL "NULLABLE_NUMBER")
      string(JSON value ERROR_VARIABLE value_error GET "${json}" ${path})
      if(NOT value_error STREQUAL "NOTFOUND" OR NOT value MATCHES "^[0-9]+$")
        set(${out} "FAIL report-malformed:${dotted}" PARENT_SCOPE)
        return()
      endif()
    endif()
  endforeach()
  set(${out} PASS PARENT_SCOPE)
endfunction()

# Judge one report. The out variable receives PASS, or FAIL followed by a space
# and one stable reason. On PASS the parent scope also receives
# <out>_FIRST_RUN (first IN_GAME run) and <out>_STABLE (IN_GAME runs from there
# to the last judged run).
function(session_evaluate_report out report_json expected_image_sha expected_blocks)
  # --- stage 1: shape ---------------------------------------------------------
  string(JSON root_type ERROR_VARIABLE root_error TYPE "${report_json}")
  if(NOT root_error STREQUAL "NOTFOUND" OR NOT root_type STREQUAL "OBJECT")
    set(${out} "FAIL report-malformed:root" PARENT_SCOPE)
    return()
  endif()
  session_check_fields(shape "${report_json}"
    STRING:schema_version STRING:label
    STRING:build.core_version STRING:build.module
    STRING:fixture.image_sha256 NUMBER:fixture.bytes
    STRING:profile.machine STRING:profile.boot STRING:profile.bios
    NUMBER:schedule.runs NUMBER:schedule.press_run NUMBER:schedule.hold_runs
    NUMBER:schedule.mask STRING:schedule.sink_accept NUMBER:schedule.throttle_k
    NUMBER:schedule.a_run NUMBER:schedule.right_run NUMBER:schedule.action_hold_runs
    STRING:schedule.audio_status
    NUMBER:deterministic.frames_delivered NUMBER:deterministic.video_null_callbacks
    NUMBER:deterministic.video_hash_duplicates NUMBER:deterministic.guest_cycles_derived
    NUMBER:deterministic.memory.system_ram_before_load
    NUMBER:deterministic.memory.system_ram_size NUMBER:deterministic.memory.save_ram_size
    NUMBER:deterministic.audio.offered_total NUMBER:deterministic.audio.consumed
    NUMBER:deterministic.audio.queued_end NUMBER:deterministic.audio.produced_derived
    BOOLEAN:deterministic.audio.produced_is_derived
    NUMBER:deterministic.audio.overrun_runs NUMBER:deterministic.audio.underrun_runs
    BOOLEAN:deterministic.audio.overrun_warning_seen
    NUMBER:deterministic.audio.single_sample_calls
    ARRAY:deterministic.samples
    NUMBER:telemetry.window_lines NUMBER:telemetry.session_lines
    NUMBER:telemetry.session_frames NUMBER:telemetry.session_wall_ns
    STRING:telemetry.audio_status
    NULLABLE_NUMBER:telemetry.audio_underrun_likely
    NULLABLE_NUMBER:telemetry.audio_occupancy_min
    NUMBER:observation.wall_ns NUMBER:observation.core_run_ns
    NUMBER:observation.core_duty_permille NUMBER:observation.ratio_ppm)
  if(NOT shape STREQUAL "PASS")
    set(${out} "${shape}" PARENT_SCOPE)
    return()
  endif()
  string(JSON schema GET "${report_json}" schema_version)
  if(NOT schema STREQUAL SESSION_SCHEMA)
    set(${out} "FAIL report-malformed:schema_version" PARENT_SCOPE)
    return()
  endif()
  string(JSON runs GET "${report_json}" schedule runs)
  string(JSON sample_count LENGTH "${report_json}" deterministic samples)
  if(NOT runs EQUAL sample_count OR runs EQUAL 0)
    set(${out} "FAIL report-malformed:deterministic.samples" PARENT_SCOPE)
    return()
  endif()
  set(sample_run_fields NUMBER:run NUMBER:video_frame_ok NUMBER:menu_ret_count
    NUMBER:game_ret_count NUMBER:blocks_total NUMBER:blocks_bonusx_nonzero
    STRING:frame_sha256 NUMBER:audio_offered NUMBER:audio_accepted)
  math(EXPR last_sample "${sample_count} - 1")
  foreach(index RANGE ${last_sample})
    string(JSON sample ERROR_VARIABLE sample_error GET "${report_json}" deterministic samples ${index})
    if(NOT sample_error STREQUAL "NOTFOUND")
      set(${out} "FAIL report-malformed:deterministic.samples.${index}" PARENT_SCOPE)
      return()
    endif()
    session_check_fields(sample_shape "${sample}" ${sample_run_fields})
    if(NOT sample_shape STREQUAL "PASS")
      string(REGEX REPLACE "^FAIL report-malformed:" "" bad_field "${sample_shape}")
      set(${out} "FAIL report-malformed:deterministic.samples.${index}.${bad_field}" PARENT_SCOPE)
      return()
    endif()
    string(JSON sample_run GET "${sample}" run)
    math(EXPR expected_run "${index} + 1")
    if(NOT sample_run EQUAL expected_run)
      set(${out} "FAIL report-malformed:deterministic.samples.${index}.run" PARENT_SCOPE)
      return()
    endif()
    string(JSON frame_ok GET "${sample}" video_frame_ok)
    if(NOT frame_ok EQUAL 0 AND NOT frame_ok EQUAL 1)
      set(${out} "FAIL report-malformed:deterministic.samples.${index}.video_frame_ok" PARENT_SCOPE)
      return()
    endif()
  endforeach()

  # --- stage 2: binding, profile and schedule ---------------------------------
  string(JSON image_sha GET "${report_json}" fixture image_sha256)
  if(NOT image_sha STREQUAL "${expected_image_sha}")
    set(${out} "FAIL image-sha-mismatch" PARENT_SCOPE)
    return()
  endif()
  string(JSON machine GET "${report_json}" profile machine)
  string(JSON boot GET "${report_json}" profile boot)
  string(JSON bios GET "${report_json}" profile bios)
  if(NOT machine STREQUAL "agb" OR NOT boot STREQUAL "direct-start" OR
     NOT bios STREQUAL "none")
    set(${out} "FAIL profile-mismatch" PARENT_SCOPE)
    return()
  endif()
  string(JSON mask GET "${report_json}" schedule mask)
  if(NOT mask EQUAL WITNESS_START_MASK)
    set(${out} "FAIL schedule-mismatch" PARENT_SCOPE)
    return()
  endif()
  # A play input must fall inside the judged run window; otherwise the oracle
  # never observes it. A zero run index means the input is not scheduled.
  string(JSON a_run GET "${report_json}" schedule a_run)
  string(JSON right_run GET "${report_json}" schedule right_run)
  math(EXPR last_judged_run "${SESSION_FIRST_RUN} + ${SESSION_JUDGED_RUNS} - 1")
  set(bad_play_run "")
  if(NOT a_run EQUAL 0 AND
     (a_run LESS SESSION_FIRST_RUN OR a_run GREATER last_judged_run))
    set(bad_play_run "${a_run}")
  endif()
  if(NOT right_run EQUAL 0 AND
     (right_run LESS SESSION_FIRST_RUN OR right_run GREATER last_judged_run))
    if(bad_play_run STREQUAL "" OR right_run LESS bad_play_run)
      set(bad_play_run "${right_run}")
    endif()
  endif()
  if(NOT bad_play_run STREQUAL "")
    set(${out} "FAIL play-input-outside-judged-window:${bad_play_run}" PARENT_SCOPE)
    return()
  endif()

  # --- stage 2b: duty, frames, audio ------------------------------------------
  string(JSON duty GET "${report_json}" observation core_duty_permille)
  if(duty GREATER 1000)
    set(${out} "FAIL report-malformed:observation.core_duty_permille" PARENT_SCOPE)
    return()
  endif()
  if(duty LESS SESSION_MIN_DUTY_PERMILLE)
    set(${out} "FAIL core-duty-low" PARENT_SCOPE)
    return()
  endif()

  string(JSON frames GET "${report_json}" deterministic frames_delivered)
  string(JSON null_callbacks GET "${report_json}" deterministic video_null_callbacks)
  if(NOT frames EQUAL runs)
    set(${out} "FAIL frames-delivered-mismatch" PARENT_SCOPE)
    return()
  endif()
  if(NOT null_callbacks EQUAL 0)
    set(${out} "FAIL video-null-callbacks" PARENT_SCOPE)
    return()
  endif()

  # The identity below is exact only while nothing is dropped, which is
  # precisely the failure it exists to expose.
  math(EXPR expected_cycles
    "${SESSION_FIRST_RUN_CYCLES} + (${frames} - 1) * ${SESSION_CYCLES_PER_FRAME}")
  math(EXPR expected_produced "${expected_cycles} / ${SESSION_AUDIO_CYCLES_PER_FRAME}")
  string(JSON reported_cycles GET "${report_json}" deterministic guest_cycles_derived)
  string(JSON produced GET "${report_json}" deterministic audio produced_derived)
  string(JSON produced_flag GET "${report_json}" deterministic audio produced_is_derived)
  string(JSON single_calls GET "${report_json}" deterministic audio single_sample_calls)
  string(JSON consumed GET "${report_json}" deterministic audio consumed)
  string(JSON offered GET "${report_json}" deterministic audio offered_total)
  string(JSON queued GET "${report_json}" deterministic audio queued_end)
  string(JSON overrun_runs GET "${report_json}" deterministic audio overrun_runs)
  string(JSON underrun_runs GET "${report_json}" deterministic audio underrun_runs)
  string(JSON overrun_seen GET "${report_json}" deterministic audio overrun_warning_seen)
  if(NOT reported_cycles EQUAL expected_cycles OR NOT produced EQUAL expected_produced OR
     NOT produced_flag OR NOT single_calls EQUAL 0 OR consumed GREATER offered)
    set(${out} "FAIL audio-counters-inconsistent" PARENT_SCOPE)
    return()
  endif()
  math(EXPR accounted "${consumed} + ${queued}")
  math(EXPR delta "${expected_produced} - ${accounted}")
  math(EXPR negative_tolerance "0 - ${SESSION_AUDIO_TOLERANCE_FRAMES}")
  if(delta LESS negative_tolerance)
    set(${out} "FAIL audio-counters-inconsistent" PARENT_SCOPE)
    return()
  endif()
  if(delta GREATER SESSION_AUDIO_TOLERANCE_FRAMES)
    set(${out} "FAIL audio-queue-overrun" PARENT_SCOPE)
    return()
  endif()
  if(overrun_runs GREATER 0 OR overrun_seen)
    set(${out} "FAIL audio-queue-overrun" PARENT_SCOPE)
    return()
  endif()
  if(underrun_runs GREATER 0)
    set(${out} "FAIL audio-queue-underrun" PARENT_SCOPE)
    return()
  endif()
  # video_hash_duplicates is type-checked in stage 1 and never judged.

  # --- stage 2c: telemetry and audio status ----------------------------------
  # The core writes one session line on unload and one window line per 300
  # guest frames. The report must carry exactly the session line and the window
  # count implied by the run count. A null underrun or occupancy means the
  # consumer refused the callback; it is never a measured zero.
  string(JSON window_lines GET "${report_json}" telemetry window_lines)
  string(JSON session_lines GET "${report_json}" telemetry session_lines)
  string(JSON session_frames GET "${report_json}" telemetry session_frames)
  string(JSON session_wall_ns GET "${report_json}" telemetry session_wall_ns)
  if(NOT session_lines EQUAL 1)
    set(${out} "FAIL telemetry-session-count" PARENT_SCOPE)
    return()
  endif()
  # The session line covers exactly the completed retro_run calls, so on the
  # passing path session_frames equals the run count. A short line means the
  # core stopped counting before the schedule ended.
  if(NOT session_frames EQUAL runs)
    set(${out} "FAIL telemetry-session-frames" PARENT_SCOPE)
    return()
  endif()
  if(session_wall_ns LESS 1)
    set(${out} "FAIL telemetry-session-wall" PARENT_SCOPE)
    return()
  endif()
  math(EXPR expected_window_lines "${runs} / 300")
  if(NOT window_lines EQUAL expected_window_lines)
    set(${out} "FAIL telemetry-window-count" PARENT_SCOPE)
    return()
  endif()
  string(JSON schedule_audio GET "${report_json}" schedule audio_status)
  string(JSON telemetry_audio GET "${report_json}" telemetry audio_status)
  # Reject an unknown enum before the consistency rules, so a value outside the
  # schema cannot skip every audio-status rule.
  if(NOT schedule_audio STREQUAL "accept" AND NOT schedule_audio STREQUAL "refuse")
    set(${out} "FAIL report-malformed:schedule.audio_status" PARENT_SCOPE)
    return()
  endif()
  if(NOT telemetry_audio STREQUAL "available" AND
     NOT telemetry_audio STREQUAL "inactive" AND
     NOT telemetry_audio STREQUAL "unavailable")
    set(${out} "FAIL report-malformed:telemetry.audio_status" PARENT_SCOPE)
    return()
  endif()
  string(JSON underrun_type TYPE "${report_json}" telemetry audio_underrun_likely)
  string(JSON occupancy_type TYPE "${report_json}" telemetry audio_occupancy_min)
  if(telemetry_audio STREQUAL "unavailable" OR telemetry_audio STREQUAL "inactive")
    if(NOT underrun_type STREQUAL "NULL" OR NOT occupancy_type STREQUAL "NULL")
      set(${out} "FAIL audio-status-inconsistent" PARENT_SCOPE)
      return()
    endif()
  endif()
  if(schedule_audio STREQUAL "refuse")
    if(NOT telemetry_audio STREQUAL "unavailable" OR
       NOT underrun_type STREQUAL "NULL" OR NOT occupancy_type STREQUAL "NULL")
      set(${out} "FAIL audio-status-inconsistent" PARENT_SCOPE)
      return()
    endif()
  elseif(schedule_audio STREQUAL "accept")
    if(NOT telemetry_audio STREQUAL "available" OR
       underrun_type STREQUAL "NULL" OR occupancy_type STREQUAL "NULL")
      set(${out} "FAIL audio-status-inconsistent" PARENT_SCOPE)
      return()
    endif()
  endif()

  # --- stage 3: transition (run-index judge) ----------------------------------
  if(runs LESS SESSION_MIN_RUNS)
    set(${out} "FAIL too-few-runs" PARENT_SCOPE)
    return()
  endif()
  string(JSON press_run GET "${report_json}" schedule press_run)
  math(EXPR last_judged "${SESSION_FIRST_RUN} + ${SESSION_JUDGED_RUNS} - 1")
  set(classes "")
  foreach(run RANGE ${SESSION_FIRST_RUN} ${last_judged})
    math(EXPR index "${run} - 1")
    string(JSON sample GET "${report_json}" deterministic samples ${index})
    # video_frame_ok is frame delivery, not capture completeness: the adapter
    # delivers stale pixels when a capture is incomplete, so this maps to the
    # oracle capture_state 2 (frame delivered) or 0, and claims nothing about
    # per-run capture completeness.
    string(JSON frame_ok GET "${sample}" video_frame_ok)
    if(frame_ok EQUAL 1)
      set(capture_state 2)
    else()
      set(capture_state 0)
    endif()
    set(oracle_sample "{}")
    string(JSON oracle_sample SET "${oracle_sample}" capture_state "${capture_state}")
    foreach(field IN ITEMS menu_ret_count game_ret_count blocks_total blocks_bonusx_nonzero)
      string(JSON value GET "${sample}" ${field})
      string(JSON oracle_sample SET "${oracle_sample}" ${field} "${value}")
    endforeach()
    witness_classify_sample(class "${oracle_sample}" "${expected_blocks}")
    list(APPEND classes "${class}")
  endforeach()

  # Per-run rules in listed order; the lowest failing run reports first.
  set(position 0)
  foreach(run RANGE ${SESSION_FIRST_RUN} ${last_judged})
    list(GET classes ${position} class)
    if(class STREQUAL "INVALID")
      set(${out} "FAIL invalid-frame:${run}" PARENT_SCOPE)
      return()
    elseif(class STREQUAL "ANOMALY")
      set(${out} "FAIL anomalous-sample:${run}" PARENT_SCOPE)
      return()
    elseif(class STREQUAL "BOOT")
      set(${out} "FAIL boot-in-window:${run}" PARENT_SCOPE)
      return()
    elseif(class STREQUAL "IN_GAME" AND (press_run EQUAL 0 OR run LESS press_run))
      set(${out} "FAIL in-game-before-input:${run}" PARENT_SCOPE)
      return()
    endif()
    math(EXPR position "${position} + 1")
  endforeach()

  list(GET classes 0 first_class)
  if(NOT first_class STREQUAL "MENU")
    set(${out} "FAIL menu-not-observed-before-transition:${SESSION_FIRST_RUN}" PARENT_SCOPE)
    return()
  endif()
  list(FIND classes IN_GAME first_game_position)
  if(first_game_position LESS 0)
    set(${out} "FAIL no-transition-observed" PARENT_SCOPE)
    return()
  endif()
  math(EXPR first_game_run "${SESSION_FIRST_RUN} + ${first_game_position}")
  if(first_game_run GREATER SESSION_BOUND_RUN)
    set(${out} "FAIL first-in-game-after-bound:${first_game_run}" PARENT_SCOPE)
    return()
  endif()
  list(LENGTH classes class_count)
  math(EXPR last_position "${class_count} - 1")
  set(stable 0)
  foreach(position RANGE ${first_game_position} ${last_position})
    list(GET classes ${position} class)
    if(NOT class STREQUAL "IN_GAME")
      math(EXPR bad_run "${SESSION_FIRST_RUN} + ${position}")
      set(${out} "FAIL regressed-from-in-game:${bad_run}" PARENT_SCOPE)
      return()
    endif()
    math(EXPR stable "${stable} + 1")
  endforeach()
  if(stable LESS WITNESS_MIN_STABLE)
    set(${out} "FAIL in-game-not-stable" PARENT_SCOPE)
    return()
  endif()

  set(${out} PASS PARENT_SCOPE)
  set(${out}_FIRST_RUN "${first_game_run}" PARENT_SCOPE)
  set(${out}_STABLE "${stable}" PARENT_SCOPE)
endfunction()
