cmake_minimum_required(VERSION 3.25)

# ci-lane HLE Libretro session gate. Runs the built module through the
# libretro_hle_session consumer against owned synthetic fixtures, judges the
# gamebloke.libretro-hle-session/1 report, and proves each judge rule can fail
# through explicit report mutations. No ARM toolchain, network, or scratch
# directory is involved.

get_filename_component(repo "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
include("${CMAKE_CURRENT_LIST_DIR}/libretro_hle_session_oracle.cmake")

set(stage admission)
set(checks_remaining admission hle-pass reset mask0 invalid v0 stale epoch boot-sp input controls)

function(session_fail reason)
  list(REMOVE_ITEM checks_remaining "${stage}")
  list(JOIN checks_remaining "," not_run)
  message(STATUS "hle-libretro-session: session_passes=0 stage=${stage} checks_not_run=${not_run}")
  message(FATAL_ERROR "hle-libretro-session: ${stage}: ${reason}")
endfunction()

foreach(required IN ITEMS SRC BIN MODULE CONSUMER FIXTURES)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    session_fail("missing ${required}")
  endif()
endforeach()
foreach(artifact IN ITEMS MODULE CONSUMER)
  if(NOT EXISTS "${${artifact}}" OR IS_DIRECTORY "${${artifact}}")
    session_fail("${artifact}-missing")
  endif()
endforeach()
if(NOT IS_DIRECTORY "${FIXTURES}")
  session_fail("fixtures-missing")
endif()
message(STATUS "hle-libretro-session: admission=passed")
list(REMOVE_ITEM checks_remaining admission)

# Run the consumer once in its own process and return the report text. Extra
# consumer arguments pass through ARGN. Report text is read only via
# string(JSON ... ERROR_VARIABLE).
function(session_run out label rom runs)
  if(NOT EXISTS "${FIXTURES}/${rom}" OR IS_DIRECTORY "${FIXTURES}/${rom}")
    session_fail("fixture-missing: ${rom}")
  endif()
  file(SHA256 "${FIXTURES}/${rom}" rom_sha)
  execute_process(
    COMMAND "${CONSUMER}" --module "${MODULE}" --rom "${FIXTURES}/${rom}"
      --expect-sha "${rom_sha}" --runs "${runs}" --label "${label}" ${ARGN}
    RESULT_VARIABLE run_result OUTPUT_VARIABLE run_text ERROR_VARIABLE run_error
    TIMEOUT 30)
  if(NOT "${run_result}" STREQUAL "0")
    session_fail("consumer-refused: ${label} ${run_result} ${run_error}")
  endif()
  string(JSON run_schema ERROR_VARIABLE schema_error GET "${run_text}"
    schema_version)
  if(NOT schema_error STREQUAL "NOTFOUND" OR
     NOT run_schema STREQUAL HLE_SESSION_SCHEMA)
    session_fail("report-malformed: ${label}")
  endif()
  set(${out} "${run_text}" PARENT_SCOPE)
  set(${out}_sha "${rom_sha}" PARENT_SCOPE)
endfunction()

# Add one expectation key; value_json is already JSON text.
function(session_expect out json key value_json)
  string(JSON result SET "${json}" "${key}" "${value_json}")
  set(${out} "${result}" PARENT_SCOPE)
endfunction()

function(session_read out report)
  string(JSON value ERROR_VARIABLE read_error GET "${report}" ${ARGN})
  if(NOT read_error STREQUAL "NOTFOUND")
    session_fail("report-malformed: ${ARGN}")
  endif()
  set(${out} "${value}" PARENT_SCOPE)
endfunction()

function(session_require_pass name report expectations)
  session_judge(verdict "${report}" "${expectations}")
  if(NOT verdict STREQUAL "PASS")
    session_fail("${name}: ${verdict}")
  endif()
  message(STATUS "hle-libretro-session: ${name}=PASS")
endfunction()

function(session_require_fail name report expectations reason)
  session_judge(verdict "${report}" "${expectations}")
  if(verdict STREQUAL "PASS")
    session_fail("negative-control-unexpectedly-passed: ${name}")
  endif()
  if(NOT verdict STREQUAL "FAIL ${reason}")
    session_fail("negative-control-wrong-reason: ${name} got '${verdict}'")
  endif()
  message(STATUS "hle-libretro-session: negative_control=${name} failed-as-expected=${reason}")
endfunction()

# Expectations shared by the four input scenarios.
function(session_input_expect out sha keyinput)
  set(expect "{}")
  session_expect(expect "${expect}" fixture_sha "\"${sha}\"")
  session_expect(expect "${expect}" registration "\"v2\"")
  session_expect(expect "${expect}" load_accepted true)
  session_expect(expect "${expect}" mask "\"0x0000003f\"")
  session_expect(expect "${expect}" boot_state "\"applied\"")
  session_expect(expect "${expect}" runs 8)
  session_expect(expect "${expect}" all_fresh true)
  session_expect(expect "${expect}" mailbox_present true)
  session_expect(expect "${expect}" keyinput "\"${keyinput}\"")
  set(${out} "${expect}" PARENT_SCOPE)
endfunction()

# --- hle-pass ----------------------------------------------------------------
set(stage hle-pass)
session_run(pass_report hle-pass owned-hle-cpuset.gba 4 --option agb-hle)
set(pass_expect "{}")
session_expect(pass_expect "${pass_expect}" fixture_sha "\"${pass_report_sha}\"")
session_expect(pass_expect "${pass_expect}" registration "\"v2\"")
session_expect(pass_expect "${pass_expect}" default_value "\"none\"")
session_expect(pass_expect "${pass_expect}" values "[\"none\",\"agb-hle\"]")
session_expect(pass_expect "${pass_expect}" load_accepted true)
session_expect(pass_expect "${pass_expect}" mask "\"0x0000003f\"")
session_expect(pass_expect "${pass_expect}" boot_state "\"applied\"")
session_expect(pass_expect "${pass_expect}" runs 4)
session_expect(pass_expect "${pass_expect}" all_fresh true)
session_expect(pass_expect "${pass_expect}" mailbox_present true)
session_expect(pass_expect "${pass_expect}" mailbox_state 2)
session_expect(pass_expect "${pass_expect}" mailbox_case 4801)
session_require_pass(hle-pass "${pass_report}" "${pass_expect}")
list(REMOVE_ITEM checks_remaining hle-pass)

# --- reset -------------------------------------------------------------------
set(stage reset)
session_run(reset_report hle-reset owned-hle-cpuset.gba 4 --option agb-hle
  --reset-after 2)
set(reset_expect "${pass_expect}")
session_expect(reset_expect "${reset_expect}" reset_performed true)
session_expect(reset_expect "${reset_expect}" reset_post_pass true)
session_require_pass(hle-reset "${reset_report}" "${reset_expect}")
list(REMOVE_ITEM checks_remaining reset)

# --- mask0 -------------------------------------------------------------------
set(stage mask0)
session_run(mask0_report mask0 owned-hle-cpuset.gba 4 --option none)
set(mask0_expect "{}")
session_expect(mask0_expect "${mask0_expect}" fixture_sha "\"${mask0_report_sha}\"")
session_expect(mask0_expect "${mask0_expect}" registration "\"v2\"")
session_expect(mask0_expect "${mask0_expect}" load_accepted true)
session_expect(mask0_expect "${mask0_expect}" mask "\"0x00000000\"")
session_expect(mask0_expect "${mask0_expect}" boot_state "\"not-applied\"")
session_expect(mask0_expect "${mask0_expect}" runs 4)
session_expect(mask0_expect "${mask0_expect}" stale_from 1)
session_expect(mask0_expect "${mask0_expect}" mailbox_present false)
session_expect(mask0_expect "${mask0_expect}" frame_equal true)
session_require_pass(mask0 "${mask0_report}" "${mask0_expect}")
list(REMOVE_ITEM checks_remaining mask0)

# --- invalid-option ----------------------------------------------------------
set(stage invalid)
session_run(invalid_report invalid-option owned-hle-cpuset.gba 4 --option bogus)
set(invalid_expect "{}")
session_expect(invalid_expect "${invalid_expect}" fixture_sha
  "\"${invalid_report_sha}\"")
session_expect(invalid_expect "${invalid_expect}" registration "\"v2\"")
session_expect(invalid_expect "${invalid_expect}" load_accepted false)
session_expect(invalid_expect "${invalid_expect}" runs 0)
session_expect(invalid_expect "${invalid_expect}" mailbox_present false)
session_require_pass(invalid-option "${invalid_report}" "${invalid_expect}")
session_read(invalid_refusal "${invalid_report}" load refusal_reason)
if(NOT invalid_refusal MATCHES
   "gamebloke_hle value is not none or agb-hle")
  session_fail("invalid-option-refusal-text: '${invalid_refusal}'")
endif()
list(REMOVE_ITEM checks_remaining invalid)

# --- fallback-v0 -------------------------------------------------------------
set(stage v0)
session_run(v0_report fallback-v0 owned-hle-cpuset.gba 4 --option-version 0
  --option agb-hle)
set(v0_expect "{}")
session_expect(v0_expect "${v0_expect}" fixture_sha "\"${v0_report_sha}\"")
session_expect(v0_expect "${v0_expect}" registration "\"v0\"")
session_expect(v0_expect "${v0_expect}" default_value "\"none\"")
session_expect(v0_expect "${v0_expect}" values "[\"none\",\"agb-hle\"]")
session_expect(v0_expect "${v0_expect}" load_accepted true)
session_expect(v0_expect "${v0_expect}" mask "\"0x0000003f\"")
session_expect(v0_expect "${v0_expect}" boot_state "\"applied\"")
session_expect(v0_expect "${v0_expect}" runs 4)
session_expect(v0_expect "${v0_expect}" all_fresh true)
session_expect(v0_expect "${v0_expect}" mailbox_present true)
session_expect(v0_expect "${v0_expect}" mailbox_state 2)
session_expect(v0_expect "${v0_expect}" mailbox_case 4801)
session_require_pass(fallback-v0 "${v0_report}" "${v0_expect}")
list(REMOVE_ITEM checks_remaining v0)

# --- stale -------------------------------------------------------------------
set(stage stale)
session_run(stale_report stale owned-arm-swi.gba 4 --option none)
set(stale_expect "{}")
session_expect(stale_expect "${stale_expect}" fixture_sha "\"${stale_report_sha}\"")
session_expect(stale_expect "${stale_expect}" registration "\"v2\"")
session_expect(stale_expect "${stale_expect}" load_accepted true)
session_expect(stale_expect "${stale_expect}" mask "\"0x00000000\"")
session_expect(stale_expect "${stale_expect}" boot_state "\"not-applied\"")
session_expect(stale_expect "${stale_expect}" runs 4)
session_expect(stale_expect "${stale_expect}" stale_from 2)
session_expect(stale_expect "${stale_expect}" mailbox_present false)
session_expect(stale_expect "${stale_expect}" frame_equal true)
session_require_pass(stale "${stale_report}" "${stale_expect}")
list(REMOVE_ITEM checks_remaining stale)

# --- epoch advance: only publishing runs are fresh ---------------------------
# The frame-stop guest draws the full background, waits for the VBlank edge, then
# stops on the no-BIOS path. Runs before the stop publish a complete 160-row
# capture and are fresh; once stopped, later runs retain capture_state=VALID and
# captured_rows=160 with an unchanged epoch but must not be fresh. Without the
# adapter's `capture_epoch > run_start_epoch` clause a regression that kept only
# the capture_state/rows test would mark those retained runs fresh.
set(stage epoch)
session_run(epoch_report epoch owned-hle-frame-stop.gba 12 --option none)
set(epoch_expect "{}")
session_expect(epoch_expect "${epoch_expect}" fixture_sha "\"${epoch_report_sha}\"")
session_expect(epoch_expect "${epoch_expect}" registration "\"v2\"")
session_expect(epoch_expect "${epoch_expect}" load_accepted true)
session_expect(epoch_expect "${epoch_expect}" mask "\"0x00000000\"")
session_expect(epoch_expect "${epoch_expect}" boot_state "\"not-applied\"")
session_expect(epoch_expect "${epoch_expect}" runs 12)
session_require_pass(epoch "${epoch_report}" "${epoch_expect}")
string(JSON epoch_run_count LENGTH "${epoch_report}" runs)
math(EXPR epoch_last_index "${epoch_run_count} - 1")
set(epoch_last_fresh -1)
set(epoch_last_fresh_end "")
foreach(index RANGE 0 ${epoch_last_index})
  string(JSON epoch_fresh GET "${epoch_report}" runs ${index} fresh)
  if(epoch_fresh STREQUAL "ON")
    math(EXPR run_number "${index} + 1")
    string(JSON epoch_start GET "${epoch_report}" runs ${index} epoch_start)
    string(JSON epoch_end GET "${epoch_report}" runs ${index} epoch_end)
    if(NOT epoch_end GREATER epoch_start)
      session_fail("epoch-fresh-without-publish: run=${run_number} start=${epoch_start} end=${epoch_end}")
    endif()
    set(epoch_last_fresh ${index})
    set(epoch_last_fresh_end "${epoch_end}")
  endif()
endforeach()
if(epoch_last_fresh LESS 0)
  session_fail("epoch-publish-missing: no fresh run")
endif()
math(EXPR epoch_first_stale "${epoch_last_fresh} + 1")
if(epoch_first_stale GREATER_EQUAL epoch_run_count)
  session_fail("epoch-stop-missing: every run was fresh")
endif()
string(JSON epoch_publish_state GET "${epoch_report}" runs ${epoch_last_fresh}
  capture_state)
string(JSON epoch_publish_rows GET "${epoch_report}" runs ${epoch_last_fresh}
  captured_rows)
if(NOT epoch_publish_state EQUAL 2 OR NOT epoch_publish_rows EQUAL 160)
  session_fail("epoch-publish-incomplete: state=${epoch_publish_state} rows=${epoch_publish_rows}")
endif()
foreach(index RANGE ${epoch_first_stale} ${epoch_last_index})
  math(EXPR run_number "${index} + 1")
  string(JSON epoch_fresh GET "${epoch_report}" runs ${index} fresh)
  string(JSON epoch_state GET "${epoch_report}" runs ${index} capture_state)
  string(JSON epoch_rows GET "${epoch_report}" runs ${index} captured_rows)
  string(JSON epoch_end GET "${epoch_report}" runs ${index} epoch_end)
  if(NOT epoch_fresh STREQUAL "OFF" OR NOT epoch_state EQUAL 2 OR
     NOT epoch_rows EQUAL 160 OR NOT epoch_end EQUAL epoch_last_fresh_end)
    session_fail("epoch-retained-stale-wrong: run=${run_number} fresh=${epoch_fresh} state=${epoch_state} rows=${epoch_rows} end=${epoch_end} publish_end=${epoch_last_fresh_end}")
  endif()
endforeach()
list(REMOVE_ITEM checks_remaining epoch)

# --- boot SP -----------------------------------------------------------------
set(stage boot-sp)
session_run(bootsp_agb_report boot-sp-agb owned-hle-input.gba 8 --option agb-hle
  --hold-a)
session_run(bootsp_none_report boot-sp-none owned-hle-input.gba 8 --option none
  --hold-a)
set(bootsp_agb_expect "{}")
session_expect(bootsp_agb_expect "${bootsp_agb_expect}" fixture_sha
  "\"${bootsp_agb_report_sha}\"")
session_expect(bootsp_agb_expect "${bootsp_agb_expect}" registration "\"v2\"")
session_expect(bootsp_agb_expect "${bootsp_agb_expect}" load_accepted true)
session_expect(bootsp_agb_expect "${bootsp_agb_expect}" mask "\"0x0000003f\"")
session_expect(bootsp_agb_expect "${bootsp_agb_expect}" boot_state "\"applied\"")
session_expect(bootsp_agb_expect "${bootsp_agb_expect}" runs 8)
session_expect(bootsp_agb_expect "${bootsp_agb_expect}" all_fresh true)
session_expect(bootsp_agb_expect "${bootsp_agb_expect}" mailbox_present true)
session_expect(bootsp_agb_expect "${bootsp_agb_expect}" keyinput "\"0x03fe\"")
session_expect(bootsp_agb_expect "${bootsp_agb_expect}" boot_sp "\"0x03007f00\"")
session_require_pass(boot-sp-agb "${bootsp_agb_report}" "${bootsp_agb_expect}")
set(bootsp_none_expect "{}")
session_expect(bootsp_none_expect "${bootsp_none_expect}" fixture_sha
  "\"${bootsp_none_report_sha}\"")
session_expect(bootsp_none_expect "${bootsp_none_expect}" registration "\"v2\"")
session_expect(bootsp_none_expect "${bootsp_none_expect}" load_accepted true)
session_expect(bootsp_none_expect "${bootsp_none_expect}" mask "\"0x00000000\"")
session_expect(bootsp_none_expect "${bootsp_none_expect}" boot_state "\"not-applied\"")
session_expect(bootsp_none_expect "${bootsp_none_expect}" runs 8)
session_expect(bootsp_none_expect "${bootsp_none_expect}" all_fresh true)
session_expect(bootsp_none_expect "${bootsp_none_expect}" mailbox_present true)
session_expect(bootsp_none_expect "${bootsp_none_expect}" keyinput "\"0x03fe\"")
session_expect(bootsp_none_expect "${bootsp_none_expect}" boot_sp "\"0x00000000\"")
session_require_pass(boot-sp-none "${bootsp_none_report}" "${bootsp_none_expect}")
list(REMOVE_ITEM checks_remaining boot-sp)

# --- input proof -------------------------------------------------------------
# No input vs A held on the enabled guest must change both the raw KEYINPUT word
# and the final frame hash. The input-disabled control writes the same raw key
# but always draws neutral, so its final frame hash must not change.
set(stage input)
session_run(input_none_report input-none owned-hle-input.gba 8 --option agb-hle)
session_run(input_held_report input-held owned-hle-input.gba 8 --option agb-hle
  --hold-a)
session_run(input_disabled_none_report input-disabled-none
  owned-hle-input-disabled.gba 8 --option agb-hle)
session_run(input_disabled_held_report input-disabled-held
  owned-hle-input-disabled.gba 8 --option agb-hle --hold-a)
session_input_expect(input_none_expect "${input_none_report_sha}" "0x03ff")
session_input_expect(input_held_expect "${input_held_report_sha}" "0x03fe")
session_input_expect(input_disabled_none_expect
  "${input_disabled_none_report_sha}" "0x03ff")
session_input_expect(input_disabled_held_expect
  "${input_disabled_held_report_sha}" "0x03fe")
session_require_pass(input-none "${input_none_report}" "${input_none_expect}")
session_require_pass(input-held "${input_held_report}" "${input_held_expect}")
session_require_pass(input-disabled-none "${input_disabled_none_report}"
  "${input_disabled_none_expect}")
session_require_pass(input-disabled-held "${input_disabled_held_report}"
  "${input_disabled_held_expect}")
session_read(input_none_final "${input_none_report}" runs 7 frame_sha256)
session_read(input_held_final "${input_held_report}" runs 7 frame_sha256)
session_read(input_disabled_none_final "${input_disabled_none_report}" runs 7
  frame_sha256)
session_read(input_disabled_held_final "${input_disabled_held_report}" runs 7
  frame_sha256)
if(input_none_final STREQUAL input_held_final)
  session_fail("frame-hash-equal: input-none and input-held share a frame hash")
endif()
if(NOT input_disabled_none_final STREQUAL input_disabled_held_final)
  session_fail("input-disabled-frame-differs: input-disabled frame hash changed under held A")
endif()
message(STATUS "hle-libretro-session: input frames enabled-none=${input_none_final} enabled-held=${input_held_final} disabled-none=${input_disabled_none_final} disabled-held=${input_disabled_held_final}")
list(REMOVE_ITEM checks_remaining input)

# --- controls: one mutation per judge rule --------------------------------
set(stage controls)
set(mutated "")
string(JSON mutated SET "${pass_report}" hle mask "\"0x00000000\"")
session_require_fail(mask-mismatch "${mutated}" "${pass_expect}" "mask-mismatch")

string(JSON mutated SET "${pass_report}" core_option registration "\"\"")
session_require_fail(option-registration-missing "${mutated}" "${pass_expect}"
  "option-registration-missing")

string(JSON mutated SET "${pass_report}" core_option default_value "\"agb-hle\"")
session_require_fail(option-default-wrong "${mutated}" "${pass_expect}"
  "option-default-wrong")

string(JSON mutated SET "${pass_report}" core_option values "[\"none\"]")
session_require_fail(option-values-wrong "${mutated}" "${pass_expect}"
  "option-values-wrong")

set(wrong_registration "${pass_expect}")
session_expect(wrong_registration "${wrong_registration}" registration "\"v0\"")
session_require_fail(option-registration-wrong "${pass_report}"
  "${wrong_registration}" "option-registration-wrong")

set(expect_not_accepted "${pass_expect}")
session_expect(expect_not_accepted "${expect_not_accepted}" load_accepted false)
session_require_fail(load-unexpectedly-accepted "${mask0_report}"
  "${expect_not_accepted}" "load-unexpectedly-accepted")

string(JSON mutated SET "${pass_report}" runs 0 epoch_start 5)
string(JSON mutated SET "${mutated}" runs 0 epoch_end 4)
session_require_fail(epoch-not-monotonic "${mutated}" "${pass_expect}"
  "epoch-not-monotonic")

string(JSON mutated SET "${mask0_report}" runs 0 fresh true)
session_require_fail(stale-run-fresh "${mutated}" "${mask0_expect}"
  "stale-run-fresh")

string(JSON mutated SET "${pass_report}" runs 0 frame_sha256 "\"\"")
set(frame_equal_expect "${pass_expect}")
session_expect(frame_equal_expect "${frame_equal_expect}" frame_equal true)
session_require_fail(frame-hash-missing "${mutated}" "${frame_equal_expect}"
  "frame-hash-missing")

string(JSON mutated SET "${reset_report}" reset marker_seen false)
session_require_fail(reset-marker-missing "${mutated}" "${reset_expect}"
  "reset-marker-missing")

string(JSON mutated SET "${reset_report}" reset mask_reapplied false)
session_require_fail(reset-reapply-missing "${mutated}" "${reset_expect}"
  "reset-reapply-missing")

string(JSON mutated SET "${reset_report}" reset post_reset_pass false)
session_require_fail(reset-pass-missing "${mutated}" "${reset_expect}"
  "reset-pass-missing")

string(JSON mutated SET "${bootsp_agb_report}" mailbox boot_sp_usr
  "\"0x00000000\"")
session_require_fail(boot-sp-wrong "${mutated}" "${bootsp_agb_expect}"
  "boot-sp-wrong")

list(REMOVE_ITEM checks_remaining controls)
list(JOIN checks_remaining "," not_run)
message(STATUS "hle-libretro-session: session_passes=1 stage=complete checks_not_run=${not_run}")
