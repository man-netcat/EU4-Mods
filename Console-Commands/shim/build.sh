#!/bin/sh
# Build the Console Commands shim for EU4 v1.37.5.0 (Linux).
set -eu
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -fPIC -shared -o libconsole_commands.so console_commands.cpp
echo "built libconsole_commands.so"
