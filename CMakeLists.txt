cmake_minimum_required(VERSION 3.16)
project(ParallelLowPassFilter C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release)
endif()

# All programs end up in build/bin
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin)

# Shared code (image I/O, kernel, borders, arguments, timing) is compiled into every program.
file(GLOB COMMON_SRC CONFIGURE_DEPENDS common/*.cpp common/*.c)

# Optional: used only if the team's image code needs OpenCV.
find_package(OpenCV QUIET)

# Builds one version from the .cpp/.c files in its folder.
# A folder with no sources yet is skipped, so the build works while code is still being written.
function(add_version target dir)
  file(GLOB SRC CONFIGURE_DEPENDS ${dir}/*.cpp ${dir}/*.c)
  if(NOT SRC)
    message(STATUS "${dir}/ has no sources yet: skipping ${target}")
    return()
  endif()
  add_executable(${target} ${SRC} ${COMMON_SRC})
  target_include_directories(${target} PRIVATE common)
  if(OpenCV_FOUND)
    target_include_directories(${target} PRIVATE ${OpenCV_INCLUDE_DIRS})
    target_link_libraries(${target} PRIVATE ${OpenCV_LIBS})
  endif()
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
