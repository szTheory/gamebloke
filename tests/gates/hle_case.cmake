# HLE service registry negative-control and positive-control cases.
#
#   cmake -DCASE=<name> -DSRC=<source dir> -DBIN=<build dir> -P tests/gates/hle_case.cmake
#
# Every input is a mutated COPY of contracts/hle-services.json under
# BIN/nc/hle_<case>; the committed file is never modified and no bad example is
# committed (D-04). `copy` proves the unmutated copy is accepted, so every
# negative case fails only for its planted reason. Each negative variant asserts
# a non-zero exit AND the validator's stable reason code through
# cmake/ExpectFail.cmake; a stale mutation fails with `mutate: no-match`.

# Script mode starts with every policy OLD; pin the floor policy set.
cmake_minimum_required(VERSION 3.25)

foreach(var CASE SRC BIN)
  if(NOT DEFINED ${var} OR "${${var}}" STREQUAL "")
    message(FATAL_ERROR "hle-case: -D${var}= is required")
  endif()
endforeach()
if(NOT CASE MATCHES "^[a-z_]+$")
  message(FATAL_ERROR "hle-case: bad case name: ${CASE}")
endif()

include("${SRC}/cmake/ExpectFail.cmake")
include("${SRC}/tests/gates/json_mutate.cmake")

set(dir "${BIN}/nc/hle_${CASE}")
file(REMOVE_RECURSE "${dir}")
file(MAKE_DIRECTORY "${dir}")
set(CHECK "${SRC}/cmake/CheckHleServices.cmake")

# services_copy(<out-var> <variant>): a fresh sandbox copy of the real registry.
function(services_copy out variant)
  set(path "${dir}/hle-services_${variant}.json")
  file(COPY_FILE "${SRC}/contracts/hle-services.json" "${path}")
  set(${out} "${path}" PARENT_SCOPE)
endfunction()

# expect_code(<code> <file> [<detail-regex>]): the real validator on <file> fails
# with <code>, and with the specific finding detail when one is given.
function(expect_code code file)
  set(detail "")
  if(NOT "${ARGV2}" STREQUAL "")
    set(detail ": ${ARGV2}")
  endif()
  gbl_expect_fail(
    COMMAND "${CMAKE_COMMAND}" "-DSERVICES=${file}" -P "${CHECK}"
    REGEX "hle: ${code}${detail}")
endfunction()

if(CASE STREQUAL "copy")
  services_copy(f copy)
  gbl_expect_pass(
    COMMAND "${CMAKE_COMMAND}" "-DSERVICES=${f}" -P "${CHECK}"
    REGEX "hle: ok \\(11 entries\\)")
  # A negation that attaches to the primary-source phrase is not a claim.
  services_copy(f safe_ceiling)
  gbl_json_mutate_set("${f}"
    "\"secondary-source-qualified identity; no primary-source claim\""
    services 0 evidence_ceiling)
  gbl_expect_pass(
    COMMAND "${CMAKE_COMMAND}" "-DSERVICES=${f}" -P "${CHECK}"
    REGEX "hle: ok \\(11 entries\\)")
  # Every coordinated clause may carry its own negation.
  services_copy(f safe_coordinated_ceiling)
  gbl_json_mutate_set("${f}"
    "\"no Nintendo BIOS equivalence, and not equivalent to the Nintendo BIOS\""
    services 0 evidence_ceiling)
  gbl_expect_pass(
    COMMAND "${CMAKE_COMMAND}" "-DSERVICES=${f}" -P "${CHECK}"
    REGEX "hle: ok \\(11 entries\\)")

elseif(CASE STREQUAL "bad_schema")
  services_copy(f schema)
  gbl_json_mutate_set("${f}" "\"gamebloke.hle-services/1\"" schema)
  expect_code(bad-schema "${f}")

elseif(CASE STREQUAL "bad_schema_two")
  services_copy(f schema_two)
  gbl_json_mutate_set("${f}" "\"gamebloke.hle-services/2\"" schema)
  expect_code(bad-schema "${f}")

elseif(CASE STREQUAL "missing_services")
  services_copy(f services)
  gbl_json_mutate_remove("${f}" services)
  expect_code(missing-field "${f}")

elseif(CASE STREQUAL "empty_name")
  services_copy(f name)
  gbl_json_mutate_set("${f}" "\"\"" services 0 name)
  expect_code(bad-name "${f}")

elseif(CASE STREQUAL "duplicate_name")
  # Copy the one real entry into index 1, so two entries share `cpuset`.
  services_copy(f duplicate)
  file(READ "${f}" before_duplicate)
  string(JSON first_service GET "${before_duplicate}" services 0)
  gbl_json_mutate_set("${f}" "${first_service}" services 1)
  expect_code(duplicate-name "${f}")

elseif(CASE STREQUAL "unknown_name")
  services_copy(f unknown)
  gbl_json_mutate_set("${f}" "\"cpusett\"" services 0 name)
  expect_code(unknown-name "${f}")

elseif(CASE STREQUAL "bad_swi")
  services_copy(f swi)
  gbl_json_mutate_set("${f}" "12" services 0 swi)
  expect_code(bad-swi "${f}")

elseif(CASE STREQUAL "bad_kind")
  services_copy(f kind)
  gbl_json_mutate_set("${f}" "\"bogus\"" services 0 kind)
  expect_code(bad-kind "${f}")

elseif(CASE STREQUAL "irq_with_swi")
  # The `irq` entry is index 5 in registry order; adding an SWI must refuse.
  services_copy(f irq)
  gbl_json_mutate_set("${f}" "9" services 5 swi)
  expect_code(irq-with-swi "${f}")

elseif(CASE STREQUAL "register_with_swi")
  # The `haltcnt` register entry is index 10; an SWI would make it look like a
  # service it is not.
  services_copy(f register_swi)
  gbl_json_mutate_set("${f}" "6" services 10 swi)
  expect_code(register-with-swi "${f}")

elseif(CASE STREQUAL "register_missing_register")
  services_copy(f register_missing)
  gbl_json_mutate_remove("${f}" services 10 register)
  expect_code(register-missing-register "${f}")

elseif(CASE STREQUAL "register_bad_address")
  services_copy(f register_address)
  gbl_json_mutate_set("${f}" "\"0x04000300\"" services 10 register address)
  expect_code(register-bad-address "${f}")

elseif(CASE STREQUAL "swi_missing_swi")
  services_copy(f swi)
  gbl_json_mutate_remove("${f}" services 0 swi)
  expect_code(swi-missing-swi "${f}")

elseif(CASE STREQUAL "bad_encoding")
  services_copy(f thumb)
  gbl_json_mutate_set("${f}" "\"DF0C\"" services 0 encodings thumb)
  expect_code(bad-encoding "${f}")
  services_copy(f arm)
  gbl_json_mutate_set("${f}" "\"EF0B0001\"" services 0 encodings arm)
  expect_code(bad-encoding "${f}")

elseif(CASE STREQUAL "bad_identity_basis")
  services_copy(f basis)
  gbl_json_mutate_set("${f}" "\"primary-source-qualified\"" services 0 identity_basis)
  expect_code(bad-identity-basis "${f}")

elseif(CASE STREQUAL "bad_identity_sources")
  services_copy(f missing)
  gbl_json_mutate_remove("${f}" services 0 identity_sources)
  expect_code(bad-identity-sources "${f}")
  services_copy(f short)
  gbl_json_mutate_set("${f}"
    "[\"GBATEK BIOS Functions\"]" services 0 identity_sources)
  expect_code(bad-identity-sources "${f}")

elseif(CASE STREQUAL "bad_evidence_ceiling")
  services_copy(f primary)
  gbl_json_mutate_set("${f}"
    "\"primary-source-qualified identity\"" services 0 evidence_ceiling)
  expect_code(bad-evidence-ceiling "${f}")
  services_copy(f equivalence)
  gbl_json_mutate_set("${f}"
    "\"secondary-source-qualified identity; equivalent to the Nintendo BIOS\""
    services 0 evidence_ceiling)
  expect_code(bad-evidence-ceiling "${f}")
  # An unrelated negation in a later clause must not launder an unnegated
  # equivalence claim.
  services_copy(f crafted_equivalence)
  gbl_json_mutate_set("${f}"
    "\"Nintendo BIOS equivalence; not equivalent to a project stub\""
    services 0 evidence_ceiling)
  expect_code(bad-evidence-ceiling "${f}")
  # A negation in a comma-coordinated neighbor must not launder the claim.
  services_copy(f coordinated_comma)
  gbl_json_mutate_set("${f}"
    "\"secondary-source-qualified identity; not Nintendo BIOS equivalence, and Nintendo BIOS equivalence\""
    services 0 evidence_ceiling)
  expect_code(bad-evidence-ceiling "${f}")
  # An unnegated equivalence clause in the same sentence stays a claim.
  services_copy(f coordinated_claim)
  gbl_json_mutate_set("${f}"
    "\"no Nintendo BIOS equivalence, equivalent to the Nintendo BIOS\""
    services 0 evidence_ceiling)
  expect_code(bad-evidence-ceiling "${f}")

elseif(CASE STREQUAL "usage")
  gbl_expect_fail(COMMAND "${CMAKE_COMMAND}" -P "${CHECK}" REGEX "hle: usage")

else()
  message(FATAL_ERROR "hle-case: unknown case: ${CASE}")
endif()
