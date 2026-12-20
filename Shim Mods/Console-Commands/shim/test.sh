#!/bin/sh
# Build and run the Console Commands shim's native unit tests.
set -eu
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -I. -I../../shim_common -o /tmp/opencode/test_console_commands \
    tests/test_main.cpp console_config.cpp command_table.cpp engine_api.cpp handlers_government.cpp \
    ../../shim_common/shim_log.cpp ../../shim_common/shim_country.cpp
/tmp/opencode/test_console_commands
