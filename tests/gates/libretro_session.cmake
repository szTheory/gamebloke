cmake_minimum_required(VERSION 3.25)

# Libretro session gate for the pinned, patched Arkanoid image. Rebuilds the
# image in a supervised scratch, binds the tracked facts file to values derived
# from the built ELF, runs the Libretro session consumer against the built
# module, judges the report and proves that two fresh-process runs share a
# byte-identical deterministic object. Build stanza copied from
# rkanoid_witness.cmake, which stays unchanged. Throughput measurements are
# printed as characterization output; nothing here compares them to a limit.

get_filename_component(repo "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
include("${CMAKE_CURRENT_LIST_DIR}/libretro_session_oracle.cmake")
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

set(stage admission)
set(checks_remaining admission toolchain source patch build derive session replay negatives receipt)
function(session_fail reason)
  # The check that failed was attempted. Only later checks were not run.
  list(REMOVE_ITEM checks_remaining "${stage}")
  list(JOIN checks_remaining "," not_run)
  message(STATUS "libretro-session: session_passes=0 stage=${stage} checks_not_run=${not_run}")
  message(FATAL_ERROR "libretro-session: ${stage}: ${reason}")
endfunction()

# Child timeout clamped to what remains of the worker budget, so a slow runner
# reaches a stage-named failure (and its checks_not_run line) before the
# supervisor kills the worker. The out variable receives whole seconds.
function(session_timeout out cap)
  string(TIMESTAMP now "%s" UTC)
  math(EXPR elapsed "${now} - ${session_worker_start}")
  witness_clamp_timeout(clamped "${cap}" "${elapsed}" "${SESSION_WORKER_BUDGET}")
  if(clamped STREQUAL "EXHAUSTED")
    session_fail("worker-budget-exhausted: ${elapsed}s of ${SESSION_WORKER_BUDGET}s used")
  endif()
  set(${out} "${clamped}" PARENT_SCOPE)
endfunction()

function(admission_expect type expected)
  list(JOIN ARGN "." field)
  string(JSON actual_type ERROR_VARIABLE parse_error TYPE "${manifest_row}" ${ARGN})
  if(NOT parse_error STREQUAL "NOTFOUND" OR NOT actual_type STREQUAL type)
    session_fail("field-type-or-missing: ${field}")
  endif()
  if(type STREQUAL "NULL")
    return()
  elseif(type STREQUAL "ARRAY")
    string(JSON length LENGTH "${manifest_row}" ${ARGN})
    list(LENGTH expected expected_length)
    if(NOT length EQUAL expected_length)
      session_fail("field-mismatch: ${field}")
    endif()
    set(actual "")
    math(EXPR last "${length}-1")
    foreach(index RANGE ${last})
      string(JSON element_type TYPE "${manifest_row}" ${ARGN} ${index})
      string(JSON element GET "${manifest_row}" ${ARGN} ${index})
      if(NOT element_type STREQUAL "STRING" OR NOT element IN_LIST expected)
        session_fail("field-mismatch: ${field}")
      endif()
      if(element IN_LIST actual)
        session_fail("field-mismatch: ${field}")
      endif()
      list(APPEND actual "${element}")
    endforeach()
  else()
    string(JSON value GET "${manifest_row}" ${ARGN})
    if(NOT value STREQUAL expected)
      session_fail("field-mismatch: ${field}")
    endif()
  endif()
endfunction()

function(admit_manifest)
  if(NOT DEFINED MANIFEST OR "${MANIFEST}" STREQUAL "")
    session_fail("manifest-missing")
  endif()
  if(NOT PYTHON_EXECUTABLE)
    session_fail("required-build-tool-missing: PYTHON_EXECUTABLE")
  endif()
  execute_process(
    COMMAND "${PYTHON_EXECUTABLE}" -B -I "${CMAKE_CURRENT_LIST_DIR}/rkanoid_admission_row.py" "${MANIFEST}"
    RESULT_VARIABLE result OUTPUT_VARIABLE manifest_row ERROR_VARIABLE refusal
    ERROR_STRIP_TRAILING_WHITESPACE TIMEOUT 10)
  if(NOT "${result}" STREQUAL "0")
    if(refusal MATCHES "^(manifest-(missing|unreadable|malformed|schema)|fixtures-type|fixture-id-(missing|duplicate)|duplicate-key|invalid-json-constant)$")
      session_fail("${refusal}")
    endif()
    session_fail("manifest-selector-failed")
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
      session_fail("license-notice-missing: ${path}")
    endif()
  endforeach()
  file(SHA256 "${repo}/${license}" actual_license_sha)
  if(NOT actual_license_sha STREQUAL license_sha)
    session_fail("license-digest-mismatch")
  endif()
  if(NOT EXISTS "${repo}/${source_lock}" OR IS_DIRECTORY "${repo}/${source_lock}")
    session_fail("source-lock-missing")
  endif()
  file(SIZE "${repo}/${source_lock}" source_lock_size)
  if(source_lock_size GREATER 16384)
    session_fail("source-lock-too-large")
  endif()
  file(SHA256 "${repo}/${source_lock}" actual_source_lock_sha)
  if(NOT actual_source_lock_sha STREQUAL source_lock_sha)
    session_fail("source-lock-digest-mismatch")
  endif()
endfunction()

find_program(PYTHON_EXECUTABLE python3)
admit_manifest()
if(NOT DEFINED _GBL_RKANOID_WORKER_DIR)
  if(NOT IS_DIRECTORY "${BIN}")
    session_fail("build-directory-missing")
  endif()
  # Leave time for admission and cleanup before the CTest limit. The worker
  # keeps its own SESSION_WORKER_BUDGET (150 s) and reports a stage before this
  # supervisor limit is reached.
  set(worker_timeout 160)
  set(worker_tools "")
  foreach(tool IN ITEMS PATCH_EXECUTABLE MAKE_EXECUTABLE)
    if(DEFINED ${tool})
      list(APPEND worker_tools "-D${tool}=${${tool}}")
    endif()
  endforeach()
  foreach(required IN ITEMS BIN MANIFEST TOOLCHAIN_ROOT MODULE)
    if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
      session_fail("missing ${required}")
    endif()
  endforeach()
  execute_process(
    COMMAND "${PYTHON_EXECUTABLE}" -B -I "${CMAKE_CURRENT_LIST_DIR}/rkanoid_supervise.py"
      "${BIN}" "${worker_timeout}" "${CMAKE_COMMAND}"
      "-DBIN=${BIN}" "-DMANIFEST=${MANIFEST}" "-DTOOLCHAIN_ROOT=${TOOLCHAIN_ROOT}"
      "-DMODULE=${MODULE}"
      ${worker_tools} -P "${CMAKE_CURRENT_LIST_FILE}"
    RESULT_VARIABLE result)
  if(NOT "${result}" STREQUAL "0")
    message(FATAL_ERROR "libretro-session: supervised worker failed (${result})")
  endif()
  return()
endif()

string(TIMESTAMP session_worker_start "%s" UTC)
# A receipt from an earlier passing run must not survive a failing one.
file(REMOVE "${BIN}/session/libretro-session-receipt.txt")
message(STATUS "libretro-session: admission=passed fixture=${fixture_id}")
list(REMOVE_ITEM checks_remaining admission)
set(stage toolchain)

if(NOT DEFINED BIN OR "${BIN}" STREQUAL "")
  session_fail("missing BIN")
endif()
if(NOT DEFINED TOOLCHAIN_ROOT OR "${TOOLCHAIN_ROOT}" STREQUAL "")
  session_fail("missing TOOLCHAIN_ROOT")
endif()
if(NOT DEFINED MODULE OR "${MODULE}" STREQUAL "")
  session_fail("missing MODULE")
endif()
set(consumer "${BIN}/libretro_session")
file(REAL_PATH "${BIN}" bin_real)
foreach(artifact IN ITEMS consumer MODULE)
  if(artifact STREQUAL "consumer")
    set(artifact_path_value "${consumer}")
    set(artifact_name consumer)
  else()
    set(artifact_path_value "${MODULE}")
    set(artifact_name module)
  endif()
  if(NOT EXISTS "${artifact_path_value}" OR IS_DIRECTORY "${artifact_path_value}" OR
     IS_SYMLINK "${artifact_path_value}")
    session_fail("${artifact_name}-missing")
  endif()
  file(REAL_PATH "${artifact_path_value}" artifact_real)
  string(FIND "${artifact_real}" "${bin_real}/" prefix_position)
  if(NOT prefix_position EQUAL 0)
    session_fail("${artifact_name}-outside-binary-root")
  endif()
endforeach()
set(toolchain_compiler "${TOOLCHAIN_ROOT}/bin/arm-none-eabi-gcc")
if(NOT EXISTS "${toolchain_compiler}" OR IS_DIRECTORY "${toolchain_compiler}")
  session_fail("locked-toolchain-missing")
endif()
get_filename_component(install_leaf "${TOOLCHAIN_ROOT}" NAME)
get_filename_component(install_parent "${TOOLCHAIN_ROOT}" DIRECTORY)
get_filename_component(install_root "${install_parent}" DIRECTORY)
if(NOT install_leaf MATCHES "^(darwin-arm64|linux-x64|linux-arm64)-15[.]2[.]1-1[.]1$" OR
   NOT install_parent STREQUAL "${install_root}/arm-none-eabi")
  session_fail("locked-toolchain-path")
endif()
set(toolchain_host "${CMAKE_MATCH_1}")
# The archive layout is assumed to hold nm and objdump beside the compiler
# on every host (verified on darwin-arm64 only); name a missing tool.
set(toolchain_nm "${TOOLCHAIN_ROOT}/bin/arm-none-eabi-nm")
set(toolchain_objdump "${TOOLCHAIN_ROOT}/bin/arm-none-eabi-objdump")
if(NOT EXISTS "${toolchain_nm}" OR IS_DIRECTORY "${toolchain_nm}")
  session_fail("locked-toolchain-tool-missing: nm")
endif()
if(NOT EXISTS "${toolchain_objdump}" OR IS_DIRECTORY "${toolchain_objdump}")
  session_fail("locked-toolchain-tool-missing: objdump")
endif()
session_timeout(session_t20 20)
execute_process(
  COMMAND sh "${repo}/scripts/fetch-toolchain.sh" --check --host "${toolchain_host}"
    --root "${install_root}" --lock "${repo}/${toolchain_lock}"
  RESULT_VARIABLE result OUTPUT_VARIABLE toolchain_output ERROR_VARIABLE error TIMEOUT ${session_t20})
if(NOT "${result}" STREQUAL "0" OR NOT toolchain_output MATCHES
   "^toolchain-check PASSED host=${toolchain_host} release=${toolchain_release} archive_sha256=([0-9a-f]+)\n")
  session_fail("locked-toolchain-check-failed: ${error}")
endif()
set(archive_sha "${CMAKE_MATCH_1}")
message(STATUS "libretro-session: toolchain_host=${toolchain_host} toolchain_release=${toolchain_release} toolchain_archive_sha256=${archive_sha}")

find_program(PATCH_EXECUTABLE patch)
find_program(MAKE_EXECUTABLE make)
foreach(program IN ITEMS PATCH_EXECUTABLE MAKE_EXECUTABLE)
  if("${${program}}" STREQUAL "" OR "${${program}}" MATCHES "-NOTFOUND$")
    session_fail("required-build-tool-missing: ${program}")
  endif()
endforeach()

set(patch_file "${repo}/${patch_path}")
if(NOT EXISTS "${patch_file}" OR IS_DIRECTORY "${patch_file}")
  session_fail("fast-start-patch-missing")
endif()
file(SHA256 "${patch_file}" actual_patch_sha)
if(NOT actual_patch_sha STREQUAL patch_sha)
  session_fail("fast-start-patch-digest-mismatch: ${actual_patch_sha}")
endif()

list(REMOVE_ITEM checks_remaining toolchain)
set(stage source)
set(scratch "${_GBL_RKANOID_WORKER_DIR}")
set(source_dir "${scratch}/source/${source_scope}")
set(rom "${scratch}/${artifact_path}")
session_timeout(session_t60 60)
execute_process(
  COMMAND "${PYTHON_EXECUTABLE}" -B -I "${CMAKE_CURRENT_LIST_DIR}/rkanoid_import.py"
    "${repo}/${source_lock}" "${source_lock_sha}" "${source_url}" "${source_commit}"
    "${source_scope}" "${scratch}/source"
  RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE source_receipt
  OUTPUT_STRIP_TRAILING_WHITESPACE TIMEOUT ${session_t60})
if(NOT "${result}" STREQUAL "0" OR NOT IS_DIRECTORY "${source_dir}")
  session_fail("pinned-source-import-failed: ${result} ${error}")
endif()
message(STATUS "libretro-session: ${source_receipt}")
list(REMOVE_ITEM checks_remaining source)
set(stage patch)

execute_process(
  COMMAND "${PATCH_EXECUTABLE}" --batch --forward -p1 -i "${patch_file}"
  WORKING_DIRECTORY "${source_dir}"
  RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output)
if(NOT "${result}" STREQUAL "0")
  session_fail("fast-start-patch-apply-failed: ${error}${output}")
endif()
message(STATUS "libretro-session: patch_sha256=${actual_patch_sha}")
list(REMOVE_ITEM checks_remaining patch)
set(stage build)

foreach(make_args IN ITEMS clean check build)
  if(make_args STREQUAL "clean")
    session_timeout(session_t60 60)
    execute_process(
      COMMAND "${MAKE_EXECUTABLE}" "${clean_target}"
      WORKING_DIRECTORY "${source_dir}"
      RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output
      TIMEOUT ${session_t60})
  elseif(make_args STREQUAL "check")
    session_timeout(session_t90 90)
    execute_process(
      COMMAND "${MAKE_EXECUTABLE}" "${check_target}"
      WORKING_DIRECTORY "${source_dir}"
      RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output
      TIMEOUT ${session_t90})
  else()
    session_timeout(session_t90 90)
    execute_process(
      COMMAND "${MAKE_EXECUTABLE}"
        "DEVKITARM=${TOOLCHAIN_ROOT}"
        "CPPFLAGS=${cppflags}"
      WORKING_DIRECTORY "${source_dir}"
      RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output
      TIMEOUT ${session_t90})
  endif()
  if(NOT "${result}" STREQUAL "0")
    session_fail("source-${make_args}-failed: ${error}${output}")
  endif()
endforeach()

set(built_rom "${source_dir}/rkanoid-modern.bin")
set(built_elf "${source_dir}/rkanoid-modern.elf")
if(NOT EXISTS "${built_rom}" OR IS_DIRECTORY "${built_rom}")
  session_fail("source-build-output-missing")
endif()
file(SHA256 "${built_rom}" actual_rom_sha)
if(NOT actual_rom_sha STREQUAL expected_rom_sha)
  session_fail("source-build-digest-mismatch: ${actual_rom_sha}")
endif()
get_filename_component(rom_parent "${rom}" DIRECTORY)
file(MAKE_DIRECTORY "${rom_parent}")
execute_process(
  COMMAND "${CMAKE_COMMAND}" -E copy "${built_rom}" "${rom}"
  RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output)
if(NOT "${result}" STREQUAL "0")
  session_fail("fixture-copy-failed: ${error}${output}")
endif()
message(STATUS "libretro-session: image_sha256=${actual_rom_sha} artifact=${artifact_path} header=raw-no-standard-cartridge-header logo=unverified")
list(REMOVE_ITEM checks_remaining build)
set(stage derive)

# Derive the oracle addresses from the sha-checked ELF. Output text is matched
# by regexes anchored on whole lines, must match exactly once, is range-checked
# and reaches the driver only as validated arguments.
if(NOT EXISTS "${built_elf}" OR IS_DIRECTORY "${built_elf}")
  session_fail("elf-missing")
endif()
function(witness_hex_pad value out)
  string(TOLOWER "${value}" lowered)
  string(REGEX REPLACE "^0x" "" digits "${lowered}")
  string(LENGTH "${digits}" length)
  while(length LESS 8)
    set(digits "0${digits}")
    string(LENGTH "${digits}" length)
  endwhile()
  set(${out} "0x${digits}" PARENT_SCOPE)
endfunction()

set(h8 "")
foreach(unused RANGE 1 8)
  string(APPEND h8 "[0-9a-f]")
endforeach()
session_timeout(session_t20 20)
execute_process(
  COMMAND "${toolchain_nm}" -S -n "${built_elf}"
  RESULT_VARIABLE result OUTPUT_VARIABLE nm_output ERROR_VARIABLE error TIMEOUT ${session_t20})
if(NOT "${result}" STREQUAL "0")
  session_fail("nm-failed: ${error}")
endif()
string(REPLACE "\r" "" nm_output "${nm_output}")
string(REGEX MATCHALL "(^|\n)${h8} ${h8} [Bb] gBlocks(\n|$)" blocks_rows "${nm_output}")
list(LENGTH blocks_rows blocks_row_count)
if(NOT blocks_row_count EQUAL 1)
  session_fail("gblocks-symbol-rows: ${blocks_row_count}")
endif()
string(REGEX MATCH "(${h8}) (${h8}) [Bb] gBlocks" ignored "${blocks_rows}")
set(blocks_address_hex "${CMAKE_MATCH_1}")
set(blocks_size_hex "${CMAKE_MATCH_2}")
math(EXPR blocks_address_value "0x${blocks_address_hex}")
math(EXPR blocks_size_value "0x${blocks_size_hex}")
math(EXPR blocks_end_value "${blocks_address_value} + ${blocks_size_value}")
math(EXPR blocks_remainder "${blocks_size_value} % ${WITNESS_BLOCK_SIZE}")
math(EXPR iwram_base "0x03000000")
math(EXPR iwram_end "0x03008000")
math(EXPR blocks_size_cap "0x2000")
if(blocks_address_value LESS iwram_base OR blocks_end_value GREATER iwram_end OR
   blocks_size_value EQUAL 0 OR blocks_size_value GREATER blocks_size_cap OR
   NOT blocks_remainder EQUAL 0)
  session_fail("gblocks-range: address=0x${blocks_address_hex} size=0x${blocks_size_hex}")
endif()
math(EXPR blocks_total_expected "${blocks_size_value} / ${WITNESS_BLOCK_SIZE}")
set(WITNESS_BLOCKS_EXPECTED "${blocks_total_expected}")

session_timeout(session_t20 20)
execute_process(
  COMMAND "${toolchain_objdump}" -d --disassemble=C_Entry "${built_elf}"
  RESULT_VARIABLE result OUTPUT_VARIABLE objdump_output ERROR_VARIABLE error TIMEOUT ${session_t20})
if(NOT "${result}" STREQUAL "0")
  session_fail("objdump-failed: ${error}")
endif()
string(REPLACE "\r" "" objdump_output "${objdump_output}")
math(EXPR rom_base "0x08000000")
math(EXPR rom_end "0x0A000000")
foreach(callee IN ITEMS RunMainMenu RunGame)
  string(REGEX MATCHALL
    "(^|\n)[ \t]*[0-9a-f]+:[ \t]+[0-9a-f]+[ \t]+bl[ \t]+[0-9a-f]+ <${callee}>(\n|$)"
    call_rows "${objdump_output}")
  list(LENGTH call_rows call_row_count)
  if(NOT call_row_count EQUAL 1)
    session_fail("call-site-rows: ${callee} ${call_row_count}")
  endif()
  string(REGEX MATCH "([0-9a-f]+):[ \t]+[0-9a-f]+[ \t]+bl" ignored "${call_rows}")
  set(call_address "${CMAKE_MATCH_1}")
  math(EXPR return_value "0x${call_address} + 4")
  if(return_value LESS rom_base OR NOT return_value LESS rom_end)
    session_fail("return-address-range: ${callee}")
  endif()
  math(EXPR return_value "0x${call_address} + 4" OUTPUT_FORMAT HEXADECIMAL)
  witness_hex_pad("${return_value}" return_${callee})
endforeach()
set(ret_menu "${return_RunMainMenu}")
set(ret_game "${return_RunGame}")
set(blocks_address "0x${blocks_address_hex}")
set(blocks_size "0x${blocks_size_hex}")
# Bind the derived values to the tracked facts file (and so to the image digest).
math(EXPR blocks_size_decimal "${blocks_size_value}")
witness_check_facts(facts_verdict "${repo}/tests/witness/rkanoid-witness-facts.txt"
  "image_sha256=${actual_rom_sha}" "patch_sha256=${actual_patch_sha}"
  "source_commit=${source_commit}" "blocks_address=${blocks_address}"
  "blocks_size=${blocks_size_decimal}" "block_size=${WITNESS_BLOCK_SIZE}"
  "bonusx_offset=${WITNESS_BONUSX_OFFSET}" "ret_menu=${ret_menu}"
  "ret_game=${ret_game}" "stack_window_address=${WITNESS_STACK_ADDRESS}"
  "stack_window_length=${WITNESS_STACK_LENGTH}" "start_mask=${WITNESS_START_MASK}")
if(NOT facts_verdict STREQUAL "PASS")
  session_fail("${facts_verdict}")
endif()
message(STATUS "libretro-session: facts=bound image_sha256=${actual_rom_sha}")
list(REMOVE_ITEM checks_remaining derive)
set(stage session)

get_filename_component(module_name "${MODULE}" NAME)
set(facts_file "${repo}/tests/witness/rkanoid-witness-facts.txt")

# Run the consumer once in its own process (fresh machine per run) and return
# the report text. The report is read only through string(JSON); extra consumer
# arguments pass through ARGN.
function(session_run out label runs)
  session_timeout(session_t30 30)
  execute_process(
    COMMAND "${consumer}" --module "${MODULE}" --rom "${rom}" --facts "${facts_file}"
      --runs "${runs}" --label "${label}" ${ARGN}
    RESULT_VARIABLE run_result OUTPUT_VARIABLE run_text ERROR_VARIABLE run_error
    TIMEOUT ${session_t30})
  if(NOT "${run_result}" STREQUAL "0")
    session_fail("consumer-refused: ${label} ${run_result} ${run_error}")
  endif()
  string(JSON run_schema ERROR_VARIABLE schema_error GET "${run_text}" schema_version)
  string(JSON run_image ERROR_VARIABLE image_error GET "${run_text}" fixture image_sha256)
  if(NOT schema_error STREQUAL "NOTFOUND" OR NOT image_error STREQUAL "NOTFOUND" OR
     NOT run_schema STREQUAL SESSION_SCHEMA OR NOT run_image STREQUAL expected_rom_sha)
    session_fail("report-malformed: ${label}")
  endif()
  set(${out} "${run_text}" PARENT_SCOPE)
endfunction()

# Scripted play: Start at run 5 (the consumer's three-run default hold), A at
# run 8 and Right at run 10, each held two runs. Every press lands inside the
# oracle's judged runs 4-11.
session_run(play_report play 11 --press-run 5 --a-run 8 --right-run 10)
session_evaluate_report(play_verdict "${play_report}" "${expected_rom_sha}" "${blocks_total_expected}")
if(NOT play_verdict STREQUAL "PASS")
  session_fail("${play_verdict}")
endif()
set(first_in_game_run "${play_verdict_FIRST_RUN}")
set(stable_runs "${play_verdict_STABLE}")
set(play_status "in-game")

# Characterization output only: nothing below compares a measurement to a limit.
function(session_read out json)
  string(JSON value ERROR_VARIABLE read_error GET "${json}" ${ARGN})
  if(NOT read_error STREQUAL "NOTFOUND")
    session_fail("report-malformed: ${ARGN}")
  endif()
  set(${out} "${value}" PARENT_SCOPE)
endfunction()
session_read(report_profile_machine "${play_report}" profile machine)
session_read(report_profile_boot "${play_report}" profile boot)
session_read(report_profile_bios "${play_report}" profile bios)
session_read(frames_delivered "${play_report}" deterministic frames_delivered)
session_read(video_null "${play_report}" deterministic video_null_callbacks)
session_read(video_duplicates "${play_report}" deterministic video_hash_duplicates)
session_read(guest_cycles "${play_report}" deterministic guest_cycles_derived)
foreach(audio_field IN ITEMS offered_total consumed queued_end produced_derived
    overrun_runs underrun_runs)
  session_read(audio_${audio_field} "${play_report}" deterministic audio ${audio_field})
endforeach()
session_read(ratio_ppm "${play_report}" observation ratio_ppm)
session_read(core_duty_permille "${play_report}" observation core_duty_permille)
set(report_profile "${report_profile_machine}/${report_profile_boot}/${report_profile_bios}")
message(STATUS "libretro-session: image_sha256=${expected_rom_sha} profile=${report_profile}")
message(STATUS "libretro-session: frames_delivered=${frames_delivered} video_null_callbacks=${video_null} video_hash_duplicates=${video_duplicates} guest_cycles_derived=${guest_cycles}")
message(STATUS "libretro-session: audio offered_total=${audio_offered_total} consumed=${audio_consumed} queued_end=${audio_queued_end} produced_derived=${audio_produced_derived} overrun_runs=${audio_overrun_runs} underrun_runs=${audio_underrun_runs}")
message(STATUS "libretro-session: observation ratio_ppm=${ratio_ppm} core_duty_permille=${core_duty_permille} (characterization only, no limit applied)")
message(STATUS "libretro-session: first_in_game_run=${first_in_game_run} stable=${stable_runs}")

# Concatenate the judged runs' frame hashes and hash the result, so two
# scenarios can be compared without trusting any single run.
function(session_judged_digest out report)
  math(EXPR last_judged "${SESSION_FIRST_RUN} + ${SESSION_JUDGED_RUNS} - 1")
  set(text "")
  foreach(run RANGE ${SESSION_FIRST_RUN} ${last_judged})
    math(EXPR index "${run} - 1")
    string(JSON sha GET "${report}" deterministic samples ${index} frame_sha256)
    string(APPEND text "${sha}")
  endforeach()
  string(SHA256 digest "${text}")
  set(${out} "${digest}" PARENT_SCOPE)
endfunction()
session_judged_digest(play_digest "${play_report}")

# Movement control: Start and A, no Right. It must reach IN_GAME, and its
# judged frames must differ from the play run so the check tells movement with
# Right apart from movement without it.
session_run(noright_report no-right 11 --press-run 5 --a-run 8)
session_evaluate_report(noright_verdict "${noright_report}" "${expected_rom_sha}" "${blocks_total_expected}")
if(NOT noright_verdict STREQUAL "PASS")
  session_fail("movement-control: ${noright_verdict}")
endif()
session_judged_digest(noright_digest "${noright_report}")
if("${play_digest}" STREQUAL "${noright_digest}")
  session_fail("movement-not-observed")
endif()
message(STATUS "libretro-session: movement_control=distinct judged_digest=${noright_digest}")

# Refused audio status: the same play schedule, but the consumer refuses the
# buffer-status callback. The report must say unavailable with null values, so
# an unmeasured run is never reported as a zero underrun.
session_run(refused_report audio-refused 11 --press-run 5 --a-run 8 --right-run 10 --audio-status refuse)
session_evaluate_report(refused_verdict "${refused_report}" "${expected_rom_sha}" "${blocks_total_expected}")
if(NOT refused_verdict STREQUAL "PASS")
  session_fail("audio-refused: ${refused_verdict}")
endif()
session_read(refused_audio_status "${refused_report}" telemetry audio_status)
if(NOT refused_audio_status STREQUAL "unavailable")
  session_fail("audio-status-inconsistent: refused run reports '${refused_audio_status}'")
endif()
session_read(play_audio_status "${play_report}" telemetry audio_status)
if(NOT play_audio_status STREQUAL "available")
  session_fail("audio-status-inconsistent: play run reports '${play_audio_status}'")
endif()
message(STATUS "libretro-session: telemetry_audio_status=${play_audio_status}")
list(REMOVE_ITEM checks_remaining session)
set(stage replay)

# --- replay in a fresh process ---------------------------------------------
# The deterministic object must not depend on the host clock; the wall-clock
# observation section is expected to differ and is not compared. The replay
# uses the same scripted-play schedule as the first run.
session_read(first_deterministic "${play_report}" deterministic)
session_run(replay_report play 11 --press-run 5 --a-run 8 --right-run 10)
session_read(replay_deterministic "${replay_report}" deterministic)
if(NOT "${replay_deterministic}" STREQUAL "${first_deterministic}")
  session_fail("replay-deterministic-differs")
endif()
session_evaluate_report(replay_verdict "${replay_report}" "${expected_rom_sha}" "${blocks_total_expected}")
if(NOT replay_verdict STREQUAL "PASS")
  session_fail("replay: ${replay_verdict}")
endif()
if(NOT replay_verdict_FIRST_RUN EQUAL first_in_game_run)
  session_fail("replay-deterministic-differs: first-in-game-run")
endif()
string(SHA256 deterministic_sha "${first_deterministic}")
message(STATUS "libretro-session: replay=identical deterministic_sha256=${deterministic_sha} first_in_game_run=${replay_verdict_FIRST_RUN}")
list(REMOVE_ITEM checks_remaining replay)
set(stage negatives)

# --- negative controls ---------------------------------------------------
# Each variant is a fresh consumer process on the same rebuilt image and facts
# binding. A PASS verdict or a different reason fails the gate; the expectation
# is never edited to match an observation.
function(session_negative name verdict reason_regex)
  if(verdict STREQUAL "PASS")
    session_fail("negative-control-unexpectedly-passed: ${name}")
  endif()
  if(NOT verdict MATCHES "^FAIL (${reason_regex})$")
    session_fail("negative-control-wrong-reason: ${name} got '${verdict}'")
  endif()
  string(REGEX REPLACE "^FAIL " "" reason "${verdict}")
  message(STATUS "libretro-session: negative_control=${name} failed-as-expected=${reason}")
  set(session_negative_lines "${session_negative_lines}negative_control_${name}=${reason}\n" PARENT_SCOPE)
endfunction()

set(session_negative_lines "")

# Stalled: START is never pressed, so the guest stays in MENU. Its judged
# frames are the silent control and must differ from the play run.
session_run(stalled_report stalled 11 --press-run 0)
session_evaluate_report(stalled_verdict "${stalled_report}" "${expected_rom_sha}" "${blocks_total_expected}")
session_negative(stalled "${stalled_verdict}" "no-transition-observed")
session_judged_digest(stalled_digest "${stalled_report}")
if("${play_digest}" STREQUAL "${stalled_digest}")
  session_fail("silent-not-distinguished")
endif()
set(silent_control "no-transition-observed")
message(STATUS "libretro-session: silent_control=no-transition-observed judged_digest=${stalled_digest}")

# Early press: START at run 4 (held runs 4 to 6) lands before the menu loop
# polls START as a fresh edge, so the guest stays in MENU. Recorded probe: no
# IN_GAME run through run 11. If the observation differs, the gate fails with
# the observed reason; the expectation is not edited.
session_run(early_report early-press 11 --press-run 4)
session_evaluate_report(early_verdict "${early_report}" "${expected_rom_sha}" "${blocks_total_expected}")
session_negative(early-press "${early_verdict}" "no-transition-observed")

# Throttled: a proportional sleep after every run (K = 3) cuts the core duty to
# about 250 permille; the duty rule fails below 500. Self-relative, not an
# absolute speed.
session_run(throttled_report throttled 6 --throttle-k 3)
session_evaluate_report(throttled_verdict "${throttled_report}" "${expected_rom_sha}" "${blocks_total_expected}")
session_read(throttled_duty "${throttled_report}" observation core_duty_permille)
message(STATUS "libretro-session: throttled core_duty_permille=${throttled_duty}")
session_negative(throttled "${throttled_verdict}" "core-duty-low")

# Sink-starved: the sink never consumes, so the adapter queue saturates at 8192
# frames and drops the oldest. The cycle-anchored identity exposes it.
session_run(starved_report sink-starved 18 --sink-accept none)
session_evaluate_report(starved_verdict "${starved_report}" "${expected_rom_sha}" "${blocks_total_expected}")
foreach(audio_field IN ITEMS overrun_runs consumed queued_end produced_derived)
  session_read(starved_${audio_field} "${starved_report}" deterministic audio ${audio_field})
endforeach()
session_read(starved_warning "${starved_report}" deterministic audio overrun_warning_seen)
math(EXPR starved_delta "${starved_produced_derived} - (${starved_consumed} + ${starved_queued_end})")
set(first_saturated_run none)
string(JSON starved_sample_count LENGTH "${starved_report}" deterministic samples)
math(EXPR starved_last "${starved_sample_count} - 1")
foreach(starved_index RANGE ${starved_last})
  string(JSON starved_offered GET "${starved_report}" deterministic samples ${starved_index} audio_offered)
  if(first_saturated_run STREQUAL none AND starved_offered EQUAL 8192)
    math(EXPR first_saturated_run "${starved_index} + 1")
  endif()
endforeach()
message(STATUS "libretro-session: sink-starved overrun_runs=${starved_overrun_runs} overrun_warning_seen=${starved_warning} consumed=${starved_consumed} queued_end=${starved_queued_end} identity_delta=${starved_delta} first_saturated_run=${first_saturated_run}")
session_negative(sink-starved "${starved_verdict}" "audio-queue-overrun")

# Corrupted image: one flipped byte must be refused before any machine work.
set(bad_rom "${scratch}/corrupted-image.bin")
execute_process(
  COMMAND "${PYTHON_EXECUTABLE}" -B -I -c
    "import sys; d = bytearray(open(sys.argv[1], 'rb').read()); d[256] ^= 1; open(sys.argv[2], 'wb').write(d)"
    "${rom}" "${bad_rom}"
  RESULT_VARIABLE bad_result ERROR_VARIABLE bad_scratch_error)
if(NOT "${bad_result}" STREQUAL "0" OR NOT EXISTS "${bad_rom}")
  session_fail("corrupted-image-scratch-failed: ${bad_scratch_error}")
endif()
session_timeout(session_t30_bad 30)
execute_process(
  COMMAND "${consumer}" --module "${MODULE}" --rom "${bad_rom}" --facts "${facts_file}"
    --runs 11 --label corrupted-image
  RESULT_VARIABLE bad_result OUTPUT_VARIABLE bad_output ERROR_VARIABLE bad_error
  TIMEOUT ${session_t30_bad})
file(REMOVE "${bad_rom}")
if("${bad_result}" STREQUAL "0")
  session_fail("negative-control-unexpectedly-passed: corrupted-image")
endif()
if(NOT "${bad_result}" STREQUAL "1" OR NOT bad_error MATCHES "image-sha-mismatch" OR
   NOT "${bad_output}" STREQUAL "")
  session_fail("negative-control-wrong-reason: corrupted-image exit=${bad_result} '${bad_error}'")
endif()
message(STATUS "libretro-session: negative_control=corrupted-image failed-as-expected=image-sha-mismatch")
string(APPEND session_negative_lines "negative_control_corrupted-image=image-sha-mismatch\n")
list(REMOVE_ITEM checks_remaining negatives)
set(stage receipt)

# --- local receipt: plain text key=value under the ignored build directory ---
set(receipt_dir "${BIN}/session")
set(receipt_file "${receipt_dir}/libretro-session-receipt.txt")
file(MAKE_DIRECTORY "${receipt_dir}")
set(receipt "ceiling=Libretro callback-boundary characterization, patched Arkanoid fixture, one host, BIOS-none: guest reached IN_GAME by the Phase 40 classifier; the script presses Start at run 5 for three runs, A at run 8 and Right at run 10 for two runs each; it exercises the menu-to-game transition, one action press and one directional press; it does not exercise level completion, scoring, audio content, long play, a frontend's pacing or presentation, or any other title; ratio and duty recorded never thresholded; no playability, audible-output or frontend-qualification claim\n")
string(APPEND receipt "image_sha256=${actual_rom_sha}\npatch_sha256=${actual_patch_sha}\n")
string(APPEND receipt "profile=${report_profile}\n")
string(APPEND receipt "toolchain_host=${toolchain_host}\n")
cmake_host_system_information(RESULT host_platform QUERY OS_PLATFORM)
string(APPEND receipt "host=${CMAKE_HOST_SYSTEM_NAME}/${host_platform}\n")
string(APPEND receipt "module=${module_name}\n")
string(APPEND receipt "schedule=start:5:3,a:8:2,right:10:2\n")
string(APPEND receipt "play=${play_status}\n")
string(APPEND receipt "first_in_game_run=${first_in_game_run}\nstable=${stable_runs}\n")
string(APPEND receipt "movement_control=distinct\n")
string(APPEND receipt "silent_control=${silent_control}\n")
string(APPEND receipt "telemetry_audio_status=${play_audio_status}\n")
string(APPEND receipt "deterministic_sha256=${deterministic_sha}\n")
string(APPEND receipt "${session_negative_lines}")
string(APPEND receipt "observation_ratio_ppm=${ratio_ppm}\nobservation_core_duty_permille=${core_duty_permille}\n")
file(WRITE "${receipt_file}" "${receipt}")
message(STATUS "libretro-session: receipt=written path=session/libretro-session-receipt.txt")
list(REMOVE_ITEM checks_remaining receipt)
list(JOIN checks_remaining "," not_run)
message(STATUS "libretro-session: session_passes=1 stage=complete checks_not_run=${not_run}")
