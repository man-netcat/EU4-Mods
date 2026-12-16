// EU5 Map Font shim for EU4 1.37.5.0 (Linux).
// EU4 uppercases map names in CGenerateNamesWork::AddNameArea via a
// CString::ToUpper call at 0x1b5dcd4. NOP that call so map names keep
// their mixed case for the EU5-style map font.
// Build: ./build.sh ; load via LD_PRELOAD (see README).
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits.h>
#include <string>
#include <sys/mman.h>
#include <unistd.h>

namespace {
constexpr uintptr_t ADDR_MapNameToUpperCall = 0x1b5dcd4;

FILE* g_log = nullptr;
void logline(const char* fmt, ...) {
    char buf[1024];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    fprintf(stderr, "[eu5-mapfont] %s\n", buf);
    if (!g_log) {
        const char* home = getenv("HOME");
        if (home) {
            std::string p = std::string(home) + "/eu5_mapfont.log";
            g_log = fopen(p.c_str(), "a");
        }
    }
    if (g_log) {
        fprintf(g_log, "[eu5-mapfont] %s\n", buf);
        fflush(g_log);
    }
}

__attribute__((constructor)) void init() {
    char exe[PATH_MAX] = {0};
    ssize_t n = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
    if (n <= 0 || !strstr(exe, "eu4")) return;
    logline("loaded into %s", exe);

    const char* keepUpper = getenv("EU5_MAPFONT_UPPER");
    if (keepUpper && strcmp(keepUpper, "1") == 0) {
        logline("mapname ToUpper patch: disabled by EU5_MAPFONT_UPPER=1");
        return;
    }

    unsigned char* p = reinterpret_cast<unsigned char*>(ADDR_MapNameToUpperCall);
    static const unsigned char expectCall[] = {0xe8, 0x25, 0xf2, 0x9e, 0x00};
    if (memcmp(p, expectCall, sizeof(expectCall)) != 0) {
        logline("mapname ToUpper patch: call bytes mismatch at 0x1b5dcd4, skipped");
        return;
    }

    uintptr_t pageBase = ADDR_MapNameToUpperCall & ~uintptr_t(4095);
    if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) {
        logline("mapname ToUpper patch: mprotect failed");
        return;
    }
    memset(p, 0x90, 5);
    __builtin___clear_cache((char*)p, (char*)p + 5);
    mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
    logline("mapname ToUpper patch: NOPed call in AddNameArea");
}
} // namespace
