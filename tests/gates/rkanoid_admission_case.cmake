cmake_minimum_required(VERSION 3.25)

foreach(var IN ITEMS SRC BIN)
  if(NOT DEFINED ${var} OR "${${var}}" STREQUAL "")
    message(FATAL_ERROR "rkanoid-admission-controls: -D${var}= is required")
  endif()
endforeach()

# Keep cleanup outside the worker so assertion failures also remove its files.
if(NOT DEFINED WORK)
  string(RANDOM LENGTH 24 token)
  set(dir "${BIN}/rkanoid-admission-${token}")
  execute_process(COMMAND "${CMAKE_COMMAND}" "-DSRC=${SRC}" "-DBIN=${BIN}"
    "-DWORK=${dir}" "-DBYPASS_ADMISSION=${BYPASS_ADMISSION}" -P "${CMAKE_CURRENT_LIST_FILE}"
    RESULT_VARIABLE rc OUTPUT_VARIABLE output ERROR_VARIABLE error TIMEOUT 30)
  file(REMOVE_RECURSE "${dir}")
  if(NOT "${rc}" STREQUAL "0")
    message(FATAL_ERROR "rkanoid-admission-controls: ${output}${error}")
  endif()
  message(STATUS "${output}")
  return()
endif()

include("${SRC}/tests/gates/json_mutate.cmake")

set(repo "${WORK}/copy")
set(bin "${WORK}/bin")
set(log "${WORK}/invocations")
set(gate "${repo}/tests/gates/homebrew_rkanoid.cmake")
set(manifest "${SRC}/tests/fixtures/manifest.json")
set(mutation "${WORK}/modified.json")
set(notice "tests/fixtures/rkanoid-homebrew-NOTICE.md")
set(license "tests/fixtures/rkanoid-MIT-LICENSE.txt")
set(source_lock "tests/fixtures/rkanoid-modern-source.lock")
file(MAKE_DIRECTORY "${bin}" "${repo}/tests/gates" "${repo}/tests/fixtures"
  "${repo}/scripts" "${repo}/toolchain")
foreach(path IN ITEMS tests/gates/homebrew_rkanoid.cmake tests/gates/rkanoid_admission_row.py
    tests/gates/rkanoid_supervise.py
    tests/fixtures/rkanoid-fast-boot.patch "${notice}" "${license}" "${source_lock}"
    scripts/fetch-toolchain.sh toolchain/arm-none-eabi.lock)
  file(COPY_FILE "${SRC}/${path}" "${repo}/${path}")
endforeach()

function(executable path content)
  file(WRITE "${path}" "${content}")
  file(CHMOD "${path}" PERMISSIONS OWNER_READ OWNER_WRITE OWNER_EXECUTE)
endfunction()
foreach(tool IN ITEMS patch make gamebloke-run)
  executable("${bin}/${tool}" "#!/bin/sh\nprintf '%s %s\\n' '${tool}' \"$*\" >> \"$GBL_RKANOID_SENTINELS\"\nexit 73\n")
endforeach()
file(WRITE "${repo}/tests/gates/rkanoid_import.py" [=[import os
from pathlib import Path
import subprocess
import sys

log = Path(os.environ["GBL_RKANOID_SENTINELS"])
mode = os.environ["GBL_RKANOID_CONTROL"]
with log.open("a") as calls:
    calls.write("source-import\n")
if not mode:
    sys.exit(73)
if mode == "worker-timeout":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
    with log.open("a") as calls:
        calls.write(f"source-stalled child={child.pid}\n")
    child.wait()
scope, dest = sys.argv[-2:]
(Path(dest) / scope).mkdir(parents=True)
print(f"source_commit={sys.argv[-3]}")
]=])

execute_process(COMMAND uname -m OUTPUT_VARIABLE arch OUTPUT_STRIP_TRAILING_WHITESPACE
  COMMAND_ERROR_IS_FATAL ANY)
if(CMAKE_HOST_SYSTEM_NAME STREQUAL "Darwin" AND arch MATCHES "^(arm64|aarch64)$")
  set(host darwin-arm64)
elseif(CMAKE_HOST_SYSTEM_NAME STREQUAL "Linux" AND arch MATCHES "^(x86_64|amd64)$")
  set(host linux-x64)
elseif(CMAKE_HOST_SYSTEM_NAME STREQUAL "Linux" AND arch MATCHES "^(arm64|aarch64)$")
  set(host linux-arm64)
else()
  message(FATAL_ERROR "rkanoid-admission-controls: unsupported host")
endif()
set(release "15.2.1-1.1")
set(toolchain "${WORK}/toolchains/arm-none-eabi/${host}-${release}")
file(MAKE_DIRECTORY "${toolchain}/bin")
file(STRINGS "${repo}/toolchain/arm-none-eabi.lock" row REGEX "^${host} ")
separate_arguments(lock_row UNIX_COMMAND "${row}")
list(GET lock_row 1 archive_bytes)
list(GET lock_row 2 archive_sha)
list(GET lock_row 5 archive_root)
file(WRITE "${toolchain}/install.json"
  "{\"host\": \"${host}\", \"release\": \"${release}\", \"archive_bytes\": ${archive_bytes}, \"archive_sha256\": \"${archive_sha}\", \"archive_root\": \"${archive_root}\"}\n")
foreach(tool IN ITEMS as readelf gcc)
  executable("${toolchain}/bin/arm-none-eabi-${tool}" "#!/bin/sh\nprintf '%s %s\\n' '${tool}' \"$*\" >> \"$GBL_RKANOID_SENTINELS\"\nprintf 'control stub 15.2.1\\n'\n")
endforeach()

function(run_gate manifest_path)
  file(REMOVE "${log}")
  execute_process(COMMAND "${CMAKE_COMMAND}" -E env "GBL_RKANOID_SENTINELS=${log}"
    "GBL_RKANOID_CONTROL=${ARGN}"
    "${CMAKE_COMMAND}" "-DBIN=${bin}" "-DMANIFEST=${manifest_path}"
    "-DTOOLCHAIN_ROOT=${toolchain}"
    "-DPATCH_EXECUTABLE=${bin}/patch" "-DMAKE_EXECUTABLE=${bin}/make" -P "${gate}"
    RESULT_VARIABLE status OUTPUT_VARIABLE output ERROR_VARIABLE error TIMEOUT 10)
  set(rc "${status}" PARENT_SCOPE)
  set(observed "${output}${error}" PARENT_SCOPE)
endfunction()

function(expect_refusal label path reason)
  run_gate("${path}")
  if(EXISTS "${log}")
    file(READ "${log}" invocations)
    if(invocations MATCHES "(^|\n)source-import\n")
      message(FATAL_ERROR "rkanoid-admission-controls: ${label} reached source import before admission refusal")
    endif()
    message(FATAL_ERROR "rkanoid-admission-controls: ${label} started a fixture command: ${invocations}")
  endif()
  file(GLOB outputs "${bin}/homebrew-rkanoid-*" "${bin}/generated/fixtures/*")
  string(REGEX REPLACE "[\r\n\t ]+" " " normalized "${observed}")
  string(FIND "${normalized}" "homebrew-rkanoid: admission: ${reason} Call Stack" refusal)
  if(NOT "${rc}" STREQUAL "1" OR outputs OR refusal LESS 0 OR
     NOT observed MATCHES "route_passes=0 stage=admission checks_not_run=toolchain,source,patch,build,right,right-repeat,no-right,replay-comparison,changed-input-comparison" OR
     observed MATCHES "admission=passed")
    message(FATAL_ERROR "rkanoid-admission-controls: ${label} expected '${reason}', observed: ${observed}")
  endif()
  message(STATUS "rkanoid-admission-controls: ${label} refused before fixture commands")
endfunction()

find_program(PYTHON_EXECUTABLE python3 REQUIRED)
execute_process(COMMAND "${PYTHON_EXECUTABLE}" -I "${repo}/tests/gates/rkanoid_admission_row.py"
  "${manifest}" OUTPUT_VARIABLE row OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)
set(one_row "{\"schema\":\"gamebloke.manifest/1\",\"fixtures\":[${row}]}")

function(set_row label value reason)
  file(WRITE "${mutation}" "${one_row}")
  gbl_json_mutate_set("${mutation}" "${value}" fixtures 0 ${ARGN})
  expect_refusal("${label}" "${mutation}" "${reason}")
endfunction()

function(field_mismatch value)
  list(JOIN ARGN "." field)
  set_row("${field}" "${value}" "field-mismatch: ${field}" ${ARGN})
endfunction()

function(field_missing)
  list(JOIN ARGN "." field)
  file(WRITE "${mutation}" "${one_row}")
  gbl_json_mutate_remove("${mutation}" fixtures 0 ${ARGN})
  expect_refusal("${field}-omitted" "${mutation}" "field-type-or-missing: ${field}")
endfunction()

if(BYPASS_ADMISSION)
  gbl_text_mutate("${gate}" "\nadmit_manifest()\n" "\n# mutation: skip admission\n")
  field_mismatch([["https://example.invalid"]] source url)
  message(FATAL_ERROR "rkanoid-admission-controls: bypass escaped the sentinel assertion")
endif()

run_gate("${manifest}")
set(expected_calls "as --version\nreadelf --version\ngcc --version\nsource-import\n")
set(actual_calls "")
if(EXISTS "${log}")
  file(READ "${log}" actual_calls)
endif()
if(NOT "${rc}" STREQUAL "1" OR NOT actual_calls STREQUAL expected_calls OR
   NOT observed MATCHES "admission=passed" OR NOT observed MATCHES "source: pinned-source-import-failed: 73" OR
   NOT observed MATCHES "route_passes=0 stage=source")
  message(FATAL_ERROR "rkanoid-admission-controls: canonical fixture did not reach the source importer sentinel: ${observed}${actual_calls}")
endif()
message(STATUS "rkanoid-admission-controls: canonical manifest reached the offline source importer sentinel")

expect_refusal(missing-manifest "${WORK}/missing.json" manifest-missing)
foreach(case IN ITEMS fixture-id-missing fixture-id-duplicate manifest-malformed
    manifest-schema fixtures-type duplicate-key invalid-json-constant)
  if(case STREQUAL "fixture-id-missing")
    set(document [[{"schema":"gamebloke.manifest/1","fixtures":[]}]])
  elseif(case STREQUAL "fixture-id-duplicate")
    set(document "{\"schema\":\"gamebloke.manifest/1\",\"fixtures\":[${row},${row}]}")
  elseif(case STREQUAL "manifest-malformed")
    set(document [[{"schema":]])
  elseif(case STREQUAL "manifest-schema")
    string(REPLACE "gamebloke.manifest/1" "gamebloke.manifest/2" document "${one_row}")
  elseif(case STREQUAL "fixtures-type")
    set(document [[{"schema":"gamebloke.manifest/1","fixtures":{}}]])
  elseif(case STREQUAL "duplicate-key")
    set(document "{\"schema\":\"wrong\",\"schema\":\"gamebloke.manifest/1\",\"fixtures\":[${row}]}")
  else()
    set(document "{\"schema\":\"gamebloke.manifest/1\",\"fixtures\":[${row}],\"constant\":NaN}")
  endif()
  file(WRITE "${mutation}" "${document}")
  expect_refusal("${case}" "${mutation}" "${case}")
endforeach()

set_row(wrong-type 42 "field-type-or-missing: source.commit" source commit)
string(REPLACE "https://github.com/benoror/gbadev\"" "https://github.com/benoror/gbadev\\u0000wrong\""
  nul_row "${one_row}")
if(nul_row STREQUAL one_row)
  message(FATAL_ERROR "rkanoid-admission-controls: source URL NUL control did not mutate the row")
endif()
file(WRITE "${mutation}" "${nul_row}")
expect_refusal(embedded-nul "${mutation}" manifest-malformed)
field_mismatch([["url"]] source kind)
field_mismatch([["https://example.invalid"]] source url)
field_mismatch([["0123456789abcdef0123456789abcdef01234567"]] source commit)
field_mismatch([["xPack other-toolchain"]] build toolchain identity)
field_missing(build toolchain sha256)
set_row(toolchain-archive-not-null [["0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123"]]
  "field-type-or-missing: build.toolchain.sha256" build toolchain sha256)
field_mismatch([["generated/fixtures/another-image.bin"]] build artifact path)
field_mismatch([["0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123"]] build artifact sha256)
field_mismatch([["BSD-2-Clause"]] license spdx)
field_mismatch([["no"]] license redistributable)
set_row(notice-path [["tests/fixtures/other-NOTICE.md"]] "field-mismatch: license.notices" license notices 0)
set_row(license-path [["tests/fixtures/other-LICENSE.txt"]] "field-mismatch: license.notices" license notices 1)
field_mismatch("[\"${notice}\"]" license notices)
field_mismatch([["real"]] bios_requirement)
field_mismatch([["project-authored"]] expected provenance_class)
field_missing(expected dispute)
set_row(dispute-not-null [["disp-dma-latch"]] "field-type-or-missing: expected.dispute" expected dispute)
field_mismatch([[ ["public-ci"] ]] permitted_use)
field_mismatch([[ ["local-only"] ]] permitted_use)
field_mismatch([[ ["public-ci","local-only","redistribution"] ]] permitted_use)
field_mismatch([[ ["public-ci","public-ci"] ]] permitted_use)

# Work on the JSON string literal, preserving its quoting and the rest of the row.
function(recipe_mismatch label before after)
  string(JSON recipe GET "${row}" build recipe)
  string(REPLACE "${before}" "${after}" changed "${recipe}")
  if(changed STREQUAL recipe)
    message(FATAL_ERROR "rkanoid-admission-controls: ${label} did not mutate build.recipe")
  endif()
  string(REPLACE "\\" "\\\\" escaped "${changed}")
  string(REPLACE "\"" "\\\"" escaped "${escaped}")
  set_row("recipe-${label}" "\"${escaped}\"" "field-mismatch: build.recipe" build recipe)
endfunction()
recipe_mismatch(scope "@rkanoid/current-modern" "@rkanoid/archival")
recipe_mismatch(source-lock-path "rkanoid-modern-source.lock" "different-source.lock")
recipe_mismatch(source-lock-sha "0a9af9e29254d100338050d0eb5a98c597d004c88e0d7a806a10143dbb5a8403"
  "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123")
recipe_mismatch(patch-path "rkanoid-fast-boot.patch" "different.patch")
recipe_mismatch(patch-sha "dab456eb1e2c3e781c183ed5481dc21db53aebc3197abdab208fa9b99a4bc701"
  "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123")
recipe_mismatch(clean "make clean" "make all")
recipe_mismatch(check "make check" "make test")
recipe_mismatch(compiler-root "<locked-host-toolchain-root>" "<unversioned>")
recipe_mismatch(build-command "make DEVKITARM=" "gmake DEVKITARM=")
recipe_mismatch(flags "GBL_TEST_FAST_BOOT=1" "GBL_TEST_FAST_BOOT=0")
recipe_mismatch(raw-image "raw direct-start image" "standard cartridge image")
recipe_mismatch(machine "profile=agb/" "profile=other/")
recipe_mismatch(boot "/direct-start/" "/bios-start/")
recipe_mismatch(bios "/none/" "/real/")
recipe_mismatch(cart "/rom-only" "/rom-save")
recipe_mismatch(save "save=none" "save=sram")
recipe_mismatch(peripherals "peripherals=none" "peripherals=rtc")

foreach(path IN ITEMS "${notice}" "${license}")
  file(REMOVE "${repo}/${path}")
  expect_refusal("missing-${path}" "${manifest}" "license-notice-missing: ${path}")
  file(COPY_FILE "${SRC}/${path}" "${repo}/${path}")
endforeach()
file(APPEND "${repo}/${license}" "\ncontrol changes the bundled license bytes\n")
expect_refusal(altered-license "${manifest}" license-digest-mismatch)
file(COPY_FILE "${SRC}/${license}" "${repo}/${license}")
file(REMOVE "${repo}/${source_lock}")
expect_refusal(missing-source-lock "${manifest}" source-lock-missing)
file(COPY_FILE "${SRC}/${source_lock}" "${repo}/${source_lock}")
file(APPEND "${repo}/${source_lock}" "\n")
expect_refusal(altered-source-lock "${manifest}" source-lock-digest-mismatch)
file(COPY_FILE "${SRC}/${source_lock}" "${repo}/${source_lock}")
execute_process(COMMAND "${PYTHON_EXECUTABLE}" -B -I "${SRC}/tests/gates/rkanoid_source_case.py"
  "${WORK}" COMMAND_ERROR_IS_FATAL ANY TIMEOUT 10)

# Exercise the real route assertions with a synthetic fixture and runner.
# Replace only the image pin in the disposable gate and its manifest.
file(WRITE "${bin}/stub-image" "rkanoid control image")
file(SHA256 "${bin}/stub-image" stub_image_sha)
string(JSON image_sha GET "${row}" build artifact sha256)
gbl_text_mutate("${gate}" "${image_sha}" "${stub_image_sha}")
file(WRITE "${mutation}" "${one_row}")
gbl_json_mutate_set("${mutation}" "\"${stub_image_sha}\"" fixtures 0 build artifact sha256)

executable("${bin}/patch" [=[#!/bin/sh
printf 'patch %s\n' "$*" >> "$GBL_RKANOID_SENTINELS"
]=])
executable("${bin}/make" [=[#!/bin/sh
printf 'make %s\n' "$*" >> "$GBL_RKANOID_SENTINELS"
cp "$(dirname "$0")/stub-image" rkanoid-modern.bin
]=])
executable("${bin}/gamebloke-run" [=[#!/usr/bin/env python3
import hashlib
import json
import os
from pathlib import Path
import sys

args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
input_text = Path(args["--input-script"]).read_text()
right = "4000000 16\n" in input_text
frame = bytes([1 if right else 2, 0]) * 38400
Path(args["--video-output"]).write_bytes(frame)
sha = hashlib.sha256(frame).hexdigest()
rom_sha = hashlib.sha256(Path(args["--rom"]).read_bytes()).hexdigest()
mode = os.environ["GBL_RKANOID_CONTROL"]
fixture_ran = "ON" if mode == "fixture-ran-string" else True
video_emitted = "ON" if mode == "video-emitted-string" else True
epoch = 20 if mode == "earlier-frame" and not right else 21
sample_cycle = epoch * 280896
cycles = 5996200 if mode == "early-stop" and not right else (6096199 if right else 6096200)
with open(os.environ["GBL_RKANOID_SENTINELS"], "a") as calls:
    calls.write(f"runner {Path(args['--video-output']).stem} epoch={epoch} cycles={cycles}\n")
print(json.dumps({
    "status": "TIMEOUT", "reason": "cycle-budget", "semantic": {"state": "absent"},
    "fixture": {"id": args["--fixture"], "ran": fixture_ran, "rom_sha256": rom_sha},
    "claim": {
        "machine": "agb", "boot": "direct-start", "bios_provider": "none",
        "cart": {"kind": "rom-only", "rom_sha256": rom_sha},
        "input_timeline": {
            "kind": "script",
            "sha256": ("94722ab4d5bbddda0b8a87cd4998a686bb34cba4281d35f4e4b07f0556026a08"
                       if right else "8971d49e3fe89cd1014434f9e7e8a4d564bccc63f16887e3c161631d52ee5f15"),
        },
    },
    "time": {"cycles": str(cycles), "budget_cycles": args["--cycles"]},
    "phase8": {"keypad": {"applied_events": 7 if right else 5, "pending_events": 0, "keyinput": 1023}},
    "phase10": {"profile_version": 16, "frame": {
        "state": "valid", "byte_length": len(frame), "epoch": str(epoch),
        "sample_cycle": str(sample_cycle), "completion_cycle": str(sample_cycle + 197120),
    }},
    "raw_video": {"emitted": video_emitted, "byte_length": len(frame), "sha256": sha},
}))
sys.exit(1)
]=])

# The gate ends with a Phase 35 benchmark stage that needs the real phase35_rkanoid
# driver. This synthetic bin has none, and that stage has its own gate, so end the
# disposable copy once the frame assertions above it have passed.
gbl_text_mutate("${gate}" "set(stage phase35-benchmark)\n" [=[set(stage phase35-benchmark)
list(REMOVE_ITEM checks_remaining phase35-benchmark)
message(STATUS "homebrew-rkanoid: route_passes=1 stage=complete ceiling=patched-input-to-video-replay checks_not_run=")
return()
]=])
run_gate("${mutation}" matching-frame)
if(NOT rc STREQUAL "0" OR NOT observed MATCHES "route_passes=1 stage=complete")
  message(FATAL_ERROR "rkanoid-admission-controls: matching frame control failed: ${observed}")
endif()
foreach(mode IN ITEMS fixture-ran-string video-emitted-string)
  run_gate("${mutation}" "${mode}")
  if(mode STREQUAL "fixture-ran-string")
    set(expected_refusal "fixture.ran")
  else()
    set(expected_refusal "raw_video.emitted")
  endif()
  string(FIND "${observed}" "${expected_refusal}" named_refusal)
  string(FIND "${observed}" "got STRING" wrong_type)
  string(FIND "${observed}"
    "route_passes=0 stage=right checks_not_run=right-repeat,no-right,replay-comparison,changed-input-comparison"
    route_refusal)
  string(FIND "${observed}" "route_passes=1" route_pass)
  if(NOT rc STREQUAL "1" OR
     named_refusal LESS 0 OR wrong_type LESS 0 OR
     route_refusal LESS 0 OR route_pass GREATER_EQUAL 0)
    message(FATAL_ERROR "rkanoid-admission-controls: ${mode} was not refused (rc=${rc}, named=${named_refusal}, type=${wrong_type}, route=${route_refusal}, pass=${route_pass}): ${observed}")
  endif()
  message(STATUS "rkanoid-admission-controls: ${mode} refused at the named boolean field")
endforeach()

foreach(mode IN ITEMS earlier-frame early-stop)
  run_gate("${mutation}" "${mode}")
  file(READ "${log}" invocations)
  if(mode STREQUAL "earlier-frame")
    set(expected_call "runner no-right epoch=20 cycles=6096200")
    set(expected_refusal "no-right frame-boundary-mismatch")
  else()
    set(expected_call "runner no-right epoch=21 cycles=5996200")
    set(expected_refusal "no-right stop-boundary-mismatch")
  endif()
  if(NOT rc STREQUAL "1" OR NOT invocations MATCHES "${expected_call}" OR
     NOT observed MATCHES "route_passes=0 stage=no-right checks_not_run=replay-comparison,changed-input-comparison" OR
     NOT observed MATCHES "${expected_refusal}" OR observed MATCHES "route_passes=1")
    message(FATAL_ERROR "rkanoid-admission-controls: ${mode} was not refused: ${observed}")
  endif()
  message(STATUS "rkanoid-admission-controls: ${mode} refused before frame comparison")
endforeach()

gbl_text_mutate("${gate}" "set(worker_timeout 150)" "set(worker_timeout 1.5)")
run_gate("${mutation}" worker-timeout)
file(READ "${log}" invocations)
file(GLOB leftovers "${bin}/homebrew-rkanoid-*")
if(NOT rc STREQUAL "1" OR NOT invocations MATCHES "source-stalled child=([0-9]+)" OR
   invocations MATCHES "patch |make |runner " OR leftovers OR
   NOT observed MATCHES "route_passes=0 stage=worker checks_not_run=unknown-after-worker-timeout" OR
   NOT observed MATCHES "worker: worker-timeout" OR observed MATCHES "route_passes=1")
  message(FATAL_ERROR "rkanoid-admission-controls: worker timeout did not stop and clean up: ${observed}${invocations}${leftovers}")
endif()
string(REGEX MATCH "source-stalled child=([0-9]+)" ignored "${invocations}")
execute_process(COMMAND ps -o stat= -p "${CMAKE_MATCH_1}"
  OUTPUT_VARIABLE child_state ERROR_QUIET OUTPUT_STRIP_TRAILING_WHITESPACE)
if(NOT child_state STREQUAL "" AND NOT child_state MATCHES "^[ \t]*Z")
  message(FATAL_ERROR "rkanoid-admission-controls: source timeout left a live child: ${child_state}")
endif()
message(STATUS "rkanoid-admission-controls: worker timeout stopped source import and removed scratch")
execute_process(COMMAND "${PYTHON_EXECUTABLE}" -B -I "${SRC}/tests/gates/rkanoid_supervise_case.py"
  "${SRC}/tests/gates/rkanoid_supervise.py" "${WORK}" COMMAND_ERROR_IS_FATAL ANY TIMEOUT 20)
message(STATUS "rkanoid-admission-controls: pass")
