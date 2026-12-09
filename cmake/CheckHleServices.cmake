# HLE service registry validator (HLE-02).
#
#   include(cmake/CheckHleServices.cmake)
#   gbl_hle_services_read(<prefix> <file>)
#
# Script mode:   cmake -DSERVICES=<contracts/hle-services.json> -P cmake/CheckHleServices.cmake
#
# contracts/hle-services.json is the closed authority for authored HLE services.
# It names each service, its SWI comment number, accepted ISA encodings, identity
# basis, parameter semantics, and the evidence ceiling. `cpuset` is the only
# pinned service; adding a service is a deliberate contract change, never a side
# effect of gate or closure work.
#
# Reason codes (printed as `hle: <code>: <detail>`, every finding reported):
#   usage                    script mode without -DSERVICES=
#   bad-schema               schema is not exactly gamebloke.hle-services/1
#   missing-field            services absent, not an array, or empty; an entry that
#                            is not an object; a missing name, swi, encodings, or
#                            identity_basis; a pinned service absent
#   bad-name                 a name that is empty or not ^[A-Za-z0-9_]+$
#   duplicate-name           two entries share a name
#   unknown-name             a service outside the pinned closed set
#   bad-swi                  swi is not the number 11
#   bad-encoding             encodings.thumb is not DF0B or encodings.arm is not EF0B0000
#   bad-identity-basis       identity_basis is not secondary-source-qualified
#   bad-identity-sources     identity_sources absent, not a non-empty array of
#                            non-empty strings, or missing a canonical source
#   bad-evidence-ceiling     evidence_ceiling empty, claims a primary source, or
#                            claims Nintendo BIOS equivalence
# The json: codes come from cmake/GblJson.cmake (the loader).
#
# On success gbl_hle_services_read sets in the caller's scope <prefix>_NAMES (the
# service names, in file order) and <prefix>_COUNT. Callers decide when to finish.

# Script mode starts with every policy OLD (IN_LIST is a plain argument under
# CMP0057 OLD on the 3.25 floor); pin the floor policy set.
cmake_minimum_required(VERSION 3.25)
include_guard(GLOBAL)

include("${CMAKE_CURRENT_LIST_DIR}/GblJson.cmake")

# The closed set. Pinning it here means deleting or renaming a service fails the
# gate instead of passing as a smaller registry.
set(GBL_PIN_HLE_SERVICES cpuset)

# The two canonical secondary sources the identity record rests on.
set(GBL_PIN_HLE_IDENTITY_SOURCES
  "GBATEK BIOS Functions"
  "GBA BIOS Reference, SWI 0x0B CpuSet")

# gbl__hle_identity_sources(<doc> <index>): one service's identity sources.
function(gbl__hle_identity_sources doc idx)
  gbl_json_type(sty "${doc}" services ${idx} identity_sources)
  if(NOT "${sty}" STREQUAL "ARRAY")
    gbl_finding(hle bad-identity-sources "services[${idx}].identity_sources")
    return()
  endif()
  gbl_json_length(slen "${doc}" services ${idx} identity_sources)
  if(slen LESS 1)
    gbl_finding(hle bad-identity-sources "services[${idx}].identity_sources")
    return()
  endif()
  set(sources "")
  math(EXPR slast "${slen}-1")
  foreach(s RANGE ${slast})
    gbl_json_string(value "${doc}" services ${idx} identity_sources ${s})
    if("${value}" STREQUAL "<missing>")
      gbl_finding(hle bad-identity-sources "services[${idx}].identity_sources[${s}]")
    else()
      list(APPEND sources "${value}")
    endif()
  endforeach()
  foreach(required IN LISTS GBL_PIN_HLE_IDENTITY_SOURCES)
    if(NOT "${required}" IN_LIST sources)
      gbl_finding(hle bad-identity-sources
        "services[${idx}].identity_sources: missing ${required}")
    endif()
  endforeach()
endfunction()

# gbl__hle_evidence_ceiling(<doc> <index>): one service's evidence ceiling.
# Reject a primary-source claim and a claimed Nintendo BIOS equivalence, but
# accept a negation that attaches to the claim itself ("no primary-source
# claim", "no Nintendo BIOS equivalence", "not equivalent to the Nintendo
# BIOS"). An unrelated negation elsewhere, including one in another
# comma- or "and"-coordinated clause, must not launder an unnegated claim.
function(gbl__hle_evidence_ceiling doc idx)
  gbl_json_string(ceiling "${doc}" services ${idx} evidence_ceiling)
  if("${ceiling}" STREQUAL "<missing>")
    gbl_finding(hle bad-evidence-ceiling "services[${idx}].evidence_ceiling")
    return()
  endif()

  # Count every primary-source occurrence against the negated ones. A phrase
  # that is not directly negated stays a claim even when another clause in the
  # same string carries a negation.
  string(REGEX MATCHALL "primary[- ]source" primary_all "${ceiling}")
  string(REGEX MATCHALL
    "(^|[^A-Za-z])(no|not|never|without)([- ]+[A-Za-z][A-Za-z-]*)*[- ]+primary[- ]source"
    primary_negated "${ceiling}")
  list(LENGTH primary_all primary_all_count)
  list(LENGTH primary_negated primary_negated_count)
  if(primary_all_count GREATER primary_negated_count)
    gbl_finding(hle bad-evidence-ceiling
      "services[${idx}].evidence_ceiling: primary-source claim")
    return()
  endif()

  # The equivalence negation must attach to the equivalence phrase in the same
  # coordinated clause. Split on clause punctuation and the coordinating "and",
  # so a negation in one clause cannot launder an unnegated claim in a
  # comma- or "and"-coordinated neighbor ("not Nintendo BIOS equivalence, and
  # Nintendo BIOS equivalence"). A crafted "Nintendo BIOS equivalence; not
  # equivalent to a stub" therefore stays a claim.
  string(REGEX REPLACE " +[Aa]nd +" ";" coordinated "${ceiling}")
  string(REGEX MATCHALL "[^;.,]+" clauses "${coordinated}")
  foreach(clause IN LISTS clauses)
    if(clause MATCHES "[Nn]intendo" AND clause MATCHES "[Ee]quivalen")
      if(NOT clause MATCHES
            "(^|[^A-Za-z])(no|not|never|without)([- ]+[A-Za-z][A-Za-z-]*)*[- ]+[Nn]intendo"
          AND NOT clause MATCHES
            "(^|[^A-Za-z])(no|not|never|without)([- ]+[A-Za-z][A-Za-z-]*)*[- ]+[Ee]quivalen")
        gbl_finding(hle bad-evidence-ceiling
          "services[${idx}].evidence_ceiling: Nintendo BIOS equivalence")
      endif()
    endif()
  endforeach()
endfunction()

function(gbl_hle_services_read prefix file)
  gbl_json_load(doc "${file}")

  gbl_json_string(schema "${doc}" schema)
  if(NOT "${schema}" STREQUAL "gamebloke.hle-services/1")
    gbl_finding(hle bad-schema "${file}")
  endif()

  set(names "")
  gbl_json_length(count "${doc}" services)
  if(count LESS 1)
    gbl_finding(hle missing-field "services")
    set(count 0)
  else()
    math(EXPR last "${count}-1")
    foreach(i RANGE ${last})
      gbl_json_type(ety "${doc}" services ${i})
      if(NOT "${ety}" STREQUAL "OBJECT")
        gbl_finding(hle missing-field "services[${i}]")
        continue()
      endif()

      gbl_json_type(nty "${doc}" services ${i} name)
      if("${nty}" STREQUAL "MISSING" OR "${nty}" STREQUAL "NULL")
        gbl_finding(hle missing-field "services[${i}].name")
      elseif(NOT "${nty}" STREQUAL "STRING")
        gbl_finding(hle bad-name "services[${i}]: name")
      else()
        string(JSON name GET "${doc}" services ${i} name)
        if("${name}" STREQUAL "" OR NOT "${name}" MATCHES "^[A-Za-z0-9_]+$")
          gbl_finding(hle bad-name "services[${i}]: name")
        else()
          if("${name}" IN_LIST names)
            gbl_finding(hle duplicate-name "services[${i}]: ${name}")
          endif()
          list(APPEND names "${name}")
        endif()
      endif()

      gbl_json_type(swi_ty "${doc}" services ${i} swi)
      if("${swi_ty}" STREQUAL "MISSING" OR "${swi_ty}" STREQUAL "NULL")
        gbl_finding(hle missing-field "services[${i}].swi")
      elseif(NOT "${swi_ty}" STREQUAL "NUMBER")
        gbl_finding(hle bad-swi "services[${i}]")
      else()
        string(JSON swi GET "${doc}" services ${i} swi)
        if(NOT "${swi}" STREQUAL "11")
          gbl_finding(hle bad-swi "services[${i}]: ${swi}")
        endif()
      endif()

      gbl_json_type(enc_ty "${doc}" services ${i} encodings)
      if(NOT "${enc_ty}" STREQUAL "OBJECT")
        gbl_finding(hle missing-field "services[${i}].encodings")
      else()
        gbl_json_string(thumb "${doc}" services ${i} encodings thumb)
        if(NOT "${thumb}" STREQUAL "DF0B")
          gbl_finding(hle bad-encoding "services[${i}].encodings.thumb")
        endif()
        gbl_json_string(arm "${doc}" services ${i} encodings arm)
        if(NOT "${arm}" STREQUAL "EF0B0000")
          gbl_finding(hle bad-encoding "services[${i}].encodings.arm")
        endif()
      endif()

      gbl_json_string(basis "${doc}" services ${i} identity_basis)
      if("${basis}" STREQUAL "<missing>")
        gbl_finding(hle missing-field "services[${i}].identity_basis")
      elseif(NOT "${basis}" STREQUAL "secondary-source-qualified")
        gbl_finding(hle bad-identity-basis "services[${i}]: ${basis}")
      endif()

      gbl__hle_identity_sources("${doc}" ${i})
      gbl__hle_evidence_ceiling("${doc}" ${i})
    endforeach()
  endif()

  foreach(pinned IN LISTS GBL_PIN_HLE_SERVICES)
    if(NOT "${pinned}" IN_LIST names)
      gbl_finding(hle missing-field "services: ${pinned} missing")
    endif()
  endforeach()
  foreach(name IN LISTS names)
    if(NOT "${name}" IN_LIST GBL_PIN_HLE_SERVICES)
      gbl_finding(hle unknown-name "services: ${name}")
    endif()
  endforeach()

  list(LENGTH names ncount)
  set(${prefix}_NAMES "${names}" PARENT_SCOPE)
  set(${prefix}_COUNT "${ncount}" PARENT_SCOPE)
endfunction()

# ---- script-mode entry (inert when include()d) --------------------------------
if(CMAKE_SCRIPT_MODE_FILE STREQUAL CMAKE_CURRENT_LIST_FILE)
  if(NOT DEFINED SERVICES OR "${SERVICES}" STREQUAL "")
    message(FATAL_ERROR "hle: usage: -DSERVICES= is required")
  endif()
  gbl_hle_services_read(S "${SERVICES}")
  gbl_findings_finish(hle "ok (${S_COUNT} entries)")
endif()
