#!/bin/sh
# Build and run the shim's native tests: everything that needs no running
# game. With EU4_GAME set they also check all addresses and code bytes
# against the real binary.
set -eu
cd "$(dirname "$0")"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
g++ -O2 -std=c++17 -Wall -Wextra -pthread -I. -I../../shim_common -o "$out/test" \
    tests/*.cpp $(ls *.cpp | grep -v '^dynname_core.cpp$') stubs.S \
    ../../shim_common/shim_log.cpp ../../shim_common/shim_country.cpp
"$out/test"
