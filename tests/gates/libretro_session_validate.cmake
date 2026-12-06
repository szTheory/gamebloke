cmake_minimum_required(VERSION 3.25)

# Standalone validator for a Libretro session report:
#   cmake -DREPORT=<report.json> -DFACTS=<facts file> -P libretro_session_validate.cmake
# The facts file is read as data (key=value lines); the report is read only
# through string(JSON) inside session_evaluate_report.

include("${CMAKE_CURRENT_LIST_DIR}/libretro_session_oracle.cmake")

foreach(required IN ITEMS REPORT FACTS)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "libretro-session-validate: missing required variable ${required}")
  endif()
  if(NOT EXISTS "${${required}}" OR IS_DIRECTORY "${${required}}")
    message(FATAL_ERROR "libretro-session-validate: ${required} is not a readable file")
  endif()
endforeach()

file(STRINGS "${FACTS}" fact_lines)
foreach(line IN LISTS fact_lines)
  if(line MATCHES "^[ \t]*(#|$)")
    continue()
  endif()
  if(NOT line MATCHES "^([a-z0-9_]+)=([0-9A-Za-z_.x-]+)$")
    message(FATAL_ERROR "libretro-session-validate: malformed facts line")
  endif()
  set(fact__${CMAKE_MATCH_1} "${CMAKE_MATCH_2}")
endforeach()
foreach(key IN ITEMS image_sha256 blocks_size block_size)
  if(NOT DEFINED fact__${key})
    message(FATAL_ERROR "libretro-session-validate: facts key missing: ${key}")
  endif()
endforeach()
if(NOT fact__blocks_size MATCHES "^[0-9]+$" OR NOT fact__block_size MATCHES "^[1-9][0-9]*$")
  message(FATAL_ERROR "libretro-session-validate: facts block sizes malformed")
endif()
math(EXPR expected_blocks "${fact__blocks_size} / ${fact__block_size}")

file(READ "${REPORT}" report_text)
session_evaluate_report(verdict "${report_text}" "${fact__image_sha256}" "${expected_blocks}")
if(verdict STREQUAL "PASS")
  message(STATUS "libretro-session-validate: verdict=PASS first_in_game_run=${verdict_FIRST_RUN} stable=${verdict_STABLE}")
else()
  string(REGEX REPLACE "^FAIL " "" reason "${verdict}")
  message(FATAL_ERROR "libretro-session-validate: verdict=FAIL ${reason}")
endif()
