cmake_minimum_required(VERSION 3.25)
project(MacShellRefraction LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_AUTOMOC ON)
find_package(Qt6 REQUIRED COMPONENTS Core Gui Quick Widgets DBus)
find_package(KWin 6.8.3 EXACT REQUIRED)
# Deliberately no CMake install rule. packaging/renderer.py owns explicit installation/approval.
add_library(macshell_refraction MODULE refraction.cpp)
target_link_libraries(macshell_refraction PRIVATE KWin::kwin)
set_target_properties(macshell_refraction PROPERTIES PREFIX "" LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/plugins/kwin/effects/plugins")

# Pin the precise KWin build, including distribution rebuilds with the same version.
get_target_property(MACSHELL_KWIN_LIBRARY KWin::kwin IMPORTED_LOCATION_NOCONFIG)
if(NOT MACSHELL_KWIN_LIBRARY)
  message(FATAL_ERROR "Cannot determine exact KWin library for ABI fingerprint")
endif()
file(SHA256 "${MACSHELL_KWIN_LIBRARY}" MACSHELL_KWIN_SHA256)
target_compile_definitions(macshell_refraction PRIVATE MACSHELL_KWIN_LIBRARY="${MACSHELL_KWIN_LIBRARY}" MACSHELL_KWIN_SHA256="${MACSHELL_KWIN_SHA256}")
