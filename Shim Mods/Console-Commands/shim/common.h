#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace consolecmd {
using CString = std::string;
struct CmdResult { bool ok; std::string msg; };
void logline(const char* fmt, ...);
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
