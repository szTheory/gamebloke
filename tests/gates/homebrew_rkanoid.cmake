cmake_minimum_required(VERSION 3.25)

get_filename_component(repo "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
set(fixture_id "rkanoid-fast-smoke")
set(source_commit "b61cb1e8d6646789c833522a7d3d64adda27581a")
set(source_url "https://github.com/benoror/gbadev")
set(source_scope "@rkanoid/current-modern")
set(source_lock "tests/fixtures/rkanoid-modern-source.lock")
set(source_lock_sha "0a9af9e29254d100338050d0eb5a98c597d004c88e0d7a806a10143dbb5a8403")
set(patch_path "tests/fixtures/rkanoid-fast-boot.patch")
set(patch_sha "dab456eb1e2c3e781c183ed5481dc21db53aebc3197abdab208fa9b99a4bc701")
set(artifact_path "generated/fixtures/${fixture_id}.bin")
set(expected_rom_sha
  "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48")
set(notice "tests/fixtures/rkanoid-homebrew-NOTICE.md")
set(license "tests/fixtures/rkanoid-MIT-LICENSE.txt")
set(license_sha "5e587e67fe2724a74edce3bbdc78acd5718d5c60727595f941aab4e173a5693a")
set(toolchain_release "15.2.1-1.1")
set(toolchain_lock "toolchain/arm-none-eabi.lock")
set(toolchain_identity
  "xPack GNU Arm Embedded GCC ${toolchain_release}; host-specific archive SHA-256 pins in ${toolchain_lock}")
set(profile_machine "agb")
set(profile_boot "direct-start")
set(profile_bios "none")
set(profile_cart "rom-only")
set(profile_version 16)
set(profile_save "none")
set(profile_peripherals "none")
set(clean_target "clean")
set(check_target "check")
set(cppflags "-I. -DGBL_TEST_FAST_BOOT=1")
string(CONCAT recipe
  "${source_scope} at source commit; import only files in ${source_lock} SHA-256=${source_lock_sha}; "
  "apply ${patch_path} SHA-256=${patch_sha}; "
  "make ${clean_target}; make ${check_target}; "
  "make DEVKITARM=<locked-host-toolchain-root> CPPFLAGS=\"${cppflags}\"; raw direct-start image; "
  "profile=${profile_machine}/${profile_boot}/${profile_bios}/${profile_cart}; "
  "save=${profile_save}; peripherals=${profile_peripherals}")
set(frame_budget 6096200)
# The last CPU unit can be refused when one cycle remains in this route.
math(EXPR minimum_stop "${frame_budget} - 1")
set(expected_frame_epoch 21)
set(expected_sample_cycle 5898816)
set(expected_completion_cycle 6095936)
set(all_black_sha
  "e2cc2a1fa6131cf4d86faa3baf78851f35a36853e2467c257b3df9d89e85cce5")
# Phase 70 identical-hash proof: the before runner is built from the Phase 70
# start revision 795dc49e384433b774790615e76f4b83ca034c14 (Release) and run on
# the admitted rkanoid image with frames=20 and audio-cycles=5616640. These are
# its raw_video.sha256 and audio.artifact.sha256; the diagnostics stage checks
# the after build against them.
set(phase70_video_sha
  "d019495a08497d0bd61e6b510b09a9b7558bb4e80641e8bcc740717df8cf78ac")
set(phase70_pcm_sha
  "9bb2b6bbcd4f1973592a2dc602fa9da25af47645f2f8370df8ed160cb3ec8852")
set(phase70_frames 20)
set(phase70_audio_cycles 5616640)
# Phase 71 deterministic instruction gate: the documented 20-frame window and
# the test-only seed that must push the total above the pinned ceiling.
set(phase71_frames 20)
set(phase71_seed 100000)

set(stage admission)
if(DEFINED STAGE AND STAGE STREQUAL "phase70-proof")
  set(checks_remaining admission toolchain source patch build phase70-proof)
elseif(DEFINED STAGE AND STAGE STREQUAL "phase71-instructions")
  set(checks_remaining admission toolchain source patch build phase71-instructions)
else()
  set(checks_remaining admission toolchain source patch build right right-repeat no-right
    replay-comparison changed-input-comparison phase35-benchmark)
endif()
function(homebrew_fail reason)
  # The check that failed was attempted. Only later checks were not run.
  list(REMOVE_ITEM checks_remaining "${stage}")
  list(JOIN checks_remaining "," not_run)
  message(STATUS "homebrew-rkanoid: route_passes=0 stage=${stage} checks_not_run=${not_run}")
  message(FATAL_ERROR "homebrew-rkanoid: ${stage}: ${reason}")
endfunction()

function(admission_expect type expected)
  list(JOIN ARGN "." field)
  string(JSON actual_type ERROR_VARIABLE parse_error TYPE "${manifest_row}" ${ARGN})
  if(NOT parse_error STREQUAL "NOTFOUND" OR NOT actual_type STREQUAL type)
    homebrew_fail("field-type-or-missing: ${field}")
  endif()
  if(type STREQUAL "NULL")
    return()
  elseif(type STREQUAL "ARRAY")
    string(JSON length LENGTH "${manifest_row}" ${ARGN})
    list(LENGTH expected expected_length)
    if(NOT length EQUAL expected_length)
      homebrew_fail("field-mismatch: ${field}")
    endif()
    set(actual "")
    math(EXPR last "${length}-1")
    foreach(index RANGE ${last})
      string(JSON element_type TYPE "${manifest_row}" ${ARGN} ${index})
      string(JSON element GET "${manifest_row}" ${ARGN} ${index})
      if(NOT element_type STREQUAL "STRING" OR NOT element IN_LIST expected)
        homebrew_fail("field-mismatch: ${field}")
      endif()
      if(element IN_LIST actual)
        homebrew_fail("field-mismatch: ${field}")
      endif()
      list(APPEND actual "${element}")
    endforeach()
  else()
    string(JSON value GET "${manifest_row}" ${ARGN})
    if(NOT value STREQUAL expected)
      homebrew_fail("field-mismatch: ${field}")
    endif()
  endif()
endfunction()

function(admit_manifest)
  if(NOT DEFINED MANIFEST OR "${MANIFEST}" STREQUAL "")
    homebrew_fail("manifest-missing")
  endif()
  if(NOT PYTHON_EXECUTABLE)
    homebrew_fail("required-build-tool-missing: PYTHON_EXECUTABLE")
  endif()
  execute_process(
    COMMAND "${PYTHON_EXECUTABLE}" -I "${CMAKE_CURRENT_LIST_DIR}/rkanoid_admission_row.py" "${MANIFEST}"
    RESULT_VARIABLE result OUTPUT_VARIABLE manifest_row ERROR_VARIABLE refusal
    ERROR_STRIP_TRAILING_WHITESPACE TIMEOUT 10)
  if(NOT "${result}" STREQUAL "0")
    if(refusal MATCHES "^(manifest-(missing|unreadable|malformed|schema)|fixtures-type|fixture-id-(missing|duplicate)|duplicate-key|invalid-json-constant)$")
      homebrew_fail("${refusal}")
    endif()
    homebrew_fail("manifest-selector-failed")
  endif()
  admission_expect(STRING "git" source kind)
  admission_expect(STRING "${source_url}" source url)
  admission_expect(STRING "${source_commit}" source commit)
  admission_expect(STRING "${recipe}" build recipe)
  admission_expect(STRING "${toolchain_identity}" build toolchain identity)
  admission_expect(NULL "" build toolchain sha256)
  admission_expect(STRING "${artifact_path}" build artifact path)
  admission_expect(STRING "${expected_rom_sha}" build artifact sha256)
  admission_expect(STRING "MIT" license spdx)
  admission_expect(STRING "yes" license redistributable)
  admission_expect(ARRAY "${notice};${license}" license notices)
  admission_expect(STRING "${profile_bios}" bios_requirement)
  admission_expect(STRING "third-party-homebrew" expected provenance_class)
  admission_expect(NULL "" expected dispute)
  admission_expect(ARRAY "public-ci;local-only" permitted_use)
  foreach(path IN ITEMS "${notice}" "${license}")
    if(NOT EXISTS "${repo}/${path}" OR IS_DIRECTORY "${repo}/${path}")
      homebrew_fail("license-notice-missing: ${path}")
    endif()
  endforeach()
  file(SHA256 "${repo}/${license}" actual_license_sha)
  if(NOT actual_license_sha STREQUAL license_sha)
    homebrew_fail("license-digest-mismatch")
  endif()
  if(NOT EXISTS "${repo}/${source_lock}" OR IS_DIRECTORY "${repo}/${source_lock}")
    homebrew_fail("source-lock-missing")
  endif()
  file(SIZE "${repo}/${source_lock}" source_lock_size)
  if(source_lock_size GREATER 16384)
    homebrew_fail("source-lock-too-large")
  endif()
  file(SHA256 "${repo}/${source_lock}" actual_source_lock_sha)
  if(NOT actual_source_lock_sha STREQUAL source_lock_sha)
    homebrew_fail("source-lock-digest-mismatch")
  endif()
endfunction()

find_program(PYTHON_EXECUTABLE python3)
admit_manifest()
if(NOT DEFINED _GBL_RKANOID_WORKER_DIR)
  if(NOT IS_DIRECTORY "${BIN}")
    homebrew_fail("build-directory-missing")
  endif()
  # Leave time for admission and cleanup before the 180-second CTest limit.
  set(worker_timeout 150)
  set(worker_phase35_args "")
  if(PHASE35_LOCAL_MATRIX)
    if(NOT DEFINED PHASE35_TIMEOUT OR
       NOT PHASE35_TIMEOUT MATCHES "^[1-9][0-9]*$" OR
       PHASE35_TIMEOUT GREATER 1200)
      homebrew_fail("phase35-local-timeout-invalid")
    endif()
    set(worker_timeout "${PHASE35_TIMEOUT}")
    list(APPEND worker_phase35_args
      "-DPHASE35_LOCAL_MATRIX=ON"
      "-DPHASE35_TIMEOUT=${PHASE35_TIMEOUT}")
    if(DEFINED PHASE35_OUTPUT)
      list(APPEND worker_phase35_args "-DPHASE35_OUTPUT=${PHASE35_OUTPUT}")
    endif()
    if(DEFINED PHASE35_SAMPLES)
      list(APPEND worker_phase35_args "-DPHASE35_SAMPLES=${PHASE35_SAMPLES}")
    endif()
  endif()
  set(worker_tools "")
  foreach(tool IN ITEMS PATCH_EXECUTABLE MAKE_EXECUTABLE)
    if(DEFINED ${tool})
      list(APPEND worker_tools "-D${tool}=${${tool}}")
    endif()
  endforeach()
  if(DEFINED STAGE AND NOT "${STAGE}" STREQUAL "")
    list(APPEND worker_tools "-DSTAGE=${STAGE}")
  endif()
  execute_process(
    COMMAND "${PYTHON_EXECUTABLE}" -I "${CMAKE_CURRENT_LIST_DIR}/rkanoid_supervise.py"
      "${BIN}" "${worker_timeout}" "${CMAKE_COMMAND}"
      "-DBIN=${BIN}" "-DMANIFEST=${MANIFEST}" "-DTOOLCHAIN_ROOT=${TOOLCHAIN_ROOT}"
      ${worker_tools} ${worker_phase35_args} -P "${CMAKE_CURRENT_LIST_FILE}"
    RESULT_VARIABLE result)
  if(NOT "${result}" STREQUAL "0")
    message(FATAL_ERROR "homebrew-rkanoid: supervised worker failed (${result})")
  endif()
  return()
endif()

message(STATUS "homebrew-rkanoid: admission=passed fixture=${fixture_id}")
list(REMOVE_ITEM checks_remaining admission)
set(stage toolchain)

if(NOT DEFINED BIN OR "${BIN}" STREQUAL "")
  homebrew_fail("missing BIN")
endif()
if(NOT DEFINED TOOLCHAIN_ROOT OR "${TOOLCHAIN_ROOT}" STREQUAL "")
  homebrew_fail("missing TOOLCHAIN_ROOT")
endif()
set(runner "${BIN}/gamebloke-run")
set(toolchain_compiler "${TOOLCHAIN_ROOT}/bin/arm-none-eabi-gcc")
if(NOT EXISTS "${runner}" OR IS_DIRECTORY "${runner}")
  homebrew_fail("runner-missing")
endif()
if(NOT EXISTS "${toolchain_compiler}" OR IS_DIRECTORY "${toolchain_compiler}")
  homebrew_fail("locked-toolchain-missing")
endif()
get_filename_component(install_leaf "${TOOLCHAIN_ROOT}" NAME)
get_filename_component(install_parent "${TOOLCHAIN_ROOT}" DIRECTORY)
get_filename_component(install_root "${install_parent}" DIRECTORY)
if(NOT install_leaf MATCHES "^(darwin-arm64|linux-x64|linux-arm64)-15[.]2[.]1-1[.]1$" OR
   NOT install_parent STREQUAL "${install_root}/arm-none-eabi")
  homebrew_fail("locked-toolchain-path")
endif()
set(toolchain_host "${CMAKE_MATCH_1}")
execute_process(
  COMMAND sh "${repo}/scripts/fetch-toolchain.sh" --check --host "${toolchain_host}"
    --root "${install_root}" --lock "${repo}/${toolchain_lock}"
  RESULT_VARIABLE result OUTPUT_VARIABLE toolchain_output ERROR_VARIABLE error TIMEOUT 20)
if(NOT "${result}" STREQUAL "0" OR NOT toolchain_output MATCHES
   "^toolchain-check PASSED host=${toolchain_host} release=${toolchain_release} archive_sha256=([0-9a-f]+)\n")
  homebrew_fail("locked-toolchain-check-failed: ${error}")
endif()
set(archive_sha "${CMAKE_MATCH_1}")
message(STATUS "homebrew-rkanoid: toolchain_host=${toolchain_host} toolchain_release=${toolchain_release} toolchain_archive_sha256=${archive_sha}")

find_program(PATCH_EXECUTABLE patch)
find_program(MAKE_EXECUTABLE make)
foreach(program IN ITEMS PATCH_EXECUTABLE MAKE_EXECUTABLE)
  if("${${program}}" STREQUAL "" OR "${${program}}" MATCHES "-NOTFOUND$")
    homebrew_fail("required-build-tool-missing: ${program}")
  endif()
endforeach()

set(patch_file "${repo}/${patch_path}")
if(NOT EXISTS "${patch_file}" OR IS_DIRECTORY "${patch_file}")
  homebrew_fail("fast-start-patch-missing")
endif()
file(SHA256 "${patch_file}" actual_patch_sha)
if(NOT actual_patch_sha STREQUAL patch_sha)
  homebrew_fail("fast-start-patch-digest-mismatch: ${actual_patch_sha}")
endif()

list(REMOVE_ITEM checks_remaining toolchain)
set(stage source)
set(scratch "${_GBL_RKANOID_WORKER_DIR}")
set(source_dir "${scratch}/source/${source_scope}")
set(rom "${scratch}/${artifact_path}")
execute_process(
  COMMAND "${PYTHON_EXECUTABLE}" -I "${CMAKE_CURRENT_LIST_DIR}/rkanoid_import.py"
    "${repo}/${source_lock}" "${source_lock_sha}" "${source_url}" "${source_commit}"
    "${source_scope}" "${scratch}/source"
  RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE source_receipt
  OUTPUT_STRIP_TRAILING_WHITESPACE TIMEOUT 60)
if(NOT "${result}" STREQUAL "0" OR NOT IS_DIRECTORY "${source_dir}")
  homebrew_fail("pinned-source-import-failed: ${result} ${error}")
endif()
message(STATUS "homebrew-rkanoid: ${source_receipt}")
list(REMOVE_ITEM checks_remaining source)
set(stage patch)

execute_process(
  COMMAND "${PATCH_EXECUTABLE}" --batch --forward -p1 -i "${patch_file}"
  WORKING_DIRECTORY "${source_dir}"
  RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output)
if(NOT "${result}" STREQUAL "0")
  homebrew_fail("fast-start-patch-apply-failed: ${error}${output}")
endif()
message(STATUS "homebrew-rkanoid: patch_sha256=${actual_patch_sha}")
list(REMOVE_ITEM checks_remaining patch)
set(stage build)

foreach(make_args IN ITEMS clean check build)
  if(make_args STREQUAL "clean")
    execute_process(
      COMMAND "${MAKE_EXECUTABLE}" "${clean_target}"
      WORKING_DIRECTORY "${source_dir}"
      RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output
      TIMEOUT 60)
  elseif(make_args STREQUAL "check")
    execute_process(
      COMMAND "${MAKE_EXECUTABLE}" "${check_target}"
      WORKING_DIRECTORY "${source_dir}"
      RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output
      TIMEOUT 90)
  else()
    execute_process(
      COMMAND "${MAKE_EXECUTABLE}"
        "DEVKITARM=${TOOLCHAIN_ROOT}"
        "CPPFLAGS=${cppflags}"
      WORKING_DIRECTORY "${source_dir}"
      RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output
      TIMEOUT 90)
  endif()
  if(NOT "${result}" STREQUAL "0")
    homebrew_fail("source-${make_args}-failed: ${error}${output}")
  endif()
endforeach()

set(built_rom "${source_dir}/rkanoid-modern.bin")
if(NOT EXISTS "${built_rom}" OR IS_DIRECTORY "${built_rom}")
  homebrew_fail("source-build-output-missing")
endif()
file(SHA256 "${built_rom}" actual_rom_sha)
if(NOT actual_rom_sha STREQUAL expected_rom_sha)
  homebrew_fail("source-build-digest-mismatch: ${actual_rom_sha}")
endif()
get_filename_component(rom_parent "${rom}" DIRECTORY)
file(MAKE_DIRECTORY "${rom_parent}")
execute_process(
  COMMAND "${CMAKE_COMMAND}" -E copy "${built_rom}" "${rom}"
  RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output)
if(NOT "${result}" STREQUAL "0")
  homebrew_fail("fixture-copy-failed: ${error}${output}")
endif()
message(STATUS "homebrew-rkanoid: image_sha256=${actual_rom_sha} artifact=${artifact_path} header=raw-no-standard-cartridge-header logo=unverified")
list(REMOVE_ITEM checks_remaining build)

if(DEFINED STAGE AND STAGE STREQUAL "phase70-proof")
  set(stage phase70-proof)
  set(proof_video "${scratch}/phase70-proof.raw")
  set(proof_pcm "${scratch}/phase70-proof.pcm")
  execute_process(
    COMMAND "${runner}" --rom "${rom}" --frames "${phase70_frames}"
      --video-output "${proof_video}" --audio-output "${proof_pcm}"
      --audio-cycles "${phase70_audio_cycles}"
    RESULT_VARIABLE proof_result
    OUTPUT_VARIABLE proof_output
    ERROR_VARIABLE proof_error
    TIMEOUT 120)
  # The bounded run may exit 1 with status=TIMEOUT; the fields decide.
  string(JSON proof_status ERROR_VARIABLE proof_status_error
    GET "${proof_output}" status)
  string(JSON proof_frame ERROR_VARIABLE proof_frame_error
    GET "${proof_output}" phase10 frame state)
  string(JSON proof_video_emitted ERROR_VARIABLE proof_video_emitted_error
    GET "${proof_output}" raw_video emitted)
  string(JSON proof_video_sha ERROR_VARIABLE proof_video_sha_error
    GET "${proof_output}" raw_video sha256)
  string(JSON proof_audio_state ERROR_VARIABLE proof_audio_state_error
    GET "${proof_output}" audio artifact state)
  string(JSON proof_pcm_sha ERROR_VARIABLE proof_pcm_sha_error
    GET "${proof_output}" audio artifact sha256)
  foreach(error_name IN ITEMS proof_status_error proof_frame_error
      proof_video_emitted_error proof_video_sha_error proof_audio_state_error
      proof_pcm_sha_error)
    if(NOT "${${error_name}}" STREQUAL "NOTFOUND")
      homebrew_fail(
        "phase70-proof malformed-run-result: ${${error_name}}; ${proof_error}${proof_output}")
    endif()
  endforeach()
  if(NOT proof_status STREQUAL "TIMEOUT" OR NOT proof_frame STREQUAL "valid" OR
     NOT proof_video_emitted OR NOT proof_audio_state STREQUAL "emitted")
    homebrew_fail(
      "phase70-proof expectation-failed (status=${proof_status}; frame=${proof_frame}; video=${proof_video_emitted}; audio=${proof_audio_state})")
  endif()
  if(NOT proof_video_sha STREQUAL phase70_video_sha)
    homebrew_fail(
      "phase70-proof video hash mismatch: ${proof_video_sha} != ${phase70_video_sha}")
  endif()
  if(NOT proof_pcm_sha STREQUAL phase70_pcm_sha)
    homebrew_fail(
      "phase70-proof PCM hash mismatch: ${proof_pcm_sha} != ${phase70_pcm_sha}")
  endif()
  list(REMOVE_ITEM checks_remaining phase70-proof)
  message(STATUS "homebrew-rkanoid: phase70-proof frames=${phase70_frames} audio_cycles=${phase70_audio_cycles} video_sha256=${proof_video_sha} pcm_sha256=${proof_pcm_sha}")
  message(STATUS "homebrew-rkanoid: route_passes=1 stage=complete ceiling=phase70-identical-hashes checks_not_run=")
  return()
endif()

if(DEFINED STAGE AND STAGE STREQUAL "phase71-instructions")
  set(stage phase71-instructions)
  set(gate "${CMAKE_CURRENT_LIST_DIR}/phase71_instructions.py")
  if(NOT EXISTS "${gate}" OR IS_DIRECTORY "${gate}")
    homebrew_fail("phase71-gate-missing")
  endif()
  execute_process(
    COMMAND "${PYTHON_EXECUTABLE}" -I "${gate}" check
      --runner "${runner}" --fixture "${rom}" --frames "${phase71_frames}"
    RESULT_VARIABLE clean_result
    OUTPUT_VARIABLE clean_output
    ERROR_VARIABLE clean_error
    OUTPUT_STRIP_TRAILING_WHITESPACE
    TIMEOUT 120)
  if(NOT "${clean_result}" STREQUAL "0")
    homebrew_fail("phase71-clean-check-failed: ${clean_error}${clean_output}")
  endif()
  if(NOT clean_output MATCHES
     "instructions=([0-9]+) seed=0 ceiling=([0-9]+) margin_percent=([0-9]+) wall_ms=([0-9]+) result=PASS")
    homebrew_fail("phase71-clean-line-malformed: ${clean_error}${clean_output}")
  endif()
  set(measured_instructions "${CMAKE_MATCH_1}")
  set(measured_ceiling "${CMAKE_MATCH_2}")
  set(measured_margin "${CMAKE_MATCH_3}")
  set(measured_wall_ms "${CMAKE_MATCH_4}")
  execute_process(
    COMMAND "${PYTHON_EXECUTABLE}" -I "${gate}" check
      --runner "${runner}" --fixture "${rom}" --frames "${phase71_frames}"
      --seed-instructions "${phase71_seed}"
    RESULT_VARIABLE seeded_result
    OUTPUT_VARIABLE seeded_output
    ERROR_VARIABLE seeded_error
    OUTPUT_STRIP_TRAILING_WHITESPACE
    TIMEOUT 120)
  if("${seeded_result}" STREQUAL "0")
    homebrew_fail("phase71-seeded-check-passed: ${seeded_output}")
  endif()
  if(NOT seeded_output MATCHES "instruction-ceiling-exceeded")
    homebrew_fail("phase71-seeded-reason-missing: ${seeded_error}${seeded_output}")
  endif()
  list(REMOVE_ITEM checks_remaining phase71-instructions)
  message(STATUS "homebrew-rkanoid: phase71-instructions frames=${phase71_frames} instructions=${measured_instructions} ceiling=${measured_ceiling} margin_percent=${measured_margin} wall_ms=${measured_wall_ms} seeded=refused")
  message(STATUS "homebrew-rkanoid: route_passes=1 stage=complete ceiling=instruction-total checks_not_run=")
  return()
endif()

function(homebrew_run case_name input_text expected_events output_sha)
  set(stage "${case_name}")
  set(input_path "${scratch}/${case_name}.input")
  set(video_path "${scratch}/${case_name}.raw")
  file(WRITE "${input_path}" "${input_text}")
  execute_process(
    COMMAND "${runner}" --rom "${rom}" --fixture "${fixture_id}"
      --cycles "${frame_budget}" --input-script "${input_path}"
      --video-output "${video_path}"
    RESULT_VARIABLE run_result
    OUTPUT_VARIABLE run_output
    ERROR_VARIABLE run_error
    TIMEOUT 60)
  if(NOT "${run_result}" STREQUAL "1")
    homebrew_fail(
      "${case_name} expected bounded TIMEOUT exit 1; got ${run_result}; ${run_error}${run_output}")
  endif()

  string(JSON status ERROR_VARIABLE status_error GET "${run_output}" status)
  string(JSON reason ERROR_VARIABLE reason_error GET "${run_output}" reason)
  string(JSON actual_fixture_id ERROR_VARIABLE fixture_id_error GET
    "${run_output}" fixture id)
  string(JSON fixture_ran ERROR_VARIABLE fixture_ran_error GET
    "${run_output}" fixture ran)
  string(JSON fixture_sha ERROR_VARIABLE fixture_sha_error GET
    "${run_output}" fixture rom_sha256)
  string(JSON machine ERROR_VARIABLE machine_error GET
    "${run_output}" claim machine)
  string(JSON boot ERROR_VARIABLE boot_error GET "${run_output}" claim boot)
  string(JSON bios ERROR_VARIABLE bios_error GET
    "${run_output}" claim bios_provider)
  string(JSON cart ERROR_VARIABLE cart_error GET
    "${run_output}" claim cart kind)
  string(JSON cart_sha ERROR_VARIABLE cart_sha_error GET "${run_output}" claim cart rom_sha256)
  string(JSON actual_profile ERROR_VARIABLE profile_error GET "${run_output}" phase10 profile_version)
  string(JSON cycles ERROR_VARIABLE cycles_error GET "${run_output}" time cycles)
  string(JSON budget ERROR_VARIABLE budget_error GET "${run_output}" time budget_cycles)
  string(JSON timeline_kind ERROR_VARIABLE timeline_kind_error GET "${run_output}" claim input_timeline kind)
  string(JSON timeline_sha ERROR_VARIABLE timeline_sha_error GET "${run_output}" claim input_timeline sha256)
  string(JSON semantic ERROR_VARIABLE semantic_error GET
    "${run_output}" semantic state)
  string(JSON applied_events ERROR_VARIABLE events_error GET
    "${run_output}" phase8 keypad applied_events)
  string(JSON pending_events ERROR_VARIABLE pending_error GET
    "${run_output}" phase8 keypad pending_events)
  string(JSON keyinput ERROR_VARIABLE keyinput_error GET
    "${run_output}" phase8 keypad keyinput)
  string(JSON frame_state ERROR_VARIABLE frame_error GET
    "${run_output}" phase10 frame state)
  string(JSON frame_bytes ERROR_VARIABLE frame_bytes_error GET
    "${run_output}" phase10 frame byte_length)
  string(JSON frame_epoch ERROR_VARIABLE frame_epoch_error GET
    "${run_output}" phase10 frame epoch)
  string(JSON sample_cycle ERROR_VARIABLE sample_cycle_error GET
    "${run_output}" phase10 frame sample_cycle)
  string(JSON completion_cycle ERROR_VARIABLE completion_cycle_error GET
    "${run_output}" phase10 frame completion_cycle)
  string(JSON video_emitted ERROR_VARIABLE video_error GET
    "${run_output}" raw_video emitted)
  string(JSON fixture_ran_type ERROR_VARIABLE fixture_ran_type_error TYPE
    "${run_output}" fixture ran)
  string(JSON video_emitted_type ERROR_VARIABLE video_emitted_type_error TYPE
    "${run_output}" raw_video emitted)
  string(JSON video_bytes ERROR_VARIABLE video_bytes_error GET
    "${run_output}" raw_video byte_length)
  string(JSON reported_sha ERROR_VARIABLE sha_error GET
    "${run_output}" raw_video sha256)

  foreach(error_name IN ITEMS status_error reason_error fixture_id_error
      fixture_ran_error fixture_sha_error machine_error boot_error bios_error
      cart_error cart_sha_error profile_error cycles_error budget_error timeline_kind_error
      timeline_sha_error semantic_error events_error pending_error keyinput_error
      frame_error frame_bytes_error frame_epoch_error sample_cycle_error
      completion_cycle_error video_error fixture_ran_type_error
      video_emitted_type_error video_bytes_error sha_error)
    if(NOT "${${error_name}}" STREQUAL "NOTFOUND")
      homebrew_fail(
        "${case_name} malformed-run-result: ${${error_name}}")
    endif()
  endforeach()

  if(NOT fixture_ran_type STREQUAL "BOOLEAN")
    homebrew_fail(
      "malformed-run-result: fixture.ran must be BOOLEAN, got ${fixture_ran_type}")
  endif()
  if(NOT video_emitted_type STREQUAL "BOOLEAN")
    homebrew_fail(
      "malformed-run-result: raw_video.emitted must be BOOLEAN, got ${video_emitted_type}")
  endif()

  if(expected_events EQUAL 7)
    set(expected_timeline_sha "94722ab4d5bbddda0b8a87cd4998a686bb34cba4281d35f4e4b07f0556026a08")
  else()
    set(expected_timeline_sha "8971d49e3fe89cd1014434f9e7e8a4d564bccc63f16887e3c161631d52ee5f15")
  endif()
  if(NOT status STREQUAL "TIMEOUT" OR NOT reason STREQUAL "cycle-budget" OR
      NOT actual_fixture_id STREQUAL fixture_id OR NOT fixture_ran OR
      NOT fixture_sha STREQUAL expected_rom_sha OR NOT cart_sha STREQUAL fixture_sha OR
      NOT machine STREQUAL profile_machine OR NOT boot STREQUAL profile_boot OR
      NOT bios STREQUAL profile_bios OR NOT cart STREQUAL profile_cart OR
      NOT actual_profile STREQUAL profile_version OR NOT budget STREQUAL frame_budget OR
      NOT timeline_kind STREQUAL "script" OR NOT timeline_sha STREQUAL expected_timeline_sha OR
      NOT semantic STREQUAL "absent" OR
      NOT applied_events STREQUAL "${expected_events}" OR
      NOT pending_events STREQUAL "0" OR NOT keyinput STREQUAL "1023" OR
      NOT frame_state STREQUAL "valid" OR NOT frame_bytes STREQUAL "76800" OR
      NOT video_emitted OR NOT video_bytes STREQUAL "76800")
    homebrew_fail(
      "${case_name} expectation-failed (status=${status}/${reason}; fixture=${actual_fixture_id}/${fixture_ran}/${fixture_sha}; profile=${machine}/${boot}/${bios}/${cart}/${actual_profile}; cycles=${cycles}/${budget}; semantic=${semantic}; input=${timeline_kind}/${timeline_sha}/${applied_events}/${pending_events}/${keyinput}; frame=${frame_state}/${frame_bytes}; video=${video_emitted}/${video_bytes})")
  endif()

  if(NOT EXISTS "${video_path}")
    homebrew_fail("${case_name} frame-missing")
  endif()
  file(SIZE "${video_path}" actual_bytes)
  file(SHA256 "${video_path}" actual_sha)
  if(NOT actual_bytes EQUAL 76800 OR
      NOT actual_sha STREQUAL reported_sha OR
      actual_sha STREQUAL all_black_sha)
    homebrew_fail(
      "${case_name} frame-integrity-failed (${actual_bytes}/${actual_sha}/${reported_sha})")
  endif()
  if(NOT frame_epoch STREQUAL expected_frame_epoch OR
     NOT sample_cycle STREQUAL expected_sample_cycle OR
     NOT completion_cycle STREQUAL expected_completion_cycle)
    homebrew_fail("${case_name} frame-boundary-mismatch: epoch=${frame_epoch} sample_cycle=${sample_cycle} completion_cycle=${completion_cycle}")
  endif()
  if(NOT cycles STREQUAL minimum_stop AND NOT cycles STREQUAL frame_budget)
    homebrew_fail("${case_name} stop-boundary-mismatch: cycles=${cycles}/${budget}")
  endif()
  string(STRIP "${input_text}" input_display)
  string(REPLACE " " "/" input_display "${input_display}")
  string(REPLACE "\n" "," input_display "${input_display}")
  message(STATUS "homebrew-rkanoid: scenario=${case_name} fresh_process=true profile=${machine}/${boot}/${bios}/${cart} profile_version=${actual_profile} image_sha256=${fixture_sha}")
  message(STATUS "homebrew-rkanoid: scenario=${case_name} input_events=${input_display} input_timeline_sha256=${timeline_sha} applied_events=${applied_events} pending_events=${pending_events} keyinput=${keyinput}")
  message(STATUS "homebrew-rkanoid: scenario=${case_name} exit_code=${run_result} status=${status} reason=${reason} cycles=${cycles} budget_cycles=${budget}")
  message(STATUS "homebrew-rkanoid: scenario=${case_name} semantic=${semantic} frame=${frame_state} emitted=true byte_length=${actual_bytes} sha256=${actual_sha} reported_sha256=${reported_sha} epoch=${frame_epoch} sample_cycle=${sample_cycle} completion_cycle=${completion_cycle}")
  set(${output_sha} "${actual_sha}" PARENT_SCOPE)
endfunction()

set(right_input
  "0 0\n2500000 8\n2750000 0\n3100000 1\n3350000 0\n4000000 16\n4500000 0\n")
homebrew_run(right "${right_input}" 7 right_sha)
list(REMOVE_ITEM checks_remaining right)
homebrew_run(right-repeat "${right_input}" 7 repeat_sha)
list(REMOVE_ITEM checks_remaining right-repeat)
homebrew_run(no-right
  "0 0\n2500000 8\n2750000 0\n3100000 1\n3350000 0\n"
  5 no_right_sha)
list(REMOVE_ITEM checks_remaining no-right)

set(stage replay-comparison)
if(NOT right_sha STREQUAL repeat_sha)
  homebrew_fail("identical timed input did not reproduce the raw frame")
endif()
message(STATUS "homebrew-rkanoid: replay_equal=true")
list(REMOVE_ITEM checks_remaining replay-comparison)
set(stage changed-input-comparison)
if(right_sha STREQUAL no_right_sha)
  homebrew_fail("Right input did not change the raw frame")
endif()

message(STATUS "homebrew-rkanoid: changed_input_differs=true")

set(stage phase35-benchmark)
set(phase35_driver "${BIN}/phase35_rkanoid")
if(NOT EXISTS "${phase35_driver}" OR IS_DIRECTORY "${phase35_driver}" OR
   IS_SYMLINK "${phase35_driver}")
  homebrew_fail("phase35-driver-target-missing-or-not-regular")
endif()
file(REAL_PATH "${BIN}" phase35_bin_real)
file(REAL_PATH "${phase35_driver}" phase35_driver_real)
if(NOT phase35_driver_real STREQUAL "${phase35_bin_real}/phase35_rkanoid")
  homebrew_fail("phase35-driver-outside-binary-root")
endif()
if(DEFINED PHASE35_OUTPUT AND NOT "${PHASE35_OUTPUT}" STREQUAL "")
  set(phase35_output "${PHASE35_OUTPUT}")
elseif(DEFINED ENV{GBL_PHASE35_OUTPUT} AND
       NOT "$ENV{GBL_PHASE35_OUTPUT}" STREQUAL "")
  set(phase35_output "$ENV{GBL_PHASE35_OUTPUT}")
else()
  set(phase35_output "${BIN}/phase35-armed/collection.json")
endif()
if(DEFINED PHASE35_SAMPLES AND NOT "${PHASE35_SAMPLES}" STREQUAL "")
  set(phase35_samples "${PHASE35_SAMPLES}")
elseif(DEFINED ENV{GBL_PHASE35_SAMPLES} AND
       NOT "$ENV{GBL_PHASE35_SAMPLES}" STREQUAL "")
  set(phase35_samples "$ENV{GBL_PHASE35_SAMPLES}")
else()
  set(phase35_samples 1)
endif()
if(NOT phase35_samples MATCHES "^(1|5)$")
  homebrew_fail("phase35-sample-count-invalid")
endif()
if(PHASE35_LOCAL_MATRIX)
  set(phase35_timeout "${PHASE35_TIMEOUT}")
else()
  set(phase35_timeout 100)
endif()
execute_process(
  COMMAND "${PYTHON_EXECUTABLE}" -I "${CMAKE_CURRENT_LIST_DIR}/phase35_benchmark.py"
    collect-armed --source "${repo}" --bin "${BIN}" --rom "${rom}"
    --output "${phase35_output}" --timeout "${phase35_timeout}"
    --samples "${phase35_samples}"
  RESULT_VARIABLE phase35_result OUTPUT_VARIABLE phase35_output_text
  ERROR_VARIABLE phase35_error OUTPUT_STRIP_TRAILING_WHITESPACE
  TIMEOUT "${phase35_timeout}")
if(NOT "${phase35_result}" STREQUAL "0")
  homebrew_fail("phase35-worker-refused: ${phase35_error}${phase35_output_text}")
endif()
if(NOT EXISTS "${phase35_output}" OR IS_DIRECTORY "${phase35_output}" OR
   IS_SYMLINK "${phase35_output}")
  homebrew_fail("phase35-collection-missing-or-not-regular")
endif()
message(STATUS "homebrew-rkanoid: phase35_samples=${phase35_samples} output=${phase35_output}")
if(PHASE35_LOCAL_MATRIX)
  message(STATUS "phase35: local matrix characterization ok samples=${phase35_samples} modes=5")
else()
  message(STATUS "phase35: arm characterization ok mode=core scenario=neutral positive=passed short-work=invalid-guest-work")
endif()
list(REMOVE_ITEM checks_remaining phase35-benchmark)
message(STATUS "homebrew-rkanoid: witness=absent reason=no-source-grounded-title-menu-to-gameplay-signal")
message(STATUS "homebrew-rkanoid: route_passes=1 stage=complete ceiling=patched-input-to-video-replay checks_not_run=")
