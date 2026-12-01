cmake_minimum_required(VERSION 3.25)

# This driver is deliberately local-only. Refuse CI before validating or using
# the generated diagnostic, and before allocating any scratch directories.
if(NOT "$ENV{CI}" STREQUAL "")
  message(FATAL_ERROR
    "libretro.relocated_consumer: local-libretro tests are prohibited when CI is set")
endif()

if(NOT DEFINED CONFIG)
  set(CONFIG "")
endif()
foreach(required IN ITEMS BIN BUILD_MODULE METADATA_SOURCE CONSUMER IMAGE MODE)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR
      "libretro.relocated_consumer: usage: -D${required}= is required")
  endif()
endforeach()
if(NOT MODE MATCHES "^(audio|artifact-controls)$")
  message(FATAL_ERROR
    "libretro.relocated_consumer: unsupported mode '${MODE}'")
endif()

include("${CMAKE_CURRENT_LIST_DIR}/libretro_install_helpers.cmake")

function(gbl_libretro_run_relocated_audio prefix build_module metadata_source
    consumer image cwd out_reason out_child_status out_output)
  set(${out_reason} "" PARENT_SCOPE)
  set(${out_child_status} "not-run" PARENT_SCOPE)
  set(${out_output} "" PARENT_SCOPE)

  # Package validation is the launch gate. A bad or redirected artifact must
  # never be passed to the dynamic consumer.
  gbl_libretro_check_layout("${prefix}" "${build_module}"
    "${metadata_source}" preflight_reason)
  if(NOT preflight_reason STREQUAL "")
    set(${out_reason} "${preflight_reason}" PARENT_SCOPE)
    set(${out_output} "${GBL_LIBRETRO_DETAIL}" PARENT_SCOPE)
    return()
  endif()

  # The shared preflight has already checked the platform-specific basename.
  get_filename_component(module_name "${build_module}" NAME)
  get_filename_component(prefix_abs "${prefix}" ABSOLUTE)
  get_filename_component(module_path
    "${prefix_abs}/lib/libretro/${module_name}" ABSOLUTE)
  get_filename_component(image_abs "${image}" ABSOLUTE)
  get_filename_component(cwd_abs "${cwd}" ABSOLUTE)
  _gbl_libretro_regular_file("${consumer}" consumer_is_regular)
  if(NOT consumer_is_regular OR NOT IS_DIRECTORY "${cwd_abs}" OR
     NOT EXISTS "${image_abs}" OR IS_DIRECTORY "${image_abs}" OR
     IS_SYMLINK "${image_abs}")
    set(${out_reason} "consumer-input-invalid" PARENT_SCOPE)
    set(${out_output}
      "consumer=${consumer}; image=${image_abs}; cwd=${cwd_abs}" PARENT_SCOPE)
    return()
  endif()

  set(clean_env_command "${CMAKE_COMMAND}" -E env)
  foreach(loader_variable IN ITEMS
      LD_LIBRARY_PATH LD_PRELOAD DYLD_LIBRARY_PATH DYLD_FALLBACK_LIBRARY_PATH
      DYLD_FRAMEWORK_PATH DYLD_FALLBACK_FRAMEWORK_PATH DYLD_INSERT_LIBRARIES)
    list(APPEND clean_env_command "--unset=${loader_variable}")
  endforeach()
  list(APPEND clean_env_command "${consumer}" audio "${module_path}" "${image_abs}")
  execute_process(
    COMMAND ${clean_env_command}
    WORKING_DIRECTORY "${cwd_abs}"
    TIMEOUT 80
    RESULT_VARIABLE child_result
    OUTPUT_VARIABLE child_stdout
    ERROR_VARIABLE child_stderr)
  set(${out_child_status} "${child_result}" PARENT_SCOPE)
  set(child_output "${child_stdout}${child_stderr}")
  if(NOT "${child_result}" STREQUAL "0")
    set(${out_reason} "consumer-failed" PARENT_SCOPE)
    set(${out_output} "${child_output}" PARENT_SCOPE)
    return()
  endif()

  string(REPLACE "\r" "" child_lines "${child_stdout}")
  string(REPLACE "\n" ";" child_lines "${child_lines}")
  foreach(required_pass IN ITEMS tracer audio input lifecycle)
    set(pass_found FALSE)
    foreach(line IN LISTS child_lines)
      if(line MATCHES "^PASS libretro\\.${required_pass}([ \t]|$)")
        set(pass_found TRUE)
        break()
      endif()
    endforeach()
    if(NOT pass_found)
      set(${out_reason} "consumer-missing-pass-${required_pass}" PARENT_SCOPE)
      set(${out_output} "${child_output}" PARENT_SCOPE)
      return()
    endif()
  endforeach()
  set(${out_output} "${child_output}" PARENT_SCOPE)
endfunction()

function(_gbl_relocated_copy_prefix source destination out_reason)
  set(${out_reason} "" PARENT_SCOPE)
  if(EXISTS "${destination}" OR IS_SYMLINK "${destination}")
    set(${out_reason} "control-prefix-already-exists" PARENT_SCOPE)
    return()
  endif()
  execute_process(
    COMMAND "${CMAKE_COMMAND}" -E copy_directory "${source}" "${destination}"
    RESULT_VARIABLE copy_result
    OUTPUT_VARIABLE copy_stdout
    ERROR_VARIABLE copy_stderr)
  if(NOT "${copy_result}" STREQUAL "0" OR
     NOT EXISTS "${destination}" OR NOT IS_DIRECTORY "${destination}" OR
     IS_SYMLINK "${destination}")
    set(${out_reason} "control-prefix-copy-failed" PARENT_SCOPE)
    set(GBL_LIBRETRO_DETAIL "${copy_stdout}${copy_stderr}" PARENT_SCOPE)
  endif()
endfunction()

function(_gbl_relocated_expect_refusal expected_reason prefix probe image cwd
    marker out_reason out_detail)
  set(${out_reason} "" PARENT_SCOPE)
  set(${out_detail} "" PARENT_SCOPE)
  gbl_libretro_run_relocated_audio("${prefix}" "${BUILD_MODULE_ABS}"
    "${METADATA_SOURCE_ABS}" "${probe}" "${image}" "${cwd}"
    actual_reason child_status child_output)
  if(NOT "${actual_reason}" STREQUAL "${expected_reason}")
    set(${out_reason} "wrong-preflight-reason" PARENT_SCOPE)
    set(${out_detail}
      "expected=${expected_reason}; actual=${actual_reason}; child-status=${child_status}; ${child_output}"
      PARENT_SCOPE)
  elseif(NOT "${child_status}" STREQUAL "not-run")
    set(${out_reason} "preflight-launched-consumer" PARENT_SCOPE)
    set(${out_detail}
      "expected child-status=not-run; actual=${child_status}; ${child_output}"
      PARENT_SCOPE)
  elseif(EXISTS "${marker}" OR IS_SYMLINK "${marker}")
    set(${out_reason} "preflight-probe-marker-present" PARENT_SCOPE)
    set(${out_detail} "marker=${marker}" PARENT_SCOPE)
  endif()
endfunction()

function(gbl_relocated_consumer_main)
  foreach(input IN ITEMS BIN BUILD_MODULE METADATA_SOURCE CONSUMER IMAGE)
    get_filename_component("${input}_ABS" "${${input}}" ABSOLUTE)
  endforeach()
  _gbl_libretro_resolve_bin("${BIN_ABS}" bin_real bin_reason)
  if(NOT bin_reason STREQUAL "")
    message(FATAL_ERROR "libretro.relocated_consumer: ${bin_reason}")
  endif()
  foreach(input IN ITEMS BUILD_MODULE METADATA_SOURCE CONSUMER IMAGE)
    _gbl_libretro_regular_file("${${input}_ABS}" input_is_regular)
    if(NOT input_is_regular)
      message(FATAL_ERROR
        "libretro.relocated_consumer: input-not-regular: ${input}=${${input}_ABS}")
    endif()
  endforeach()

  gbl_libretro_make_scratch("${bin_real}" relocated-consumer scratch)
  set(failure "")
  set(detail "")
  gbl_libretro_install_and_move("${bin_real}" "${CONFIG}" "${scratch}"
    "${BUILD_MODULE_ABS}" "${METADATA_SOURCE_ABS}" moved_prefix install_reason)
  if(NOT install_reason STREQUAL "")
    set(failure "${install_reason}")
    set(detail "${GBL_LIBRETRO_DETAIL}")
  elseif(MODE STREQUAL "audio")
    set(consumer_cwd "${scratch}/consumer-working-directory")
    file(MAKE_DIRECTORY "${consumer_cwd}")
    if(NOT IS_DIRECTORY "${consumer_cwd}")
      set(failure "consumer-working-directory-create-failed")
    else()
      gbl_libretro_run_relocated_audio("${moved_prefix}" "${BUILD_MODULE_ABS}"
        "${METADATA_SOURCE_ABS}" "${CONSUMER_ABS}" "${IMAGE_ABS}"
        "${consumer_cwd}" consumer_reason child_status consumer_output)
      if(NOT consumer_reason STREQUAL "")
        set(failure "${consumer_reason}")
        set(detail "child-status=${child_status}; ${consumer_output}")
      elseif(NOT "${child_status}" STREQUAL "0")
        set(failure "consumer-failed")
        set(detail "child-status=${child_status}; ${consumer_output}")
      else()
        get_filename_component(module_name "${BUILD_MODULE_ABS}" NAME)
        set(detail
          "module=${moved_prefix}/lib/libretro/${module_name}\n${consumer_output}")
      endif()
    endif()
  else()
    gbl_libretro_check_layout("${moved_prefix}" "${BUILD_MODULE_ABS}"
      "${METADATA_SOURCE_ABS}" base_reason)
    if(NOT base_reason STREQUAL "")
      set(failure "base-package-preflight-${base_reason}")
      set(detail "${GBL_LIBRETRO_DETAIL}")
    endif()

    set(probe "${scratch}/launch-probe")
    if(failure STREQUAL "")
      file(WRITE "${probe}" "#!/bin/sh\n: > ./probe.marker\nexit 73\n")
      execute_process(
        COMMAND chmod u+x "${probe}"
        RESULT_VARIABLE chmod_result
        OUTPUT_VARIABLE chmod_stdout
        ERROR_VARIABLE chmod_stderr)
      execute_process(
        COMMAND /bin/sh -c "test -x \"\$1\"" gbl-check "${probe}"
        RESULT_VARIABLE executable_result
        OUTPUT_QUIET
        ERROR_QUIET)
      if(NOT "${chmod_result}" STREQUAL "0" OR
         NOT "${executable_result}" STREQUAL "0")
        set(failure "launch-probe-create-failed")
        set(detail "${chmod_stdout}${chmod_stderr}")
      endif()
    endif()

    if(failure STREQUAL "")
      get_filename_component(module_name "${BUILD_MODULE_ABS}" NAME)
      set(module_relpath "lib/libretro/${module_name}")
      set(metadata_relpath "share/libretro/info/gamebloke_libretro.info")
      set(control_lines "")

      foreach(control IN ITEMS missing-module missing-metadata misnamed-metadata)
        set(control_prefix "${scratch}/control-${control}")
        _gbl_relocated_copy_prefix("${moved_prefix}" "${control_prefix}"
          copy_reason)
        if(NOT copy_reason STREQUAL "")
          set(failure "${control}-${copy_reason}")
          set(detail "${GBL_LIBRETRO_DETAIL}")
          break()
        endif()

        if(control STREQUAL "missing-module")
          set(mutation_source "${control_prefix}/${module_relpath}")
          _gbl_libretro_regular_file("${mutation_source}" mutation_source_regular)
          if(NOT mutation_source_regular)
            set(failure "missing-module-control-source-missing")
          else()
            execute_process(
              COMMAND "${CMAKE_COMMAND}" -E rm "${mutation_source}"
              RESULT_VARIABLE mutation_result
              OUTPUT_VARIABLE mutation_stdout
              ERROR_VARIABLE mutation_stderr)
            if(NOT "${mutation_result}" STREQUAL "0" OR
               EXISTS "${mutation_source}" OR IS_SYMLINK "${mutation_source}")
              set(failure "missing-module-mutation-failed")
              set(detail "${mutation_stdout}${mutation_stderr}")
            endif()
          endif()
        elseif(control STREQUAL "missing-metadata")
          set(mutation_source "${control_prefix}/${metadata_relpath}")
          _gbl_libretro_regular_file("${mutation_source}" mutation_source_regular)
          if(NOT mutation_source_regular)
            set(failure "missing-metadata-control-source-missing")
          else()
            execute_process(
              COMMAND "${CMAKE_COMMAND}" -E rm "${mutation_source}"
              RESULT_VARIABLE mutation_result
              OUTPUT_VARIABLE mutation_stdout
              ERROR_VARIABLE mutation_stderr)
            if(NOT "${mutation_result}" STREQUAL "0" OR
               EXISTS "${mutation_source}" OR IS_SYMLINK "${mutation_source}")
              set(failure "missing-metadata-mutation-failed")
              set(detail "${mutation_stdout}${mutation_stderr}")
            endif()
          endif()
        else()
          set(mutation_source "${control_prefix}/${metadata_relpath}")
          set(mutation_target
            "${control_prefix}/share/libretro/info/gamebloke_libretro_wrong.info")
          _gbl_libretro_regular_file("${mutation_source}" mutation_source_regular)
          if(NOT mutation_source_regular OR
             EXISTS "${mutation_target}" OR IS_SYMLINK "${mutation_target}")
            set(failure "misnamed-metadata-control-source-missing")
          else()
            execute_process(
              COMMAND "${CMAKE_COMMAND}" -E rename
                "${mutation_source}" "${mutation_target}"
              RESULT_VARIABLE mutation_result
              OUTPUT_VARIABLE mutation_stdout
              ERROR_VARIABLE mutation_stderr)
            if(NOT "${mutation_result}" STREQUAL "0" OR
               EXISTS "${mutation_source}" OR IS_SYMLINK "${mutation_source}" OR
               NOT EXISTS "${mutation_target}" OR IS_DIRECTORY "${mutation_target}" OR
               IS_SYMLINK "${mutation_target}")
              set(failure "misnamed-metadata-mutation-failed")
              set(detail "${mutation_stdout}${mutation_stderr}")
            endif()
          endif()
        endif()

        if(NOT failure STREQUAL "")
          break()
        endif()
        set(control_cwd "${scratch}/working-${control}")
        file(MAKE_DIRECTORY "${control_cwd}")
        if(NOT IS_DIRECTORY "${control_cwd}")
          set(failure "${control}-working-directory-create-failed")
          break()
        endif()
        set(marker "${control_cwd}/probe.marker")
        _gbl_relocated_expect_refusal("${control}" "${control_prefix}"
          "${probe}" "${IMAGE_ABS}" "${control_cwd}" "${marker}"
          refusal_reason refusal_detail)
        if(NOT refusal_reason STREQUAL "")
          set(failure "${control}-${refusal_reason}")
          set(detail "${refusal_detail}")
          break()
        endif()
        string(APPEND control_lines "blocked launch: ${control}\n")
      endforeach()
    endif()

    if(failure STREQUAL "")
      set(positive_cwd "${scratch}/working-intact-positive-control")
      file(MAKE_DIRECTORY "${positive_cwd}")
      set(positive_marker "${positive_cwd}/probe.marker")
      if(NOT IS_DIRECTORY "${positive_cwd}")
        set(failure "positive-control-working-directory-create-failed")
      else()
        gbl_libretro_run_relocated_audio("${moved_prefix}" "${BUILD_MODULE_ABS}"
          "${METADATA_SOURCE_ABS}" "${probe}" "${IMAGE_ABS}"
          "${positive_cwd}" positive_reason positive_child_status positive_output)
        _gbl_libretro_regular_file("${positive_marker}" marker_is_regular)
        if(NOT positive_reason STREQUAL "consumer-failed" OR
           NOT "${positive_child_status}" STREQUAL "73" OR
           NOT marker_is_regular)
          set(failure "intact-positive-control-failed")
          set(detail
            "reason=${positive_reason}; child-status=${positive_child_status}; marker=${positive_marker}; ${positive_output}")
        else()
          string(APPEND control_lines
            "intact install reached launch probe: consumer-failed; child-status=73\n")
        endif()
      endif()
    endif()
    if(failure STREQUAL "")
      set(detail "${control_lines}")
    endif()
  endif()

  gbl_libretro_remove_scratch("${bin_real}" "${scratch}")
  if(NOT failure STREQUAL "")
    message(FATAL_ERROR "libretro.relocated_consumer: ${failure}: ${detail}")
  endif()
  if(MODE STREQUAL "audio")
    message("PASS: relocated Libretro audio consumer loaded from an unrelated working directory; ${detail}")
  else()
    message("PASS: package preflight blocked launch for missing-module, missing-metadata, and misnamed-metadata; ${detail}")
  endif()
endfunction()

gbl_relocated_consumer_main()
