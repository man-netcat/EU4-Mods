// Support Independence Fix shim: guards the vanilla EU4 crash where
// CSupportIndependence::OnDisable dereferences an already-removed
// relation during peace-treaty annexation (ClearRelations -> Transfer).
//
// The shim tracks live CSupportIndependence objects: Link and OnEnable
// register, the deleting destructor unregisters. OnDisable for an
// unregistered (already torn down) object is skipped — the relation is
// already gone, so teardown is complete. Unregistered objects created
// via paths bypassing Link/OnEnable (e.g. save loading) fall back to a
// plausibility check on their country indices before calling orig.
//
// Trampoline: one shared low page for all four hooks (256-byte stride),
// same allocation strategy as Dynamic Tag Identity's HookInstaller.
#include "engine_api.h"
#include "shim_country.h"
#include "shim_log.h"

#include <cstdint>
#include <cstring>
#include <limits.h>
#include <mutex>
#include <sys/mman.h>
#include <unordered_set>

namespace {

using VoidMethodFn = void (*)(void*);
VoidMethodFn g_origOnDisable = nullptr;
VoidMethodFn g_origLink = nullptr;
VoidMethodFn g_origOnEnable = nullptr;
VoidMethodFn g_origD0 = nullptr;

std::mutex g_mutex;
std::unordered_set<void*> g_live;

bool rel32Fits(uintptr_t from, uintptr_t to) {
    int64_t d = (int64_t)to - (int64_t)(from + 5);
    return d >= INT32_MIN && d <= INT32_MAX;
}

unsigned char* g_page = nullptr;
uintptr_t g_pageOff = 0;

unsigned char* allocPage(uintptr_t target) {
    static const uintptr_t hints[] = {0x08000000, 0x10000000, 0x20000000,
                                      0x30000000, 0x01000000};
    for (uintptr_t h : hints) {
        void* m = mmap((void*)h, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                       MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (m == MAP_FAILED) continue;
        if (rel32Fits(target, (uintptr_t)m)) {
            shimlog::line("trampoline page at %p", m);
            return (unsigned char*)m;
        }
        munmap(m, 4096);
    }
    return nullptr;
}

bool installHook(uintptr_t target, void* hookFunc, int stolenLen,
                 void** trampolineOut) {
    if (!g_page) {
        g_page = allocPage(target);
        if (!g_page) return false;
    }
    if (g_pageOff + 256 > 4096) {
        shimlog::line("trampoline page full");
        return false;
    }
    unsigned char* t = g_page + g_pageOff;
    g_pageOff += 256;
    unsigned char* p = t;
    *p++ = 0x48; *p++ = 0xB8; memcpy(p, &hookFunc, 8); p += 8;
    *p++ = 0xFF; *p++ = 0xE0;
    while ((uintptr_t)p % 16) *p++ = 0xCC;
    unsigned char* origStub = p;
    memcpy(p, (void*)target, stolenLen); p += stolenLen;
    *p++ = 0xE9;
    int32_t back = (int32_t)((int64_t)(target + stolenLen) -
                             (int64_t)((uintptr_t)p + 4));
    memcpy(p, &back, 4); p += 4;
    __builtin___clear_cache((char*)t, (char*)p);

    if (!rel32Fits(target, (uintptr_t)t)) return false;
    uintptr_t pageBase = target & ~uintptr_t(4095);
    if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) {
        shimlog::line("mprotect failed for %p", (void*)target);
        return false;
    }
    unsigned char* dst = (unsigned char*)target;
    int32_t rel = (int32_t)((int64_t)(uintptr_t)t - (int64_t)(target + 5));
    dst[0] = 0xE9; memcpy(dst + 1, &rel, 4);
    for (int i = 5; i < stolenLen; ++i) dst[i] = 0x90;
    __builtin___clear_cache((char*)target, (char*)target + stolenLen);
    mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
    *trampolineOut = origStub;
    return true;
}

void hookLink(void* self) {
    g_origLink(self);
    std::lock_guard<std::mutex> lock(g_mutex);
    g_live.insert(self);
}

void hookOnEnable(void* self) {
    g_origOnEnable(self);
    std::lock_guard<std::mutex> lock(g_mutex);
    g_live.insert(self);
}

void hookD0(void* self) {
    {
        std::lock_guard<std::mutex> lock(g_mutex);
        g_live.erase(self);
    }
    g_origD0(self);
}

void hookOnDisable(void* self) {
    bool live = false;
    {
        std::lock_guard<std::mutex> lock(g_mutex);
        auto it = g_live.find(self);
        if (it != g_live.end()) {
            g_live.erase(it);
            live = true;
        }
    }
    if (live) {
        g_origOnDisable(self);
        return;
    }
    // Unregistered: either already torn down (the crash case) or created
    // via a path bypassing Link/OnEnable. Plausibility-check the country
    // indices; only call orig if they are sane.
    int16_t oi = *(int16_t*)((char*)self + suppindfix::SI_OVERLORD_IDX_OFF);
    int16_t si = *(int16_t*)((char*)self + suppindfix::SI_SUBJECT_IDX_OFF);
    void* db = *(void**)suppindfix::ADDR_CountryDataBasePtr;
    int count = 0;
    if (db)
        shimcommon::countryByIndexAt(db, suppindfix::COUNTRIES_OFF,
                                     suppindfix::COUNT_OFF, 0, &count);
    if (count > 0 && oi >= 0 && si >= 0 && oi < count && si < count) {
        shimlog::line("SI OnDisable unregistered but plausible (%p idx %d/%d), calling orig",
                      self, (int)oi, (int)si);
        g_origOnDisable(self);
    } else {
        shimlog::line("SI OnDisable skipped for dead relation %p (idx %d/%d count %d)",
                      self, (int)oi, (int)si, count);
    }
}

__attribute__((constructor)) void init() {
    shimlog::init("support-independence-fix", "suppind_fix.log");
    shimlog::line("init start");
    struct GuardHook { const char* name; uintptr_t addr; void* fn; int stolen; VoidMethodFn* orig; };
    GuardHook guards[] = {
        {"Link", suppindfix::ADDR_SI_Link, (void*)&hookLink, 11, &g_origLink},
        {"OnEnable", suppindfix::ADDR_SI_OnEnable, (void*)&hookOnEnable, 9, &g_origOnEnable},
        {"OnDisable", suppindfix::ADDR_SI_OnDisable, (void*)&hookOnDisable, 9, &g_origOnDisable},
        {"D0", suppindfix::ADDR_SI_D0, (void*)&hookD0, 9, &g_origD0},
    };
    for (auto& g : guards) {
        void* tramp = nullptr;
        if (installHook(g.addr, g.fn, g.stolen, &tramp)) {
            *g.orig = (VoidMethodFn)tramp;
            shimlog::line("hooked CSupportIndependence::%s (crash guard)", g.name);
        } else {
            shimlog::line("guard hook %s install failed (vanilla behaviour kept)", g.name);
        }
    }
}

}  // namespace
