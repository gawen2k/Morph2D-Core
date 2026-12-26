cmake_minimum_required(VERSION 3.20)
project(Morph2D LANGUAGES CXX)

# All runtime targets inherit the same language requirement.
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_library(morph2d STATIC src/model.cpp src/motion.cpp src/evaluate.cpp src/render.cpp
            src/dynamics.cpp src/scene.cpp src/speech.cpp src/performer.cpp)
target_include_directories(morph2d PUBLIC $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include> $<INSTALL_INTERFACE:include>)
target_compile_features(morph2d PUBLIC cxx_std_20)
set_target_properties(morph2d PROPERTIES POSITION_INDEPENDENT_CODE ON)

add_library(morph2d_frame STATIC src/frame.cpp)
target_include_directories(morph2d_frame PUBLIC src)
target_link_libraries(morph2d_frame PUBLIC morph2d)
set_target_properties(morph2d_frame PROPERTIES POSITION_INDEPENDENT_CODE ON)

add_executable(morph2d_player examples/player.cpp)
target_link_libraries(morph2d_player PRIVATE morph2d_frame)
add_executable(morph2d_scene examples/scene.cpp)
target_link_libraries(morph2d_scene PRIVATE morph2d)

option(MORPH2D_AUTHORING "Build the optional ctypes bridge" OFF)
if(MORPH2D_AUTHORING)
    add_library(morph2d_authoring SHARED authoring/bridge.cpp authoring/exposure.cpp authoring/resample.cpp
                authoring/assemble.cpp authoring/perform.cpp)
    target_link_libraries(morph2d_authoring PRIVATE morph2d_frame)
    set_target_properties(morph2d_authoring PROPERTIES WINDOWS_EXPORT_ALL_SYMBOLS ON)
endif()

include(CTest)
if(BUILD_TESTING)
    add_executable(morph2d_tests tests/runtime.cpp)
    target_link_libraries(morph2d_tests PRIVATE morph2d)
    add_test(NAME runtime COMMAND morph2d_tests "${CMAKE_CURRENT_SOURCE_DIR}/examples/flag.m2d")
    add_executable(morph2d_hierarchy_tests tests/hierarchy.cpp)
    target_link_libraries(morph2d_hierarchy_tests PRIVATE morph2d)
    add_test(NAME hierarchy COMMAND morph2d_hierarchy_tests "${CMAKE_CURRENT_SOURCE_DIR}/examples/hierarchy.m2d")
    add_executable(morph2d_motion_tests tests/motion.cpp)
    target_link_libraries(morph2d_motion_tests PRIVATE morph2d)
    add_test(NAME motion COMMAND morph2d_motion_tests "${CMAKE_CURRENT_SOURCE_DIR}/examples/hierarchy.m2d")
    add_executable(morph2d_performer_tests tests/performer.cpp)
    target_link_libraries(morph2d_performer_tests PRIVATE morph2d)
    add_test(NAME performer COMMAND morph2d_performer_tests "${CMAKE_CURRENT_SOURCE_DIR}/authoring/motions")
    add_executable(morph2d_scene_tests tests/scene.cpp)
    target_link_libraries(morph2d_scene_tests PRIVATE morph2d)
    add_test(NAME scene COMMAND morph2d_scene_tests)
endif()

if(BUILD_TESTING AND MORPH2D_AUTHORING AND Python3_EXECUTABLE)
    add_test(NAME authoring_revisions COMMAND "${CMAKE_COMMAND}" -E env
        "MORPH2D_LIBRARY=$<TARGET_FILE:morph2d_authoring>"
        "MORPH2D_PLAYER=$<TARGET_FILE:morph2d_player>"
        "MORPH2D_SCENE=$<TARGET_FILE:morph2d_scene>"
        "${Python3_EXECUTABLE}" -m unittest discover -s tests -p "test_authoring*.py")
    set_tests_properties(authoring_revisions PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
endif()

set(MORPH2D_GODOT_CPP "" CACHE PATH "Optional godot-cpp checkout for the Godot probe")
if(MORPH2D_GODOT_CPP)
    add_subdirectory(godot)
endif()

include(GNUInstallDirs)
install(TARGETS morph2d EXPORT Morph2DTargets ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR})
install(EXPORT Morph2DTargets FILE Morph2DConfig.cmake NAMESPACE Morph2D::
        DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/Morph2D)
install(TARGETS morph2d_player morph2d_scene RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})
install(DIRECTORY include/morph2d DESTINATION include)
install(FILES LICENSE NOTICE THIRD_PARTY_NOTICES.md
        DESTINATION ${CMAKE_INSTALL_DATADIR}/morph2d)
install(DIRECTORY examples/consumer DESTINATION ${CMAKE_INSTALL_DATADIR}/morph2d)
install(FILES examples/flag.m2d examples/hierarchy.m2d DESTINATION ${CMAKE_INSTALL_DATADIR}/morph2d)
if(TARGET morph2d_godot)
    set(MORPH2D_GODOT_DEMO_DIR "${CMAKE_INSTALL_DATADIR}/morph2d/godot/project")
    install(TARGETS morph2d_godot
            LIBRARY DESTINATION "${MORPH2D_GODOT_DEMO_DIR}/bin"
            RUNTIME DESTINATION "${MORPH2D_GODOT_DEMO_DIR}/bin")
    install(FILES examples/flag.m2d examples/hierarchy.m2d
            DESTINATION "${MORPH2D_GODOT_DEMO_DIR}")
    install(FILES godot/project/project.godot godot/project/flag.tscn
                  godot/project/flag.gd godot/project/morph2d.gdextension
            DESTINATION "${MORPH2D_GODOT_DEMO_DIR}")
    install(FILES "${CMAKE_CURRENT_BINARY_DIR}/godot/project/.godot/extension_list.cfg"
            DESTINATION "${MORPH2D_GODOT_DEMO_DIR}/.godot")
    install(FILES "${MORPH2D_GODOT_CPP}/LICENSE.md"
            DESTINATION "${CMAKE_INSTALL_DATADIR}/morph2d"
            RENAME LICENSE.godot-cpp.md)
endif()

if(MORPH2D_AUTHORING)
    install(TARGETS morph2d_authoring LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
            RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})
    install(FILES examples/flag.m2d examples/viewer.html DESTINATION ${CMAKE_INSTALL_DATADIR}/morph2d/examples)
    install(DIRECTORY godot/project DESTINATION ${CMAKE_INSTALL_DATADIR}/morph2d/godot
            FILES_MATCHING PATTERN "*.gd" PATTERN "*.godot" PATTERN "*.tscn"
            PATTERN "*.gdextension" PATTERN "export_presets.cfg" PATTERN ".godot" EXCLUDE)
    install(DIRECTORY authoring DESTINATION ${CMAKE_INSTALL_DATADIR}/morph2d
            FILES_MATCHING PATTERN "*.py" PATTERN "*.motion" PATTERN "__pycache__" EXCLUDE)
    install(FILES web/page.html web/page.js DESTINATION ${CMAKE_INSTALL_DATADIR}/morph2d/web)
endif()
