#pragma once
#include <cstdint>
#include <string>
#include <vector>
#include "shim_types.h"
#include "shim_log.h"
#include <cstdarg>

namespace consolecmd {
struct CmdResult { bool ok; std::string msg; };
inline void logline(const char* fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    shimlog::vline(fmt, ap);
    va_end(ap);
}
inline std::string toLowerStr(std::string s) {
    for (char& c : s) if (c >= 'A' && c <= 'Z') c += 32;
    return s;
}
inline bool allDigits(const std::string& s) {
    if (s.empty()) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    return true;
}


} // namespace consolecmd
