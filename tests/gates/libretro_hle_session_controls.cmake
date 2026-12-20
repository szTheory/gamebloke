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
    "\"hle\":{\"mask\":\"0x000003ff\",\"boot_state\":\"applied\","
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

# Synthetic epoch-advance report: two publishing runs whose capture epoch
# advances, then two stopped runs that retain the last complete 160-row capture
# with an unchanged epoch. It has the shape the real `epoch` scenario produces;
# only the fields session_epoch_verdict reads are present.
function(ctl_epoch_report out)
  string(CONCAT samples
    "{\"run\":1,\"epoch_start\":0,\"epoch_end\":1,\"capture_state\":2,"
    "\"captured_rows\":160,\"fresh\":true}"
    ",{\"run\":2,\"epoch_start\":1,\"epoch_end\":2,\"capture_state\":2,"
    "\"captured_rows\":160,\"fresh\":true}"
    ",{\"run\":3,\"epoch_start\":2,\"epoch_end\":2,\"capture_state\":2,"
    "\"captured_rows\":160,\"fresh\":false}"
    ",{\"run\":4,\"epoch_start\":2,\"epoch_end\":2,\"capture_state\":2,"
    "\"captured_rows\":160,\"fresh\":false}")
  string(CONCAT report
    "{\"schema_version\":\"gamebloke.libretro-hle-session/1\","
    "\"runs\":[${samples}]}")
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
  ctl_expect(expect "${expect}" mask "\"0x000003ff\"")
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

# --- epoch advance -----------------------------------------------------------
# Every committed test of the retained-capture rule runs through
# session_epoch_verdict. One mutation per branch proves each reason is reachable,
# including the one the real scenario relies on: a retained run that stayed fresh
# would otherwise be indistinguishable from a new publish.
ctl_epoch_report(epoch_base)
session_epoch_verdict(r "${epoch_base}")
expect_pass(epoch-advance "${r}")

ctl_set(rep "${epoch_base}" true runs 2 fresh)
session_epoch_verdict(r "${rep}")
expect_fail(epoch-retained-run-fresh "${r}" "epoch-fresh-without-publish")

ctl_set(rep "${epoch_base}" 0 runs 0 epoch_end)
session_epoch_verdict(r "${rep}")
expect_fail(epoch-publish-not-advanced "${r}" "epoch-fresh-without-publish")

ctl_set(rep "${epoch_base}" false runs 0 fresh)
ctl_set(rep "${rep}" false runs 1 fresh)
session_epoch_verdict(r "${rep}")
expect_fail(epoch-publish-missing "${r}" "epoch-publish-missing")

ctl_set(rep "${epoch_base}" 1 runs 1 capture_state)
session_epoch_verdict(r "${rep}")
expect_fail(epoch-publish-incomplete "${r}" "epoch-publish-incomplete")

ctl_set(rep "${epoch_base}" 3 runs 2 epoch_end)
session_epoch_verdict(r "${rep}")
expect_fail(epoch-retained-epoch-moved "${r}" "epoch-retained-stale-wrong")

ctl_set(rep "${epoch_base}" 3 runs 2 epoch_end)
ctl_set(rep "${rep}" true runs 2 fresh)
ctl_set(rep "${rep}" 4 runs 3 epoch_end)
ctl_set(rep "${rep}" true runs 3 fresh)
session_epoch_verdict(r "${rep}")
expect_fail(epoch-stop-missing "${r}" "epoch-stop-missing")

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

# --- qualification -----------------------------------------------------------
# A canonical-v1 report echoes the pinned digest and shows mask 0 at the first
# observable KEYINPUT write (run index 5). Each mutation proves one reason.
function(ctl_qualification_report out)
  ctl_report(base)
  set(canonical_digest
    "a7a83f87f4ed4e022ed063056f746d28b0e2fc81426ad3e27ef78be644735e30")
  string(CONCAT qualification
    "{\"key\":\"gamebloke_qualification\",\"value\":\"canonical-v1\","
    "\"default\":\"off\",\"values\":[\"off\",\"canonical-v1\"],"
    "\"session\":{\"qualification\":\"canonical-v1\","
    "\"input_timeline_sha256\":\"${canonical_digest}\"},"
    "\"run_keyinput\":[\"0x0000\",\"0x0000\",\"0x0000\",\"0x0000\","
    "\"0x0000\",\"0x03ff\",\"0x03f7\",\"0x03fe\",\"0x03ef\",\"0x03ff\"]}")
  ctl_set(report "${base}" "${qualification}" qualification)
  set(${out} "${report}" PARENT_SCOPE)
endfunction()

ctl_qualification_report(qual_base)
set(qual_expect "${expect}")
ctl_expect(qual_expect "${qual_expect}" qualification "\"canonical-v1\"")
ctl_judge(r "${qual_base}" "${qual_expect}")
expect_pass(qualification-nominal "${r}")

ctl_set(rep "${qual_base}"
  "\"0000000000000000000000000000000000000000000000000000000000000000\""
  qualification session input_timeline_sha256)
ctl_judge(r "${rep}" "${qual_expect}")
expect_fail(timeline-mismatch "${r}" "timeline-mismatch")

ctl_set(rep "${qual_base}" "\"\"" qualification session qualification)
ctl_judge(r "${rep}" "${qual_expect}")
expect_fail(qualification-option-missing "${r}" "qualification-option-missing")

ctl_set(rep "${qual_base}" "\"0x03fe\"" qualification run_keyinput 5)
ctl_judge(r "${rep}" "${qual_expect}")
expect_fail(timeline-not-installed "${r}" "timeline-not-installed")

ctl_set(rep "${qual_base}" "\"off\"" qualification session qualification)
ctl_set(rep "${rep}" "\"null\"" qualification session input_timeline_sha256)
ctl_set(qual_off_expect "${qual_expect}" "\"off\"" qualification)
ctl_judge(r "${rep}" "${qual_off_expect}")
expect_pass(qualification-off-nominal "${r}")

# --- save RAM ----------------------------------------------------------------
ctl_set(rep "${base}" 1 memory save_ram_size)
ctl_judge(r "${rep}" "${expect}")
expect_fail(save-ram-present "${r}" "save-ram-present")

# --- doc-claim: the docs state their ceiling and make no overclaim ------------
# Fixed-string checks only (string(FIND)); doc text never becomes a pattern.
set(DOC_CEILING
  "This is not a playability, audible-output, or RetroArch frontend-qualification claim.")
set(DOC_FORBIDDEN
  "is playable" "plays correctly" "playable in retroarch"
  "audible output is verified" "qualified in retroarch" "runs at full speed"
  "meets real time" "real-time speed is achieved"
  "frontend qualification is established")

# out receives PASS or "FAIL <reason>" with reason one of doc-heading-missing,
# doc-fragment-missing, doc-ceiling-missing, doc-overclaim.
function(doc_claim_check out text heading)
  set(padded "\n${text}\n")
  string(FIND "${padded}" "\n${heading}\n" at)
  if(at EQUAL -1)
    set(${out} "FAIL doc-heading-missing" PARENT_SCOPE)
    return()
  endif()
  # Scope every later scan to the section body: from the heading line to the
  # next heading of equal or higher level (fewer or equal leading #).
  string(REGEX MATCH "^#+" hashes "${heading}")
  string(LENGTH "${hashes}" level)
  string(LENGTH "\n${heading}\n" head_len)
  math(EXPR body_start "${at} + ${head_len}")
  string(SUBSTRING "${padded}" ${body_start} -1 rest)
  set(body "${rest}")
  set(marker "")
  foreach(k RANGE 1 ${level})
    string(REPEAT "#" ${k} marker)
    string(FIND "${rest}" "\n${marker} " stop)
    if(NOT stop EQUAL -1)
      string(LENGTH "${body}" body_len)
      if(stop LESS body_len)
        string(SUBSTRING "${rest}" 0 ${stop} body)
      endif()
    endif()
  endforeach()
  set(text "${body}")
  foreach(fragment IN LISTS ARGN)
    string(FIND "${text}" "${fragment}" at)
    if(at EQUAL -1)
      set(${out} "FAIL doc-fragment-missing" PARENT_SCOPE)
      return()
    endif()
  endforeach()
  string(FIND "${text}" "${DOC_CEILING}" at)
  if(at EQUAL -1)
    set(${out} "FAIL doc-ceiling-missing" PARENT_SCOPE)
    return()
  endif()
  string(TOLOWER "${text}" lowered)
  foreach(phrase IN LISTS DOC_FORBIDDEN)
    string(FIND "${lowered}" "${phrase}" at)
    if(NOT at EQUAL -1)
      set(${out} "FAIL doc-overclaim" PARENT_SCOPE)
      return()
    endif()
  endforeach()
  set(${out} PASS PARENT_SCOPE)
endfunction()

# Synthetic negative controls first: the check must be able to fail.
set(syn_head "## Synthetic heading")
set(syn_good "intro\n${syn_head}\nalpha beta gamma\n${DOC_CEILING}\n")
doc_claim_check(r "${syn_good}" "${syn_head}" "alpha" "gamma")
expect_pass(doc-claim-synthetic-good "${r}")
doc_claim_check(r "intro\nalpha beta gamma\n${DOC_CEILING}\n" "${syn_head}" "alpha")
expect_fail(doc-claim-heading-missing "${r}" "doc-heading-missing")
doc_claim_check(r "${syn_good}" "${syn_head}" "alpha" "delta")
expect_fail(doc-claim-fragment-missing "${r}" "doc-fragment-missing")
doc_claim_check(r "intro\n${syn_head}\nalpha beta gamma\n" "${syn_head}" "alpha")
expect_fail(doc-claim-ceiling-missing "${r}" "doc-ceiling-missing")
doc_claim_check(r "${syn_good}The core PLAYS CORRECTLY.\n" "${syn_head}" "alpha")
expect_fail(doc-claim-overclaim-case-insensitive "${r}" "doc-overclaim")
foreach(phrase IN LISTS DOC_FORBIDDEN)
  doc_claim_check(r "${syn_good}x ${phrase} y\n" "${syn_head}" "alpha")
  expect_fail("doc-claim-overclaim:${phrase}" "${r}" "doc-overclaim")
endforeach()

# Scoping controls: a gutted section fails even when its fragment, ceiling or a
# forbidden phrase appears elsewhere; a forbidden phrase outside the section is
# not this section's overclaim.
doc_claim_check(r "${syn_head}\n\n## Other\nalpha beta gamma\n${DOC_CEILING}\n"
  "${syn_head}" "alpha")
expect_fail(doc-claim-gutted-section-fragment "${r}" "doc-fragment-missing")
doc_claim_check(r "${syn_head}\nalpha\n## Other\n${DOC_CEILING}\n" "${syn_head}"
  "alpha")
expect_fail(doc-claim-gutted-section-ceiling "${r}" "doc-ceiling-missing")
doc_claim_check(r "${syn_good}## Other\nIt plays correctly.\n" "${syn_head}" "alpha")
expect_pass(doc-claim-overclaim-outside-section "${r}")
doc_claim_check(r "${syn_good}### Sub\nIt plays correctly.\n" "${syn_head}" "alpha")
expect_fail(doc-claim-overclaim-in-subsection "${r}" "doc-overclaim")

# Real docs: the HLE session report states its ceiling and carries its fragments.
file(READ "${SRC}/docs/verification.md" doc_verification)
doc_claim_check(r "${doc_verification}" "## HLE Libretro session report"
  "gamebloke_hle" "agb-hle" "capture_epoch" "owned-hle-input.gba"
  "hle.libretro-session" "input-disabled" "stale")
expect_pass(doc-claim-verification-hle "${r}")

# Real docs: the gate-wiring section names every gate, its lane, and its ceiling.
file(READ "${SRC}/docs/verify.md" doc_verify)
doc_claim_check(r "${doc_verify}" "### HLE Libretro session gates"
  "hle.libretro-session" "hle.libretro-session-controls"
  "gates.phase54.owner-session.unit" "gates.phase54.replay.unit"
  "hygiene" "blocking-human")
expect_pass(doc-claim-verify-hle-gates "${r}")

# Registration parity: the documented gate names must exist in the real
# registrations, not only in the docs. The synthetic negative control removes one
# name from a copy of the real file and requires registration-missing.
function(doc_registration_check out core_text ci_text)
  foreach(name IN ITEMS hle.libretro-session hle.libretro-session-controls)
    string(FIND "${core_text}" "NAME ${name}" at)
    if(at EQUAL -1)
      set(${out} "FAIL registration-missing" PARENT_SCOPE)
      return()
    endif()
  endforeach()
  foreach(name IN ITEMS gates.phase54.owner-session.unit
      gates.phase54.replay.unit)
    string(FIND "${ci_text}" "NAME ${name}" at)
    if(at EQUAL -1)
      set(${out} "FAIL registration-missing" PARENT_SCOPE)
      return()
    endif()
  endforeach()
  set(${out} PASS PARENT_SCOPE)
endfunction()

file(READ "${SRC}/tests/core.cmake" doc_core)
file(READ "${SRC}/tests/ci_gates.cmake" doc_ci)
doc_registration_check(r "${doc_core}" "${doc_ci}")
expect_pass(registration-parity "${r}")
string(REPLACE "NAME hle.libretro-session-controls" "NAME removed-controls"
  gutted_core "${doc_core}")
doc_registration_check(r "${gutted_core}" "${doc_ci}")
expect_fail(registration-missing "${r}" "registration-missing")

get_property(total GLOBAL PROPERTY CTL_CASES)
message(STATUS "libretro-hle-session-controls: cases=${total} all-ok")
