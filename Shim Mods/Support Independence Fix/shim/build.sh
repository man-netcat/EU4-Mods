#!/bin/sh
# Build the Support Independence Fix shim for EU4 v1.37.5.0 (Linux).
set -eu
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -fPIC -shared -I../../shim_common -o libsuppindfix.so \
    fix.cpp \
    ../../shim_common/shim_log.cpp ../../shim_common/shim_country.cpp
echo "built libsuppindfix.so"
echo "install: cp libsuppindfix.so ~/libsuppindfix.so"
