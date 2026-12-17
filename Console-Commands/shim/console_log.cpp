#include "common.h"
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <string>

namespace consolecmd {
static FILE* g_log = nullptr;
void logline(const char* fmt, ...) {
    char buf[1024];
    va_list ap; va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    fprintf(stderr, "[console-commands] %s\n", buf);
    if (!g_log) {
        const char* home = getenv("HOME");
        if (home) {
            std::string p = std::string(home) + "/console_commands.log";
            g_log = fopen(p.c_str(), "a");
        }
    }
    if (g_log) { fprintf(g_log, "[console-commands] %s\n", buf); fflush(g_log); }
}


} // namespace consolecmd
