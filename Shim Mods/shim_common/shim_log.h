#pragma once
#include <cstdarg>
#include <cstdint>

// Shared shim logging (compiled into each shim .so separately).
// The composition root calls init() once with its log tag and file
// name; line() writes "[tag] msg" to stderr and ~/fileName.
namespace shimlog {
void init(const char* tag, const char* fileName);
void vline(const char* fmt, va_list ap);
void line(const char* fmt, ...);
uint64_t nowMs();
} // namespace shimlog
