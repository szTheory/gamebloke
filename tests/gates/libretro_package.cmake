cmake_minimum_required(VERSION 3.25)

foreach(required IN ITEMS BIN BUILD_MODULE METADATA_SOURCE)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "libretro.package.layout: usage: -D${required}= is required")
  endif()
endforeach()
if(NOT DEFINED CONFIG)
  set(CONFIG "")
endif()
include("${CMAKE_CURRENT_LIST_DIR}/libretro_install_helpers.cmake")

function(_gbl_package_files prefix out_files)
  file(GLOB_RECURSE package_files LIST_DIRECTORIES FALSE
    RELATIVE "${prefix}" "${prefix}/*")
  list(SORT package_files)
  set(${out_files} "${package_files}" PARENT_SCOPE)
endfunction()

function(_gbl_package_install prefix component out_result out_detail)
  set(command "${CMAKE_COMMAND}" -E env --unset=DESTDIR
    "${CMAKE_COMMAND}" --install "${BIN}" --prefix "${prefix}")
  if(NOT "${component}" STREQUAL "")
    list(APPEND command --component "${component}")
  endif()
  if(NOT "${CONFIG}" STREQUAL "")
    list(APPEND command --config "${CONFIG}")
  endif()
  execute_process(
    COMMAND ${command}
    RESULT_VARIABLE install_result
    OUTPUT_VARIABLE install_stdout
    ERROR_VARIABLE install_stderr)
  set(${out_result} "${install_result}" PARENT_SCOPE)
  set(${out_detail} "${install_stdout}${install_stderr}" PARENT_SCOPE)
endfunction()

function(_gbl_package_copy source destination out_result out_detail)
  execute_process(
    COMMAND "${CMAKE_COMMAND}" -E copy_directory "${source}" "${destination}"
    RESULT_VARIABLE copy_result
    OUTPUT_VARIABLE copy_stdout
    ERROR_VARIABLE copy_stderr)
  if("${copy_result}" STREQUAL "0")
    foreach(relative_file IN ITEMS "${module_relpath}" "${metadata_relpath}")
      execute_process(
        COMMAND chmod u+w "${destination}/${relative_file}"
        RESULT_VARIABLE chmod_result
        OUTPUT_VARIABLE chmod_stdout
        ERROR_VARIABLE chmod_stderr)
      if(NOT "${chmod_result}" STREQUAL "0")
        set(${out_result} "${chmod_result}" PARENT_SCOPE)
        set(${out_detail} "${chmod_stdout}${chmod_stderr}" PARENT_SCOPE)
        return()
      endif()
    endforeach()
  endif()
  set(${out_result} "${copy_result}" PARENT_SCOPE)
  set(${out_detail} "${copy_stdout}${copy_stderr}" PARENT_SCOPE)
endfunction()

function(gbl_package_main)
  gbl_libretro_make_scratch("${BIN}" package scratch)
  set(failure "")
  set(detail "")

  if(CMAKE_HOST_SYSTEM_NAME STREQUAL "Linux")
    set(module_name "gamebloke_libretro.so")
  elseif(CMAKE_HOST_SYSTEM_NAME STREQUAL "Darwin")
    set(module_name "gamebloke_libretro.dylib")
  else()
    set(failure "unsupported-host")
  endif()
  set(module_relpath "lib/libretro/${module_name}")
  set(metadata_relpath "share/libretro/info/gamebloke_libretro.info")

  if(failure STREQUAL "")
    gbl_libretro_install_and_move("${BIN}" "${CONFIG}" "${scratch}"
      "${BUILD_MODULE}" "${METADATA_SOURCE}" moved_prefix install_reason)
    if(NOT install_reason STREQUAL "")
      set(failure "${install_reason}")
      set(detail "${GBL_LIBRETRO_DETAIL}")
    elseif(EXISTS "${scratch}/component-original" OR
        IS_SYMLINK "${scratch}/component-original")
      set(failure "stale-original-prefix")
    else()
      gbl_libretro_check_layout("${moved_prefix}" "${BUILD_MODULE}"
        "${METADATA_SOURCE}" layout_reason)
      if(NOT layout_reason STREQUAL "")
        set(failure "clean-package-${layout_reason}")
        set(detail "${GBL_LIBRETRO_DETAIL}")
      endif()
    endif()
  endif()

  set(default_prefix "${scratch}/default-prefix")
  if(failure STREQUAL "")
    _gbl_package_install("${default_prefix}" "" default_result default_detail)
    if(NOT "${default_result}" STREQUAL "0")
      set(failure "default-install-failed")
      set(detail "${default_detail}")
    elseif(NOT EXISTS "${default_prefix}/bin/gamebloke-run" OR
        IS_DIRECTORY "${default_prefix}/bin/gamebloke-run" OR
        IS_SYMLINK "${default_prefix}/bin/gamebloke-run")
      set(failure "default-runner-missing")
    else()
      execute_process(
        COMMAND /bin/sh -c "test -f \"\$1\" && test ! -L \"\$1\""
          gbl-check "${default_prefix}/bin/gamebloke-run"
        RESULT_VARIABLE runner_file_result OUTPUT_QUIET ERROR_QUIET)
      if(NOT "${runner_file_result}" STREQUAL "0")
        set(failure "default-runner-not-regular")
      else()
        _gbl_package_files("${default_prefix}" default_files)
        if(NOT "${default_files}" STREQUAL
            "bin/gamebloke-run;share/gamebloke/profiles/agb-hle.json")
          set(failure "unexpected-default-install-layout")
          set(detail "expected=bin/gamebloke-run;share/gamebloke/profiles/agb-hle.json; actual=${default_files}")
        endif()
      endif()
    endif()
  endif()

  if(failure STREQUAL "")
    set(missing_module_copy "${scratch}/control-missing-module")
    _gbl_package_copy("${moved_prefix}" "${missing_module_copy}" copy_result copy_detail)
    if(NOT "${copy_result}" STREQUAL "0")
      set(failure "missing-module-copy-failed")
      set(detail "${copy_detail}")
    else()
      execute_process(
        COMMAND "${CMAKE_COMMAND}" -E rm
          "${missing_module_copy}/${module_relpath}"
        RESULT_VARIABLE mutation_result OUTPUT_VARIABLE mutation_stdout
        ERROR_VARIABLE mutation_stderr)
      if(NOT "${mutation_result}" STREQUAL "0")
        set(failure "missing-module-mutation-failed")
        set(detail "${mutation_stdout}${mutation_stderr}")
      else()
        gbl_libretro_check_layout("${missing_module_copy}" "${BUILD_MODULE}"
          "${METADATA_SOURCE}" control_reason)
        if(NOT control_reason STREQUAL "missing-module")
          set(failure "missing-module-control-unexpected")
          set(detail "expected=missing-module; actual=${control_reason} ${GBL_LIBRETRO_DETAIL}")
        endif()
      endif()
    endif()
  endif()

  if(failure STREQUAL "")
    set(missing_metadata_copy "${scratch}/control-missing-metadata")
    _gbl_package_copy("${moved_prefix}" "${missing_metadata_copy}" copy_result copy_detail)
    if(NOT "${copy_result}" STREQUAL "0")
      set(failure "missing-metadata-copy-failed")
      set(detail "${copy_detail}")
    else()
      execute_process(
        COMMAND "${CMAKE_COMMAND}" -E rm
          "${missing_metadata_copy}/${metadata_relpath}"
        RESULT_VARIABLE mutation_result OUTPUT_VARIABLE mutation_stdout
        ERROR_VARIABLE mutation_stderr)
      if(NOT "${mutation_result}" STREQUAL "0")
        set(failure "missing-metadata-mutation-failed")
        set(detail "${mutation_stdout}${mutation_stderr}")
      else()
        gbl_libretro_check_layout("${missing_metadata_copy}" "${BUILD_MODULE}"
          "${METADATA_SOURCE}" control_reason)
        if(NOT control_reason STREQUAL "missing-metadata")
          set(failure "missing-metadata-control-unexpected")
          set(detail "expected=missing-metadata; actual=${control_reason} ${GBL_LIBRETRO_DETAIL}")
        endif()
      endif()
    endif()
  endif()

  if(failure STREQUAL "")
    set(misnamed_metadata_copy "${scratch}/control-misnamed-metadata")
    _gbl_package_copy("${moved_prefix}" "${misnamed_metadata_copy}" copy_result copy_detail)
    if(NOT "${copy_result}" STREQUAL "0")
      set(failure "misnamed-metadata-copy-failed")
      set(detail "${copy_detail}")
    else()
      execute_process(
        COMMAND "${CMAKE_COMMAND}" -E rename
          "${misnamed_metadata_copy}/${metadata_relpath}"
          "${misnamed_metadata_copy}/share/libretro/info/gamebloke_libretro_wrong.info"
        RESULT_VARIABLE mutation_result OUTPUT_VARIABLE mutation_stdout
        ERROR_VARIABLE mutation_stderr)
      if(NOT "${mutation_result}" STREQUAL "0")
        set(failure "misnamed-metadata-mutation-failed")
        set(detail "${mutation_stdout}${mutation_stderr}")
      else()
        gbl_libretro_check_layout("${misnamed_metadata_copy}" "${BUILD_MODULE}"
          "${METADATA_SOURCE}" control_reason)
        if(NOT control_reason STREQUAL "misnamed-metadata")
          set(failure "misnamed-metadata-control-unexpected")
          set(detail "expected=misnamed-metadata; actual=${control_reason} ${GBL_LIBRETRO_DETAIL}")
        endif()
      endif()
    endif()
  endif()

  if(failure STREQUAL "")
    if(EXISTS "${scratch}/component-original" OR
        IS_SYMLINK "${scratch}/component-original")
      set(failure "stale-original-prefix")
    else()
      gbl_libretro_check_layout("${moved_prefix}" "${BUILD_MODULE}"
        "${METADATA_SOURCE}" final_reason)
      if(NOT final_reason STREQUAL "")
        set(failure "clean-package-after-controls-${final_reason}")
        set(detail "${GBL_LIBRETRO_DETAIL}")
      endif()
    endif()
  endif()
  gbl_libretro_remove_scratch("${BIN}" "${scratch}")
  if(NOT failure STREQUAL "")
    message(FATAL_ERROR "libretro.package.layout: ${failure}: ${detail}")
  endif()
  message("PASS: default install excludes Libretro; moved pair matches source; negative controls missing-module, missing-metadata, and misnamed-metadata refused; scratch cleanup verified")
endfunction()

gbl_package_main()
