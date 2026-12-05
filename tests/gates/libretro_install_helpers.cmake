# Shared, content-free helpers for the installed Libretro module package.
# This file only defines functions; callers own scratch cleanup and reporting.

include_guard(GLOBAL)

function(_gbl_libretro_resolve_bin bin out_bin out_reason)
  set(${out_bin} "" PARENT_SCOPE)
  set(${out_reason} "" PARENT_SCOPE)
  get_filename_component(bin_abs "${bin}" ABSOLUTE)
  if(NOT EXISTS "${bin_abs}" OR NOT IS_DIRECTORY "${bin_abs}")
    set(${out_reason} "missing-build-root" PARENT_SCOPE)
    return()
  endif()
  get_filename_component(bin_real "${bin_abs}" REALPATH)
  set(install_script "${bin_real}/cmake_install.cmake")
  if(NOT EXISTS "${install_script}" OR IS_DIRECTORY "${install_script}" OR
     IS_SYMLINK "${install_script}")
    set(${out_reason} "missing-install-script" PARENT_SCOPE)
    return()
  endif()
  set(${out_bin} "${bin_real}" PARENT_SCOPE)
endfunction()

function(_gbl_libretro_check_scratch bin scratch out_reason)
  set(${out_reason} "" PARENT_SCOPE)
  _gbl_libretro_resolve_bin("${bin}" bin_real bin_reason)
  if(NOT bin_reason STREQUAL "")
    set(${out_reason} "${bin_reason}" PARENT_SCOPE)
    return()
  endif()

  get_filename_component(scratch_abs "${scratch}" ABSOLUTE)
  if(IS_SYMLINK "${scratch_abs}" OR NOT EXISTS "${scratch_abs}" OR
     NOT IS_DIRECTORY "${scratch_abs}")
    set(${out_reason} "unsafe-scratch-directory" PARENT_SCOPE)
    return()
  endif()
  get_filename_component(scratch_parent "${scratch_abs}" DIRECTORY)
  get_filename_component(scratch_parent_real "${scratch_parent}" REALPATH)
  get_filename_component(scratch_name "${scratch_abs}" NAME)
  if(NOT scratch_parent_real STREQUAL bin_real OR
     NOT scratch_name MATCHES "^gamebloke-phase25-libretro-[a-z0-9-]+\\.[A-Za-z0-9]+$")
    set(${out_reason} "scratch-outside-build-root" PARENT_SCOPE)
    return()
  endif()
  get_property(allocated_scratch GLOBAL PROPERTY GBL_LIBRETRO_ALLOCATED_SCRATCHES)
  list(FIND allocated_scratch "${scratch_abs}" allocated_index)
  if(allocated_index EQUAL -1)
    set(${out_reason} "scratch-not-allocated-by-this-run" PARENT_SCOPE)
    return()
  endif()
  set(marker "${scratch_abs}/.gbl-phase25-scratch")
  if(NOT EXISTS "${marker}" OR IS_DIRECTORY "${marker}" OR IS_SYMLINK "${marker}")
    set(${out_reason} "scratch-marker-missing" PARENT_SCOPE)
    return()
  endif()
  file(READ "${marker}" marker_contents)
  if(NOT marker_contents STREQUAL "${scratch_abs}\n")
    set(${out_reason} "scratch-marker-mismatch" PARENT_SCOPE)
    return()
  endif()
endfunction()

function(gbl_libretro_make_scratch bin tag out_path)
  set(${out_path} "" PARENT_SCOPE)
  if(NOT tag MATCHES "^[a-z0-9-]+$")
    message(FATAL_ERROR "libretro-package: invalid scratch tag")
  endif()
  _gbl_libretro_resolve_bin("${bin}" bin_real bin_reason)
  if(NOT bin_reason STREQUAL "")
    message(FATAL_ERROR "libretro-package: ${bin_reason}")
  endif()

  execute_process(
    COMMAND mktemp -d "${bin_real}/gamebloke-phase25-libretro-${tag}.XXXXXXXXXX"
    RESULT_VARIABLE mktemp_result
    OUTPUT_VARIABLE scratch_output
    ERROR_VARIABLE mktemp_error
    OUTPUT_STRIP_TRAILING_WHITESPACE)
  if(NOT "${mktemp_result}" STREQUAL "0" OR scratch_output STREQUAL "")
    message(FATAL_ERROR
      "libretro-package: scratch-allocation-failed: ${mktemp_error}")
  endif()
  get_filename_component(scratch_abs "${scratch_output}" ABSOLUTE)
  if(IS_SYMLINK "${scratch_abs}" OR NOT EXISTS "${scratch_abs}" OR
     NOT IS_DIRECTORY "${scratch_abs}")
    message(FATAL_ERROR "libretro-package: unsafe-scratch-directory")
  endif()
  get_filename_component(scratch_parent "${scratch_abs}" DIRECTORY)
  get_filename_component(scratch_parent_real "${scratch_parent}" REALPATH)
  get_filename_component(scratch_name "${scratch_abs}" NAME)
  if(NOT scratch_parent_real STREQUAL bin_real OR
     NOT scratch_name MATCHES "^gamebloke-phase25-libretro-${tag}\\.[A-Za-z0-9]+$")
    message(FATAL_ERROR "libretro-package: scratch-outside-build-root")
  endif()

  set_property(GLOBAL APPEND PROPERTY GBL_LIBRETRO_ALLOCATED_SCRATCHES "${scratch_abs}")
  set(marker "${scratch_abs}/.gbl-phase25-scratch")
  execute_process(
    COMMAND "${CMAKE_COMMAND}" -E echo "${scratch_abs}"
    OUTPUT_FILE "${marker}"
    RESULT_VARIABLE marker_result
    ERROR_VARIABLE marker_error)
  if(NOT "${marker_result}" STREQUAL "0" OR NOT EXISTS "${marker}" OR
     IS_SYMLINK "${marker}")
    execute_process(COMMAND "${CMAKE_COMMAND}" -E rm -r "${scratch_abs}"
      RESULT_VARIABLE cleanup_result ERROR_VARIABLE cleanup_error)
    if(NOT "${cleanup_result}" STREQUAL "0" OR EXISTS "${scratch_abs}" OR
       IS_SYMLINK "${scratch_abs}")
      message(FATAL_ERROR
        "libretro-package: scratch-marker-failed; cleanup-failed=${cleanup_result} ${cleanup_error}")
    endif()
    message(FATAL_ERROR "libretro-package: scratch-marker-failed; cleanup-verified: ${marker_error}")
  endif()
  file(READ "${marker}" marker_contents)
  if(NOT marker_contents STREQUAL "${scratch_abs}\n")
    execute_process(COMMAND "${CMAKE_COMMAND}" -E rm -r "${scratch_abs}"
      RESULT_VARIABLE cleanup_result ERROR_VARIABLE cleanup_error)
    if(NOT "${cleanup_result}" STREQUAL "0" OR EXISTS "${scratch_abs}" OR
       IS_SYMLINK "${scratch_abs}")
      message(FATAL_ERROR
        "libretro-package: scratch-marker-mismatch; cleanup-failed=${cleanup_result} ${cleanup_error}")
    endif()
    message(FATAL_ERROR "libretro-package: scratch-marker-mismatch; cleanup-verified")
  endif()
  set(${out_path} "${scratch_abs}" PARENT_SCOPE)
endfunction()

function(gbl_libretro_remove_scratch bin scratch)
  _gbl_libretro_check_scratch("${bin}" "${scratch}" scratch_reason)
  if(NOT scratch_reason STREQUAL "")
    message(FATAL_ERROR "libretro-package: cleanup-refused: ${scratch_reason}")
  endif()
  get_filename_component(scratch_abs "${scratch}" ABSOLUTE)
  execute_process(
    COMMAND "${CMAKE_COMMAND}" -E rm -r "${scratch_abs}"
    RESULT_VARIABLE remove_result
    OUTPUT_VARIABLE remove_stdout
    ERROR_VARIABLE remove_stderr)
  if(NOT "${remove_result}" STREQUAL "0" OR EXISTS "${scratch_abs}" OR
     IS_SYMLINK "${scratch_abs}")
    message(FATAL_ERROR
      "libretro-package: cleanup-failed: ${remove_result}; ${remove_stdout}${remove_stderr}")
  endif()
  get_property(allocated_scratch GLOBAL PROPERTY GBL_LIBRETRO_ALLOCATED_SCRATCHES)
  list(REMOVE_ITEM allocated_scratch "${scratch_abs}")
  set_property(GLOBAL PROPERTY GBL_LIBRETRO_ALLOCATED_SCRATCHES "${allocated_scratch}")
endfunction()

function(_gbl_libretro_regular_file path out_regular)
  set(${out_regular} FALSE PARENT_SCOPE)
  if(NOT EXISTS "${path}" OR IS_DIRECTORY "${path}" OR IS_SYMLINK "${path}")
    return()
  endif()
  execute_process(
    COMMAND /bin/sh -c "test -f \"\$1\" && test ! -L \"\$1\"" gbl-check "${path}"
    RESULT_VARIABLE file_test_result
    OUTPUT_QUIET
    ERROR_QUIET)
  if("${file_test_result}" STREQUAL "0")
    set(${out_regular} TRUE PARENT_SCOPE)
  endif()
endfunction()

function(_gbl_libretro_hash path out_hash out_reason)
  set(${out_hash} "" PARENT_SCOPE)
  set(${out_reason} "" PARENT_SCOPE)
  execute_process(
    COMMAND "${CMAKE_COMMAND}" -E sha256sum "${path}"
    RESULT_VARIABLE hash_result
    OUTPUT_VARIABLE hash_output
    ERROR_VARIABLE hash_error
    OUTPUT_STRIP_TRAILING_WHITESPACE)
  if(NOT "${hash_result}" STREQUAL "0")
    set(${out_reason} "hash-failed:${hash_error}" PARENT_SCOPE)
    return()
  endif()
  string(REGEX MATCH "^([0-9A-Fa-f]+)[ \t]" hash_match "${hash_output}")
  set(hash_value "${CMAKE_MATCH_1}")
  string(LENGTH "${hash_value}" hash_length)
  if(NOT hash_length EQUAL 64)
    set(${out_reason} "hash-output-invalid" PARENT_SCOPE)
    return()
  endif()
  set(${out_hash} "${hash_value}" PARENT_SCOPE)
endfunction()

function(gbl_libretro_install_and_move bin config scratch build_module metadata_source out_prefix out_reason)
  set(${out_prefix} "" PARENT_SCOPE)
  set(${out_reason} "" PARENT_SCOPE)
  set(GBL_LIBRETRO_DETAIL "" PARENT_SCOPE)
  _gbl_libretro_resolve_bin("${bin}" bin_real bin_reason)
  if(NOT bin_reason STREQUAL "")
    set(${out_reason} "${bin_reason}" PARENT_SCOPE)
    return()
  endif()
  _gbl_libretro_check_scratch("${bin_real}" "${scratch}" scratch_reason)
  if(NOT scratch_reason STREQUAL "")
    set(${out_reason} "${scratch_reason}" PARENT_SCOPE)
    return()
  endif()

  get_filename_component(scratch_abs "${scratch}" ABSOLUTE)
  set(original_prefix "${scratch_abs}/component-original")
  set(moved_prefix "${scratch_abs}/component-moved")
  if(EXISTS "${original_prefix}" OR IS_SYMLINK "${original_prefix}" OR
     EXISTS "${moved_prefix}" OR IS_SYMLINK "${moved_prefix}")
    set(${out_reason} "prefix-already-exists" PARENT_SCOPE)
    return()
  endif()
  set(install_command "${CMAKE_COMMAND}" -E env --unset=DESTDIR
    "${CMAKE_COMMAND}" --install "${bin_real}"
    --component GameblokeLibretro --prefix "${original_prefix}")
  if(NOT "${config}" STREQUAL "")
    list(APPEND install_command --config "${config}")
  endif()
  execute_process(
    COMMAND ${install_command}
    RESULT_VARIABLE install_result
    OUTPUT_VARIABLE install_stdout
    ERROR_VARIABLE install_stderr)
  if(NOT "${install_result}" STREQUAL "0")
    set(${out_reason} "component-install-failed" PARENT_SCOPE)
    set(GBL_LIBRETRO_DETAIL "${install_stdout}${install_stderr}" PARENT_SCOPE)
    return()
  endif()
  if(NOT EXISTS "${original_prefix}" OR NOT IS_DIRECTORY "${original_prefix}" OR
     IS_SYMLINK "${original_prefix}")
    set(${out_reason} "component-prefix-missing" PARENT_SCOPE)
    return()
  endif()

  execute_process(
    COMMAND "${CMAKE_COMMAND}" -E rename "${original_prefix}" "${moved_prefix}"
    RESULT_VARIABLE move_result
    OUTPUT_VARIABLE move_stdout
    ERROR_VARIABLE move_stderr)
  if(NOT "${move_result}" STREQUAL "0" OR EXISTS "${original_prefix}" OR
     IS_SYMLINK "${original_prefix}")
    set(${out_reason} "component-move-failed" PARENT_SCOPE)
    set(GBL_LIBRETRO_DETAIL "${move_stdout}${move_stderr}" PARENT_SCOPE)
    return()
  endif()
  if(NOT EXISTS "${moved_prefix}" OR NOT IS_DIRECTORY "${moved_prefix}" OR
     IS_SYMLINK "${moved_prefix}")
    set(${out_reason} "moved-prefix-missing" PARENT_SCOPE)
    return()
  endif()
  set(${out_prefix} "${moved_prefix}" PARENT_SCOPE)
endfunction()

function(gbl_libretro_check_layout prefix build_module metadata_source out_reason)
  set(${out_reason} "" PARENT_SCOPE)
  set(GBL_LIBRETRO_DETAIL "" PARENT_SCOPE)
  if(CMAKE_HOST_SYSTEM_NAME STREQUAL "Linux")
    set(expected_module_name "gamebloke_libretro.so")
  elseif(CMAKE_HOST_SYSTEM_NAME STREQUAL "Darwin")
    set(expected_module_name "gamebloke_libretro.dylib")
  else()
    set(${out_reason} "unsupported-host" PARENT_SCOPE)
    return()
  endif()
  get_filename_component(build_module_name "${build_module}" NAME)
  if(NOT build_module_name STREQUAL expected_module_name)
    set(${out_reason} "build-module-basename-mismatch" PARENT_SCOPE)
    set(GBL_LIBRETRO_DETAIL
      "expected=${expected_module_name}; actual=${build_module_name}" PARENT_SCOPE)
    return()
  endif()
  foreach(source_file IN ITEMS "${build_module}" "${metadata_source}")
    _gbl_libretro_regular_file("${source_file}" source_is_regular)
    if(NOT source_is_regular)
      set(${out_reason} "source-file-not-regular" PARENT_SCOPE)
      set(GBL_LIBRETRO_DETAIL "${source_file}" PARENT_SCOPE)
      return()
    endif()
  endforeach()

  get_filename_component(prefix_abs "${prefix}" ABSOLUTE)
  if(IS_SYMLINK "${prefix_abs}")
    set(${out_reason} "symlinked-prefix" PARENT_SCOPE)
    return()
  endif()
  if(NOT EXISTS "${prefix_abs}" OR NOT IS_DIRECTORY "${prefix_abs}")
    set(${out_reason} "missing-prefix" PARENT_SCOPE)
    return()
  endif()
  set(module_relpath "lib/libretro/${expected_module_name}")
  set(metadata_relpath "share/libretro/info/gamebloke_libretro.info")
  foreach(relative_dir IN ITEMS lib lib/libretro share share/libretro share/libretro/info)
    set(directory_path "${prefix_abs}/${relative_dir}")
    if(IS_SYMLINK "${directory_path}")
      set(${out_reason} "symlinked-component" PARENT_SCOPE)
      set(GBL_LIBRETRO_DETAIL "${relative_dir}" PARENT_SCOPE)
      return()
    endif()
    if(NOT EXISTS "${directory_path}" OR NOT IS_DIRECTORY "${directory_path}")
      if(relative_dir MATCHES "^lib(/|$)")
        set(${out_reason} "missing-module" PARENT_SCOPE)
      else()
        set(${out_reason} "missing-metadata" PARENT_SCOPE)
      endif()
      return()
    endif()
  endforeach()

  set(module_path "${prefix_abs}/${module_relpath}")
  if(NOT EXISTS "${module_path}")
    set(${out_reason} "missing-module" PARENT_SCOPE)
    return()
  endif()
  _gbl_libretro_regular_file("${module_path}" module_is_regular)
  if(NOT module_is_regular)
    set(${out_reason} "module-not-regular" PARENT_SCOPE)
    return()
  endif()

  set(metadata_path "${prefix_abs}/${metadata_relpath}")
  if(NOT EXISTS "${metadata_path}")
    file(GLOB alternate_info_files LIST_DIRECTORIES FALSE
      "${prefix_abs}/share/libretro/info/*.info")
    if(alternate_info_files)
      set(${out_reason} "misnamed-metadata" PARENT_SCOPE)
    else()
      set(${out_reason} "missing-metadata" PARENT_SCOPE)
    endif()
    return()
  endif()
  _gbl_libretro_regular_file("${metadata_path}" metadata_is_regular)
  if(NOT metadata_is_regular)
    set(${out_reason} "metadata-not-regular" PARENT_SCOPE)
    return()
  endif()

  file(GLOB_RECURSE all_entries LIST_DIRECTORIES TRUE
    RELATIVE "${prefix_abs}" "${prefix_abs}/*")
  foreach(relative_entry IN LISTS all_entries)
    if(IS_SYMLINK "${prefix_abs}/${relative_entry}")
      set(${out_reason} "symlinked-entry" PARENT_SCOPE)
      set(GBL_LIBRETRO_DETAIL "${relative_entry}" PARENT_SCOPE)
      return()
    endif()
  endforeach()
  file(GLOB_RECURSE installed_files LIST_DIRECTORIES FALSE
    RELATIVE "${prefix_abs}" "${prefix_abs}/*")
  list(SORT installed_files)
  set(expected_files "${module_relpath}" "${metadata_relpath}")
  list(SORT expected_files)
  if(NOT "${installed_files}" STREQUAL "${expected_files}")
    set(${out_reason} "unexpected-layout" PARENT_SCOPE)
    set(GBL_LIBRETRO_DETAIL
      "expected=${expected_files}; actual=${installed_files}" PARENT_SCOPE)
    return()
  endif()

  _gbl_libretro_hash("${build_module}" build_module_hash module_hash_reason)
  if(NOT module_hash_reason STREQUAL "")
    set(${out_reason} "${module_hash_reason}" PARENT_SCOPE)
    return()
  endif()
  _gbl_libretro_hash("${module_path}" installed_module_hash module_hash_reason)
  if(NOT module_hash_reason STREQUAL "")
    set(${out_reason} "${module_hash_reason}" PARENT_SCOPE)
    return()
  endif()
  if(NOT build_module_hash STREQUAL installed_module_hash)
    set(${out_reason} "module-identity-mismatch" PARENT_SCOPE)
    set(GBL_LIBRETRO_DETAIL
      "build=${build_module_hash}; installed=${installed_module_hash}" PARENT_SCOPE)
    return()
  endif()
  _gbl_libretro_hash("${metadata_source}" source_metadata_hash metadata_hash_reason)
  if(NOT metadata_hash_reason STREQUAL "")
    set(${out_reason} "${metadata_hash_reason}" PARENT_SCOPE)
    return()
  endif()
  _gbl_libretro_hash("${metadata_path}" installed_metadata_hash metadata_hash_reason)
  if(NOT metadata_hash_reason STREQUAL "")
    set(${out_reason} "${metadata_hash_reason}" PARENT_SCOPE)
    return()
  endif()
  if(NOT source_metadata_hash STREQUAL installed_metadata_hash)
    set(${out_reason} "metadata-identity-mismatch" PARENT_SCOPE)
    set(GBL_LIBRETRO_DETAIL
      "source=${source_metadata_hash}; installed=${installed_metadata_hash}" PARENT_SCOPE)
    return()
  endif()
endfunction()
