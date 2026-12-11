cmake_minimum_required(VERSION 3.20)
project(edgenerve VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

option(EDGENERVE_BUILD_TESTS "Build C++20 unit tests" ON)

add_library(edgenerve_core INTERFACE)
target_include_directories(edgenerve_core INTERFACE
    $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/cpp/include>
    $<INSTALL_INTERFACE:include>
)

if(MSVC)
    target_compile_options(edgenerve_core INTERFACE /W4 /WX)
else()
    target_compile_options(edgenerve_core INTERFACE -Wall -Wextra -Wpedantic -Werror)
endif()

add_library(edgenerve_c SHARED
    cpp/src/edgenerve_c.cpp
)
target_link_libraries(edgenerve_c PRIVATE edgenerve_core)
set_target_properties(edgenerve_c PROPERTIES
    OUTPUT_NAME "edgenerve"
    CXX_VISIBILITY_PRESET hidden
)

if(EDGENERVE_BUILD_TESTS)
    enable_testing()
    add_executable(edgenerve_cpp_tests cpp/tests/test_core.cpp)
    target_link_libraries(edgenerve_cpp_tests PRIVATE edgenerve_core)
    add_test(NAME edgenerve_cpp_tests COMMAND edgenerve_cpp_tests)
endif()
