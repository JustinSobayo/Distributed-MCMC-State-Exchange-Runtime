cmake_minimum_required(VERSION 3.20)

# C++ TCP PT coordinator — implement per
# docs/cpp_state_communication_implementation_plan.md
project(distributed_mcmc_state_exchange_runtime LANGUAGES CXX)
if(WIN32)
  message(FATAL_ERROR "Phase A coordinator uses POSIX sockets; build on Linux/HiPerGator")
endif()

include(FetchContent)
find_package(nlohmann_json QUIET)
if(NOT nlohmann_json_FOUND)
  FetchContent_Declare(nlohmann_json URL https://github.com/nlohmann/json/releases/download/v3.11.3/json.tar.xz DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
  FetchContent_MakeAvailable(nlohmann_json)
endif()
add_executable(pt_coordinator src/main.cpp src/coordinator.cpp src/protocol.cpp)
target_compile_features(pt_coordinator PRIVATE cxx_std_17)
target_include_directories(pt_coordinator PRIVATE include)
target_link_libraries(pt_coordinator PRIVATE nlohmann_json::nlohmann_json)
enable_testing()
add_executable(protocol_test tests/protocol_test.cpp src/protocol.cpp)
target_compile_features(protocol_test PRIVATE cxx_std_17)
target_include_directories(protocol_test PRIVATE include)
target_link_libraries(protocol_test PRIVATE nlohmann_json::nlohmann_json)
add_test(NAME protocol_test COMMAND protocol_test)
find_package(Python3 COMPONENTS Interpreter QUIET)
if(Python3_Interpreter_FOUND)
  add_test(NAME coordinator_mock COMMAND ${CMAKE_COMMAND} -E env
    PT_CPP_BINARY=$<TARGET_FILE:pt_coordinator>
    ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/integration_mock.py)
endif()
