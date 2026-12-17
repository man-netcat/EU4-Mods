#!/bin/sh
# Build the Dynamic Names Core shim for EU4 v1.37.5.0 (Linux).
# Addresses in dynname_core.cpp are for this exact binary build; if the game
# updates, re-derive them (nm -C eu4 | grep ...) and bump the constants.
set -eu
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -fPIC -shared -o libdynname_core.so dynname_core.cpp stubs.S
echo "built libdynname_core.so"
nm -D libdynname_core.so | head -n 20 || true
