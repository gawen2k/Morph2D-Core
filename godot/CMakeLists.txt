set(GODOTCPP_BUILD_PROFILE "${CMAKE_CURRENT_SOURCE_DIR}/profile.json" CACHE FILEPATH "Probe API")
set(GODOTCPP_DISABLE_EXCEPTIONS OFF CACHE BOOL "SDK diagnostics use exceptions")
# The 4.5 binding's debug allocation layout depends on padding in the host.
# Release export templates do not provide that padding.
if(CMAKE_CROSSCOMPILING)
    set(GODOTCPP_TARGET "template_release" CACHE STRING "Match the Godot export template" FORCE)
endif()
add_subdirectory("${MORPH2D_GODOT_CPP}" godot-cpp EXCLUDE_FROM_ALL)
add_library(morph2d_godot SHARED extension.cpp)
target_link_libraries(morph2d_godot PRIVATE morph2d godot::cpp)
set(scene "${CMAKE_CURRENT_BINARY_DIR}/project")
set_target_properties(morph2d_godot PROPERTIES
    PREFIX ""
    LIBRARY_OUTPUT_DIRECTORY "${scene}/bin$<0:>"
    RUNTIME_OUTPUT_DIRECTORY "${scene}/bin$<0:>")
foreach(file project.godot flag.tscn flag.gd morph2d.gdextension)
    configure_file("project/${file}" "${scene}/${file}" COPYONLY)
endforeach()
configure_file("../examples/flag.m2d" "${scene}/flag.m2d" COPYONLY)
configure_file("../examples/hierarchy.m2d" "${scene}/hierarchy.m2d" COPYONLY)
# Load the built extension at startup, including the first headless import.
file(GENERATE OUTPUT "${scene}/.godot/extension_list.cfg" CONTENT "res://morph2d.gdextension\n")
if(EMSCRIPTEN)
    # Godot does not supply a C++ exception tag. Include the PIC exception runtime.
    target_link_options(morph2d_godot PRIVATE -sSIDE_MODULE=1 -fwasm-exceptions)
    target_link_libraries(morph2d_godot PRIVATE c++abi-legacyexcept unwind-legacyexcept)
    target_compile_options(morph2d_godot PRIVATE -fwasm-exceptions)
    target_compile_options(morph2d PRIVATE -fPIC -fwasm-exceptions)
    set_target_properties(morph2d_godot PROPERTIES SUFFIX ".wasm")
endif()

set(MORPH2D_GODOT_EXECUTABLE "" CACHE FILEPATH "Godot host for the optional headless test")
if(BUILD_TESTING AND MORPH2D_GODOT_EXECUTABLE AND NOT CMAKE_CROSSCOMPILING)
    add_test(NAME godot_import COMMAND "${MORPH2D_GODOT_EXECUTABLE}" --headless --path "${scene}" --import)
    add_test(NAME godot_flag COMMAND "${MORPH2D_GODOT_EXECUTABLE}" --headless --path "${scene}" -- --verify)
    set_tests_properties(godot_import PROPERTIES FIXTURES_SETUP godot_project TIMEOUT 60)
    set_tests_properties(godot_flag PROPERTIES FIXTURES_REQUIRED godot_project TIMEOUT 30
        PASS_REGULAR_EXPRESSION "Morph2D hierarchy OK: 9 poses")
    set_tests_properties(godot_import godot_flag PROPERTIES FAIL_REGULAR_EXPRESSION "ERROR:")
endif()
