# HLE-07 fresh-process determinism gate.
#
#   cmake -DSRC=<source dir> -DCANDIDATE=<cpu_test binary> \
#     -P tests/gates/hle_determinism.cmake
#
# Runs the `hle.determinism` selector twice in separate OS processes with
# identical arguments and asserts the printed trace digest, cycles, instructions
# and mailbox are byte-identical. A mutation control runs the one-source-byte-
# flipped twin (`hle.determinism.mutated`) and asserts the destination digest
# differs while the trace/cycle/instruction/mailbox fields stay identical, so the
# comparison provably has teeth over the copied destination bytes.
#
# The selector prints the bounded, order-sensitive digest built in tests/cpu_test.c
# over deterministic gbl_trace_record fields (excluding pointer/allocator-derived
# fields, per the canonical comparison in tests/state_check.h). Whole gbl_machine
# structs are never compared across processes.
cmake_minimum_required(VERSION 3.25)

foreach(required IN ITEMS SRC CANDIDATE)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "hle-determinism: usage: -D${required}= is required")
  endif()
endforeach()

get_filename_component(CANDIDATE "${CANDIDATE}" ABSOLUTE)
if(NOT EXISTS "${CANDIDATE}" OR IS_DIRECTORY "${CANDIDATE}")
  message(FATAL_ERROR "hle-determinism: candidate is missing: ${CANDIDATE}")
endif()

# extract_record(<text> <out>): the single hle-determinism JSON record from a
# cpu_test TAP run.
function(extract_record text out)
  string(REPLACE "\n" ";" lines "${text}")
  foreach(line IN LISTS lines)
    if(line MATCHES "hle-determinism")
      set(${out} "${line}" PARENT_SCOPE)
      return()
    endif()
  endforeach()
  message(FATAL_ERROR "hle-determinism: selector output has no hle-determinism record")
endfunction()

# run_selector(<selector> <record-out>): run the selector in a fresh OS process.
function(run_selector selector out)
  execute_process(
    COMMAND "${CANDIDATE}" "${selector}"
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
  if(NOT "${result}" STREQUAL "0")
    message(FATAL_ERROR
      "hle-determinism: selector ${selector} exited ${result}: ${error}")
  endif()
  extract_record("${output}" record)
  set(${out} "${record}" PARENT_SCOPE)
endfunction()

# field(<record> <key> <out>): one printed JSON field.
function(field record key out)
  string(JSON value ERROR_VARIABLE error GET "${record}" "${key}")
  if(NOT "${error}" STREQUAL "NOTFOUND")
    message(FATAL_ERROR "hle-determinism: record has no ${key}: ${error}")
  endif()
  set(${out} "${value}" PARENT_SCOPE)
endfunction()

# Two fresh processes with identical arguments must agree on every printed field.
run_selector(hle.determinism first)
run_selector(hle.determinism second)
foreach(key IN ITEMS digest trace_digest trace_records cycles instructions
    mailbox_status mailbox_case_id)
  field("${first}" "${key}" first_value)
  field("${second}" "${key}" second_value)
  if(NOT "${first_value}" STREQUAL "${second_value}")
    message(FATAL_ERROR
      "hle-determinism: ${key} differs across fresh processes: "
      "${first_value} != ${second_value}")
  endif()
endforeach()

# Mutation control: one flipped source byte must change the destination digest.
run_selector(hle.determinism.mutated mutated)
field("${first}" digest base_digest)
field("${mutated}" digest mutated_digest)
if("${base_digest}" STREQUAL "${mutated_digest}")
  message(FATAL_ERROR "hle-determinism: mutation control did not change the digest")
endif()

# The trace, cycle, instruction and mailbox fields stay identical; only the
# destination digest changes. Asserting that keeps the control specific to the
# copied destination bytes rather than incidentally over the trace.
foreach(key IN ITEMS trace_digest trace_records cycles instructions
    mailbox_status mailbox_case_id)
  field("${first}" "${key}" base_value)
  field("${mutated}" "${key}" mutated_value)
  if(NOT "${base_value}" STREQUAL "${mutated_value}")
    message(FATAL_ERROR
      "hle-determinism: mutation unexpectedly changed ${key}: "
      "${base_value} != ${mutated_value}")
  endif()
endforeach()

message(STATUS
  "hle-determinism: two fresh processes agree on digest/trace/cycles/instructions/mailbox; one-byte mutation changes the destination digest")
