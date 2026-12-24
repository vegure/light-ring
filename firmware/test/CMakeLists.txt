cmake_minimum_required(VERSION 3.16)
project(light_ring_tests C)

set(CMAKE_C_STANDARD 11)
set(CORE ${CMAKE_CURRENT_SOURCE_DIR}/../components/core)
file(GLOB CORE_SRCS ${CORE}/src/*.c)

add_executable(test_core test_core.c ${CORE_SRCS})
target_include_directories(test_core PRIVATE ${CORE}/include)
target_compile_options(test_core PRIVATE -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover)
target_link_options(test_core PRIVATE -fsanitize=address,undefined)
target_link_libraries(test_core m)

enable_testing()
add_test(NAME core COMMAND test_core)
