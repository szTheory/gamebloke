cmake_minimum_required(VERSION 3.25)

# deck.es-de.snippet: validates the tracked ES-DE custom-system snippet and the
# Steam Deck section of the first-use guide, then proves the validators reject
# five mutations with distinct reasons.
#
#   cmake -DSRC=<source dir> -DBIN=<build dir> -P tests/gates/es_de_snippet.cmake
#
# The positive files are the real tracked documents. Every control is written
# under ${BIN}/es-de-snippet-control; the gate writes nowhere else and needs no
# build, network, or host state.

foreach(required IN ITEMS SRC BIN)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "es-de-snippet: usage: -D${required}= is required")
  endif()
endforeach()
get_filename_component(SRC "${SRC}" ABSOLUTE)
get_filename_component(BIN "${BIN}" ABSOLUTE)

set(snippet_path "${SRC}/docs/es-de-gamebloke-es_systems.xml")
set(guide_path "${SRC}/docs/retroarch-first-use.md")
set(control_dir "${BIN}/es-de-snippet-control")

# gbl_require(<content> <token> <reason> <missing-var>)
# Records the first missing token's reason; later failures do not overwrite it.
function(gbl_require content token reason missing_var)
  string(FIND "${content}" "${token}" offset)
  if(offset EQUAL -1)
    if("${${missing_var}}" STREQUAL "")
      set(${missing_var} "${reason}" PARENT_SCOPE)
    endif()
  endif()
endfunction()

# validate_snippet(<path> <ok-var> <reason-var>)
function(validate_snippet path ok_var reason_var)
  if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
    set(${ok_var} FALSE PARENT_SCOPE)
    set(${reason_var} "missing-snippet-file" PARENT_SCOPE)
    return()
  endif()
  file(READ "${path}" content)
  set(missing "")

  gbl_require("${content}" "<systemList>" "missing-system-list" missing)
  string(REGEX MATCHALL "<system>" open_tags "${content}")
  string(REGEX MATCHALL "</system>" close_tags "${content}")
  list(LENGTH open_tags open_count)
  list(LENGTH close_tags close_count)
  if(NOT open_count EQUAL 1 OR NOT close_count EQUAL 1)
    if("${missing}" STREQUAL "")
      set(missing "missing-system-block")
    endif()
  endif()
  gbl_require("${content}" "<name>gba</name>" "missing-system-name" missing)
  gbl_require("${content}" "%ROMPATH%/gba" "wrong-rom-path" missing)
  gbl_require("${content}" "<extension>.gba</extension>" "missing-extension" missing)
  gbl_require("${content}" "<platform>gba</platform>" "missing-platform" missing)
  gbl_require("${content}" "<theme>gba</theme>" "missing-theme" missing)
  gbl_require("${content}" "<command label=\"RetroArch (Gamebloke)\">"
    "missing-command-label" missing)
  gbl_require("${content}" "%EMULATOR_RETROARCH%" "missing-emulator-variable" missing)
  gbl_require("${content}" "gamebloke_libretro.so" "wrong-core-name" missing)
  gbl_require("${content}" "%CORE_RETROARCH%/gamebloke_libretro.so"
    "wrong-core-variable" missing)
  gbl_require("${content}" "-L %CORE_RETROARCH%/gamebloke_libretro.so"
    "wrong-core-argument" missing)
  gbl_require("${content}" "%ROM%" "missing-rom-variable" missing)
  gbl_require("${content}"
    "%EMULATOR_RETROARCH% -L %CORE_RETROARCH%/gamebloke_libretro.so %ROM%"
    "wrong-command" missing)

  string(REGEX MATCH "<command[^>]*>([^<]*)</command>" command_match "${content}")
  if(command_match STREQUAL "")
    if("${missing}" STREQUAL "")
      set(missing "missing-command")
    endif()
  else()
    string(FIND "${CMAKE_MATCH_1}" "~" tilde_offset)
    if(NOT tilde_offset EQUAL -1 AND "${missing}" STREQUAL "")
      set(missing "tilde-in-command")
    endif()
  endif()

  if("${missing}" STREQUAL "")
    set(${ok_var} TRUE PARENT_SCOPE)
    set(${reason_var} "" PARENT_SCOPE)
  else()
    set(${ok_var} FALSE PARENT_SCOPE)
    set(${reason_var} "${missing}" PARENT_SCOPE)
  endif()
endfunction()

# validate_guide(<path> <ok-var> <reason-var>)
function(validate_guide path ok_var reason_var)
  if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}")
    set(${ok_var} FALSE PARENT_SCOPE)
    set(${reason_var} "missing-guide-file" PARENT_SCOPE)
    return()
  endif()
  file(READ "${path}" content)
  set(missing "")

  gbl_require("${content}" "~/ES-DE/custom_systems/es_systems.xml"
    "missing-es-de-custom-systems-path" missing)
  gbl_require("${content}" "/var/lib/flatpak/exports/bin/org.libretro.RetroArch"
    "missing-system-flatpak-executable" missing)
  gbl_require("${content}" "~/.local/share/flatpak/exports/bin/org.libretro.RetroArch"
    "missing-user-flatpak-executable" missing)
  gbl_require("${content}"
    "~/.var/app/org.libretro.RetroArch/config/retroarch/cores/"
    "missing-core-directory" missing)
  gbl_require("${content}"
    "~/.var/app/org.libretro.RetroArch/config/retroarch/cores/gamebloke_libretro.so"
    "missing-core-module" missing)
  gbl_require("${content}"
    "~/.var/app/org.libretro.RetroArch/config/retroarch/cores/gamebloke_libretro.info"
    "missing-core-metadata" missing)
  gbl_require("${content}"
    "~/.var/app/org.libretro.RetroArch/config/retroarch/logs/retroarch.log"
    "missing-log-path" missing)
  gbl_require("${content}" "flatpak run org.libretro.RetroArch"
    "missing-flatpak-command" missing)
  gbl_require("${content}" "grep -F \"Gamebloke guest stopped\""
    "missing-log-verification" missing)
  gbl_require("${content}" "test -f" "missing-file-check" missing)
  gbl_require("${content}" "Gamebloke stopped:" "missing-on-screen-message" missing)
  gbl_require("${content}" "does not establish" "missing-ceiling-refusal" missing)
  gbl_require("${content}" "compatibility" "missing-ceiling-compatibility" missing)
  gbl_require("${content}" "accuracy" "missing-ceiling-accuracy" missing)
  gbl_require("${content}" "playability" "missing-ceiling-playability" missing)
  gbl_require("${content}" "real-time" "missing-ceiling-real-time" missing)
  gbl_require("${content}" "presentation" "missing-ceiling-presentation" missing)
  gbl_require("${content}" "owner Deck session" "missing-owner-session" missing)

  if("${missing}" STREQUAL "")
    set(${ok_var} TRUE PARENT_SCOPE)
    set(${reason_var} "" PARENT_SCOPE)
  else()
    set(${ok_var} FALSE PARENT_SCOPE)
    set(${reason_var} "${missing}" PARENT_SCOPE)
  endif()
endfunction()

# expect_failure(<validator> <path> <expected-reason> <label>)
function(expect_failure validator path expected label)
  cmake_language(CALL ${validator} "${path}" control_ok control_reason)
  if(control_ok)
    message(FATAL_ERROR "es-de-snippet: control ${label} passed but must fail")
  endif()
  if(NOT "${control_reason}" STREQUAL "${expected}")
    message(FATAL_ERROR
      "es-de-snippet: control ${label}: expected ${expected}; got ${control_reason}")
  endif()
endfunction()

# ---- Positive: the real tracked documents --------------------------------
validate_snippet("${snippet_path}" ok reason)
if(NOT ok)
  message(FATAL_ERROR "es-de-snippet: ${snippet_path}: ${reason}")
endif()
validate_guide("${guide_path}" ok reason)
if(NOT ok)
  message(FATAL_ERROR "es-de-snippet: ${guide_path}: ${reason}")
endif()

# ---- Negative controls ---------------------------------------------------
file(REMOVE_RECURSE "${control_dir}")
file(MAKE_DIRECTORY "${control_dir}")
file(READ "${snippet_path}" snippet)
file(READ "${guide_path}" guide)

# 1. A command with no %ROM% drops the selected image.
string(REPLACE "%ROM%" "" mutated "${snippet}")
if(mutated STREQUAL snippet)
  message(FATAL_ERROR "es-de-snippet: control setup did not remove %ROM%")
endif()
set(no_rom "${control_dir}/snippet-no-rom.xml")
file(WRITE "${no_rom}" "${mutated}")
expect_failure(validate_snippet "${no_rom}" "missing-rom-variable" "no-rom")

# 2. A wrong core name launches another emulator's core.
string(REPLACE "gamebloke_libretro.so" "mgba_libretro.so" mutated "${snippet}")
if(mutated STREQUAL snippet)
  message(FATAL_ERROR "es-de-snippet: control setup did not replace the core name")
endif()
set(wrong_core "${control_dir}/snippet-wrong-core.xml")
file(WRITE "${wrong_core}" "${mutated}")
expect_failure(validate_snippet "${wrong_core}" "wrong-core-name" "wrong-core")

# 3. An extension without .gba admits no cartridge image.
string(REPLACE "<extension>.gba</extension>" "<extension></extension>"
  mutated "${snippet}")
if(mutated STREQUAL snippet)
  message(FATAL_ERROR "es-de-snippet: control setup did not remove the extension")
endif()
set(no_extension "${control_dir}/snippet-no-extension.xml")
file(WRITE "${no_extension}" "${mutated}")
expect_failure(validate_snippet "${no_extension}" "missing-extension" "no-extension")

# 4. A system block with no <name>gba</name> cannot match the GBA system.
string(REPLACE "<name>gba</name>" "" mutated "${snippet}")
if(mutated STREQUAL snippet)
  message(FATAL_ERROR "es-de-snippet: control setup did not remove the system name")
endif()
set(no_name "${control_dir}/snippet-no-name.xml")
file(WRITE "${no_name}" "${mutated}")
expect_failure(validate_snippet "${no_name}" "missing-system-name" "no-name")

# 5. A guide without the exact core module path misdirects the install.
string(REPLACE
  "~/.var/app/org.libretro.RetroArch/config/retroarch/cores/gamebloke_libretro.so"
  "" mutated "${guide}")
if(mutated STREQUAL guide)
  message(FATAL_ERROR "es-de-snippet: control setup did not remove the core module path")
endif()
set(no_module "${control_dir}/guide-no-core-module.md")
file(WRITE "${no_module}" "${mutated}")
expect_failure(validate_guide "${no_module}" "missing-core-module" "no-core-module")

message("PASS deck.es-de.snippet: positive docs/es-de-gamebloke-es_systems.xml and docs/retroarch-first-use.md; controls no-rom, wrong-core, no-extension, no-name, no-core-module")
