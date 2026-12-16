#!/bin/sh
# Build the Dynamic Names and Flags shim for EU4 v1.37.5.0 (Linux).
# Addresses in dynamic_names_flags.cpp are for this exact binary build; if the game
# updates, re-derive them (nm -C eu4 | grep ...) and bump the constants.
set -eu
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -fPIC -shared -o libdynamic_names_flags.so dynamic_names_flags.cpp stubs.S
echo "built libdynamic_names_flags.so"
nm -D libdynamic_names_flags.so | head -n 20 || true
