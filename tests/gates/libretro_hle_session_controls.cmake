cmake_minimum_required(VERSION 3.25)

# Offline controls for the HLE session judge. Needs only -DSRC: every report is
# synthetic (digests come from string(SHA256)), no ROM, module, consumer, or
# scratch directory is involved. Each case changes exactly one thing from a
# baseline and must produce one stable verdict, so a rule that cannot fail is
# caught here.

if(NOT DEFINED SRC OR "${SRC}" STREQUAL "")
  message(FATAL_ERROR "libretro-hle-session-controls: -DSRC= is required")
endif()

include("${SRC}/tests/gates/libretro_hle_session_oracle.cmake")
set_property(GLOBAL PROPERTY CTL_CASES 0)

function(ctl_fail name detail)
  message(FATAL_ERROR "libretro-hle-session-controls: case=${name} FAILED: ${detail}")
endfunction()

function(ctl_ok name)
  get_property(count GLOBAL PROPERTY CTL_CASES)
  math(EXPR count "${count} + 1")
  set_property(GLOBAL PROPERTY CTL_CASES "${count}")
  message(STATUS "libretro-hle-session-controls: case=${name} ok")
endfunction()

function(expect_pass name actual)
  if(NOT "${actual}" STREQUAL "PASS")
    ctl_fail("${name}" "expected PASS, got '${actual}'")
  endif()
  ctl_ok("${name}")
endfunction()

function(expect_fail name actual reason)
  if(NOT "${actual}" STREQUAL "FAIL ${reason}")
    ctl_fail("${name}" "expected 'FAIL ${reason}', got '${actual}'")
  endif()
  ctl_ok("${name}")
endfunction()

# Set one field: ctl_set(out json value-json path...).
function(ctl_set out json value)
  string(JSON result SET "${json}" ${ARGN} "${value}")
  set(${out} "${result}" PARENT_SCOPE)
endfunction()

# Add one expectation key.
function(ctl_expect out json key value_json)
  string(JSON result SET "${json}" "${key}" "${value_json}")
  set(${out} "${result}" PARENT_SCOPE)
endfunction()

function(ctl_judge out report expectations)
  session_judge(verdict "${report}" "${expectations}")
  set(${out} "${verdict}" PARENT_SCOPE)
endfunction()

# Synthetic schema-1 report. Four runs, identical frame hashes, a fresh capture
# per run, an accepted load, an applied mask and boot state, a PASS mailbox, and
# no reset and no save RAM.
function(ctl_report out)
  string(SHA256 image_sha "synthetic-hle-image")
  string(SHA256 frame_sha "synthetic-hle-frame")
  set(samples "")
  foreach(index RANGE 0 3)
    math(EXPR run "${index} + 1")
    math(EXPR epoch_end "${index} + 1")
    if(index GREATER 0)
      string(APPEND samples ",")
    endif()
    string(APPEND samples
      "{\"run\":${run},\"epoch_start\":${index},\"epoch_end\":${epoch_end},"
      "\"capture_state\":2,\"captured_rows\":160,\"fresh\":true,"
      "\"frame_sha256\":\"${frame_sha}\"}")
  endforeach()
  string(CONCAT report
    "{\"schema_version\":\"gamebloke.libretro-hle-session/1\","
    "\"label\":\"synthetic\","
    "\"build\":{\"core_version\":\"synthetic\",\"module\":\"synthetic\"},"
    "\"fixture\":{\"image_sha256\":\"${image_sha}\",\"bytes\":2048},"
    "\"core_option\":{\"key\":\"gamebloke_hle\",\"value\":\"agb-hle\","
    "\"api_version\":2,\"registration\":\"v2\",\"default_value\":\"none\","
    "\"values\":[\"none\",\"agb-hle\"]},"
    "\"load\":{\"accepted\":true,\"refusal_reason\":\"\"},"
    "\"hle\":{\"mask\":\"0x0000003f\",\"boot_state\":\"applied\","
    "\"marker_seen\":true},"
    "\"runs\":[${samples}],"
    "\"reset\":{\"performed\":false,\"marker_seen\":false,"
    "\"mask_reapplied\":false,\"boot_state_reapplied\":false,"
    "\"post_reset_pass\":false},"
    "\"mailbox\":{\"present\":true,\"magic\":\"0x47424c4b\",\"version\":1,"
    "\"state\":2,\"case_id\":4801,\"keyinput\":\"0x03ff\","
    "\"boot_sp_usr\":\"0x03007f00\"},"
    "\"memory\":{\"system_ram_size\":32768,\"save_ram_size\":0}}")
  set(${out} "${report}" PARENT_SCOPE)
endfunction()

function(ctl_expectations out)
  string(SHA256 image_sha "synthetic-hle-image")
  set(expect "{}")
  ctl_expect(expect "${expect}" fixture_sha "\"${image_sha}\"")
  ctl_expect(expect "${expect}" registration "\"v2\"")
  ctl_expect(expect "${expect}" default_value "\"none\"")
  ctl_expect(expect "${expect}" values "[\"none\",\"agb-hle\"]")
  ctl_expect(expect "${expect}" load_accepted true)
  ctl_expect(expect "${expect}" mask "\"0x0000003f\"")
  ctl_expect(expect "${expect}" boot_state "\"applied\"")
  ctl_expect(expect "${expect}" runs 4)
  ctl_expect(expect "${expect}" all_fresh true)
  ctl_expect(expect "${expect}" frame_equal true)
  ctl_expect(expect "${expect}" mailbox_present true)
  ctl_expect(expect "${expect}" mailbox_state 2)
  ctl_expect(expect "${expect}" mailbox_case 4801)
  ctl_expect(expect "${expect}" keyinput "\"0x03ff\"")
  ctl_expect(expect "${expect}" boot_sp "\"0x03007f00\"")
  set(${out} "${expect}" PARENT_SCOPE)
endfunction()

# --- nominal -----------------------------------------------------------------
ctl_report(base)
ctl_expectations(expect)
ctl_judge(r "${base}" "${expect}")
expect_pass(nominal "${r}")

# --- schema and binding ------------------------------------------------------
ctl_set(rep "${base}" "\"wrong\"" schema_version)
ctl_judge(r "${rep}" "${expect}")
expect_fail(schema-mismatch "${r}" "schema-mismatch")

string(SHA256 other_image "other-image")
ctl_set(rep "${base}" "\"${other_image}\"" fixture image_sha256)
ctl_judge(r "${rep}" "${expect}")
expect_fail(fixture-sha-mismatch "${r}" "fixture-sha-mismatch")

# --- core option -------------------------------------------------------------
ctl_set(rep "${base}" "\"\"" core_option registration)
ctl_judge(r "${rep}" "${expect}")
expect_fail(option-registration-missing "${r}" "option-registration-missing")

ctl_set(wrong_reg "${expect}" "\"v0\"" registration)
ctl_judge(r "${base}" "${wrong_reg}")
expect_fail(option-registration-wrong "${r}" "option-registration-wrong")

ctl_set(rep "${base}" "\"agb-hle\"" core_option default_value)
ctl_judge(r "${rep}" "${expect}")
expect_fail(option-default-wrong "${r}" "option-default-wrong")

ctl_set(rep "${base}" "[\"none\"]" core_option values)
ctl_judge(r "${rep}" "${expect}")
expect_fail(option-values-wrong "${r}" "option-values-wrong")

# --- load --------------------------------------------------------------------
ctl_set(rep "${base}" false load accepted)
ctl_judge(r "${rep}" "${expect}")
expect_fail(load-refused "${r}" "load-refused")

ctl_set(expect_not_accepted "${expect}" false load_accepted)
ctl_judge(r "${base}" "${expect_not_accepted}")
expect_fail(load-unexpectedly-accepted "${r}" "load-unexpectedly-accepted")

# --- mask and boot state -----------------------------------------------------
ctl_set(rep "${base}" "\"0x00000000\"" hle mask)
ctl_judge(r "${rep}" "${expect}")
expect_fail(mask-mismatch "${r}" "mask-mismatch")

ctl_set(rep "${base}" "\"not-applied\"" hle boot_state)
ctl_judge(r "${rep}" "${expect}")
expect_fail(boot-state-missing "${r}" "boot-state-missing")

# --- run count and epoch order ----------------------------------------------
ctl_set(expect_three "${expect}" 3 runs)
ctl_judge(r "${base}" "${expect_three}")
expect_fail(run-count-mismatch "${r}" "run-count-mismatch")

ctl_set(rep "${base}" 2 runs 0 epoch_start)
ctl_set(rep "${rep}" 1 runs 0 epoch_end)
ctl_judge(r "${rep}" "${expect}")
expect_fail(epoch-not-monotonic "${r}" "epoch-not-monotonic")

# --- freshness and capture ---------------------------------------------------
ctl_set(rep "${base}" false runs 0 fresh)
ctl_judge(r "${rep}" "${expect}")
expect_fail(freshness-missing "${r}" "freshness-missing")

ctl_set(rep "${base}" 1 runs 0 capture_state)
ctl_judge(r "${rep}" "${expect}")
expect_fail(capture-incomplete "${r}" "capture-incomplete")

ctl_set(expect_stale "${expect}" 2 stale_from)
ctl_set(rep "${base}" true runs 1 fresh)
ctl_judge(r "${rep}" "${expect_stale}")
expect_fail(stale-run-fresh "${r}" "stale-run-fresh")

# --- frame hashes ------------------------------------------------------------
ctl_set(rep "${base}" "\"\"" runs 0 frame_sha256)
ctl_judge(r "${rep}" "${expect}")
expect_fail(frame-hash-missing "${r}" "frame-hash-missing")

string(SHA256 other_frame "other-frame")
ctl_set(rep "${base}" "\"${other_frame}\"" runs 1 frame_sha256)
ctl_judge(r "${rep}" "${expect}")
expect_fail(frame-hash-differs "${r}" "frame-hash-differs")

ctl_set(expect_frames_differ "${expect}" false frame_equal)
ctl_judge(r "${base}" "${expect_frames_differ}")
expect_fail(frame-hash-equal "${r}" "frame-hash-equal")

ctl_set(expect_disabled "${expect}" true input_disabled)
ctl_judge(r "${rep}" "${expect_disabled}")
expect_fail(input-disabled-frame-differs "${r}" "input-disabled-frame-differs")

# --- mailbox -----------------------------------------------------------------
ctl_set(rep "${base}" "\"0x03fe\"" mailbox keyinput)
ctl_judge(r "${rep}" "${expect}")
expect_fail(keyinput-wrong "${r}" "keyinput-wrong")

ctl_set(rep "${base}" false mailbox present)
ctl_judge(r "${rep}" "${expect}")
expect_fail(mailbox-missing "${r}" "mailbox-missing")

ctl_set(rep "${base}" 1 mailbox state)
ctl_judge(r "${rep}" "${expect}")
expect_fail(mailbox-state-wrong "${r}" "mailbox-state-wrong")

ctl_set(rep "${base}" 0 mailbox case_id)
ctl_judge(r "${rep}" "${expect}")
expect_fail(mailbox-case-wrong "${r}" "mailbox-case-wrong")

ctl_set(rep "${base}" "\"0x00000000\"" mailbox boot_sp_usr)
ctl_judge(r "${rep}" "${expect}")
expect_fail(boot-sp-wrong "${r}" "boot-sp-wrong")

# --- reset -------------------------------------------------------------------
ctl_set(expect_reset "${expect}" true reset_performed)
ctl_set(expect_reset "${expect_reset}" true reset_post_pass)
ctl_judge(r "${base}" "${expect_reset}")
expect_fail(reset-marker-missing "${r}" "reset-marker-missing")

ctl_set(rep "${base}" true reset performed)
ctl_set(rep "${rep}" true reset marker_seen)
ctl_set(rep "${rep}" true reset boot_state_reapplied)
ctl_judge(r "${rep}" "${expect_reset}")
expect_fail(reset-reapply-missing "${r}" "reset-reapply-missing")

ctl_set(rep "${rep}" true reset mask_reapplied)
ctl_judge(r "${rep}" "${expect_reset}")
expect_fail(reset-pass-missing "${r}" "reset-pass-missing")

# --- save RAM ----------------------------------------------------------------
ctl_set(rep "${base}" 1 memory save_ram_size)
ctl_judge(r "${rep}" "${expect}")
expect_fail(save-ram-present "${r}" "save-ram-present")

get_property(total GLOBAL PROPERTY CTL_CASES)
message(STATUS "libretro-hle-session-controls: cases=${total} all-ok")
