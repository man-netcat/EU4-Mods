#pragma once
#include "shim_log.h"
#include <cstdarg>
#include <cstdint>

// Forwarding wrappers so existing logline()/nowMs() call sites are
// untouched; the implementation lives in shim_common/shim_log.cpp.
inline void logline(const char* fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    shimlog::vline(fmt, ap);
    va_end(ap);
}
inline uint64_t nowMs() { return shimlog::nowMs(); }
