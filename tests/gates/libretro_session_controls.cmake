cmake_minimum_required(VERSION 3.25)

# Offline controls for the Libretro session validator. Needs only -DSRC: every
# report is synthetic (digests come from string(SHA256)), no ROM, image,
# consumer, network or scratch directory is involved. Each case changes exactly
# one thing from a baseline and must produce one stable verdict, so a rule that
# cannot fail would be caught here. No case depends on an absolute speed.

if(NOT DEFINED SRC OR "${SRC}" STREQUAL "")
  message(FATAL_ERROR "libretro-session-controls: -DSRC= is required")
endif()

include("${SRC}/tests/gates/libretro_session_oracle.cmake")
set_property(GLOBAL PROPERTY CTL_CASES 0)

function(ctl_fail name detail)
  message(FATAL_ERROR "libretro-session-controls: case=${name} FAILED: ${detail}")
endfunction()

function(ctl_ok name)
  get_property(count GLOBAL PROPERTY CTL_CASES)
  math(EXPR count "${count} + 1")
  set_property(GLOBAL PROPERTY CTL_CASES "${count}")
  message(STATUS "libretro-session-controls: case=${name} ok")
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

function(ctl_remove out json)
  string(JSON result REMOVE "${json}" ${ARGN})
  set(${out} "${result}" PARENT_SCOPE)
endfunction()

# Closed-form audio baseline for a frame count (same identity as the validator,
# written independently here).
function(ctl_audio out_cycles out_produced frames)
  math(EXPR cycles "197120 + (${frames} - 1) * 280896")
  math(EXPR produced "${cycles} / 512")
  set(${out_cycles} "${cycles}" PARENT_SCOPE)
  set(${out_produced} "${produced}" PARENT_SCOPE)
endfunction()

# Synthetic schema-v1 report. states is a string with one letter per run (M menu
# facts, G in-game facts, B boot-like facts). Duty is 1000 and the audio fields
# satisfy the identity exactly.
function(ctl_report out states press_run)
  string(LENGTH "${states}" runs)
  string(SHA256 image_sha "synthetic-image")
  ctl_audio(cycles produced "${runs}")
  math(EXPR window_lines "${runs} / 300")
  set(samples "")
  math(EXPR last "${runs} - 1")
  foreach(index RANGE ${last})
    string(SUBSTRING "${states}" ${index} 1 state)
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
    math(EXPR run "${index} + 1")
    string(SHA256 frame "frame:${state}:${run}")
    if(index GREATER 0)
      string(APPEND samples ",")
    endif()
    string(APPEND samples
      "{\"run\":${run},\"video_frame_ok\":1,\"menu_ret_count\":${menu},"
      "\"game_ret_count\":${game},\"blocks_total\":162,"
      "\"blocks_bonusx_nonzero\":${nonzero},\"frame_sha256\":\"${frame}\","
      "\"audio_offered\":534,\"audio_accepted\":534}")
  endforeach()
  string(CONCAT report
    "{\"schema_version\":\"gamebloke.libretro-session/1\",\"label\":\"synthetic\","
    "\"build\":{\"core_version\":\"synthetic\",\"module\":\"synthetic\"},"
    "\"fixture\":{\"image_sha256\":\"${image_sha}\",\"bytes\":1},"
    "\"profile\":{\"machine\":\"agb\",\"boot\":\"direct-start\",\"bios\":\"none\"},"
    "\"schedule\":{\"runs\":${runs},\"press_run\":${press_run},\"hold_runs\":3,\"mask\":8,\"sink_accept\":\"all\",\"throttle_k\":0,\"a_run\":8,\"right_run\":10,\"action_hold_runs\":2,\"audio_status\":\"accept\"},"
    "\"deterministic\":{\"frames_delivered\":${runs},\"video_null_callbacks\":0,"
    "\"video_hash_duplicates\":0,\"guest_cycles_derived\":${cycles},"
    "\"memory\":{\"system_ram_before_load\":0,\"system_ram_size\":1,\"save_ram_size\":1},"
    "\"audio\":{\"offered_total\":${produced},\"consumed\":${produced},\"queued_end\":0,"
    "\"produced_derived\":${produced},\"produced_is_derived\":true,\"overrun_runs\":0,"
    "\"underrun_runs\":0,\"overrun_warning_seen\":false,\"single_sample_calls\":0},"
    "\"samples\":[${samples}]},"
    "\"telemetry\":{\"window_lines\":${window_lines},\"session_lines\":1,"
    "\"session_frames\":${runs},\"session_wall_ns\":1000,\"audio_status\":\"available\","
    "\"audio_underrun_likely\":1,\"audio_occupancy_min\":10},"
    "\"observation\":{\"wall_ns\":1000,\"core_run_ns\":1000,\"core_duty_permille\":1000,\"ratio_ppm\":100000}}")
  set(${out} "${report}" PARENT_SCOPE)
endfunction()

function(ctl_judge out report)
  string(SHA256 image "synthetic-image")
  session_evaluate_report(verdict "${report}" "${image}" 162)
  set(${out} "${verdict}" PARENT_SCOPE)
  set(${out}_FIRST_RUN "${verdict_FIRST_RUN}" PARENT_SCOPE)
  set(${out}_STABLE "${verdict_STABLE}" PARENT_SCOPE)
endfunction()

# --- nominal -----------------------------------------------------------------
ctl_report(base "MMMMGGGGGGG" 5)
ctl_judge(r "${base}")
expect_pass(nominal "${r}")
if(NOT r_FIRST_RUN EQUAL 5 OR NOT r_STABLE EQUAL 7)
  ctl_fail(nominal-first-and-stable "first=${r_FIRST_RUN} stable=${r_STABLE}")
endif()
ctl_ok(nominal-first-and-stable)

# --- transition cases --------------------------------------------------------
ctl_report(rep "MMMMMMMMMMM" 0)
ctl_judge(r "${rep}")
expect_fail(stalled-no-press "${r}" "no-transition-observed")

ctl_report(rep "MMMMMGGGGGG" 8)
ctl_judge(r "${rep}")
expect_fail(in-game-before-input "${r}" "in-game-before-input:6")

ctl_report(rep "MMMMGGGMGGG" 5)
ctl_judge(r "${rep}")
expect_fail(regressed-from-in-game "${r}" "regressed-from-in-game:8")

ctl_report(late "MMMMMMMMMGG" 5)
ctl_judge(r "${late}")
expect_fail(first-in-game-after-bound "${r}" "first-in-game-after-bound:10")

set(SESSION_BOUND_RUN 11)
ctl_judge(r "${late}")
expect_fail(in-game-not-stable "${r}" "in-game-not-stable")
set(SESSION_BOUND_RUN 9)

ctl_set(rep "${base}" 0 deterministic samples 5 video_frame_ok)
ctl_judge(r "${rep}")
expect_fail(invalid-frame "${r}" "invalid-frame:6")

ctl_set(rep "${base}" 161 deterministic samples 6 blocks_total)
ctl_judge(r "${rep}")
expect_fail(anomalous-sample "${r}" "anomalous-sample:7")

ctl_report(rep "MMMMBGGGGGG" 5)
ctl_judge(r "${rep}")
expect_fail(boot-in-window "${r}" "boot-in-window:5")

ctl_report(rep "MMMGGGGGGGG" 1)
ctl_judge(r "${rep}")
expect_fail(menu-not-observed-before-transition "${r}"
  "menu-not-observed-before-transition:4")

ctl_report(short10 "MMMMGGGGGG" 5)
ctl_judge(r "${short10}")
expect_fail(too-few-runs "${r}" "too-few-runs")

# --- shape cases (reasons carry the full dotted path of the first bad field) --
ctl_remove(rep "${base}" deterministic audio)
ctl_judge(r "${rep}")
expect_fail(shape-audio-dropped "${r}" "report-malformed:deterministic.audio.offered_total")

ctl_set(rep "${base}" "\"wrong\"" schema_version)
ctl_judge(r "${rep}")
expect_fail(shape-schema-version "${r}" "report-malformed:schema_version")

ctl_set(rep "${base}" "\"11\"" deterministic frames_delivered)
ctl_judge(r "${rep}")
expect_fail(shape-frames-delivered-string "${r}" "report-malformed:deterministic.frames_delivered")

ctl_remove(rep "${base}" deterministic samples 10)
ctl_judge(r "${rep}")
expect_fail(shape-samples-short "${r}" "report-malformed:deterministic.samples")

ctl_set(rep "${base}" 1001 observation core_duty_permille)
ctl_judge(r "${rep}")
expect_fail(shape-duty-over-1000 "${r}" "report-malformed:observation.core_duty_permille")

string(SHA256 other_sha "other-image")
ctl_set(rep "${base}" "\"${other_sha}\"" fixture image_sha256)
ctl_judge(r "${rep}")
expect_fail(image-sha-mismatch "${r}" "image-sha-mismatch")

ctl_set(rep "${base}" "\"retail\"" profile bios)
ctl_judge(r "${rep}")
expect_fail(profile-mismatch "${r}" "profile-mismatch")

ctl_set(rep "${base}" 4 schedule mask)
ctl_judge(r "${rep}")
expect_fail(schedule-mismatch "${r}" "schedule-mismatch")

# --- play schedule cases -----------------------------------------------------
ctl_set(rep "${base}" 3 schedule a_run)
ctl_judge(r "${rep}")
expect_fail(play-a-run-before-window "${r}" "play-input-outside-judged-window:3")

ctl_set(rep "${base}" 12 schedule right_run)
ctl_judge(r "${rep}")
expect_fail(play-right-run-after-window "${r}" "play-input-outside-judged-window:12")

ctl_set(rep "${base}" 0 schedule a_run)
ctl_judge(r "${rep}")
expect_pass(play-a-run-absent "${r}")

# --- telemetry and audio-status cases ---------------------------------------
ctl_set(rep "${base}" 0 telemetry session_lines)
ctl_judge(r "${rep}")
expect_fail(telemetry-session-count "${r}" "telemetry-session-count")

ctl_set(rep "${base}" 12 telemetry session_frames)
ctl_judge(r "${rep}")
expect_fail(telemetry-session-frames "${r}" "telemetry-session-frames")

# The passing path covers every completed retro_run call; a zero-frame (or any
# short) session line must be refused, not merely upper-bounded.
ctl_set(rep "${base}" 0 telemetry session_frames)
ctl_judge(r "${rep}")
expect_fail(telemetry-session-frames-zero "${r}" "telemetry-session-frames")

ctl_set(rep "${base}" 0 telemetry session_wall_ns)
ctl_judge(r "${rep}")
expect_fail(telemetry-session-wall "${r}" "telemetry-session-wall")

ctl_set(rep "${base}" 1 telemetry window_lines)
ctl_judge(r "${rep}")
expect_fail(telemetry-window-count "${r}" "telemetry-window-count")

ctl_set(rep "${base}" "\"unavailable\"" telemetry audio_status)
ctl_judge(r "${rep}")
expect_fail(audio-status-unavailable-with-numbers "${r}" "audio-status-inconsistent")

ctl_set(rep "${base}" null telemetry audio_underrun_likely)
ctl_judge(r "${rep}")
expect_fail(audio-status-accept-null-underrun "${r}" "audio-status-inconsistent")

ctl_set(rep "${base}" "\"refuse\"" schedule audio_status)
ctl_set(rep "${rep}" "\"unavailable\"" telemetry audio_status)
ctl_judge(r "${rep}")
expect_fail(audio-status-refuse-with-numbers "${r}" "audio-status-inconsistent")

# An unknown enum must be refused before any consistency rule, so a bogus value
# cannot skip every audio-status check.
ctl_set(rep "${base}" "\"bogus\"" schedule audio_status)
ctl_judge(r "${rep}")
expect_fail(audio-status-unknown-schedule "${r}"
  "report-malformed:schedule.audio_status")

ctl_set(rep "${base}" "\"bogus\"" telemetry audio_status)
ctl_judge(r "${rep}")
expect_fail(audio-status-unknown-telemetry "${r}"
  "report-malformed:telemetry.audio_status")

# --- duty cases --------------------------------------------------------------
ctl_set(rep "${base}" 499 observation core_duty_permille)
ctl_judge(r "${rep}")
expect_fail(duty-499 "${r}" "core-duty-low")

ctl_set(rep "${base}" 500 observation core_duty_permille)
ctl_judge(r "${rep}")
expect_pass(duty-500 "${r}")

ctl_set(rep "${base}" 1 observation ratio_ppm)
ctl_judge(r "${rep}")
expect_pass(ratio-not-thresholded-tiny "${r}")

ctl_set(rep "${base}" 5000000 observation ratio_ppm)
ctl_judge(r "${rep}")
expect_pass(ratio-not-thresholded-huge "${r}")

# --- frame cases -------------------------------------------------------------
ctl_set(rep "${base}" 10 deterministic frames_delivered)
ctl_judge(r "${rep}")
expect_fail(frames-delivered-mismatch "${r}" "frames-delivered-mismatch")

ctl_set(rep "${base}" 1 deterministic video_null_callbacks)
ctl_judge(r "${rep}")
expect_fail(video-null-callbacks "${r}" "video-null-callbacks")

# --- audio cases -------------------------------------------------------------
ctl_audio(cycles produced 11)
math(EXPR plus "${produced} + 1")
math(EXPR minus "${produced} - 1")
ctl_set(rep "${base}" ${plus} deterministic audio produced_derived)
ctl_judge(r "${rep}")
expect_fail(produced-derived-plus-one "${r}" "audio-counters-inconsistent")
ctl_set(rep "${base}" ${minus} deterministic audio produced_derived)
ctl_judge(r "${rep}")
expect_fail(produced-derived-minus-one "${r}" "audio-counters-inconsistent")

math(EXPR over_offered "${produced} + 1")
ctl_set(rep "${base}" ${over_offered} deterministic audio consumed)
ctl_judge(r "${rep}")
expect_fail(consumed-above-offered "${r}" "audio-counters-inconsistent")

ctl_set(rep "${base}" false deterministic audio produced_is_derived)
ctl_judge(r "${rep}")
expect_fail(produced-not-derived "${r}" "audio-counters-inconsistent")

ctl_set(rep "${base}" 1 deterministic audio single_sample_calls)
ctl_judge(r "${rep}")
expect_fail(single-sample-calls "${r}" "audio-counters-inconsistent")

ctl_set(rep "${base}" 10 deterministic audio queued_end)
ctl_judge(r "${rep}")
expect_fail(queued-end-identity-break "${r}" "audio-counters-inconsistent")

ctl_set(rep "${base}" 2 deterministic audio queued_end)
ctl_judge(r "${rep}")
expect_pass(tolerance-long-side-2 "${r}")
ctl_set(rep "${base}" 3 deterministic audio queued_end)
ctl_judge(r "${rep}")
expect_fail(tolerance-long-side-3 "${r}" "audio-counters-inconsistent")

# Short side: a dropped-frame overrun the consumer did not count.
math(EXPR short2 "${produced} - 2")
math(EXPR short3 "${produced} - 3")
ctl_set(rep "${base}" ${short2} deterministic audio consumed)
ctl_set(rep "${rep}" ${short2} deterministic audio offered_total)
ctl_judge(r "${rep}")
expect_pass(tolerance-short-side-2 "${r}")
ctl_set(rep "${base}" ${short3} deterministic audio consumed)
ctl_set(rep "${rep}" ${short3} deterministic audio offered_total)
ctl_judge(r "${rep}")
expect_fail(tolerance-short-side-3-uncounted-overrun "${r}" "audio-queue-overrun")

# Sink-starved shape: nothing consumed, queue full, every overrun counter zero.
ctl_report(starved "MMMMMMMMMMMMMMMMMM" 5)
ctl_audio(cycles18 produced18 18)
ctl_set(starved "${starved}" 0 deterministic audio consumed)
ctl_set(starved "${starved}" 0 deterministic audio offered_total)
ctl_set(starved "${starved}" 8192 deterministic audio queued_end)
ctl_set(starved "${starved}" ${produced18} deterministic audio produced_derived)
ctl_set(starved "${starved}" ${cycles18} deterministic guest_cycles_derived)
ctl_judge(r "${starved}")
expect_fail(sink-starved-identity-only "${r}" "audio-queue-overrun")

ctl_set(rep "${base}" 1 deterministic audio overrun_runs)
ctl_judge(r "${rep}")
expect_fail(overrun-runs "${r}" "audio-queue-overrun")

ctl_set(rep "${base}" true deterministic audio overrun_warning_seen)
ctl_judge(r "${rep}")
expect_fail(overrun-warning-seen "${r}" "audio-queue-overrun")

ctl_set(rep "${base}" 1 deterministic audio underrun_runs)
ctl_judge(r "${rep}")
expect_fail(underrun-runs "${r}" "audio-queue-underrun")

# --- ordering ----------------------------------------------------------------
ctl_report(throttled "MMMMGG" 5)
ctl_set(throttled "${throttled}" 250 observation core_duty_permille)
ctl_judge(r "${throttled}")
expect_fail(duty-before-too-few-runs "${r}" "core-duty-low")

ctl_report(rep "MMMMMMMMMMMMMMMMMM" 5)
ctl_audio(cycles18 produced18 18)
ctl_set(rep "${rep}" 4 deterministic audio overrun_runs)
ctl_judge(r "${rep}")
expect_fail(overrun-before-transition "${r}" "audio-queue-overrun")

# --- duplicates never judged -------------------------------------------------
foreach(dups IN ITEMS 0 140)
  ctl_set(rep "${base}" ${dups} deterministic video_hash_duplicates)
  ctl_judge(r "${rep}")
  expect_pass(video-hash-duplicates-${dups} "${r}")
endforeach()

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

# Real docs.
file(READ "${SRC}/docs/verification.md" doc_verification)
file(READ "${SRC}/docs/verify.md" doc_verify)
doc_claim_check(r "${doc_verification}" "## Libretro session report"
  "core_duty_permille" "never thresholded" "consumer-defined" "derived"
  "within 2 frames" "capture completeness")
expect_pass(doc-claim-verification-session "${r}")
doc_claim_check(r "${doc_verify}" "### Libretro session gates"
  "homebrew.rkanoid.libretro-session"
  "homebrew.rkanoid.libretro-session-controls" "diagnostics-arm"
  "never thresholded")
expect_pass(doc-claim-verify-gates "${r}")
doc_claim_check(r "${doc_verification}" "## When the core runs slower than real time"
  "no internal pacing" "8192-frame audio queue" "retro_run")
expect_pass(doc-claim-verification-slow-core "${r}")

get_property(total GLOBAL PROPERTY CTL_CASES)
message(STATUS "libretro-session-controls: cases=${total} all-ok")
