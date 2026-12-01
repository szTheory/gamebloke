cmake_minimum_required(VERSION 3.25)

foreach(required IN ITEMS GBL_SOURCE_DIR GBL_BINARY_DIR
                          GBL_EXPECTED_BINARY_ROOT GBL_ARTIFACT_LEAF
                          GBL_TOOLCHAIN_LEAF)
  if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
    message(FATAL_ERROR "libretro-audio-preflight: missing ${required}")
  endif()
endforeach()
cmake_path(ABSOLUTE_PATH GBL_BINARY_DIR BASE_DIRECTORY "${GBL_SOURCE_DIR}"
  NORMALIZE OUTPUT_VARIABLE binary_configured)
if(NOT IS_DIRECTORY "${binary_configured}")
  message(FATAL_ERROR "libretro-audio-preflight: configured binary tree is missing")
endif()
if(IS_SYMLINK "${binary_configured}")
  message(FATAL_ERROR
    "libretro-audio-preflight: configured binary directory is a symlink")
endif()

file(REAL_PATH "${GBL_SOURCE_DIR}" source_real)
cmake_path(IS_PREFIX source_real "${binary_configured}" NORMALIZE
  binary_configured_inside_source)
if(NOT binary_configured_inside_source)
  message(FATAL_ERROR
    "libretro-audio-preflight: configured binary directory is outside the source tree")
endif()

# Reject symlinks in every component below the source root. Checking only the
# binary directory leaf misses an ignored parent symlink that redirects writes.
file(RELATIVE_PATH binary_relative "${source_real}" "${binary_configured}")
set(binary_walk "${source_real}")
if(NOT binary_relative STREQUAL ".")
  string(REPLACE "/" ";" binary_components "${binary_relative}")
  foreach(component IN LISTS binary_components)
    cmake_path(APPEND binary_walk "${component}")
    if(IS_SYMLINK "${binary_walk}")
      message(FATAL_ERROR
        "libretro-audio-preflight: binary path contains a symlinked directory")
    endif()
  endforeach()
endif()

file(REAL_PATH "${binary_configured}" binary_real)
if(NOT IS_ABSOLUTE "${GBL_EXPECTED_BINARY_ROOT}" OR
   NOT binary_real STREQUAL GBL_EXPECTED_BINARY_ROOT)
  message(FATAL_ERROR
    "libretro-audio-preflight: canonical binary directory differs from the generator root")
endif()
cmake_path(IS_PREFIX source_real "${binary_real}" NORMALIZE
  binary_real_inside_source)
if(NOT binary_real_inside_source)
  message(FATAL_ERROR
    "libretro-audio-preflight: canonical binary directory is outside the source tree")
endif()

set(generated_dir "${binary_configured}/generated")
set(output_dir "${generated_dir}/fixtures")
foreach(directory IN ITEMS "${generated_dir}" "${output_dir}")
  if(IS_SYMLINK "${directory}")
    message(FATAL_ERROR
      "libretro-audio-preflight: output path contains a symlinked directory")
  endif()
  if(EXISTS "${directory}" AND NOT IS_DIRECTORY "${directory}")
    message(FATAL_ERROR
      "libretro-audio-preflight: output path component is not a directory")
  endif()
endforeach()

cmake_path(APPEND binary_real generated fixtures OUTPUT_VARIABLE output_real)
cmake_path(IS_PREFIX binary_real "${output_real}" NORMALIZE inside_binary)
cmake_path(IS_PREFIX source_real "${output_real}" NORMALIZE output_inside_source)
if(NOT inside_binary OR NOT output_inside_source OR output_real STREQUAL binary_real)
  message(FATAL_ERROR
    "libretro-audio-preflight: canonical output directory escapes ignored build storage")
endif()

foreach(leaf IN ITEMS "${GBL_ARTIFACT_LEAF}" "${GBL_TOOLCHAIN_LEAF}")
  if(NOT leaf MATCHES "^[A-Za-z0-9._-]+$")
    message(FATAL_ERROR "libretro-audio-preflight: output name is not a leaf name")
  endif()
endforeach()
set(artifact "${output_dir}/${GBL_ARTIFACT_LEAF}")
set(toolchain "${generated_dir}/${GBL_TOOLCHAIN_LEAF}")
set(artifact_canonical "${output_real}/${GBL_ARTIFACT_LEAF}")
set(toolchain_canonical "${binary_real}/generated/${GBL_TOOLCHAIN_LEAF}")
foreach(leaf IN ITEMS "${artifact}" "${toolchain}")
  if(IS_SYMLINK "${leaf}")
    message(FATAL_ERROR "libretro-audio-preflight: output leaf is a symlink")
  endif()
  if(IS_DIRECTORY "${leaf}")
    message(FATAL_ERROR "libretro-audio-preflight: output leaf is a directory")
  endif()
endforeach()

# Check ordinary Git ignore behavior before creating any local-only bytes.
# Omitting --no-index means a tracked path is not reported as ignored.
foreach(path IN ITEMS "${GBL_BINARY_DIR}" "${binary_configured}"
                      "${binary_real}" "${artifact}" "${toolchain}"
                      "${artifact_canonical}" "${toolchain_canonical}")
  execute_process(
    COMMAND git check-ignore -q -- "${path}"
    WORKING_DIRECTORY "${GBL_SOURCE_DIR}"
    RESULT_VARIABLE ignore_result
    ERROR_QUIET)
  if(NOT "${ignore_result}" STREQUAL "0")
    message(FATAL_ERROR
      "libretro-audio-preflight: build tree and generated outputs must be ignored and untracked")
  endif()
endforeach()
foreach(path IN ITEMS "${artifact}" "${artifact_canonical}"
                      "${toolchain}" "${toolchain_canonical}")
  file(RELATIVE_PATH path_relative "${source_real}" "${path}")
  execute_process(
    COMMAND git ls-files --error-unmatch -- "${path_relative}"
    WORKING_DIRECTORY "${source_real}"
    RESULT_VARIABLE tracked_result
    OUTPUT_QUIET ERROR_QUIET)
  if("${tracked_result}" STREQUAL "0")
    message(FATAL_ERROR
      "libretro-audio-preflight: generated output path is already tracked")
  elseif(NOT "${tracked_result}" STREQUAL "1")
    message(FATAL_ERROR
      "libretro-audio-preflight: could not verify generated output tracking state")
  endif()
endforeach()

# Content-addressed prior files are verified by the generator through its
# opened directory handles; this script never follows, rewrites, or removes one.
