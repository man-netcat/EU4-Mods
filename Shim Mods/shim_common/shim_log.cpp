#include "shim_log.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

namespace {
FILE* g_log = nullptr;
char g_tag[64] = "[shim]";
char g_fileName[128] = "shim.log";
bool g_inited = false;
} // namespace

namespace shimlog {

void init(const char* tag, const char* fileName) {
    if (g_inited) return;
    g_inited = true;
    if (tag) std::snprintf(g_tag, sizeof(g_tag), "%s", tag);
    if (fileName) std::snprintf(g_fileName, sizeof(g_fileName), "%s", fileName);
}

void vline(const char* fmt, va_list ap) {
    char buf[1024];
    vsnprintf(buf, sizeof(buf), fmt, ap);
    fprintf(stderr, "%s %s\n", g_tag, buf);
    if (!g_log) {
        const char* home = getenv("HOME");
        if (home) {
            std::string p = std::string(home) + "/" + g_fileName;
            g_log = fopen(p.c_str(), "a");
        }
    }
    if (g_log) { fprintf(g_log, "%s %s\n", g_tag, buf); fflush(g_log); }
}

void line(const char* fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vline(fmt, ap);
    va_end(ap);
}

uint64_t nowMs() {
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

} // namespace shimlog
