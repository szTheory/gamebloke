# Routing control for the Phase 45 G4/SWI record gate (CR-01).
#
#   cmake -DSRC=<source root> -P tests/gates/phase45_routing.cmake
#
# A pull request whose every changed path is under .planning/ skips the heavy
# ci and asan jobs, so the always-on hygiene job is the only job that can run
# the record gate on that change class. The hygiene job runs the `hygiene` test
# preset, which selects tests by label. This control proves the gate is listed
# in the hygiene inventory and that the hygiene preset selects one of its
# labels; dropping either side fails here instead of silently skipping the gate.
#
# Reason lines:
#   phase45-routing: missing from tests/inventory/hygiene.txt
#   phase45-routing: hygiene preset has no include label filter
#   phase45-routing: hygiene filter selects none of <labels>
#   phase45-routing: <test> (<labels>) runs in the hygiene lane
cmake_minimum_required(VERSION 3.25)

if(NOT DEFINED SRC OR "${SRC}" STREQUAL "")
  message(FATAL_ERROR "phase45-routing: -DSRC= is required")
endif()

set(test_name "gates.phase45.records.unit")
file(STRINGS "${SRC}/tests/inventory/hygiene.txt" rows)
set(labels "")
foreach(row IN LISTS rows)
  if(row MATCHES "^${test_name} ([^ ]+)")
    set(labels "${CMAKE_MATCH_1}")
    break()
  endif()
endforeach()
if("${labels}" STREQUAL "")
  message(FATAL_ERROR
    "phase45-routing: ${test_name} is missing from tests/inventory/hygiene.txt")
endif()

file(READ "${SRC}/CMakePresets.json" presets)
string(JSON preset_count LENGTH "${presets}" testPresets)
set(filter "")
math(EXPR last "${preset_count}-1")
foreach(index RANGE ${last})
  string(JSON preset_name GET "${presets}" testPresets ${index} name)
  if("${preset_name}" STREQUAL "hygiene")
    string(JSON filter GET "${presets}" testPresets ${index} filter include label)
  endif()
endforeach()
if("${filter}" STREQUAL "")
  message(FATAL_ERROR
    "phase45-routing: the hygiene test preset has no include label filter")
endif()

# CTest matches the anchored preset regex against each whole label.
string(REPLACE "," ";" label_list "${labels}")
set(selected FALSE)
foreach(label IN LISTS label_list)
  if("${label}" MATCHES "${filter}")
    set(selected TRUE)
  endif()
endforeach()
if(NOT selected)
  message(FATAL_ERROR
    "phase45-routing: hygiene filter '${filter}' selects none of '${labels}'")
endif()

message(STATUS "phase45-routing: ${test_name} (${labels}) runs in the hygiene lane")
