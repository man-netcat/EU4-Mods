#!/bin/sh
# Build the Dynamic Names Core shim for EU4 v1.37.5.0 (Linux).
# Addresses in engine_api.h are for this exact binary build; if the game
# updates, re-derive them (nm -C eu4 | grep ...) and bump the constants.
set -eu
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -fPIC -shared -I../../shim_common -o libdynname_core.so \
    dynname_core.cpp guard.cpp engine_api.cpp config.cpp locdb.cpp \
    entries.cpp rankdata.cpp transliterate.cpp \
    flags.cpp colony_flags.cpp texture_loader.cpp texmap_guard.cpp hooks.cpp trampoline.cpp patches.cpp stubs.S \
    mapfit.cpp geometry.cpp glyph.cpp names.cpp blocks.cpp construction.cpp \
    ../../shim_common/shim_log.cpp ../../shim_common/shim_country.cpp
echo "built libdynname_core.so"
nm -D libdynname_core.so | head -n 20 || true
