# Source guard for the telemetry cost contract.
#
#   cmake -DSRC=<source root> -P tests/gates/telemetry_cost.cmake
#
# The adapter must read the monotonic clock in exactly one place, and the
# telemetry helper must reach the log interface only. Full-line comments are
# dropped before the checks so a comment cannot satisfy or break them.

if(NOT DEFINED SRC)
  message(FATAL_ERROR "libretro.telemetry.cost: missing-src")
endif()

set(source_file "${SRC}/adapters/libretro/gamebloke_libretro.c")
if(NOT EXISTS "${source_file}")
  message(FATAL_ERROR "libretro.telemetry.cost: source-missing")
endif()

file(READ "${source_file}" source)
set(code "${source}")

# Drop full-line comments. A block-comment continuation starts with '*', and
# the closing line starts with '*/', so the '*' rule covers both.
string(REGEX REPLACE "(^|\n)[ \t]*//[^\n]*" "\\1" code "${code}")
string(REGEX REPLACE "(^|\n)[ \t]*/\\*[^\n]*" "\\1" code "${code}")
string(REGEX REPLACE "(^|\n)[ \t]*\\*[^\n]*" "\\1" code "${code}")

string(REGEX MATCHALL "clock_gettime\\(" clock_calls "${code}")
list(LENGTH clock_calls clock_count)
if(NOT clock_count EQUAL 1)
  message(FATAL_ERROR
    "libretro.telemetry.cost: clock-read-count expected=1 actual=${clock_count}")
endif()

string(FIND "${code}" "gbl_retro_telemetry_line" definition)
if(definition EQUAL -1)
  message(FATAL_ERROR "libretro.telemetry.cost: helper-missing")
endif()
string(SUBSTRING "${code}" ${definition} -1 tail)
string(FIND "${tail}" "{" open)
if(open EQUAL -1)
  message(FATAL_ERROR "libretro.telemetry.cost: helper-body-missing")
endif()
string(SUBSTRING "${tail}" ${open} -1 body_tail)
string(FIND "${body_tail}" "}" close)
if(close EQUAL -1)
  message(FATAL_ERROR "libretro.telemetry.cost: helper-body-unterminated")
endif()
string(SUBSTRING "${body_tail}" 0 ${close} body)

if(NOT body MATCHES "gbl_retro_log\\(")
  message(FATAL_ERROR "libretro.telemetry.cost: helper-not-log-only")
endif()
if(body MATCHES "gbl_retro_message\\(")
  message(FATAL_ERROR "libretro.telemetry.cost: helper-uses-message-path")
endif()
if(body MATCHES "SET_MESSAGE")
  message(FATAL_ERROR "libretro.telemetry.cost: helper-uses-set-message")
endif()

if(NOT code MATCHES "GBL_RETRO_TELEMETRY_WINDOW_FRAMES 300u")
  message(FATAL_ERROR "libretro.telemetry.cost: window-constant-missing")
endif()

message(STATUS "PASS libretro.telemetry.cost clock_gettime_calls=${clock_count}")
