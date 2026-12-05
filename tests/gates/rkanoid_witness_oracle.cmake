cmake_minimum_required(VERSION 3.25)

# Include-only oracle for the patched Arkanoid menu-to-game witness.
# Constants and functions only: the including gate (and the controls test)
# decide when anything runs. Transcript text is read only through string(JSON)
# and is never evaluated.

# START is KEYINPUT bit 3 (J_START 0x0008 in the upstream register header).
# The menu detects it as a new-press edge, polled once per frame.
set(WITNESS_START_MASK 8)

# One frame is 228 lines of 1232 cycles.
set(WITNESS_FRAME_CYCLES 280896)

# The PPU frame-completion offset (197120) plus the 264-cycle sample margin
# the existing route also uses: the capture is still INCOMPLETE exactly at
# 197120. Must equal the driver's WITNESS_COMPLETION_OFFSET plus
# WITNESS_SAMPLE_MARGIN.
set(WITNESS_SAMPLE_OFFSET 197384)

# The menu loop captures the previous keypad state about 962000 cycles after
# reset (research bracketed it between 960000 and 965000). 1100000 is about
# 138000 cycles after that and outside the line-160 poll window of every
# frame, so the press is a fresh edge.
set(WITNESS_PRESS_CYCLE 1100000)

# Hold for 3 frames so at least one line-160 poll window sees the press.
set(WITNESS_HOLD_FRAMES 3)
math(EXPR WITNESS_HOLD_CYCLES "${WITNESS_HOLD_FRAMES} * ${WITNESS_FRAME_CYCLES}")

# First sampled epoch. Its deadline, 3 * 280896 + 197384 = 1040072 cycles,
# is after menu entry (about 962000) and before the press (1100000), so the
# first sample of every run, including both controls, positively reads MENU
# (D-01, D-04). Epochs 0 to 2 precede menu entry and are not sampled.
set(WITNESS_FIRST_EPOCH 3)

# The sample count: sampled epochs are 3 to 10.
set(WITNESS_EPOCHS 8)
math(EXPR WITNESS_LAST_EPOCH "${WITNESS_FIRST_EPOCH} + ${WITNESS_EPOCHS} - 1")

# Latest allowed first IN_GAME epoch. Research observed the first IN_GAME
# sample at epoch 5. The latency from the press is at most one poll interval
# plus about 114000 cycles of loading plus one sample interval, about 2.4
# frames, so epoch 8 leaves about 4.8 frames of slack from the press.
set(WITNESS_BOUND_EPOCH 8)

# WITNESS_MIN_STABLE (3) is the number of IN_GAME samples counted from the first IN_GAME epoch inclusive to the last sampled epoch, and every sample in that span must classify IN_GAME.
# Bound arithmetic: with the first IN_GAME epoch observed at 5, samples 3 to
# 10 and WITNESS_MIN_STABLE 3, a transition at epoch 8 leaves the samples
# 8, 9, 10 (3, passes). A transition at epoch 9 leaves 2 and fails
# (first-in-game-after-bound under bound 8, in-game-not-stable if the bound
# were raised to 9 or 10). So a drift of up to 3 frames in the transition
# passes and a drift of 4 or more frames fails.
set(WITNESS_MIN_STABLE 3)

# Largest allowed difference between the actual sample cycles of two variants
# at the same epoch. The requested deadlines are identical by construction,
# and gbl_cpu_run may finish the instruction in flight, so actual cycles can
# differ by a few cycles when the guest executes different instructions. The
# recorded maximum cross-run difference (schedule, no-input control, wrong
# button control, same epoch) was 3 cycles; 64 is the smallest of 64, 128 and
# 256 with at least a factor of two margin, and it stays far below 1232, one
# scanline.
set(WITNESS_SAMPLE_CYCLE_TOLERANCE 64)

# Seconds the worker may spend before it must report a stage-named failure
# itself. The supervisor kill (100 s) and the CTest limit (120 s) sit above it,
# so a slow runner reaches a stage and checks_not_run line, not a bare kill.
set(WITNESS_WORKER_BUDGET 90)

# Child timeout for one step: the step's own cap, clamped to what is left of the
# worker budget. The out variable receives a whole number of seconds (at least
# 1) or EXHAUSTED when no budget is left.
function(witness_clamp_timeout out cap elapsed budget)
  math(EXPR remaining "${budget} - ${elapsed}")
  if(remaining LESS 1)
    set(${out} EXHAUSTED PARENT_SCOPE)
  elseif(remaining LESS cap)
    set(${out} "${remaining}" PARENT_SCOPE)
  else()
    set(${out} "${cap}" PARENT_SCOPE)
  endif()
endfunction()

# Source facts for the pinned image. The symbol addresses are derived from the
# built ELF by the gate and are not constants here.
# Block is 40 bytes (levels.h); bonusX is the u16 at offset 34.
set(WITNESS_BLOCK_SIZE 40)
set(WITNESS_BONUSX_OFFSET 34)
# The user stack top is Cpu_Stack_USR 0x03007F00 (start-up assembly); the
# saved return address of C_Entry lies inside the 256 bytes below it.
set(WITNESS_STACK_ADDRESS 0x03007e00)
set(WITNESS_STACK_LENGTH 256)

# Every sample must sit at the sampling point this oracle defines: its requested
# deadline is exactly epoch * WITNESS_FRAME_CYCLES + WITNESS_SAMPLE_OFFSET and
# its actual cycle reaches that deadline by at most WITNESS_SAMPLE_CYCLE_TOLERANCE
# (the tail of the instruction in flight). The out variable receives PASS or
# FAIL sample-point-drift:EPOCH. The driver's own constants are not trusted.
function(witness_check_sample_point out sample_json)
  string(JSON epoch ERROR_VARIABLE e1 GET "${sample_json}" epoch)
  string(JSON deadline ERROR_VARIABLE e2 GET "${sample_json}" deadline)
  string(JSON cycle ERROR_VARIABLE e3 GET "${sample_json}" cycle)
  if(NOT e1 STREQUAL "NOTFOUND" OR NOT e2 STREQUAL "NOTFOUND" OR
     NOT e3 STREQUAL "NOTFOUND" OR NOT epoch MATCHES "^[0-9]+$" OR
     NOT deadline MATCHES "^[0-9]+$" OR NOT cycle MATCHES "^[0-9]+$")
    set(${out} "FAIL sample-point-drift:unreadable" PARENT_SCOPE)
    return()
  endif()
  math(EXPR expected "${epoch} * ${WITNESS_FRAME_CYCLES} + ${WITNESS_SAMPLE_OFFSET}")
  if(NOT deadline EQUAL expected OR cycle LESS deadline)
    set(${out} "FAIL sample-point-drift:${epoch}" PARENT_SCOPE)
    return()
  endif()
  math(EXPR overshoot "${cycle} - ${deadline}")
  if(overshoot GREATER WITNESS_SAMPLE_CYCLE_TOLERANCE)
    set(${out} "FAIL sample-point-drift:${epoch}" PARENT_SCOPE)
    return()
  endif()
  set(${out} PASS PARENT_SCOPE)
endfunction()

# Classify one sample object. Result is one of INVALID, MENU, IN_GAME, BOOT,
# ANOMALY. MENU and IN_GAME each need both independent witnesses to agree.
function(witness_classify_sample out sample_json blocks_total_expected)
  set(fields capture_state menu_ret_count game_ret_count blocks_total
    blocks_bonusx_nonzero)
  foreach(field IN LISTS fields)
    string(JSON value__${field} ERROR_VARIABLE parse_error GET "${sample_json}" ${field})
    if(NOT parse_error STREQUAL "NOTFOUND" OR NOT value__${field} MATCHES "^[0-9]+$")
      set(${out} ANOMALY PARENT_SCOPE)
      return()
    endif()
  endforeach()
  set(capture "${value__capture_state}")
  set(menu "${value__menu_ret_count}")
  set(game "${value__game_ret_count}")
  set(total "${value__blocks_total}")
  set(nonzero "${value__blocks_bonusx_nonzero}")
  if(NOT capture EQUAL 2)
    set(${out} INVALID PARENT_SCOPE)
  elseif(menu GREATER 0 AND game EQUAL 0 AND nonzero EQUAL 0)
    set(${out} MENU PARENT_SCOPE)
  elseif(game GREATER 0 AND menu EQUAL 0 AND total GREATER 0 AND
         total EQUAL blocks_total_expected AND nonzero EQUAL total)
    set(${out} IN_GAME PARENT_SCOPE)
  elseif(menu EQUAL 0 AND game EQUAL 0 AND nonzero EQUAL 0)
    # Defensive: the sampled window starts after menu entry, so a BOOT sample
    # inside it is a failure, not a normal state.
    set(${out} BOOT PARENT_SCOPE)
  else()
    set(${out} ANOMALY PARENT_SCOPE)
  endif()
endfunction()

# Judge a recorded schedule transcript. The out variable receives PASS, or FAIL
# followed by a space and one stable reason. On PASS the parent scope also
# receives <out>_FIRST_EPOCH, <out>_FIRST_CYCLE and <out>_STABLE. The optional
# seventh argument is the expected block count (default WITNESS_BLOCKS_EXPECTED).
function(witness_evaluate_transition out transcript_json first_press_cycle
    bound_epoch min_stable expected_samples)
  if(ARGC GREATER 6)
    set(expected_blocks "${ARGV6}")
  elseif(DEFINED WITNESS_BLOCKS_EXPECTED)
    set(expected_blocks "${WITNESS_BLOCKS_EXPECTED}")
  else()
    message(FATAL_ERROR "witness_evaluate_transition: expected block count missing")
  endif()

  string(JSON sample_count ERROR_VARIABLE count_error LENGTH "${transcript_json}" samples)
  string(JSON first_epoch ERROR_VARIABLE first_error GET "${transcript_json}" first_epoch)
  if(NOT count_error STREQUAL "NOTFOUND" OR NOT first_error STREQUAL "NOTFOUND" OR
     NOT sample_count EQUAL expected_samples OR
     NOT first_epoch STREQUAL "${WITNESS_FIRST_EPOCH}")
    set(${out} "FAIL sample-count-mismatch" PARENT_SCOPE)
    return()
  endif()

  set(classes "")
  set(epochs "")
  set(cycles "")
  math(EXPR last_index "${sample_count} - 1")
  foreach(index RANGE ${last_index})
    string(JSON sample ERROR_VARIABLE sample_error GET "${transcript_json}" samples ${index})
    string(JSON epoch ERROR_VARIABLE epoch_error GET "${sample}" epoch)
    string(JSON cycle ERROR_VARIABLE cycle_error GET "${sample}" cycle)
    if(NOT sample_error STREQUAL "NOTFOUND" OR NOT epoch_error STREQUAL "NOTFOUND" OR
       NOT cycle_error STREQUAL "NOTFOUND" OR NOT epoch MATCHES "^[0-9]+$" OR
       NOT cycle MATCHES "^[0-9]+$")
      set(${out} "FAIL anomalous-sample" PARENT_SCOPE)
      return()
    endif()
    witness_check_sample_point(point "${sample}")
    if(NOT point STREQUAL "PASS")
      set(${out} "${point}" PARENT_SCOPE)
      return()
    endif()
    witness_classify_sample(class "${sample}" "${expected_blocks}")
    list(APPEND classes "${class}")
    list(APPEND epochs "${epoch}")
    list(APPEND cycles "${cycle}")
  endforeach()

  foreach(check IN ITEMS "INVALID|invalid-frame" "ANOMALY|anomalous-sample"
      "BOOT|boot-in-window")
    string(REPLACE "|" ";" pair "${check}")
    list(GET pair 0 wanted)
    list(GET pair 1 reason)
    foreach(index RANGE ${last_index})
      list(GET classes ${index} class)
      if(class STREQUAL wanted)
        list(GET epochs ${index} epoch)
        set(${out} "FAIL ${reason}:${epoch}" PARENT_SCOPE)
        return()
      endif()
    endforeach()
  endforeach()

  foreach(index RANGE ${last_index})
    list(GET classes ${index} class)
    list(GET cycles ${index} cycle)
    if(class STREQUAL "IN_GAME" AND cycle LESS first_press_cycle)
      list(GET epochs ${index} epoch)
      set(${out} "FAIL in-game-before-input:${epoch}" PARENT_SCOPE)
      return()
    endif()
  endforeach()

  list(GET classes 0 first_class)
  list(GET cycles 0 first_cycle)
  list(GET epochs 0 first_sampled_epoch)
  if(NOT first_class STREQUAL "MENU" OR NOT first_cycle LESS first_press_cycle)
    set(${out} "FAIL menu-not-observed-before-transition:${first_sampled_epoch}" PARENT_SCOPE)
    return()
  endif()

  list(FIND classes IN_GAME first_game_index)
  if(first_game_index LESS 0)
    set(${out} "FAIL no-transition-observed" PARENT_SCOPE)
    return()
  endif()
  list(GET epochs ${first_game_index} first_game_epoch)
  list(GET cycles ${first_game_index} first_game_cycle)
  if(first_game_epoch GREATER bound_epoch)
    set(${out} "FAIL first-in-game-after-bound:${first_game_epoch}" PARENT_SCOPE)
    return()
  endif()

  set(stable 0)
  foreach(index RANGE ${first_game_index} ${last_index})
    list(GET classes ${index} class)
    if(NOT class STREQUAL "IN_GAME")
      list(GET epochs ${index} epoch)
      set(${out} "FAIL regressed-from-in-game:${epoch}" PARENT_SCOPE)
      return()
    endif()
    math(EXPR stable "${stable} + 1")
  endforeach()
  if(stable LESS min_stable)
    set(${out} "FAIL in-game-not-stable" PARENT_SCOPE)
    return()
  endif()

  set(${out} PASS PARENT_SCOPE)
  set(${out}_FIRST_EPOCH "${first_game_epoch}" PARENT_SCOPE)
  set(${out}_FIRST_CYCLE "${first_game_cycle}" PARENT_SCOPE)
  set(${out}_STABLE "${stable}" PARENT_SCOPE)
endfunction()

# Compare tracked facts with derived values. Each extra argument is KEY=VALUE.
# The out variable receives PASS, FAIL witness-facts-missing: KEY (the key is
# absent from the file) or FAIL witness-facts-mismatch: KEY. Facts-file lines
# are read as data only; comment and blank lines are ignored.
function(witness_check_facts out facts_file)
  if(NOT EXISTS "${facts_file}" OR IS_DIRECTORY "${facts_file}")
    set(${out} "FAIL witness-facts-missing: file" PARENT_SCOPE)
    return()
  endif()
  file(STRINGS "${facts_file}" fact_lines)
  set(fact_keys "")
  foreach(line IN LISTS fact_lines)
    if(line MATCHES "^[ \t]*(#|$)")
      continue()
    endif()
    if(NOT line MATCHES "^([a-z0-9_]+)=([0-9A-Za-z_.x-]+)$")
      set(${out} "FAIL witness-facts-mismatch: line" PARENT_SCOPE)
      return()
    endif()
    set(fact__${CMAKE_MATCH_1} "${CMAKE_MATCH_2}")
    list(APPEND fact_keys "${CMAKE_MATCH_1}")
  endforeach()
  foreach(pair IN LISTS ARGN)
    if(NOT pair MATCHES "^([a-z0-9_]+)=(.*)$")
      message(FATAL_ERROR "witness_check_facts: bad pair")
    endif()
    set(key "${CMAKE_MATCH_1}")
    set(wanted "${CMAKE_MATCH_2}")
    if(NOT key IN_LIST fact_keys)
      set(${out} "FAIL witness-facts-missing: ${key}" PARENT_SCOPE)
      return()
    endif()
    if(NOT "${fact__${key}}" STREQUAL "${wanted}")
      set(${out} "FAIL witness-facts-mismatch: ${key}" PARENT_SCOPE)
      return()
    endif()
  endforeach()
  set(${out} PASS PARENT_SCOPE)
endfunction()

# Shared structural check: the out variable receives PASS when the transcript
# has the expected first epoch and sample count, otherwise FAIL
# sample-count-mismatch. Internal helper.
function(witness_check_shape out transcript_json expected_samples)
  string(JSON sample_count ERROR_VARIABLE count_error LENGTH "${transcript_json}" samples)
  string(JSON first_epoch ERROR_VARIABLE first_error GET "${transcript_json}" first_epoch)
  if(NOT count_error STREQUAL "NOTFOUND" OR NOT first_error STREQUAL "NOTFOUND" OR
     NOT sample_count EQUAL expected_samples OR
     NOT first_epoch STREQUAL "${WITNESS_FIRST_EPOCH}")
    set(${out} "FAIL sample-count-mismatch" PARENT_SCOPE)
  else()
    set(${out} PASS PARENT_SCOPE)
  endif()
endfunction()

# Judge a control transcript (no input, or a wrong button). D-04: every sample,
# from the first sampled epoch, must classify MENU. The out variable receives
# PASS or FAIL followed by one stable reason. The optional third argument is
# the expected block count (default WITNESS_BLOCKS_EXPECTED).
function(witness_evaluate_control out transcript_json expected_samples)
  if(ARGC GREATER 3)
    set(expected_blocks "${ARGV3}")
  elseif(DEFINED WITNESS_BLOCKS_EXPECTED)
    set(expected_blocks "${WITNESS_BLOCKS_EXPECTED}")
  else()
    message(FATAL_ERROR "witness_evaluate_control: expected block count missing")
  endif()
  witness_check_shape(shape "${transcript_json}" "${expected_samples}")
  if(NOT shape STREQUAL "PASS")
    set(${out} "${shape}" PARENT_SCOPE)
    return()
  endif()
  math(EXPR last_index "${expected_samples} - 1")
  foreach(index RANGE ${last_index})
    string(JSON sample ERROR_VARIABLE sample_error GET "${transcript_json}" samples ${index})
    string(JSON epoch ERROR_VARIABLE epoch_error GET "${sample}" epoch)
    if(NOT sample_error STREQUAL "NOTFOUND" OR NOT epoch_error STREQUAL "NOTFOUND" OR
       NOT epoch MATCHES "^[0-9]+$")
      set(${out} "FAIL control-menu-not-observed:${index}" PARENT_SCOPE)
      return()
    endif()
    witness_check_sample_point(point "${sample}")
    if(NOT point STREQUAL "PASS")
      set(${out} "${point}" PARENT_SCOPE)
      return()
    endif()
    witness_classify_sample(class "${sample}" "${expected_blocks}")
    if(class STREQUAL "INVALID")
      set(${out} "FAIL control-invalid-frame:${epoch}" PARENT_SCOPE)
      return()
    elseif(class STREQUAL "IN_GAME")
      set(${out} "FAIL control-left-menu:${epoch}" PARENT_SCOPE)
      return()
    elseif(NOT class STREQUAL "MENU")
      set(${out} "FAIL control-menu-not-observed:${epoch}" PARENT_SCOPE)
      return()
    endif()
  endforeach()
  set(${out} PASS PARENT_SCOPE)
endfunction()

# Compare two runs of identical input exactly (a replay must reproduce the
# first run). The out variable receives PASS, FAIL replay-mismatch: FIELD, or
# FAIL replay-mismatch: FIELD@EPOCH.
function(witness_compare_replay out a_json b_json)
  foreach(field IN ITEMS image_sha256 events_sha256 first_epoch epochs final_cycles stop)
    string(JSON a_value ERROR_VARIABLE a_error GET "${a_json}" ${field})
    string(JSON b_value ERROR_VARIABLE b_error GET "${b_json}" ${field})
    if(NOT a_error STREQUAL "NOTFOUND" OR NOT b_error STREQUAL "NOTFOUND" OR
       NOT "${a_value}" STREQUAL "${b_value}")
      set(${out} "FAIL replay-mismatch: ${field}" PARENT_SCOPE)
      return()
    endif()
  endforeach()
  string(JSON a_count ERROR_VARIABLE a_error LENGTH "${a_json}" samples)
  string(JSON b_count ERROR_VARIABLE b_error LENGTH "${b_json}" samples)
  if(NOT a_error STREQUAL "NOTFOUND" OR NOT b_error STREQUAL "NOTFOUND" OR
     NOT a_count STREQUAL b_count OR a_count EQUAL 0)
    set(${out} "FAIL replay-mismatch: samples" PARENT_SCOPE)
    return()
  endif()
  math(EXPR last_index "${a_count} - 1")
  foreach(index RANGE ${last_index})
    string(JSON a_sample ERROR_VARIABLE a_error GET "${a_json}" samples ${index})
    string(JSON b_sample ERROR_VARIABLE b_error GET "${b_json}" samples ${index})
    string(JSON epoch ERROR_VARIABLE epoch_error GET "${a_sample}" epoch)
    if(NOT a_error STREQUAL "NOTFOUND" OR NOT b_error STREQUAL "NOTFOUND" OR
       NOT epoch_error STREQUAL "NOTFOUND")
      set(${out} "FAIL replay-mismatch: samples" PARENT_SCOPE)
      return()
    endif()
    foreach(field IN ITEMS epoch deadline cycle capture_state menu_ret_count
        game_ret_count blocks_bonusx_nonzero ram_sha256 frame_sha256)
      string(JSON a_value ERROR_VARIABLE a_error GET "${a_sample}" ${field})
      string(JSON b_value ERROR_VARIABLE b_error GET "${b_sample}" ${field})
      if(NOT a_error STREQUAL "NOTFOUND" OR NOT b_error STREQUAL "NOTFOUND" OR
         NOT "${a_value}" STREQUAL "${b_value}")
        set(${out} "FAIL replay-mismatch: ${field}@${epoch}" PARENT_SCOPE)
        return()
      endif()
    endforeach()
  endforeach()
  set(${out} PASS PARENT_SCOPE)
endfunction()

# The transcript must name exactly the expected image digest.
function(witness_check_binding out transcript_json expected_image_sha)
  string(JSON actual ERROR_VARIABLE error GET "${transcript_json}" image_sha256)
  if(NOT error STREQUAL "NOTFOUND" OR NOT "${actual}" STREQUAL "${expected_image_sha}")
    set(${out} "FAIL image-sha-mismatch" PARENT_SCOPE)
  else()
    set(${out} PASS PARENT_SCOPE)
  endif()
endfunction()

# Two variants must sample the machine at the same points. Requested deadlines
# must be exactly equal. The actual cycle of a sample can exceed its deadline by
# the tail of the instruction in flight, which depends on what the guest runs,
# so the actual cycles may differ by at most WITNESS_SAMPLE_CYCLE_TOLERANCE.
function(witness_check_same_sampling out a_json b_json)
  string(JSON a_count ERROR_VARIABLE a_error LENGTH "${a_json}" samples)
  string(JSON b_count ERROR_VARIABLE b_error LENGTH "${b_json}" samples)
  if(NOT a_error STREQUAL "NOTFOUND" OR NOT b_error STREQUAL "NOTFOUND" OR
     NOT a_count STREQUAL b_count OR a_count EQUAL 0)
    set(${out} "FAIL sample-count-mismatch" PARENT_SCOPE)
    return()
  endif()
  math(EXPR last_index "${a_count} - 1")
  foreach(index RANGE ${last_index})
    string(JSON a_sample ERROR_VARIABLE a_error GET "${a_json}" samples ${index})
    string(JSON b_sample ERROR_VARIABLE b_error GET "${b_json}" samples ${index})
    string(JSON epoch ERROR_VARIABLE epoch_error GET "${a_sample}" epoch)
    string(JSON a_deadline ERROR_VARIABLE d1 GET "${a_sample}" deadline)
    string(JSON b_deadline ERROR_VARIABLE d2 GET "${b_sample}" deadline)
    string(JSON a_cycle ERROR_VARIABLE c1 GET "${a_sample}" cycle)
    string(JSON b_cycle ERROR_VARIABLE c2 GET "${b_sample}" cycle)
    foreach(err IN ITEMS a_error b_error epoch_error d1 d2 c1 c2)
      if(NOT "${${err}}" STREQUAL "NOTFOUND")
        set(${out} "FAIL sample-count-mismatch" PARENT_SCOPE)
        return()
      endif()
    endforeach()
    if(NOT "${a_deadline}" STREQUAL "${b_deadline}")
      set(${out} "FAIL control-sample-deadlines-differ:${epoch}" PARENT_SCOPE)
      return()
    endif()
    if(a_cycle GREATER b_cycle)
      math(EXPR difference "${a_cycle} - ${b_cycle}")
    else()
      math(EXPR difference "${b_cycle} - ${a_cycle}")
    endif()
    if(difference GREATER WITNESS_SAMPLE_CYCLE_TOLERANCE)
      set(${out} "FAIL control-sample-cycles-differ:${epoch}" PARENT_SCOPE)
      return()
    endif()
  endforeach()
  set(${out} PASS PARENT_SCOPE)
endfunction()
