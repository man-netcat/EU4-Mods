#pragma once
#include <cstdint>
#include <cstring>
#include <string>
using CString = std::string;
struct TagObj { char chars[4]; int16_t index; };
inline uint64_t tagWord(const TagObj* t) {
    uint64_t w = 0;
    memcpy(&w, t, sizeof(uint64_t) < 6 ? sizeof(uint64_t) : 6);
    return w;
}
