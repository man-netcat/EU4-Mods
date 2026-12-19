#!/bin/sh
# Build the Annexation Distance shim for EU4 v1.37.5.0 (Linux).
set -eu
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -fPIC -shared -I../../shim_common -o libannexdistance.so \
    annex.cpp \
    ../../shim_common/shim_log.cpp ../../shim_common/shim_country.cpp
echo "built libannexdistance.so"
echo "install: cp libannexdistance.so ~/libannexdistance.so"
