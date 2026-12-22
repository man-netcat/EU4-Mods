#!/bin/sh
# Build and run the dynname shim's native unit tests (pure logic
# only; engine-facing hooks/stubs are exercised live in-game).
set -eu
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -I. -I../../shim_common -o /tmp/opencode/test_dynname_core \
    tests/test_main.cpp config.cpp locdb.cpp rankdata.cpp transliterate.cpp \
    engine_api.cpp texmap_guard.cpp flags.cpp texture_loader.cpp guard.cpp blocks.cpp \
    ../../shim_common/shim_log.cpp ../../shim_common/shim_country.cpp
/tmp/opencode/test_dynname_core
