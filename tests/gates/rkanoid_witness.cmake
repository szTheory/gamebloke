cmake_minimum_required(VERSION 3.25)

# Menu-to-game witness for the pinned, patched Arkanoid image. Rebuilds the
# image in a supervised scratch, derives the oracle addresses from the built
# ELF, runs one timed START schedule in the headless driver and judges the
# recorded transcript. Build stanza copied from homebrew_rkanoid.cmake, which
# stays unchanged.

get_filename_component(repo "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
include("${CMAKE_CURRENT_LIST_DIR}/rkanoid_witness_oracle.cmake")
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
set(checks_remaining admission toolchain source patch build derive transition
  controls replay negatives receipt)
function(witness_fail reason)
  # The check that failed was attempted. Only later checks were not run.
  list(REMOVE_ITEM checks_remaining "${stage}")
  list(JOIN checks_remaining "," not_run)
  message(STATUS "rkanoid-witness: witness_passes=0 stage=${stage} checks_not_run=${not_run}")
  message(FATAL_ERROR "rkanoid-witness: ${stage}: ${reason}")
endfunction()

# Child timeout clamped to what remains of the worker budget, so a slow runner
# reaches a stage-named failure (and its checks_not_run line) before the
# supervisor kills the worker. The out variable receives whole seconds.
function(witness_timeout out cap)
  string(TIMESTAMP now "%s" UTC)
  math(EXPR elapsed "${now} - ${witness_worker_start}")
  witness_clamp_timeout(clamped "${cap}" "${elapsed}" "${WITNESS_WORKER_BUDGET}")
  if(clamped STREQUAL "EXHAUSTED")
    witness_fail("worker-budget-exhausted: ${elapsed}s of ${WITNESS_WORKER_BUDGET}s used")
  endif()
  set(${out} "${clamped}" PARENT_SCOPE)
endfunction()

function(admission_expect type expected)
  list(JOIN ARGN "." field)
  string(JSON actual_type ERROR_VARIABLE parse_error TYPE "${manifest_row}" ${ARGN})
  if(NOT parse_error STREQUAL "NOTFOUND" OR NOT actual_type STREQUAL type)
    witness_fail("field-type-or-missing: ${field}")
  endif()
  if(type STREQUAL "NULL")
    return()
  elseif(type STREQUAL "ARRAY")
    string(JSON length LENGTH "${manifest_row}" ${ARGN})
    list(LENGTH expected expected_length)
    if(NOT length EQUAL expected_length)
      witness_fail("field-mismatch: ${field}")
    endif()
    set(actual "")
    math(EXPR last "${length}-1")
    foreach(index RANGE ${last})
      string(JSON element_type TYPE "${manifest_row}" ${ARGN} ${index})
      string(JSON element GET "${manifest_row}" ${ARGN} ${index})
      if(NOT element_type STREQUAL "STRING" OR NOT element IN_LIST expected)
        witness_fail("field-mismatch: ${field}")
      endif()
      if(element IN_LIST actual)
        witness_fail("field-mismatch: ${field}")
      endif()
      list(APPEND actual "${element}")
    endforeach()
  else()
    string(JSON value GET "${manifest_row}" ${ARGN})
    if(NOT value STREQUAL expected)
      witness_fail("field-mismatch: ${field}")
    endif()
  endif()
endfunction()

function(admit_manifest)
  if(NOT DEFINED MANIFEST OR "${MANIFEST}" STREQUAL "")
    witness_fail("manifest-missing")
  endif()
  if(NOT PYTHON_EXECUTABLE)
    witness_fail("required-build-tool-missing: PYTHON_EXECUTABLE")
  endif()
  execute_process(
    COMMAND "${PYTHON_EXECUTABLE}" -I "${CMAKE_CURRENT_LIST_DIR}/rkanoid_admission_row.py" "${MANIFEST}"
    RESULT_VARIABLE result OUTPUT_VARIABLE manifest_row ERROR_VARIABLE refusal
    ERROR_STRIP_TRAILING_WHITESPACE TIMEOUT 10)
  if(NOT "${result}" STREQUAL "0")
    if(refusal MATCHES "^(manifest-(missing|unreadable|malformed|schema)|fixtures-type|fixture-id-(missing|duplicate)|duplicate-key|invalid-json-constant)$")
      witness_fail("${refusal}")
    endif()
    witness_fail("manifest-selector-failed")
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
      witness_fail("license-notice-missing: ${path}")
    endif()
  endforeach()
  file(SHA256 "${repo}/${license}" actual_license_sha)
  if(NOT actual_license_sha STREQUAL license_sha)
    witness_fail("license-digest-mismatch")
  endif()
  if(NOT EXISTS "${repo}/${source_lock}" OR IS_DIRECTORY "${repo}/${source_lock}")
    witness_fail("source-lock-missing")
  endif()
  file(SIZE "${repo}/${source_lock}" source_lock_size)
  if(source_lock_size GREATER 16384)
    witness_fail("source-lock-too-large")
  endif()
  file(SHA256 "${repo}/${source_lock}" actual_source_lock_sha)
  if(NOT actual_source_lock_sha STREQUAL source_lock_sha)
    witness_fail("source-lock-digest-mismatch")
  endif()
endfunction()

find_program(PYTHON_EXECUTABLE python3)
admit_manifest()
if(NOT DEFINED _GBL_RKANOID_WORKER_DIR)
  if(NOT IS_DIRECTORY "${BIN}")
    witness_fail("build-directory-missing")
  endif()
  # Leave time for admission and cleanup before the 120-second CTest limit.
  # The worker keeps its own WITNESS_WORKER_BUDGET (90 s) and reports a stage
  # before this supervisor limit is reached.
  set(worker_timeout 100)
  set(worker_tools "")
  foreach(tool IN ITEMS PATCH_EXECUTABLE MAKE_EXECUTABLE)
    if(DEFINED ${tool})
      list(APPEND worker_tools "-D${tool}=${${tool}}")
    endif()
  endforeach()
  if(DEFINED RETAIN_ARTIFACT_DIR AND NOT "${RETAIN_ARTIFACT_DIR}" STREQUAL "")
    list(APPEND worker_tools "-DRETAIN_ARTIFACT_DIR=${RETAIN_ARTIFACT_DIR}")
  endif()
  execute_process(
    COMMAND "${PYTHON_EXECUTABLE}" -I "${CMAKE_CURRENT_LIST_DIR}/rkanoid_supervise.py"
      "${BIN}" "${worker_timeout}" "${CMAKE_COMMAND}"
      "-DBIN=${BIN}" "-DMANIFEST=${MANIFEST}" "-DTOOLCHAIN_ROOT=${TOOLCHAIN_ROOT}"
      ${worker_tools} -P "${CMAKE_CURRENT_LIST_FILE}"
    RESULT_VARIABLE result)
  if(NOT "${result}" STREQUAL "0")
    message(FATAL_ERROR "rkanoid-witness: supervised worker failed (${result})")
  endif()
  return()
endif()

string(TIMESTAMP witness_worker_start "%s" UTC)
# A receipt from an earlier passing run must not survive a failing one.
file(REMOVE "${BIN}/witness/rkanoid-witness-receipt.txt")
message(STATUS "rkanoid-witness: admission=passed fixture=${fixture_id}")
list(REMOVE_ITEM checks_remaining admission)
set(stage toolchain)

if(NOT DEFINED BIN OR "${BIN}" STREQUAL "")
  witness_fail("missing BIN")
endif()
if(NOT DEFINED TOOLCHAIN_ROOT OR "${TOOLCHAIN_ROOT}" STREQUAL "")
  witness_fail("missing TOOLCHAIN_ROOT")
endif()
set(driver "${BIN}/rkanoid_witness")
if(NOT EXISTS "${driver}" OR IS_DIRECTORY "${driver}" OR IS_SYMLINK "${driver}")
  witness_fail("driver-missing")
endif()
file(REAL_PATH "${BIN}" bin_real)
file(REAL_PATH "${driver}" driver_real)
if(NOT driver_real STREQUAL "${bin_real}/rkanoid_witness")
  witness_fail("driver-outside-binary-root")
endif()
set(toolchain_compiler "${TOOLCHAIN_ROOT}/bin/arm-none-eabi-gcc")
if(NOT EXISTS "${toolchain_compiler}" OR IS_DIRECTORY "${toolchain_compiler}")
  witness_fail("locked-toolchain-missing")
endif()
get_filename_component(install_leaf "${TOOLCHAIN_ROOT}" NAME)
get_filename_component(install_parent "${TOOLCHAIN_ROOT}" DIRECTORY)
get_filename_component(install_root "${install_parent}" DIRECTORY)
if(NOT install_leaf MATCHES "^(darwin-arm64|linux-x64|linux-arm64)-15[.]2[.]1-1[.]1$" OR
   NOT install_parent STREQUAL "${install_root}/arm-none-eabi")
  witness_fail("locked-toolchain-path")
endif()
set(toolchain_host "${CMAKE_MATCH_1}")
# The archive layout is assumed to hold nm and objdump beside the compiler
# on every host (verified on darwin-arm64 only); name a missing tool.
set(toolchain_nm "${TOOLCHAIN_ROOT}/bin/arm-none-eabi-nm")
set(toolchain_objdump "${TOOLCHAIN_ROOT}/bin/arm-none-eabi-objdump")
if(NOT EXISTS "${toolchain_nm}" OR IS_DIRECTORY "${toolchain_nm}")
  witness_fail("locked-toolchain-tool-missing: nm")
endif()
if(NOT EXISTS "${toolchain_objdump}" OR IS_DIRECTORY "${toolchain_objdump}")
  witness_fail("locked-toolchain-tool-missing: objdump")
endif()
witness_timeout(witness_t20 20)
execute_process(
  COMMAND sh "${repo}/scripts/fetch-toolchain.sh" --check --host "${toolchain_host}"
    --root "${install_root}" --lock "${repo}/${toolchain_lock}"
  RESULT_VARIABLE result OUTPUT_VARIABLE toolchain_output ERROR_VARIABLE error TIMEOUT ${witness_t20})
if(NOT "${result}" STREQUAL "0" OR NOT toolchain_output MATCHES
   "^toolchain-check PASSED host=${toolchain_host} release=${toolchain_release} archive_sha256=([0-9a-f]+)\n")
  witness_fail("locked-toolchain-check-failed: ${error}")
endif()
set(archive_sha "${CMAKE_MATCH_1}")
message(STATUS "rkanoid-witness: toolchain_host=${toolchain_host} toolchain_release=${toolchain_release} toolchain_archive_sha256=${archive_sha}")

find_program(PATCH_EXECUTABLE patch)
find_program(MAKE_EXECUTABLE make)
foreach(program IN ITEMS PATCH_EXECUTABLE MAKE_EXECUTABLE)
  if("${${program}}" STREQUAL "" OR "${${program}}" MATCHES "-NOTFOUND$")
    witness_fail("required-build-tool-missing: ${program}")
  endif()
endforeach()

set(patch_file "${repo}/${patch_path}")
if(NOT EXISTS "${patch_file}" OR IS_DIRECTORY "${patch_file}")
  witness_fail("fast-start-patch-missing")
endif()
file(SHA256 "${patch_file}" actual_patch_sha)
if(NOT actual_patch_sha STREQUAL patch_sha)
  witness_fail("fast-start-patch-digest-mismatch: ${actual_patch_sha}")
endif()

list(REMOVE_ITEM checks_remaining toolchain)
set(stage source)
set(scratch "${_GBL_RKANOID_WORKER_DIR}")
set(source_dir "${scratch}/source/${source_scope}")
set(rom "${scratch}/${artifact_path}")
witness_timeout(witness_t60 60)
execute_process(
  COMMAND "${PYTHON_EXECUTABLE}" -I "${CMAKE_CURRENT_LIST_DIR}/rkanoid_import.py"
    "${repo}/${source_lock}" "${source_lock_sha}" "${source_url}" "${source_commit}"
    "${source_scope}" "${scratch}/source"
  RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE source_receipt
  OUTPUT_STRIP_TRAILING_WHITESPACE TIMEOUT ${witness_t60})
if(NOT "${result}" STREQUAL "0" OR NOT IS_DIRECTORY "${source_dir}")
  witness_fail("pinned-source-import-failed: ${result} ${error}")
endif()
message(STATUS "rkanoid-witness: ${source_receipt}")
list(REMOVE_ITEM checks_remaining source)
set(stage patch)

execute_process(
  COMMAND "${PATCH_EXECUTABLE}" --batch --forward -p1 -i "${patch_file}"
  WORKING_DIRECTORY "${source_dir}"
  RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output)
if(NOT "${result}" STREQUAL "0")
  witness_fail("fast-start-patch-apply-failed: ${error}${output}")
endif()
message(STATUS "rkanoid-witness: patch_sha256=${actual_patch_sha}")
list(REMOVE_ITEM checks_remaining patch)
set(stage build)

foreach(make_args IN ITEMS clean check build)
  if(make_args STREQUAL "clean")
    witness_timeout(witness_t60 60)
    execute_process(
      COMMAND "${MAKE_EXECUTABLE}" "${clean_target}"
      WORKING_DIRECTORY "${source_dir}"
      RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output
      TIMEOUT ${witness_t60})
  elseif(make_args STREQUAL "check")
    witness_timeout(witness_t90 90)
    execute_process(
      COMMAND "${MAKE_EXECUTABLE}" "${check_target}"
      WORKING_DIRECTORY "${source_dir}"
      RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output
      TIMEOUT ${witness_t90})
  else()
    witness_timeout(witness_t90 90)
    execute_process(
      COMMAND "${MAKE_EXECUTABLE}"
        "DEVKITARM=${TOOLCHAIN_ROOT}"
        "CPPFLAGS=${cppflags}"
      WORKING_DIRECTORY "${source_dir}"
      RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output
      TIMEOUT ${witness_t90})
  endif()
  if(NOT "${result}" STREQUAL "0")
    witness_fail("source-${make_args}-failed: ${error}${output}")
  endif()
endforeach()

set(built_rom "${source_dir}/rkanoid-modern.bin")
set(built_elf "${source_dir}/rkanoid-modern.elf")
if(NOT EXISTS "${built_rom}" OR IS_DIRECTORY "${built_rom}")
  witness_fail("source-build-output-missing")
endif()
file(SHA256 "${built_rom}" actual_rom_sha)
if(NOT actual_rom_sha STREQUAL expected_rom_sha)
  witness_fail("source-build-digest-mismatch: ${actual_rom_sha}")
endif()
get_filename_component(rom_parent "${rom}" DIRECTORY)
file(MAKE_DIRECTORY "${rom_parent}")
execute_process(
  COMMAND "${CMAKE_COMMAND}" -E copy "${built_rom}" "${rom}"
  RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output)
if(NOT "${result}" STREQUAL "0")
  witness_fail("fixture-copy-failed: ${error}${output}")
endif()
message(STATUS "rkanoid-witness: image_sha256=${actual_rom_sha} artifact=${artifact_path} header=raw-no-standard-cartridge-header logo=unverified")
# Release packaging may ask for a retained copy of the verified image.
if(DEFINED RETAIN_ARTIFACT_DIR AND NOT "${RETAIN_ARTIFACT_DIR}" STREQUAL "")
  get_filename_component(retain_abs "${RETAIN_ARTIFACT_DIR}" ABSOLUTE)
  file(MAKE_DIRECTORY "${retain_abs}")
  execute_process(
    COMMAND "${CMAKE_COMMAND}" -E copy "${rom}" "${retain_abs}/${fixture_id}.bin"
    RESULT_VARIABLE result ERROR_VARIABLE error OUTPUT_VARIABLE output)
  if(NOT "${result}" STREQUAL "0")
    witness_fail("fixture-retain-failed: ${error}${output}")
  endif()
endif()
list(REMOVE_ITEM checks_remaining build)
set(stage derive)

# Derive the oracle addresses from the sha-checked ELF. Output text is matched
# by regexes anchored on whole lines, must match exactly once, is range-checked
# and reaches the driver only as validated arguments.
if(NOT EXISTS "${built_elf}" OR IS_DIRECTORY "${built_elf}")
  witness_fail("elf-missing")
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
witness_timeout(witness_t20 20)
execute_process(
  COMMAND "${toolchain_nm}" -S -n "${built_elf}"
  RESULT_VARIABLE result OUTPUT_VARIABLE nm_output ERROR_VARIABLE error TIMEOUT ${witness_t20})
if(NOT "${result}" STREQUAL "0")
  witness_fail("nm-failed: ${error}")
endif()
string(REPLACE "\r" "" nm_output "${nm_output}")
string(REGEX MATCHALL "(^|\n)${h8} ${h8} [Bb] gBlocks(\n|$)" blocks_rows "${nm_output}")
list(LENGTH blocks_rows blocks_row_count)
if(NOT blocks_row_count EQUAL 1)
  witness_fail("gblocks-symbol-rows: ${blocks_row_count}")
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
  witness_fail("gblocks-range: address=0x${blocks_address_hex} size=0x${blocks_size_hex}")
endif()
math(EXPR blocks_total_expected "${blocks_size_value} / ${WITNESS_BLOCK_SIZE}")
set(WITNESS_BLOCKS_EXPECTED "${blocks_total_expected}")

witness_timeout(witness_t20 20)
execute_process(
  COMMAND "${toolchain_objdump}" -d --disassemble=C_Entry "${built_elf}"
  RESULT_VARIABLE result OUTPUT_VARIABLE objdump_output ERROR_VARIABLE error TIMEOUT ${witness_t20})
if(NOT "${result}" STREQUAL "0")
  witness_fail("objdump-failed: ${error}")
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
    witness_fail("call-site-rows: ${callee} ${call_row_count}")
  endif()
  string(REGEX MATCH "([0-9a-f]+):[ \t]+[0-9a-f]+[ \t]+bl" ignored "${call_rows}")
  set(call_address "${CMAKE_MATCH_1}")
  math(EXPR return_value "0x${call_address} + 4")
  if(return_value LESS rom_base OR NOT return_value LESS rom_end)
    witness_fail("return-address-range: ${callee}")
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
  witness_fail("${facts_verdict}")
endif()
message(STATUS "rkanoid-witness: facts=bound image_sha256=${actual_rom_sha}")
list(REMOVE_ITEM checks_remaining derive)
set(stage transition)

math(EXPR release_cycle "${WITNESS_PRESS_CYCLE} + ${WITNESS_HOLD_CYCLES}")
set(schedule "0:0,${WITNESS_PRESS_CYCLE}:${WITNESS_START_MASK},${release_cycle}:0")

# Run the driver once in its own process (fresh machine per run) and return the
# stdout text. Every variant shares the first epoch, sample count, derived
# addresses and facts-bound arguments; only the events text, the label and,
# for one negative control, the blocks address differ.
function(witness_run_driver out label events)
  set(addr "${blocks_address}")
  if(ARGC GREATER 3)
    set(addr "${ARGV3}")
  endif()
  witness_timeout(witness_t30 30)
  execute_process(
    COMMAND "${driver}" --rom "${rom}" --image-sha256 "${expected_rom_sha}"
      --events "${events}" --first-epoch "${WITNESS_FIRST_EPOCH}"
      --epochs "${WITNESS_EPOCHS}" --blocks-address "${addr}"
      --blocks-size "${blocks_size}" --block-size "${WITNESS_BLOCK_SIZE}"
      --bonusx-offset "${WITNESS_BONUSX_OFFSET}" --ret-menu "${ret_menu}"
      --ret-game "${ret_game}" --stack-address "${WITNESS_STACK_ADDRESS}"
      --stack-length "${WITNESS_STACK_LENGTH}" --label "${label}"
    RESULT_VARIABLE run_result OUTPUT_VARIABLE run_text ERROR_VARIABLE run_error
    TIMEOUT ${witness_t30})
  if(NOT "${run_result}" STREQUAL "0")
    witness_fail("driver-refused: ${label} ${run_result} ${run_error}")
  endif()
  string(JSON run_schema ERROR_VARIABLE schema_error GET "${run_text}" schema)
  string(JSON run_image ERROR_VARIABLE image_error GET "${run_text}" image_sha256)
  string(JSON run_stop ERROR_VARIABLE stop_error GET "${run_text}" stop)
  if(NOT schema_error STREQUAL "NOTFOUND" OR NOT image_error STREQUAL "NOTFOUND" OR
     NOT stop_error STREQUAL "NOTFOUND" OR
     NOT run_schema STREQUAL "gamebloke.rkanoid-witness-run/1" OR
     NOT run_image STREQUAL expected_rom_sha OR
     NOT run_stop STREQUAL "samples-complete")
    witness_fail("transcript-malformed: ${label}")
  endif()
  witness_check_binding(binding "${run_text}" "${expected_rom_sha}")
  if(NOT binding STREQUAL "PASS")
    witness_fail("${binding}: ${label}")
  endif()
  set(${out} "${run_text}" PARENT_SCOPE)
endfunction()

# Read one field of a transcript; the empty string and a stage failure when the
# field is absent.
function(witness_field out transcript field)
  string(JSON value ERROR_VARIABLE field_error GET "${transcript}" ${field})
  if(NOT field_error STREQUAL "NOTFOUND")
    witness_fail("transcript-malformed: ${field}")
  endif()
  set(${out} "${value}" PARENT_SCOPE)
endfunction()

# Record one guest-level negative control: the verdict must be FAIL with a
# reason matching the regex. A pass or another reason fails the gate.
function(witness_negative name verdict reason_regex)
  if(verdict STREQUAL "PASS")
    witness_fail("negative-control-unexpectedly-passed: ${name}")
  endif()
  if(NOT verdict MATCHES "^FAIL (${reason_regex})$")
    witness_fail("negative-control-wrong-reason: ${name} got '${verdict}'")
  endif()
  string(REGEX REPLACE "^FAIL " "" reason "${verdict}")
  message(STATUS "rkanoid-witness: negative_control=${name} failed-as-expected=${reason}")
endfunction()

# Press times and event lists. The release is held for 3 frames; every variant
# below changes exactly one thing against the schedule.
set(press_cycle "${WITNESS_PRESS_CYCLE}")
math(EXPR short_release_cycle "${press_cycle} + 1232")
set(jitter_cycles 3000)
math(EXPR jitter_press "${press_cycle} + ${jitter_cycles}")
math(EXPR jitter_release "${release_cycle} + ${jitter_cycles}")
math(EXPR bound_cycle "${WITNESS_BOUND_EPOCH} * ${WITNESS_FRAME_CYCLES} + ${WITNESS_SAMPLE_OFFSET}")
math(EXPR corrupted_release "${release_cycle} + 1")

# --- schedule ---------------------------------------------------------------
witness_run_driver(transcript schedule "${schedule}")
witness_evaluate_transition(verdict "${transcript}" "${WITNESS_PRESS_CYCLE}"
  "${WITNESS_BOUND_EPOCH}" "${WITNESS_MIN_STABLE}" "${WITNESS_EPOCHS}"
  "${blocks_total_expected}")
if(NOT verdict STREQUAL "PASS")
  witness_fail("${verdict}")
endif()
set(first_epoch "${verdict_FIRST_EPOCH}")
set(first_cycle "${verdict_FIRST_CYCLE}")
set(first_stable "${verdict_STABLE}")
list(REMOVE_ITEM checks_remaining transition)
set(stage controls)

message(STATUS "rkanoid-witness: label=direct state oracle")
message(STATUS "rkanoid-witness: image_sha256=${actual_rom_sha} patch_sha256=${actual_patch_sha} profile=${profile_machine}/${profile_boot}/${profile_bios}/${profile_cart} toolchain_host=${toolchain_host}")
message(STATUS "rkanoid-witness: blocks_address=${blocks_address} blocks_size=${blocks_size} ret_menu=${ret_menu} ret_game=${ret_game}")
message(STATUS "rkanoid-witness: schedule=${schedule} first_epoch=${WITNESS_FIRST_EPOCH} epochs=${WITNESS_EPOCHS} bound_epoch=${WITNESS_BOUND_EPOCH} bound_cycle=${bound_cycle} min_stable=${WITNESS_MIN_STABLE}")
message(STATUS "rkanoid-witness: first_in_game_epoch=${first_epoch} first_in_game_cycle=${first_cycle}")
message(STATUS "rkanoid-witness: stable_samples=${first_stable} ceiling=in-game entry state observed (no compatibility, playability, timing, audio, real-time, RetroArch, controller or gameplay-correctness claim)")

# --- controls A and B (D-04): MENU at every sample, same sampling ----------
set(control_a_events "0:0")
set(control_b_events "0:0,${press_cycle}:1,${release_cycle}:0")
foreach(control IN ITEMS a b)
  witness_run_driver(control_${control} "control-${control}" "${control_${control}_events}")
  witness_evaluate_control(control_verdict "${control_${control}}" "${WITNESS_EPOCHS}"
    "${blocks_total_expected}")
  if(NOT control_verdict STREQUAL "PASS")
    witness_fail("control-${control}: ${control_verdict}")
  endif()
  witness_check_same_sampling(sampling "${transcript}" "${control_${control}}")
  if(NOT sampling STREQUAL "PASS")
    witness_fail("control-${control}: ${sampling}")
  endif()
  message(STATUS "rkanoid-witness: scenario=control-${control} first_epoch=${WITNESS_FIRST_EPOCH} samples=${WITNESS_EPOCHS} menu_at_every_sample=yes verdict=PASS")
endforeach()

# --- jitter: the whole press shifted, result does not hang on one press cycle
set(jitter_events "0:0,${jitter_press}:${WITNESS_START_MASK},${jitter_release}:0")
witness_run_driver(jitter_transcript jitter "${jitter_events}")
witness_evaluate_transition(jitter_verdict "${jitter_transcript}" "${jitter_press}"
  "${WITNESS_BOUND_EPOCH}" "${WITNESS_MIN_STABLE}" "${WITNESS_EPOCHS}"
  "${blocks_total_expected}")
if(NOT jitter_verdict STREQUAL "PASS")
  witness_fail("jitter: ${jitter_verdict}")
endif()
message(STATUS "rkanoid-witness: scenario=jitter shift_cycles=${jitter_cycles} first_in_game_epoch=${jitter_verdict_FIRST_EPOCH} verdict=PASS")
list(REMOVE_ITEM checks_remaining controls)
set(stage replay)

# --- replay in a fresh process ---------------------------------------------
witness_run_driver(replay_transcript schedule "${schedule}")
if(NOT "${replay_transcript}" STREQUAL "${transcript}")
  witness_fail("replay-stdout-differs")
endif()
witness_compare_replay(replay_compare "${transcript}" "${replay_transcript}")
if(NOT replay_compare STREQUAL "PASS")
  witness_fail("${replay_compare}")
endif()
witness_evaluate_transition(replay_verdict "${replay_transcript}" "${WITNESS_PRESS_CYCLE}"
  "${WITNESS_BOUND_EPOCH}" "${WITNESS_MIN_STABLE}" "${WITNESS_EPOCHS}"
  "${blocks_total_expected}")
if(NOT replay_verdict STREQUAL "PASS")
  witness_fail("replay: ${replay_verdict}")
endif()
if(NOT replay_verdict_FIRST_EPOCH EQUAL first_epoch)
  witness_fail("replay-first-in-game-differs: epoch")
endif()
if(NOT replay_verdict_FIRST_CYCLE EQUAL first_cycle)
  witness_fail("replay-first-in-game-differs: cycle")
endif()
message(STATUS "rkanoid-witness: replay first_in_game_epoch=${replay_verdict_FIRST_EPOCH} first_in_game_cycle=${replay_verdict_FIRST_CYCLE} equal_to_first=yes")
message(STATUS "rkanoid-witness: replay=identical stdout=byte-identical fields=compared")
list(REMOVE_ITEM checks_remaining replay)
set(stage negatives)

# --- guest-level and gate-level negative controls (D-04) --------------------
math(EXPR short_bound "${first_epoch} - 1")
witness_evaluate_transition(negative_verdict "${transcript}" "${WITNESS_PRESS_CYCLE}"
  "${short_bound}" "${WITNESS_MIN_STABLE}" "${WITNESS_EPOCHS}" "${blocks_total_expected}")
witness_negative(bound-one-frame-short "${negative_verdict}" "first-in-game-after-bound:[0-9]+")

set(short_events "0:0,${press_cycle}:${WITNESS_START_MASK},${short_release_cycle}:0")
witness_run_driver(short_transcript short-press "${short_events}")
witness_evaluate_transition(negative_verdict "${short_transcript}" "${WITNESS_PRESS_CYCLE}"
  "${WITNESS_BOUND_EPOCH}" "${WITNESS_MIN_STABLE}" "${WITNESS_EPOCHS}" "${blocks_total_expected}")
witness_negative(short-press "${negative_verdict}" "no-transition-observed")

set(wrong_bit_events "0:0,${press_cycle}:16,${release_cycle}:0")
witness_run_driver(wrong_bit_transcript wrong-bit "${wrong_bit_events}")
witness_evaluate_transition(negative_verdict "${wrong_bit_transcript}" "${WITNESS_PRESS_CYCLE}"
  "${WITNESS_BOUND_EPOCH}" "${WITNESS_MIN_STABLE}" "${WITNESS_EPOCHS}" "${blocks_total_expected}")
witness_negative(wrong-bit "${negative_verdict}" "no-transition-observed")

set(corrupted_events "0:0,${press_cycle}:${WITNESS_START_MASK},${corrupted_release}:0")
witness_run_driver(corrupted_transcript corrupted-replay-input "${corrupted_events}")
witness_compare_replay(negative_verdict "${transcript}" "${corrupted_transcript}")
witness_negative(corrupted-replay-input "${negative_verdict}" "replay-mismatch: events_sha256")

# Shift up by 0x2000 when the shifted block still fits in IWRAM, otherwise
# down, so the driver never refuses the arguments (exit 2) for a layout reason.
math(EXPR shifted_end "${blocks_end_value} + 0x2000")
if(shifted_end GREATER iwram_end)
  set(shift_delta "-0x2000")
else()
  set(shift_delta "0x2000")
endif()
math(EXPR shifted_value "${blocks_address_value} + (${shift_delta})" OUTPUT_FORMAT HEXADECIMAL)
math(EXPR shifted_end "${shifted_value} + ${blocks_size_value}")
if(shifted_value LESS iwram_base OR shifted_end GREATER iwram_end)
  witness_fail("negative-control-address-out-of-range: wrong-state-address")
endif()
witness_hex_pad("${shifted_value}" shifted_address)
witness_run_driver(shifted_transcript wrong-state-address "${schedule}" "${shifted_address}")
witness_evaluate_transition(negative_verdict "${shifted_transcript}" "${WITNESS_PRESS_CYCLE}"
  "${WITNESS_BOUND_EPOCH}" "${WITNESS_MIN_STABLE}" "${WITNESS_EPOCHS}" "${blocks_total_expected}")
witness_negative(wrong-state-address "${negative_verdict}" "anomalous-sample:[0-9]+")

# One flipped image byte: the driver must refuse on the pinned digest.
set(bad_rom "${scratch}/corrupted-image.bin")
execute_process(
  COMMAND "${PYTHON_EXECUTABLE}" -I -c
    "import sys; d = bytearray(open(sys.argv[1], 'rb').read()); d[256] ^= 1; open(sys.argv[2], 'wb').write(d)"
    "${rom}" "${bad_rom}"
  RESULT_VARIABLE result ERROR_VARIABLE error)
if(NOT "${result}" STREQUAL "0" OR NOT EXISTS "${bad_rom}")
  witness_fail("corrupted-image-scratch-failed: ${error}")
endif()
witness_timeout(witness_t30 30)
execute_process(
  COMMAND "${driver}" --rom "${bad_rom}" --image-sha256 "${expected_rom_sha}"
    --events "${schedule}" --first-epoch "${WITNESS_FIRST_EPOCH}"
    --epochs "${WITNESS_EPOCHS}" --blocks-address "${blocks_address}"
    --blocks-size "${blocks_size}" --block-size "${WITNESS_BLOCK_SIZE}"
    --bonusx-offset "${WITNESS_BONUSX_OFFSET}" --ret-menu "${ret_menu}"
    --ret-game "${ret_game}" --stack-address "${WITNESS_STACK_ADDRESS}"
    --stack-length "${WITNESS_STACK_LENGTH}" --label corrupted-image
  RESULT_VARIABLE result OUTPUT_VARIABLE bad_output ERROR_VARIABLE bad_error TIMEOUT ${witness_t30})
if("${result}" STREQUAL "0")
  witness_fail("negative-control-unexpectedly-passed: corrupted-image")
endif()
if(NOT "${result}" STREQUAL "1" OR NOT bad_error MATCHES "image-sha-mismatch" OR
   NOT "${bad_output}" STREQUAL "")
  witness_fail("negative-control-wrong-reason: corrupted-image exit=${result} '${bad_error}'")
endif()
message(STATUS "rkanoid-witness: negative_control=corrupted-image failed-as-expected=image-sha-mismatch")
file(REMOVE "${bad_rom}")
list(REMOVE_ITEM checks_remaining negatives)
set(stage receipt)

# --- local receipt: plain text key=value under the ignored build directory ---
# Nothing run-derived is committed (D-05); the receipt stays local.
set(receipt_dir "${BIN}/witness")
set(receipt_file "${receipt_dir}/rkanoid-witness-receipt.txt")
file(MAKE_DIRECTORY "${receipt_dir}")
set(receipt "label=direct state oracle\n")
string(APPEND receipt "ceiling=in-game entry state observed (no compatibility, playability, timing, audio, real-time, RetroArch, controller or gameplay-correctness claim)\n")
string(APPEND receipt "image_sha256=${actual_rom_sha}\npatch_sha256=${actual_patch_sha}\n")
string(APPEND receipt "profile=${profile_machine}/${profile_boot}/${profile_bios}/${profile_cart}\n")
string(APPEND receipt "toolchain_host=${toolchain_host}\n")
cmake_host_system_information(RESULT host_platform QUERY OS_PLATFORM)
string(APPEND receipt "host=${CMAKE_HOST_SYSTEM_NAME}/${host_platform}\n")
string(APPEND receipt "schedule=${schedule}\n")
string(APPEND receipt "bound_epoch=${WITNESS_BOUND_EPOCH}\nbound_cycle=${bound_cycle}\n")
string(APPEND receipt "first_in_game_epoch=${first_epoch}\nfirst_in_game_cycle=${first_cycle}\n")
foreach(variant IN ITEMS transcript control_a control_b jitter_transcript replay_transcript
    short_transcript wrong_bit_transcript corrupted_transcript shifted_transcript)
  witness_field(variant_events_sha "${${variant}}" events_sha256)
  string(JSON variant_count LENGTH "${${variant}}" samples)
  math(EXPR variant_last "${variant_count} - 1")
  string(JSON variant_frame GET "${${variant}}" samples ${variant_last} frame_sha256)
  string(APPEND receipt "${variant}_events_sha256=${variant_events_sha}\n")
  string(APPEND receipt "${variant}_frame_sha256_last=${variant_frame}\n")
endforeach()
string(APPEND receipt "replay=identical\n")
file(WRITE "${receipt_file}" "${receipt}")
message(STATUS "rkanoid-witness: receipt=written path=witness/rkanoid-witness-receipt.txt replay=identical")
list(REMOVE_ITEM checks_remaining receipt)
list(JOIN checks_remaining "," not_run)
message(STATUS "rkanoid-witness: witness_passes=1 stage=complete checks_not_run=${not_run}")
