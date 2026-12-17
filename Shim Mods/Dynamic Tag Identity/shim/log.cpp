#include "log.h"
#include <chrono>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <string>

static FILE* g_log = nullptr;
void logline(const char* fmt, ...) {
    char buf[1024];
    va_list ap; va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    fprintf(stderr, "[dynname-core] %s\n", buf);
    if (!g_log) {
        const char* home = getenv("HOME");
        if (home) {
            std::string p = std::string(home) + "/dynname_core.log";
            g_log = fopen(p.c_str(), "a");
        }
    }
    if (g_log) { fprintf(g_log, "[dynname-core] %s\n", buf); fflush(g_log); }
}

uint64_t nowMs() {
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

