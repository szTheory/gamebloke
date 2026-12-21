cmake_minimum_required(VERSION 3.25)

# ci-lane HLE Libretro session gate. Runs the built module through the
# libretro_hle_session consumer against owned synthetic fixtures, judges the
# gamebloke.libretro-hle-session/1 report, and proves each judge rule can fail
# through explicit report mutations. No ARM toolchain, network, or scratch
# directory is involved.

include("${CMAKE_CURRENT_LIST_DIR}/libretro_hle_session_oracle.cmake")

set(stage admission)
set(checks_remaining admission hle-pass reset mask0 invalid v0 stale epoch boot-sp input qualification qualification-off qualification-invalid qualification-v0 qualification-reset controls)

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
  session_expect(expect "${expect}" mask "\"0x00007fff\"")
  session_expect(expect "${expect}" boot_state "\"applied\"")
  session_expect(expect "${expect}" runs 8)
  session_expect(expect "${expect}" all_fresh true)
  session_expect(expect "${expect}" mailbox_present true)
  session_expect(expect "${expect}" keyinput "\"${keyinput}\"")
  set(${out} "${expect}" PARENT_SCOPE)
endfunction()

# Read one run's guest-visible KEYINPUT word from the qualification block.
function(session_require_keyinput report index expected)
  session_read(value "${report}" qualification run_keyinput ${index})
  if(NOT value STREQUAL expected)
    session_fail("qualification-keyinput-${index}: '${value}'")
  endif()
endfunction()

# --- hle-pass ----------------------------------------------------------------
set(stage hle-pass)
session_run(pass_report hle-pass owned-hle-cpuset.gba 4 --option agb-hle)
set(pass_expect "{}")
session_expect(pass_expect "${pass_expect}" fixture_sha "\"${pass_report_sha}\"")
session_expect(pass_expect "${pass_expect}" registration "\"v2\"")
session_expect(pass_expect "${pass_expect}" default_value "\"agb-hle\"")
session_expect(pass_expect "${pass_expect}" values "[\"agb-hle\",\"none\"]")
session_expect(pass_expect "${pass_expect}" load_accepted true)
session_expect(pass_expect "${pass_expect}" mask "\"0x00007fff\"")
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
session_expect(v0_expect "${v0_expect}" default_value "\"agb-hle\"")
session_expect(v0_expect "${v0_expect}" values "[\"agb-hle\",\"none\"]")
session_expect(v0_expect "${v0_expect}" load_accepted true)
session_expect(v0_expect "${v0_expect}" mask "\"0x00007fff\"")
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
# session_epoch_verdict (oracle) owns the judgement; the controls twin mutates a
# synthetic report into each of its stable failure reasons.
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
session_epoch_verdict(epoch_verdict "${epoch_report}")
if(NOT epoch_verdict STREQUAL "PASS")
  string(REGEX REPLACE "^FAIL " "" epoch_reason "${epoch_verdict}")
  session_fail("${epoch_reason}")
endif()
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
session_expect(bootsp_agb_expect "${bootsp_agb_expect}" mask "\"0x00007fff\"")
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

# --- qualification: the canonical workload replaces the sampled pad ---------
# Under --hold-a the guest must see Start, A, Right and release rather than the
# held A. Indices 0-4 are the zeroed IWRAM word; run 6 (index 5) is the first
# observable KEYINPUT write, at cycle 1320704 (197120 + 4 * 280896). The first
# Start event is at 1404480, so index 5 still reads mask 0 (0x03ff).
set(stage qualification)
session_run(qualification_report qualification owned-hle-input.gba 14
  --option agb-hle --qualification canonical-v1 --hold-a)
set(qualification_expect "{}")
session_expect(qualification_expect "${qualification_expect}" fixture_sha
  "\"${qualification_report_sha}\"")
session_expect(qualification_expect "${qualification_expect}" registration
  "\"v2\"")
session_expect(qualification_expect "${qualification_expect}" load_accepted true)
session_expect(qualification_expect "${qualification_expect}" mask
  "\"0x00007fff\"")
session_expect(qualification_expect "${qualification_expect}" boot_state
  "\"applied\"")
session_expect(qualification_expect "${qualification_expect}" runs 14)
session_expect(qualification_expect "${qualification_expect}" qualification
  "\"canonical-v1\"")
session_require_pass(qualification "${qualification_report}"
  "${qualification_expect}")
session_read(qualification_default "${qualification_report}"
  qualification default)
if(NOT qualification_default STREQUAL "off")
  session_fail("qualification-default-wrong: '${qualification_default}'")
endif()
session_read(qualification_values "${qualification_report}"
  qualification values)
string(JSON qualification_value_count ERROR_VARIABLE qualification_values_error
  LENGTH "${qualification_report}" qualification values)
if(NOT qualification_values_error STREQUAL "NOTFOUND" OR
   NOT qualification_value_count EQUAL 2)
  session_fail("qualification-values-wrong: '${qualification_values}'")
endif()
session_read(qualification_value_0 "${qualification_report}"
  qualification values 0)
session_read(qualification_value_1 "${qualification_report}"
  qualification values 1)
if(NOT qualification_value_0 STREQUAL "off" OR
   NOT qualification_value_1 STREQUAL "canonical-v1")
  session_fail("qualification-values-wrong: '${qualification_values}'")
endif()
session_read(qualification_digest "${qualification_report}"
  qualification session input_timeline_sha256)
if(NOT qualification_digest STREQUAL
   "a7a83f87f4ed4e022ed063056f746d28b0e2fc81426ad3e27ef78be644735e30")
  session_fail("qualification-digest-wrong: '${qualification_digest}'")
endif()
session_require_keyinput("${qualification_report}" 0 "0x0000")
session_require_keyinput("${qualification_report}" 5 "0x03ff")
session_require_keyinput("${qualification_report}" 6 "0x03f7")
session_require_keyinput("${qualification_report}" 9 "0x03fe")
session_require_keyinput("${qualification_report}" 11 "0x03ef")
session_require_keyinput("${qualification_report}" 13 "0x03ff")
list(REMOVE_ITEM checks_remaining qualification)

# --- qualification-off: the sampled pad applies when no timeline is installed
set(stage qualification-off)
session_run(qualification_off_report qualification-off owned-hle-input.gba 14
  --qualification off --hold-a)
set(qualification_off_expect "{}")
session_expect(qualification_off_expect "${qualification_off_expect}"
  fixture_sha "\"${qualification_off_report_sha}\"")
session_expect(qualification_off_expect "${qualification_off_expect}"
  registration "\"v2\"")
session_expect(qualification_off_expect "${qualification_off_expect}"
  load_accepted true)
session_expect(qualification_off_expect "${qualification_off_expect}" runs 14)
session_expect(qualification_off_expect "${qualification_off_expect}"
  qualification "\"off\"")
session_require_pass(qualification-off "${qualification_off_report}"
  "${qualification_off_expect}")
session_read(qualification_off_digest "${qualification_off_report}"
  qualification session input_timeline_sha256)
if(NOT qualification_off_digest STREQUAL "null")
  session_fail("qualification-off-digest-not-null: '${qualification_off_digest}'")
endif()
session_require_keyinput("${qualification_off_report}" 0 "0x0000")
session_require_keyinput("${qualification_off_report}" 5 "0x03fe")
list(REMOVE_ITEM checks_remaining qualification-off)

# --- qualification-invalid: an unknown value refuses the load ----------------
set(stage qualification-invalid)
session_run(qualification_invalid_report qualification-invalid
  owned-hle-input.gba 14 --qualification bogus)
set(qualification_invalid_expect "{}")
session_expect(qualification_invalid_expect "${qualification_invalid_expect}"
  fixture_sha "\"${qualification_invalid_report_sha}\"")
session_expect(qualification_invalid_expect "${qualification_invalid_expect}"
  registration "\"v2\"")
session_expect(qualification_invalid_expect "${qualification_invalid_expect}"
  load_accepted false)
session_expect(qualification_invalid_expect "${qualification_invalid_expect}"
  runs 0)
session_require_pass(qualification-invalid "${qualification_invalid_report}"
  "${qualification_invalid_expect}")
session_read(qualification_invalid_refusal "${qualification_invalid_report}"
  load refusal_reason)
if(NOT qualification_invalid_refusal MATCHES
   "gamebloke_qualification value is not off or canonical-v1")
  session_fail("qualification-invalid-refusal-text: '${qualification_invalid_refusal}'")
endif()
list(REMOVE_ITEM checks_remaining qualification-invalid)

# --- qualification-v0: the second legacy variable is delivered ---------------
set(stage qualification-v0)
session_run(qualification_v0_report qualification-v0 owned-hle-input.gba 8
  --option-version 0 --option agb-hle --qualification canonical-v1 --hold-a)
set(qualification_v0_expect "{}")
session_expect(qualification_v0_expect "${qualification_v0_expect}"
  fixture_sha "\"${qualification_v0_report_sha}\"")
session_expect(qualification_v0_expect "${qualification_v0_expect}"
  registration "\"v0\"")
session_expect(qualification_v0_expect "${qualification_v0_expect}"
  load_accepted true)
session_expect(qualification_v0_expect "${qualification_v0_expect}" runs 8)
session_expect(qualification_v0_expect "${qualification_v0_expect}"
  qualification "\"canonical-v1\"")
session_require_pass(qualification-v0 "${qualification_v0_report}"
  "${qualification_v0_expect}")
session_read(qualification_v0_digest "${qualification_v0_report}"
  qualification session input_timeline_sha256)
if(NOT qualification_v0_digest STREQUAL
   "a7a83f87f4ed4e022ed063056f746d28b0e2fc81426ad3e27ef78be644735e30")
  session_fail("qualification-v0-digest-wrong: '${qualification_v0_digest}'")
endif()
session_require_keyinput("${qualification_v0_report}" 5 "0x03ff")
list(REMOVE_ITEM checks_remaining qualification-v0)

# --- qualification-reset: the canonical timeline is re-installed after reset -
# The reset path clears the machine's input events. If the adapter did not
# re-install the canonical timeline, qualification-active retro_run would still
# suppress the sampled pad, so the guest would read the no-input mask 0x03ff
# rather than a canonical event. Post-reset run 7 (array index 8) must carry
# Start (0x03f7): the canonical timeline, not the no-input 0x03ff and not the
# held-A 0x03fe. The load-time qualification stage cannot catch this regression
# because it never resets.
set(stage qualification-reset)
session_run(qualification_reset_report qualification-reset owned-hle-input.gba 9
  --option agb-hle --qualification canonical-v1 --hold-a --reset-after 2)
set(qualification_reset_expect "{}")
session_expect(qualification_reset_expect "${qualification_reset_expect}"
  fixture_sha "\"${qualification_reset_report_sha}\"")
session_expect(qualification_reset_expect "${qualification_reset_expect}"
  registration "\"v2\"")
session_expect(qualification_reset_expect "${qualification_reset_expect}"
  load_accepted true)
session_expect(qualification_reset_expect "${qualification_reset_expect}" mask
  "\"0x00007fff\"")
session_expect(qualification_reset_expect "${qualification_reset_expect}"
  boot_state "\"applied\"")
session_expect(qualification_reset_expect "${qualification_reset_expect}"
  runs 9)
session_expect(qualification_reset_expect "${qualification_reset_expect}"
  reset_performed true)
session_require_pass(qualification-reset "${qualification_reset_report}"
  "${qualification_reset_expect}")
session_read(qualification_reset_echo "${qualification_reset_report}"
  qualification session qualification)
if(NOT qualification_reset_echo STREQUAL "canonical-v1")
  session_fail("qualification-reset-echo-wrong: '${qualification_reset_echo}'")
endif()
session_read(qualification_reset_digest "${qualification_reset_report}"
  qualification session input_timeline_sha256)
if(NOT qualification_reset_digest STREQUAL
   "a7a83f87f4ed4e022ed063056f746d28b0e2fc81426ad3e27ef78be644735e30")
  session_fail(
    "qualification-reset-digest-wrong: '${qualification_reset_digest}'")
endif()
session_require_keyinput("${qualification_reset_report}" 7 "0x03ff")
session_require_keyinput("${qualification_reset_report}" 8 "0x03f7")
list(REMOVE_ITEM checks_remaining qualification-reset)

# --- controls: one mutation per judge rule --------------------------------
set(stage controls)
set(mutated "")
string(JSON mutated SET "${pass_report}" hle mask "\"0x00000000\"")
session_require_fail(mask-mismatch "${mutated}" "${pass_expect}" "mask-mismatch")

string(JSON mutated SET "${pass_report}" core_option registration "\"\"")
session_require_fail(option-registration-missing "${mutated}" "${pass_expect}"
  "option-registration-missing")

string(JSON mutated SET "${pass_report}" core_option default_value "\"none\"")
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

# Qualification judge: the canonical digest and the first observable KEYINPUT
# write, plus the option echo, each fail for their own stable reason.
set(qualification_control_expect "${qualification_expect}")
string(JSON mutated SET "${qualification_report}" qualification session
  input_timeline_sha256
  "\"0000000000000000000000000000000000000000000000000000000000000000\"")
session_require_fail(qualification-timeline-mismatch "${mutated}"
  "${qualification_control_expect}" "timeline-mismatch")

string(JSON mutated SET "${qualification_report}" qualification session
  qualification "\"\"")
session_require_fail(qualification-option-missing "${mutated}"
  "${qualification_control_expect}" "qualification-option-missing")

string(JSON mutated SET "${qualification_report}" qualification run_keyinput 5
  "\"0x03fe\"")
session_require_fail(qualification-not-installed "${mutated}"
  "${qualification_control_expect}" "timeline-not-installed")

list(REMOVE_ITEM checks_remaining controls)
list(JOIN checks_remaining "," not_run)
message(STATUS "hle-libretro-session: session_passes=1 stage=complete checks_not_run=${not_run}")
