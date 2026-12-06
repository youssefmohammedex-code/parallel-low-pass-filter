cmake_minimum_required(VERSION 3.16)
project(ParallelLowPassFilter C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release)
endif()

# All programs end up in build/bin
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin)

# Shared code (image I/O, blur, arguments, timing), built once and linked into every program.
file(GLOB COMMON_SRC CONFIGURE_DEPENDS common/*.cpp)
add_library(lpf_common STATIC ${COMMON_SRC})
target_include_directories(lpf_common PUBLIC common)

# Builds one version from the .cpp files in its folder.
# A folder with no sources yet is skipped, so the build works while code is still being written.
function(add_version target dir)
  file(GLOB SRC CONFIGURE_DEPENDS ${dir}/*.cpp)
  if(NOT SRC)
    message(STATUS "${dir}/ has no sources yet: skipping ${target}")
    return()
  endif()
  add_executable(${target} ${SRC})
  target_link_libraries(${target} PRIVATE lpf_common)
endfunction()

add_version(lpf_sequential sequential)

add_version(lpf_openmp openmp)
if(TARGET lpf_openmp)
  find_package(OpenMP REQUIRED)
  target_link_libraries(lpf_openmp PRIVATE OpenMP::OpenMP_CXX)
endif()

add_version(lpf_mpi mpi)
if(TARGET lpf_mpi)
  find_package(MPI REQUIRED)
  target_link_libraries(lpf_mpi PRIVATE MPI::MPI_CXX)
endif()

# Unit tests for the shared code (run with: ctest --test-dir build -C Release)
enable_testing()
add_executable(test_blur tests/test_blur.cpp)
target_link_libraries(test_blur PRIVATE lpf_common)
add_test(NAME test_blur COMMAND test_blur WORKING_DIRECTORY ${CMAKE_BINARY_DIR})
