#!/bin/sh
# Build the EU5 Map Font shim for EU4 v1.37.5.0 (Linux).
# The address in mapfont_shim.cpp is for this exact binary build; if the game
# updates, re-derive it and bump the constant.
set -eu
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -fPIC -shared -o libeu5_mapfont.so mapfont_shim.cpp
echo "built libeu5_mapfont.so"
