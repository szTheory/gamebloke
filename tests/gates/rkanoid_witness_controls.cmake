cmake_minimum_required(VERSION 3.25)

# Controls for the menu-to-game witness comparator. No network and no image:
# synthetic transcripts (every digest is synthetic) exercise the same oracle
# functions the gate calls, and the built driver is exercised only on argument
# and digest refusals that happen before any machine work. The toolchain-stage
# cases at the end are not offline-pure: they run the real gate (python3 and the
# supervisor), which writes a scratch directory under the real BIN and removes
# it again; they stop before any import, patch or build step.

foreach(var IN ITEMS SRC BIN MANIFEST)
  if(NOT DEFINED ${var} OR "${${var}}" STREQUAL "")
    message(FATAL_ERROR "rkanoid-witness-controls: -D${var}= is required")
  endif()
endforeach()

# Keep cleanup outside the worker so any failure also removes the scratch.
if(NOT DEFINED WORK)
  string(RANDOM LENGTH 24 ALPHABET "0123456789abcdef" token)
  set(dir "${BIN}/rkanoid-witness-controls-${token}")
  execute_process(COMMAND "${CMAKE_COMMAND}" "-DSRC=${SRC}" "-DBIN=${BIN}"
    "-DMANIFEST=${MANIFEST}" "-DWORK=${dir}" -P "${CMAKE_CURRENT_LIST_FILE}"
    RESULT_VARIABLE rc OUTPUT_VARIABLE output ERROR_VARIABLE error TIMEOUT 45)
  file(REMOVE_RECURSE "${dir}")
  if(NOT "${rc}" STREQUAL "0")
    message(FATAL_ERROR "rkanoid-witness-controls: worker failed (${rc})\n${output}${error}")
  endif()
  message(STATUS "${output}${error}")
  return()
endif()

include("${SRC}/tests/gates/rkanoid_witness_oracle.cmake")
file(MAKE_DIRECTORY "${WORK}")
set_property(GLOBAL PROPERTY CTL_CASES 0)

function(ctl_fail name detail)
  message(FATAL_ERROR "rkanoid-witness-controls: case=${name} FAILED: ${detail}")
endfunction()

function(ctl_ok name)
  get_property(count GLOBAL PROPERTY CTL_CASES)
  math(EXPR count "${count} + 1")
  set_property(GLOBAL PROPERTY CTL_CASES "${count}")
  message(STATUS "rkanoid-witness-controls: case=${name} ok")
endfunction()

function(expect_pass name actual)
  if(NOT "${actual}" STREQUAL "PASS")
    ctl_fail("${name}" "expected PASS, got '${actual}'")
  endif()
  ctl_ok("${name}")
endfunction()

# The result must be exactly "FAIL <reason>".
function(expect_fail name actual reason)
  if(NOT "${actual}" STREQUAL "FAIL ${reason}")
    ctl_fail("${name}" "expected 'FAIL ${reason}', got '${actual}'")
  endif()
  ctl_ok("${name}")
endfunction()

function(expect_equal name actual expected)
  if(NOT "${actual}" STREQUAL "${expected}")
    ctl_fail("${name}" "expected '${expected}', got '${actual}'")
  endif()
  ctl_ok("${name}")
endfunction()

# Synthetic transcript in the driver's JSON shape. states is a list of B (boot),
# M (menu) and G (game), the first entry being epoch first_epoch.
function(ctl_build out first_epoch states)
  string(SHA256 image_sha "synthetic-image")
  set(events "0:0,${WITNESS_PRESS_CYCLE}:${WITNESS_START_MASK},1942688:0")
  string(SHA256 events_sha "${events}")
  list(LENGTH states count)
  set(samples "")
  set(index 0)
  set(deadline 0)
  foreach(state IN LISTS states)
    math(EXPR epoch "${first_epoch} + ${index}")
    math(EXPR deadline "${epoch} * ${WITNESS_FRAME_CYCLES} + ${WITNESS_SAMPLE_OFFSET}")
    if(state STREQUAL "M")
      set(menu 1)
      set(game 0)
      set(nonzero 0)
    elseif(state STREQUAL "G")
      set(menu 0)
      set(game 1)
      set(nonzero 162)
    else()
      set(menu 0)
      set(game 0)
      set(nonzero 0)
    endif()
    string(SHA256 ram "ram:${state}:${epoch}")
    string(SHA256 frame "frame:${state}:${epoch}")
    if(index GREATER 0)
      string(APPEND samples ",")
    endif()
    string(APPEND samples
      "{\"epoch\":${epoch},\"deadline\":${deadline},\"cycle\":${deadline},"
      "\"capture_state\":2,\"menu_ret_count\":${menu},\"game_ret_count\":${game},"
      "\"blocks_total\":162,\"blocks_bonusx_nonzero\":${nonzero},"
      "\"ram_sha256\":\"${ram}\",\"frame_sha256\":\"${frame}\"}")
    math(EXPR index "${index} + 1")
  endforeach()
  set(${out}
    "{\"schema\":\"gamebloke.rkanoid-witness-run/1\",\"label\":\"synthetic\",\"image_sha256\":\"${image_sha}\",\"first_epoch\":${first_epoch},\"epochs\":${count},\"events\":\"${events}\",\"events_sha256\":\"${events_sha}\",\"final_cycles\":${deadline},\"last_termination\":0,\"last_reason\":0,\"stop\":\"samples-complete\",\"samples\":[${samples}]}"
    PARENT_SCOPE)
endfunction()

set(blocks 162)
set(press "${WITNESS_PRESS_CYCLE}")
set(bound "${WITNESS_BOUND_EPOCH}")
set(stable "${WITNESS_MIN_STABLE}")
set(count "${WITNESS_EPOCHS}")
set(first "${WITNESS_FIRST_EPOCH}")
set(base_states M M G G G G G G)
ctl_build(base "${first}" "${base_states}")

# Test 1: the nominal transition.
witness_evaluate_transition(r "${base}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_pass(transition-nominal "${r}")
expect_equal(transition-first-epoch "${r_FIRST_EPOCH}" 5)
expect_equal(transition-first-cycle "${r_FIRST_CYCLE}" 1601864)
expect_equal(transition-stable-count "${r_STABLE}" 6)

# Test 2: bound arithmetic.
witness_evaluate_transition(r "${base}" "${press}" 5 "${stable}" "${count}" "${blocks}")
expect_pass(bound-equal-first-epoch "${r}")
witness_evaluate_transition(r "${base}" "${press}" 4 "${stable}" "${count}" "${blocks}")
expect_fail(bound-below-first-epoch "${r}" "first-in-game-after-bound:5")
ctl_build(late8 "${first}" "M;M;M;M;M;G;G;G")
witness_evaluate_transition(r "${late8}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_pass(transition-at-epoch-8-passes "${r}")
ctl_build(late9 "${first}" "M;M;M;M;M;M;G;G")
witness_evaluate_transition(r "${late9}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(transition-at-epoch-9-after-bound "${r}" "first-in-game-after-bound:9")
witness_evaluate_transition(r "${late9}" "${press}" 10 "${stable}" "${count}" "${blocks}")
expect_fail(transition-at-epoch-9-not-stable "${r}" "in-game-not-stable")

# Test 3: mutated transcripts fail with the exact reason name.
ctl_build(mutant "${first}" "M;M;M;M;M;M;M;M")
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(mutate-all-menu "${r}" "no-transition-observed")

string(JSON mutant SET "${base}" samples 3 blocks_bonusx_nonzero 0)
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(mutate-bonusx-zero "${r}" "anomalous-sample:6")

string(JSON mutant SET "${base}" samples 3 game_ret_count 0)
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(mutate-game-return-absent "${r}" "anomalous-sample:6")

string(JSON mutant SET "${base}" samples 4 capture_state 1)
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(mutate-invalid-frame "${r}" "invalid-frame:7")

ctl_build(mutant "${first}" "G;G;G;G;G;G;G;G")
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(mutate-in-game-before-input "${r}" "in-game-before-input:3")

ctl_build(mutant "${first}" "B;M;G;G;G;G;G;G")
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(mutate-boot-first-epoch "${r}" "boot-in-window:3")

ctl_build(mutant "${first}" "M;M;B;G;G;G;G;G")
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(mutate-boot-later-epoch "${r}" "boot-in-window:5")

witness_evaluate_transition(r "${base}" 1000000 "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(mutate-no-sample-before-press "${r}" "menu-not-observed-before-transition:3")

ctl_build(mutant "${first}" "M;M;G;G;M;G;G;G")
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(mutate-regressed-from-in-game "${r}" "regressed-from-in-game:7")

ctl_build(mutant "${first}" "M;M;G;G;G;G;G")
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(mutate-seven-samples "${r}" "sample-count-mismatch")

ctl_build(mutant 0 "${base_states}")
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(mutate-first-epoch-zero "${r}" "sample-count-mismatch")

# Test 4: control evaluation requires MENU at every sample from epoch 3.
ctl_build(control "${first}" "M;M;M;M;M;M;M;M")
witness_evaluate_control(r "${control}" "${count}" "${blocks}")
expect_pass(control-all-menu "${r}")

ctl_build(mutant "${first}" "M;M;M;G;M;M;M;M")
witness_evaluate_control(r "${mutant}" "${count}" "${blocks}")
expect_fail(control-left-menu "${r}" "control-left-menu:6")

ctl_build(mutant "${first}" "B;M;M;M;M;M;M;M")
witness_evaluate_control(r "${mutant}" "${count}" "${blocks}")
expect_fail(control-boot-first-sample "${r}" "control-menu-not-observed:3")

string(JSON mutant SET "${control}" samples 5 game_ret_count 1)
witness_evaluate_control(r "${mutant}" "${count}" "${blocks}")
expect_fail(control-anomalous-sample "${r}" "control-menu-not-observed:8")

string(JSON mutant SET "${control}" samples 2 capture_state 1)
witness_evaluate_control(r "${mutant}" "${count}" "${blocks}")
expect_fail(control-invalid-frame "${r}" "control-invalid-frame:5")

ctl_build(mutant "${first}" "M;M;M;M;M;M;M")
witness_evaluate_control(r "${mutant}" "${count}" "${blocks}")
expect_fail(control-seven-samples "${r}" "sample-count-mismatch")

# Test 5: replay comparison and image binding.
ctl_build(copy "${first}" "${base_states}")
witness_compare_replay(r "${base}" "${copy}")
expect_pass(replay-identical "${r}")

string(JSON mutant SET "${base}" events_sha256 "\"changed\"")
witness_compare_replay(r "${base}" "${mutant}")
expect_fail(replay-events-sha "${r}" "replay-mismatch: events_sha256")

string(JSON mutant SET "${base}" final_cycles 1)
witness_compare_replay(r "${base}" "${mutant}")
expect_fail(replay-final-cycles "${r}" "replay-mismatch: final_cycles")

string(JSON mutant SET "${base}" samples 1 deadline 1)
witness_compare_replay(r "${base}" "${mutant}")
expect_fail(replay-deadline "${r}" "replay-mismatch: deadline@4")

string(JSON mutant SET "${base}" samples 2 cycle 1)
witness_compare_replay(r "${base}" "${mutant}")
expect_fail(replay-cycle "${r}" "replay-mismatch: cycle@5")

string(JSON mutant SET "${base}" samples 6 ram_sha256 "\"changed\"")
witness_compare_replay(r "${base}" "${mutant}")
expect_fail(replay-ram-sha "${r}" "replay-mismatch: ram_sha256@9")

string(JSON mutant SET "${base}" samples 7 frame_sha256 "\"changed\"")
witness_compare_replay(r "${base}" "${mutant}")
expect_fail(replay-frame-sha "${r}" "replay-mismatch: frame_sha256@10")

ctl_build(later_onset "${first}" "M;M;M;G;G;G;G;G")
witness_compare_replay(r "${base}" "${later_onset}")
expect_fail(replay-onset-one-epoch-later "${r}" "replay-mismatch: menu_ret_count@5")
witness_evaluate_transition(ra "${base}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
witness_evaluate_transition(rb "${later_onset}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
if(NOT ra STREQUAL "PASS" OR NOT rb STREQUAL "PASS" OR
   ra_FIRST_EPOCH EQUAL rb_FIRST_EPOCH OR ra_FIRST_CYCLE EQUAL rb_FIRST_CYCLE)
  ctl_fail(replay-onset-first-epochs-differ "${ra_FIRST_EPOCH} vs ${rb_FIRST_EPOCH}")
endif()
ctl_ok(replay-onset-first-epochs-differ)

string(SHA256 base_image "synthetic-image")
witness_check_binding(r "${base}" "${base_image}")
expect_pass(binding-matches "${r}")
string(SHA256 other_image "another-synthetic-image")
witness_check_binding(r "${base}" "${other_image}")
expect_fail(binding-different-image "${r}" "image-sha-mismatch")

# Test 6: same sampling (deadlines exact, actual cycles within the tolerance).
witness_check_same_sampling(r "${base}" "${copy}")
expect_pass(sampling-identical "${r}")

set(edge_cycle 0)
math(EXPR edge_cycle "1601864 + ${WITNESS_SAMPLE_CYCLE_TOLERANCE}")
string(JSON mutant SET "${base}" samples 2 cycle ${edge_cycle})
witness_check_same_sampling(r "${base}" "${mutant}")
expect_pass(sampling-cycle-at-tolerance "${r}")

math(EXPR over_cycle "1601864 + ${WITNESS_SAMPLE_CYCLE_TOLERANCE} + 1")
string(JSON mutant SET "${base}" samples 2 cycle ${over_cycle})
witness_check_same_sampling(r "${base}" "${mutant}")
expect_fail(sampling-cycle-over-tolerance "${r}" "control-sample-cycles-differ:5")

string(JSON mutant SET "${base}" samples 4 deadline 1)
witness_check_same_sampling(r "${base}" "${mutant}")
expect_fail(sampling-deadline-differs "${r}" "control-sample-deadlines-differ:7")

ctl_build(short "${first}" "M;M;G;G;G;G;G")
witness_check_same_sampling(r "${base}" "${short}")
expect_fail(sampling-length-differs "${r}" "sample-count-mismatch")

# Test 6b: every sample sits at the oracle's own sampling point. A driver whose
# constants drifted uniformly (every deadline and cycle moved together) is
# invisible to the cross-variant comparison, so each judge checks the formula.
function(ctl_shift out transcript delta)
  set(result "${transcript}")
  string(JSON total LENGTH "${result}" samples)
  math(EXPR last "${total} - 1")
  foreach(index RANGE ${last})
    string(JSON deadline GET "${result}" samples ${index} deadline)
    string(JSON cycle GET "${result}" samples ${index} cycle)
    math(EXPR deadline "${deadline} + ${delta}")
    math(EXPR cycle "${cycle} + ${delta}")
    string(JSON result SET "${result}" samples ${index} deadline ${deadline})
    string(JSON result SET "${result}" samples ${index} cycle ${cycle})
  endforeach()
  set(${out} "${result}" PARENT_SCOPE)
endfunction()

# Two variants drifted together still agree with each other: the comparison
# alone cannot see it.
ctl_shift(drifted "${base}" -264)
ctl_shift(drifted_too "${base}" -264)
witness_check_same_sampling(r "${drifted}" "${drifted_too}")
expect_pass(drift-invisible-to-cross-variant-comparison "${r}")
witness_evaluate_transition(r "${drifted}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(transition-drift-minus-margin "${r}" "sample-point-drift:3")
ctl_shift(drifted "${base}" 1)
witness_evaluate_transition(r "${drifted}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(transition-uniform-deadline-drift "${r}" "sample-point-drift:3")
ctl_shift(drifted "${control}" -264)
witness_evaluate_control(r "${drifted}" "${count}" "${blocks}")
expect_fail(control-uniform-deadline-drift "${r}" "sample-point-drift:3")

math(EXPR within "1601864 + ${WITNESS_SAMPLE_CYCLE_TOLERANCE}")
string(JSON mutant SET "${base}" samples 2 cycle ${within})
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_pass(transition-cycle-at-tolerance "${r}")
math(EXPR beyond "1601864 + ${WITNESS_SAMPLE_CYCLE_TOLERANCE} + 1")
string(JSON mutant SET "${base}" samples 2 cycle ${beyond})
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(transition-cycle-past-tolerance "${r}" "sample-point-drift:5")
string(JSON mutant SET "${control}" samples 2 cycle ${beyond})
witness_evaluate_control(r "${mutant}" "${count}" "${blocks}")
expect_fail(control-cycle-past-tolerance "${r}" "sample-point-drift:5")
string(JSON mutant SET "${base}" samples 2 cycle 1601863)
witness_evaluate_transition(r "${mutant}" "${press}" "${bound}" "${stable}" "${count}" "${blocks}")
expect_fail(transition-cycle-before-deadline "${r}" "sample-point-drift:5")

# Test 6c: the worker budget clamp (a slow runner must reach a stage-named
# failure before the supervisor kill, so child timeouts never exceed what is
# left of WITNESS_WORKER_BUDGET).
witness_clamp_timeout(r 90 0 "${WITNESS_WORKER_BUDGET}")
expect_equal(budget-cap-kept-when-time-remains "${r}" 90)
witness_clamp_timeout(r 90 50 "${WITNESS_WORKER_BUDGET}")
expect_equal(budget-clamps-to-remaining "${r}" 40)
witness_clamp_timeout(r 30 "${WITNESS_WORKER_BUDGET}" "${WITNESS_WORKER_BUDGET}")
expect_equal(budget-exhausted-exactly "${r}" EXHAUSTED)
witness_clamp_timeout(r 30 200 "${WITNESS_WORKER_BUDGET}")
expect_equal(budget-exhausted-past "${r}" EXHAUSTED)
if(NOT WITNESS_WORKER_BUDGET LESS 100)
  ctl_fail(budget-below-supervisor "worker budget must stay under the 100 s supervisor limit")
endif()
ctl_ok(budget-below-supervisor)

# Test 7: driver refusals before any machine work (no image).
set(driver "${BIN}/rkanoid_witness")
if(NOT EXISTS "${driver}" OR IS_DIRECTORY "${driver}")
  ctl_fail(driver-present "driver-missing")
endif()

# Argument values come from the facts file so the addresses are stated once.
set(facts_file "${SRC}/tests/witness/rkanoid-witness-facts.txt")
file(STRINGS "${facts_file}" fact_lines)
foreach(line IN LISTS fact_lines)
  if(line MATCHES "^([a-z0-9_]+)=([0-9A-Za-z_.x-]+)$")
    set(fact__${CMAKE_MATCH_1} "${CMAKE_MATCH_2}")
  endif()
endforeach()

string(REPEAT "A" 256 dummy_text)
set(dummy_rom "${WORK}/dummy.bin")
file(WRITE "${dummy_rom}" "${dummy_text}")
string(REPEAT "0" 64 zero_sha)
set(events "0:0,${press}:${WITNESS_START_MASK},1942688:0")
set(base_args
  --rom "${dummy_rom}" --image-sha256 "${zero_sha}" --events "${events}"
  --first-epoch ${first} --epochs ${count}
  --blocks-address "${fact__blocks_address}" --blocks-size 0x00001950
  --block-size "${fact__block_size}" --bonusx-offset "${fact__bonusx_offset}"
  --ret-menu "${fact__ret_menu}" --ret-game "${fact__ret_game}"
  --stack-address "${fact__stack_window_address}"
  --stack-length "${fact__stack_window_length}" --label controls)

function(ctl_driver name expected_rc expected_error)
  execute_process(COMMAND "${driver}" ${ARGN}
    RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err
    ERROR_STRIP_TRAILING_WHITESPACE TIMEOUT 20)
  if(NOT "${rc}" STREQUAL "${expected_rc}")
    ctl_fail("${name}" "exit ${rc}, expected ${expected_rc}: ${err}")
  endif()
  if(NOT "${err}" STREQUAL "rkanoid-witness: ${expected_error}")
    ctl_fail("${name}" "stderr '${err}', expected '${expected_error}'")
  endif()
  if(NOT "${out}" STREQUAL "")
    ctl_fail("${name}" "unexpected stdout from a refused run")
  endif()
  ctl_ok("${name}")
endfunction()

# Copy of base_args with the value after one flag replaced.
function(ctl_with out flag value)
  set(result "")
  set(replace_next FALSE)
  foreach(arg IN LISTS base_args)
    if(replace_next)
      list(APPEND result "${value}")
      set(replace_next FALSE)
    else()
      list(APPEND result "${arg}")
      if(arg STREQUAL flag)
        set(replace_next TRUE)
      endif()
    endif()
  endforeach()
  set(${out} "${result}" PARENT_SCOPE)
endfunction()

ctl_driver(driver-no-arguments 2 "arguments-invalid: usage")
ctl_with(args --events "0:0,1100000:8,1000:0")
ctl_driver(driver-unsorted-events 2 "arguments-invalid: --events" ${args})
ctl_with(args --blocks-address "0x02000000")
ctl_driver(driver-blocks-outside-iwram 2 "arguments-invalid: --blocks-size" ${args})
ctl_with(args --ret-menu "0x0800018d")
ctl_driver(driver-unaligned-return-address 2 "arguments-invalid: --ret-menu" ${args})
ctl_driver(driver-wrong-digest 1 "image-sha-mismatch" ${base_args})

# Test 8: the repo facts file agrees with the oracle constants and itself.
witness_check_facts(r "${facts_file}"
  "blocks_address=${fact__blocks_address}" "ret_menu=${fact__ret_menu}"
  "ret_game=${fact__ret_game}" "block_size=${WITNESS_BLOCK_SIZE}"
  "bonusx_offset=${WITNESS_BONUSX_OFFSET}"
  "stack_window_address=${WITNESS_STACK_ADDRESS}"
  "stack_window_length=${WITNESS_STACK_LENGTH}"
  "start_mask=${WITNESS_START_MASK}")
expect_pass(facts-repo-file "${r}")

# Test 9: facts mutation cases (offline, on scratch copies of the facts file).
file(READ "${facts_file}" facts_text)
string(REGEX REPLACE "(^|\n)blocks_address=[^\n]*" "\\1blocks_address=0x03000001"
  facts_bad_address "${facts_text}")
if(facts_bad_address STREQUAL facts_text)
  ctl_fail(facts-address-mutation-applied "the blocks_address line was not found")
endif()
file(WRITE "${WORK}/facts-bad-address.txt" "${facts_bad_address}")
witness_check_facts(r "${WORK}/facts-bad-address.txt" "blocks_address=${fact__blocks_address}")
expect_fail(facts-address-mismatch "${r}" "witness-facts-mismatch: blocks_address")

string(REGEX REPLACE "(^|\n)ret_menu=[^\n]*" "" facts_no_ret_menu "${facts_text}")
if(facts_no_ret_menu STREQUAL facts_text)
  ctl_fail(facts-key-mutation-applied "the ret_menu line was not found")
endif()
file(WRITE "${WORK}/facts-no-ret-menu.txt" "${facts_no_ret_menu}")
witness_check_facts(r "${WORK}/facts-no-ret-menu.txt" "ret_menu=${fact__ret_menu}")
expect_fail(facts-key-missing "${r}" "witness-facts-missing: ret_menu")

# Test 10: the real gate fails visibly, with a stable reason, when the locked
# toolchain or one of its tools is absent. The gate checks the built driver
# first, so the real BIN is passed; every case ends in the toolchain stage,
# before any import, patch or build step.
function(ctl_gate name toolchain_root reason)
  execute_process(
    COMMAND "${CMAKE_COMMAND}" "-DBIN=${BIN}" "-DMANIFEST=${MANIFEST}"
      "-DTOOLCHAIN_ROOT=${toolchain_root}" -P "${SRC}/tests/gates/rkanoid_witness.cmake"
    RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err TIMEOUT 40)
  set(combined "${out}${err}")
  if("${rc}" STREQUAL "0")
    ctl_fail("${name}" "the gate passed with an incomplete toolchain")
  endif()
  if(NOT combined MATCHES "rkanoid-witness: toolchain: ${reason}")
    ctl_fail("${name}" "reason '${reason}' not found in: ${combined}")
  endif()
  if(combined MATCHES "rkanoid-witness: (source|patch_sha256|image_sha256)")
    ctl_fail("${name}" "later-stage output after a toolchain failure: ${combined}")
  endif()
  # The gate's own stage line must say it stopped in the toolchain stage with
  # every import, patch and build check still not run.
  if(NOT combined MATCHES "witness_passes=0 stage=toolchain checks_not_run=[a-z,]*source,patch,build")
    ctl_fail("${name}" "no toolchain-stage line with source, patch and build not run: ${combined}")
  endif()
  get_property(gate_cases GLOBAL PROPERTY CTL_GATE_CASES)
  math(EXPR gate_cases "${gate_cases} + 1")
  set_property(GLOBAL PROPERTY CTL_GATE_CASES "${gate_cases}")
  ctl_ok("${name}")
endfunction()
set_property(GLOBAL PROPERTY CTL_GATE_CASES 0)

set(empty_root "${WORK}/toolchain-empty")
file(MAKE_DIRECTORY "${empty_root}")
ctl_gate(toolchain-missing "${empty_root}" "locked-toolchain-missing")

set(fake_root "${WORK}/fake/arm-none-eabi/linux-x64-15.2.1-1.1")
file(MAKE_DIRECTORY "${fake_root}/bin")
file(WRITE "${fake_root}/bin/arm-none-eabi-gcc" "")
ctl_gate(tool-missing-nm "${fake_root}" "locked-toolchain-tool-missing: nm")

file(WRITE "${fake_root}/bin/arm-none-eabi-nm" "")
ctl_gate(tool-missing-objdump "${fake_root}" "locked-toolchain-tool-missing: objdump")

# Every gate case above was checked, by the gate's own stage line, to stop in
# the toolchain stage with source, patch and build not run. Count them so a
# dropped case cannot pass silently.
get_property(gate_cases GLOBAL PROPERTY CTL_GATE_CASES)
expect_equal(gate-cases-stopped-before-import "${gate_cases}" 3)

# Test 10b: a stale receipt from an earlier passing run is deleted when a run
# starts, so a failing run cannot leave a passing-looking receipt behind. A
# scratch BIN without a driver makes the gate fail at its toolchain stage.
set(stale_bin "${WORK}/stale-bin")
file(MAKE_DIRECTORY "${stale_bin}/witness")
set(stale_receipt "${stale_bin}/witness/rkanoid-witness-receipt.txt")
file(WRITE "${stale_receipt}" "replay=identical\n")
execute_process(
  COMMAND "${CMAKE_COMMAND}" "-DBIN=${stale_bin}" "-DMANIFEST=${MANIFEST}"
    "-DTOOLCHAIN_ROOT=${empty_root}" -P "${SRC}/tests/gates/rkanoid_witness.cmake"
  RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err TIMEOUT 40)
if("${rc}" STREQUAL "0")
  ctl_fail(stale-receipt-removed "the gate passed without a driver")
endif()
if(EXISTS "${stale_receipt}")
  ctl_fail(stale-receipt-removed "the stale receipt survived a failing run")
endif()
ctl_ok(stale-receipt-removed)

# Test 11: the worker must clamp every child timeout to its budget, so a slow
# runner reports a stage instead of being killed by the supervisor. The only
# literal TIMEOUT left in the gate is the admission selector in the parent.
file(READ "${SRC}/tests/gates/rkanoid_witness.cmake" gate_text)
string(REGEX MATCHALL "TIMEOUT [0-9]+" literal_timeouts "${gate_text}")
list(LENGTH literal_timeouts literal_count)
expect_equal(gate-no-unclamped-child-timeouts "${literal_count}" 1)
string(REGEX MATCHALL "TIMEOUT [$][{]witness_t[0-9]+[}]" clamped_uses "${gate_text}")
string(REGEX MATCHALL "witness_timeout[(]witness_t[0-9]+ [0-9]+[)]" clamp_calls "${gate_text}")
list(LENGTH clamped_uses use_count)
list(LENGTH clamp_calls call_count)
expect_equal(gate-every-clamped-timeout-is-computed "${use_count}" "${call_count}")

get_property(total GLOBAL PROPERTY CTL_CASES)
message(STATUS "rkanoid-witness-controls: cases=${total}")
