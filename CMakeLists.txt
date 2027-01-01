cmake_minimum_required(VERSION 3.20)

project(
    quantum-dot-tuning-publication
    LANGUAGES CXX
)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(fish-backend CONFIG REQUIRED)

add_executable(
    export-measurements
    src/export_measurements.cpp
)

target_link_libraries(
    export-measurements
    PRIVATE
        falcon::fish-viewer-adapter
)
