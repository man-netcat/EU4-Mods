#!/bin/sh
# Build the Console Commands shim for EU4 v1.37.5.0 (Linux).
set -eu
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -fPIC -shared -o libconsole_commands.so \
    console_commands.cpp console_log.cpp engine_api.cpp console_config.cpp \
    command_table.cpp handlers_culture.cpp handlers_tech.cpp \
    handlers_government.cpp handlers_imperial.cpp handlers_rank.cpp
echo "built libconsole_commands.so"
